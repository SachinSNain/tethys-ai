"""Check both neural input paths against the exported tile.

Models carry seeded random weights and the scaler is fitted on the tile itself. Both
are fixtures for interface checks; neither is suitable for training or mapping.
"""

import argparse
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import torch
from pyproj import Transformer

from scripts.audit_benchmark import centered_window, spatial_grid
from scripts.inference_adapters import (
    anchored_windows, core_slices, file_sha256, load_tile, read_window, score_spatial,
    score_tabular, tabular_rows,
)
from scripts.neural_models import FTTransformer, HydroUNet, NumericTransform
from scripts.profile_neural_models import feature_contract

ROOT = Path(__file__).resolve().parents[1]


def expect_rejected(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError("A reordered feature list was accepted")


def check_order(tile, transform, priors):
    names = tile.feature_names
    swapped = (names[1], names[0], *names[2:])
    expect_rejected(lambda: tabular_rows(tile, swapped))
    expect_rejected(lambda: transform.apply(torch.zeros(1, len(names)), swapped))
    wrong = replace(transform, feature_names=swapped)
    expect_rejected(lambda: score_tabular(FTTransformer(len(names)), wrong, tile))
    if priors:
        expect_rejected(lambda: score_spatial(HydroUNet(len(names), priors), wrong, tile, 32))
    rows, y, x = tabular_rows(tile, names)
    assert rows.shape == (int(tile.valid.sum()), len(names))
    np.testing.assert_array_equal(rows.numpy(), tile.values[:, y, x].T)


def check_windows(tile, patch):
    windows = anchored_windows(tile, patch)
    coverage = np.zeros(tile.valid.shape, dtype=int)
    edge_context = 0
    for window in windows:
        target, source = core_slices(window, tile.valid.shape)
        coverage[target] += 1
        data, inside = read_window(tile, window)
        assert data.shape == (len(tile.feature_names), patch, patch)
        assert inside[source].all()
        # Every in-tile context cell must be the same cell in the same channel order.
        wy, wx = np.nonzero(inside)
        np.testing.assert_array_equal(
            data[:, wy, wx], tile.values[:, wy + window.row, wx + window.column]
        )
        edge_context += not inside.all()
        west, south, east, north = window.bounds(tile)
        assert all(value % tile.cell == 0 for value in (west, south, east, north))
        # The core's lattice position is a whole multiple of the core size.
        assert (west / tile.cell + window.halo) % window.core == 0
        assert (-north / tile.cell + window.halo) % window.core == 0
    assert (coverage == 1).all()
    return windows, edge_context


def check_lattice_invariance(tile, transform, patch, model):
    """A tile cut at an arbitrary offset must reuse the same geographic windows."""
    dy, dx, size = 7, 11, 130
    tile = replace(tile, values=tile.values[:, :167, :167], valid=tile.valid[:167, :167])
    cropped = replace(
        tile, values=tile.values[:, dy:dy + size, dx:dx + size],
        valid=tile.valid[dy:dy + size, dx:dx + size],
        west=tile.west + dx * tile.cell, north=tile.north - dy * tile.cell,
    )

    def inside(source):
        height, width = source.valid.shape
        return {
            window.bounds(source): window for window in anchored_windows(source, patch)
            if window.row >= 0 and window.column >= 0
            and window.row + patch <= height and window.column + patch <= width
        }

    full, part = inside(tile), inside(cropped)
    shared = full.keys() & part.keys()
    assert shared and part.keys() <= full.keys()
    a = score_spatial(model, transform, tile, patch)
    b = score_spatial(model, transform, cropped, patch)
    largest = 0.0
    for bounds in shared:
        window = part[bounds]
        target, _ = core_slices(window, cropped.valid.shape)
        shifted = (slice(target[0].start + dy, target[0].stop + dy),
                   slice(target[1].start + dx, target[1].stop + dx))
        np.testing.assert_allclose(b[target], a[shifted], rtol=0, atol=1e-5)
        finite = np.isfinite(b[target])
        if finite.any():
            largest = max(largest, float(np.abs(b[target] - a[shifted])[finite].max()))
    return len(shared), largest


def check_nodata(tile, transform, models, patch):
    """Inject a hole into an in-memory copy; the exported tile is not modified."""
    values, valid = tile.values[:, :167, :167].copy(), tile.valid[:167, :167].copy()
    values[0, 70:76, 80:86] = np.nan
    valid[70:76, 80:86] = False
    holed = replace(tile, values=values, valid=valid)
    np.testing.assert_array_equal(np.isfinite(score_tabular(models["ft"], transform, holed)), valid)
    if "unet" in models:
        np.testing.assert_array_equal(np.isfinite(score_spatial(models["unet"], transform, holed, patch)), valid)
    assert tabular_rows(holed, holed.feature_names)[0].shape[0] == int(valid.sum())
    return int((~valid).sum())


def pilot_round_trip(tile):
    pilot = json.loads((ROOT / "runs/pilot/pilot.json").read_text(encoding="utf-8"))
    project = Transformer.from_crs("EPSG:4326", pilot["grid"]["crs"], always_xy=True)
    audit_grid = spatial_grid({"crs": pilot["grid"]["crs"], "cell_size_m": tile.cell,
                               "crs_transform": [30, 0, tile.west, 0, -30, tile.north]})
    results = []
    for sample in pilot["samples"]:
        x, y = project.transform(sample["longitude"], sample["latitude"])
        row, column = int((tile.north - y) // tile.cell), int((x - tile.west) // tile.cell)
        if not (0 <= row < tile.valid.shape[0] and 0 <= column < tile.valid.shape[1]):
            continue
        vector = tile.values[:, row, column]
        windows = {}
        for patch in (32, 64):
            owner = [w for w in anchored_windows(tile, patch)
                     if w.row + w.halo <= row < w.row + w.halo + w.core
                     and w.column + w.halo <= column < w.column + w.halo + w.core]
            assert len(owner) == 1
            owning = list(owner[0].bounds(tile))
            centred = list(centered_window((row, column), patch, audit_grid))
            windows[str(patch)] = {
                "owning_window_bounds": owning, "audit_centred_window_bounds": centred,
                "audit_window_matches": owning == centred,
            }
        results.append({
            "evidence_id": sample["evidence_id"], "row": row, "column": column,
            "feature_vector": {n: round(float(v), 4) for n, v in zip(tile.feature_names, vector)},
            "elevation_minus_pilot_m": float(vector[tile.feature_names.index("elevation")] - sample["surface_elevation_m"]),
            "slope_minus_pilot_deg": float(vector[tile.feature_names.index("slope")] - sample["surface_slope_deg"]),
            "windows": windows,
        })
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tile", type=Path, default=ROOT / "runs/phase2/tile")
    parser.add_argument("--output", type=Path,
                        default=ROOT / "runs/phase2/reports/model_input_check.json")
    args = parser.parse_args()
    torch.manual_seed(42)
    torch.set_num_threads(2)
    tile = load_tile(args.tile)
    manifest_path = args.tile / "feature_manifest.json"
    names, priors = feature_contract(json.loads(manifest_path.read_bytes()))
    assert names == tile.feature_names
    rows, _, _ = tabular_rows(tile, tile.feature_names)
    transform = NumericTransform.fit(rows, tile.feature_names)
    models = {"ft": FTTransformer(len(names)).eval()}
    if priors:
        models["unet"] = HydroUNet(len(names), priors).eval()
    check_order(tile, transform, priors)

    ft_scores = score_tabular(models["ft"], transform, tile)
    np.testing.assert_array_equal(np.isfinite(ft_scores), tile.valid)
    report = {
        "data_status": "real predictors, fixture weights and fixture scaler",
        "release_status": "provisional", "benchmark_status": "unavailable",
        "manifest_sha256": file_sha256(manifest_path),
        "feature_names": tile.feature_names, "feature_order_verified": True,
        "reordered_features_rejected": True,
        "hydrology_prior_channels": {names[i]: i for i in priors},
        "ft_input_shape": [rows.shape[0], rows.shape[1]], "patches": {},
    }
    if not priors:
        report["hydro_unet_status"] = "unavailable_without_manifest_priors"
    for patch in (32, 64) if priors else ():
        windows, edge_context = check_windows(tile, patch)
        np.testing.assert_array_equal(
            np.isfinite(score_spatial(models["unet"], transform, tile, patch)), tile.valid
        )
        shared, largest = check_lattice_invariance(tile, transform, patch, models["unet"])
        report["patches"][str(patch)] = {
            "core": patch // 2, "halo": patch // 4, "windows": len(windows),
            "windows_using_replicate_padding": edge_context,
            "each_cell_owned_once": True,
            "lattice_invariance_windows_compared": shared,
            "lattice_invariance_max_score_difference": largest,
            # The profile script starts its cores at the tile corner instead.
            "tile_corner_offset_from_lattice_cells": {
                "columns": (tile.west // tile.cell) % (patch // 2),
                "rows": (-(tile.north // tile.cell)) % (patch // 2),
            },
        }
    report["injected_nodata_pixels_left_unscored"] = check_nodata(tile, transform, models, 64)
    report["pilot_points"] = pilot_round_trip(tile) if {"elevation", "slope"} <= set(names) else []
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
