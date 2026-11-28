"""Citywide v0.3 predictor stack: the unchanged v0.2 method on the GBA ward extent.

    python -m scripts.build_stack_v03 [--skip-fetch]

The v0.2 fetch and build modules are reused as they are; only their grid, output folder and
version label are replaced here, so v0.2 code and outputs stay untouched. Afterwards this
script adds coverage for every inventory observation and an overlap comparison with v0.2.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer

import scripts.build_stack_v02 as build
import scripts.fetch_phase2_v02 as fetch
from scripts.phase2_v02_grid import CELL, INVENTORY, PATCH, ROOT
from scripts.phase2_v03_grid import citywide_grid
from scripts.window_lattice import WindowLattice

OUTPUT = ROOT / "runs/phase2/v0.3"
VERSION = "phase2-stack-v0.3.0"
V02 = ROOT / "runs/phase2/v0.2"
GRID = citywide_grid()


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def configure():
    for module in (fetch, build):
        module.stack_grid = lambda inventory_path=None: GRID
    build.OUTPUT = OUTPUT
    build.VERSION = VERSION
    original = build.coverage_markdown
    build.coverage_markdown = lambda report: original(report).replace("# v0.2 coverage", "# v0.3 coverage")


def all_observation_coverage(mask, names, stack):
    """Point, uncertainty-cell and 64-cell window validity for every inventory observation."""
    lattice = WindowLattice(GRID.west, GRID.north, CELL)
    project = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    rows = []
    for o in json.loads(INVENTORY.read_text(encoding="utf-8"))["observations"]:
        if o.get("longitude") is None or o.get("latitude") is None:
            rows.append({"evidence_id": o["evidence_id"], "site_id": o["site_id"],
                         "benchmark_status": o["benchmark_status"], "geocode": "withheld or unresolved",
                         "point_inside_stack": False, "point_valid": False, "windows_fully_valid": False})
            continue
        x, y = project.transform(o["longitude"], o["latitude"])
        r, c = int((GRID.north - y) // CELL), int((x - GRID.west) // CELL)
        inside = 0 <= r < GRID.height and 0 <= c < GRID.width
        cells = lattice.uncertainty_cells(x, y, o["positional_uncertainty_m"])
        windows = {lattice.owning_window(rr, cc, PATCH) for rr, cc in cells}
        full, valid_inputs = True, []
        for w in windows:
            r0, c0 = w.row, w.column
            ok = 0 <= r0 and r0 + PATCH <= GRID.height and 0 <= c0 and c0 + PATCH <= GRID.width
            full &= ok
            valid_inputs.append(int(mask[max(r0, 0):r0 + PATCH, max(c0, 0):c0 + PATCH].sum()) if ok else None)
        cell_valid = [bool(mask[rr, cc]) for rr, cc in cells if 0 <= rr < GRID.height and 0 <= cc < GRID.width]
        rows.append({
            "evidence_id": o["evidence_id"], "site_id": o["site_id"], "benchmark_status": o["benchmark_status"],
            "positional_uncertainty_m": o["positional_uncertainty_m"], "point_inside_stack": inside,
            "point_valid": bool(inside and mask[r, c]), "uncertainty_cells": len(cells),
            "uncertainty_cells_valid": sum(cell_valid), "windows_64": len(windows),
            "windows_fully_inside": full, "window_valid_input_cells": valid_inputs,
            "windows_fully_valid": full and all(v == PATCH * PATCH for v in valid_inputs),
        })
    return rows


def compare_with_v02(stack, names):
    """Cell-by-cell agreement on the v0.2 footprint, which lies inside the citywide grid."""
    with rasterio.open(V02 / "predictors_30m.tif") as source:
        old, old_names, transform = source.read(), list(source.descriptions), source.transform
    r0 = int(round((GRID.north - transform.f) / CELL))
    c0 = int(round((transform.c - GRID.west) / CELL))
    h, w = old.shape[1:]
    result = {"offset_rows_cols": [r0, c0]}
    for i, name in enumerate(old_names):
        if name not in names:
            result[name] = "not in v0.3"
            continue
        new = stack[names.index(name), r0:r0 + h, c0:c0 + w]
        both = (old[i] != -9999) & (new != -9999)
        diff = np.abs(old[i][both] - new[both])
        result[name] = {"cells_compared": int(both.sum()), "identical_share": round(float((diff == 0).mean()), 6),
                        "max_abs_difference": float(diff.max()) if diff.size else None,
                        "p99_abs_difference": float(np.quantile(diff, 0.99)) if diff.size else None,
                        "validity_disagreements": int(((old[i] != -9999) != (new != -9999)).sum())}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-fetch", action="store_true")
    parser.add_argument("--post-only", action="store_true", help="Only add coverage and comparison reports")
    args = parser.parse_args()
    configure()
    print(f"v0.3 grid {GRID.width} x {GRID.height}, bounds {GRID.bounds}", flush=True)
    if not args.post_only:
        if not args.skip_fetch:
            sys.argv = [sys.argv[0]]
            fetch.main()
        build.main()

    manifest_path = OUTPUT / "feature_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    names = manifest["feature_names"]
    with rasterio.open(OUTPUT / "predictors_30m.tif") as source:
        stack = source.read()
    with rasterio.open(OUTPUT / "valid_mask_30m.tif") as source:
        mask = source.read(1) == 1
    coverage = all_observation_coverage(mask, names, stack)
    (OUTPUT / "coverage_all_observations.json").write_text(json.dumps({
        "stack_version": VERSION, "inventory_sha256": sha256(INVENTORY),
        "note": "All 30 inventory observations, including those not yet reviewed. Only "
                "pending_benchmark_freeze rows are reviewed positives; the rest are leads.",
        "summary": {"observations": len(coverage), "points_inside": sum(r["point_inside_stack"] for r in coverage),
                    "points_valid": sum(r["point_valid"] for r in coverage),
                    "windows_fully_valid": sum(r["windows_fully_valid"] for r in coverage)},
        "observations": coverage}, indent=1), encoding="utf-8")
    comparison = compare_with_v02(stack, names)
    (OUTPUT / "comparison_with_v02.json").write_text(json.dumps(comparison, indent=1), encoding="utf-8")
    manifest["citywide_extension"] = {
        "method": "v0.2 code and validation rules unchanged; grid, output folder and version replaced",
        "grid_rule": "GBA 2025 ward bounding box + 1.5 km, snapped outward to 64-cell window cores",
        "wrapper_code": {p: sha256(ROOT / p) for p in ("scripts/build_stack_v03.py", "scripts/phase2_v03_grid.py")},
        "extra_reports": {n: sha256(OUTPUT / n) for n in ("coverage_all_observations.json", "comparison_with_v02.json")},
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in comparison.items()}, indent=1)[:3000])
    print("done", flush=True)


if __name__ == "__main__":
    main()
