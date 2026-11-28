"""The v0.2 stack extent, derived from reviewed sites and the shared window lattice.

The inventory is only read. Window geometry comes from scripts.window_lattice.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from pyproj import Transformer

from scripts.phase2_grid import CRS, GRID
from scripts.window_lattice import WindowLattice

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "data/interim/flood_inventory.json"
REVIEWED_STATUS = "pending_benchmark_freeze"
CELL = 30
PATCH = 64
MARGIN_CELLS = 32  # one 64-cell core beyond the required windows


@dataclass(frozen=True)
class StackGrid:
    west: int
    north: int
    width: int
    height: int
    cell: int = CELL

    @property
    def transform(self):
        return [self.cell, 0, self.west, 0, -self.cell, self.north]

    @property
    def bounds(self):
        return [self.west, self.north - self.height * self.cell,
                self.west + self.width * self.cell, self.north]

    @property
    def shape(self):
        return (self.height, self.width)

    def lonlat_bounds(self, margin=0):
        project = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
        west, south, east, north = self.bounds
        points = [project.transform(x, y) for x in (west - margin, east + margin)
                  for y in (south - margin, north + margin)]
        longitudes, latitudes = zip(*points)
        return [min(longitudes), min(latitudes), max(longitudes), max(latitudes)]


def reviewed_observations(inventory_path=INVENTORY):
    observations = json.loads(Path(inventory_path).read_text(encoding="utf-8"))["observations"]
    reviewed = [row for row in observations if row["benchmark_status"] == REVIEWED_STATUS]
    project = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    return [
        {**row, "xy": project.transform(row["longitude"], row["latitude"])} for row in reviewed
    ]


def required_windows(grid, observation, patch=PATCH):
    """Owning windows of every cell that the point uncertainty circle touches."""
    lattice = WindowLattice(grid.west, grid.north, grid.cell)
    x, y = observation["xy"]
    cells = lattice.uncertainty_cells(x, y, observation["positional_uncertainty_m"])
    owners = {}
    for row, column in cells:
        owners.setdefault(lattice.owning_window(row, column, patch), []).append((row, column))
    return cells, owners


def stack_grid(inventory_path=INVENTORY):
    """Union of all required windows and the v0.1 Bellandur tile, plus a margin."""
    reference = StackGrid(0, 0, 1, 1)
    boxes = [GRID.bounds]
    for observation in reviewed_observations(inventory_path):
        _, owners = required_windows(reference, observation)
        boxes += [window.bounds(reference) for window in owners]
    margin = MARGIN_CELLS * CELL
    west = min(box[0] for box in boxes) - margin
    south = min(box[1] for box in boxes) - margin
    east = max(box[2] for box in boxes) + margin
    north = max(box[3] for box in boxes) + margin
    return StackGrid(int(west), int(north), int((east - west) // CELL),
                     int((north - south) // CELL))
