"""Tile loading and the FT-Transformer / U-Net adapters on the common grid.

Windows are anchored to the CRS lattice (origin 0, 0), not to the tile corner. Each
cell has one owning window whose central core is half the patch. Context beyond the
tile is replicate padding and is flagged in the context mask.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
import torch

from scripts.phase2_grid import CRS, NODATA
from scripts.window_lattice import WindowLattice


@dataclass(frozen=True)
class Tile:
    values: np.ndarray  # [C, H, W] float32, NaN where NoData
    valid: np.ndarray  # [H, W] bool
    feature_names: tuple[str, ...]
    west: int
    north: int
    cell: int


def file_sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def load_tile(directory):
    """Load the tile only if files, grid, band order and mask agree with the manifest."""
    directory = Path(directory)
    manifest = json.loads((directory / "feature_manifest.json").read_text(encoding="utf-8"))
    names = tuple(manifest["feature_names"])
    for filename, expected in manifest["files"].items():
        if file_sha256(directory / filename) != expected:
            raise ValueError(f"Checksum mismatch: {filename}")
    if names != tuple(row["name"] for row in manifest["features"]):
        raise ValueError("Manifest feature order is internally inconsistent")
    grid = manifest["grid"]
    arrays = {}
    for filename in ("predictors_30m.tif", manifest["mask"]["file"]):
        with rasterio.open(directory / filename) as source:
            if (source.crs.to_string() != CRS or list(source.transform)[:6] != grid["crs_transform"]
                    or [source.height, source.width] != grid["shape"]):
                raise ValueError(f"Grid mismatch: {filename}")
            arrays[filename] = source.read()
            if filename == "predictors_30m.tif":
                if source.descriptions != names or source.nodata != NODATA:
                    raise ValueError("Band order or NoData differs from the manifest")
                if set(source.dtypes) != {"float32"}:
                    raise ValueError("Predictors must be float32")
    raw = arrays["predictors_30m.tif"]
    mask = arrays[manifest["mask"]["file"]][0]
    present = np.isfinite(raw) & (raw != NODATA)
    if not np.isin(mask, (0, 1)).all() or not np.array_equal(mask == 1, present.all(axis=0)):
        raise ValueError("Valid mask disagrees with predictor NoData")
    cell, _, west, _, _, north = grid["crs_transform"]
    return Tile(np.where(present, raw, np.nan), mask == 1, names, west, north, cell)


def require_order(tile, feature_names):
    if tuple(feature_names) != tile.feature_names:
        raise ValueError("Model feature order differs from the tile manifest")


def tabular_rows(tile, feature_names):
    """Return [N, F] rows for valid pixels, in row-major order, with their indices."""
    require_order(tile, feature_names)
    rows, columns = np.nonzero(tile.valid)
    return torch.from_numpy(tile.values[:, rows, columns].T.copy()), rows, columns


def anchored_windows(tile, patch):
    """Windows whose cores partition the CRS lattice and cover the tile."""
    height, width = tile.valid.shape
    lattice = WindowLattice(tile.west, tile.north, tile.cell)
    return lattice.windows_for_extent(height, width, patch)


def core_slices(window, shape):
    """Matching (tile, window) slices for the part of the core inside the tile."""
    tile_slices, window_slices = [], []
    for origin, length in zip((window.row, window.column), shape):
        start = origin + window.halo
        low, high = max(start, 0), min(start + window.core, length)
        tile_slices.append(slice(low, high))
        window_slices.append(slice(low - origin, high - origin))
    return tuple(tile_slices), tuple(window_slices)


def read_window(tile, window):
    """Return [C, P, P] raw values and a [P, P] mask of cells that are inside the tile."""
    height, width = tile.valid.shape
    rows = np.arange(window.row, window.row + window.size)
    columns = np.arange(window.column, window.column + window.size)
    inside = ((rows >= 0) & (rows < height))[:, None] & ((columns >= 0) & (columns < width))[None, :]
    patch = tile.values[:, np.clip(rows, 0, height - 1)[:, None], np.clip(columns, 0, width - 1)]
    return patch, inside


@torch.inference_mode()
def score_tabular(model, transform, tile, device="cpu", batch=4096):
    rows, y, x = tabular_rows(tile, transform.feature_names)
    model.eval()
    scores = np.full(tile.valid.shape, np.nan, dtype="float32")
    if len(rows):
        output = torch.cat([
            model(transform.apply(chunk.to(device), tile.feature_names)).sigmoid().cpu()
            for chunk in rows.split(batch)
        ])
        scores[y, x] = output.numpy()
    return scores


@torch.inference_mode()
def score_spatial(model, transform, tile, patch, device="cpu", batch=8):
    """Central-crop scoring. NoData inputs are imputed for context and never scored."""
    require_order(tile, transform.feature_names)
    model.eval()
    scores = np.full(tile.valid.shape, np.nan, dtype="float32")
    writes = np.zeros(tile.valid.shape, dtype="int16")
    windows = anchored_windows(tile, patch)
    for start in range(0, len(windows), batch):
        group = windows[start:start + batch]
        inputs = torch.from_numpy(np.stack([read_window(tile, w)[0] for w in group])).to(device)
        inputs = transform.apply(inputs.movedim(1, -1), tile.feature_names).movedim(-1, 1)
        outputs = model(inputs).sigmoid().cpu().numpy()
        for window, output in zip(group, outputs):
            target, source = core_slices(window, tile.valid.shape)
            scores[target] = output[source]
            writes[target] += 1
    if not (writes == 1).all():
        raise RuntimeError("Every tile cell must have exactly one owning window")
    scores[~tile.valid] = np.nan
    return scores
