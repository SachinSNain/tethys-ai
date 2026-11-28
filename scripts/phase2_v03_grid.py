"""The v0.3 citywide stack extent: the GBA 2025 ward layer's bounding box on the predictor lattice.

Ward geometry is read only for its outer bounds. The box is padded by MARGIN_M and snapped
outward to the zero-anchored 30 m lattice, then rounded out to whole 64-cell window cores so
the U-Net lattice tiles it without partial cores at the edges.
"""

import json
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import shape

from scripts.phase2_v02_grid import CELL, ROOT, StackGrid

WARDS = ROOT / "data/raw/pilot/gba_wards_2025_bharatlas.geojson"
MARGIN_M = 1500
CORE = 32 * CELL  # 64-cell window core


def ward_bounds_utm(path=WARDS):
    features = json.loads(Path(path).read_text(encoding="utf-8"))["features"]
    bounds = shapely.bounds([shape(f["geometry"]) for f in features])
    west, south, east, north = bounds[:, 0].min(), bounds[:, 1].min(), bounds[:, 2].max(), bounds[:, 3].max()
    project = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    xs, ys = zip(*[project.transform(x, y) for x in np.linspace(west, east, 50) for y in (south, north)] +
                 [project.transform(x, y) for x in (west, east) for y in np.linspace(south, north, 50)])
    return min(xs), min(ys), max(xs), max(ys)


def citywide_grid(path=WARDS):
    west, south, east, north = ward_bounds_utm(path)
    west = np.floor((west - MARGIN_M) / CORE) * CORE
    south = np.floor((south - MARGIN_M) / CORE) * CORE
    east = np.ceil((east + MARGIN_M) / CORE) * CORE
    north = np.ceil((north + MARGIN_M) / CORE) * CORE
    return StackGrid(int(west), int(north), int((east - west) // CELL), int((north - south) // CELL))


if __name__ == "__main__":
    grid = citywide_grid()
    print(grid, grid.bounds, f"{grid.width * grid.height:,} cells")
