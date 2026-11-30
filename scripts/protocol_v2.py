"""Shared rules for the Protocol v2 BBMP vulnerable-point benchmark. Settings are in configs/protocol_v2.json."""

import hashlib
import json
from math import floor
from pathlib import Path

import numpy as np
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/protocol_v2.json"
OUTPUT = ROOT / "runs/protocol_v2/v0.2"
PRIVATE = ROOT / "data/raw/protocol_v2"  # Git ignores this; reuse terms for the BBMP list are not confirmed
REVIEWED_STATUS = "pending_benchmark_freeze"


def load_config(path=CONFIG):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256(path):
    """Hash text with LF line endings, so Windows and macOS checkouts agree."""
    data = Path(path).read_bytes()
    if Path(path).suffix in {".csv", ".json", ".geojson", ".md", ".py"}:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def verified_sites(inventory_path):
    """One projected point per reviewed site. Any record outside 2022-2024 stops the run."""
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    sites = {}
    for row in json.loads(Path(inventory_path).read_text(encoding="utf-8"))["observations"]:
        if row["benchmark_status"] != REVIEWED_STATUS:
            continue
        if not "2022-01-01" <= row["event_date_ist"] <= "2024-12-31":
            raise SystemExit(f"{row['evidence_id']} is outside 2022-2024")
        sites.setdefault(row["site_id"], []).append(to_utm.transform(row["longitude"], row["latitude"]))
    return {site: tuple(np.mean(points, axis=0)) for site, points in sorted(sites.items())}


def group_points(xy, distance):
    """Single-linkage groups: points joined by a chain of steps no longer than `distance`."""
    xy = np.asarray(xy, float)
    parent = list(range(len(xy)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(xy)):
        for j in np.flatnonzero(np.hypot(*(xy[:i] - xy[i]).T) <= distance) if i else ():
            parent[find(i)] = find(int(j))
    return [find(i) for i in range(len(xy))]


def _cuts(values, parts, block):
    """Cut lines on block edges that give the most even counts."""
    values, cuts = np.sort(np.asarray(values, float)), []
    edges = np.arange(floor(values[0] / block) + 1, floor(values[-1] / block) + 1) * block
    for k in range(1, parts):
        options = [e for e in edges if not cuts or e > cuts[-1]]
        if not options:
            raise ValueError("Not enough blocks for the requested folds")
        target = len(values) * k / parts
        cuts.append(float(min(options, key=lambda e: (abs(np.searchsorted(values, e) - target), e))))
    return cuts


def make_folds(xy, columns, rows, block):
    """Compact rectangular folds. Every boundary is a block edge, so no block is split."""
    xy = np.asarray(xy, float)
    x_cuts = _cuts(xy[:, 0], columns, block)
    column = np.searchsorted(x_cuts, xy[:, 0], side="right")
    return {"block_m": block, "x_cuts": x_cuts,
            "y_cuts": [_cuts(xy[column == c, 1], rows, block) for c in range(columns)]}


def fold_of(xy, folds):
    xy = np.asarray(xy, float).reshape(-1, 2)
    column = np.searchsorted(folds["x_cuts"], xy[:, 0], side="right")
    rows = len(folds["y_cuts"][0]) + 1
    row = np.array([np.searchsorted(folds["y_cuts"][c], y, side="right") for c, y in zip(column, xy[:, 1])], int)
    return column * rows + row


def block_of(x, y, block):
    return f"{floor(x / block)}:{floor(y / block)}"


def purge(train_xy, evaluation_xy, distance):
    """True for training rows at least `distance` (Chebyshev) from every evaluation row."""
    train_xy, evaluation_xy = np.asarray(train_xy, float), np.asarray(evaluation_xy, float)
    keep = np.ones(len(train_xy), bool)
    for point in evaluation_xy:
        keep &= np.abs(train_xy - point).max(axis=1) >= distance
    return keep


def wilson(successes, total, z=1.959964):
    """95% Wilson interval for a proportion."""
    if total == 0:
        return [None, None]
    p, d = successes / total, 1 + z * z / total
    centre = (p + z * z / (2 * total)) / d
    half = z * np.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / d
    return [float(max(0, centre - half)), float(min(1, centre + half))]
