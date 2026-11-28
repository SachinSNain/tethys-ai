"""Geographic ownership and full source windows for central-crop U-Net inference."""

from dataclasses import dataclass
from math import floor, isfinite


@dataclass(frozen=True, order=True)
class Window:
    row: int
    column: int
    size: int

    @property
    def halo(self):
        return self.size // 4

    @property
    def core(self):
        return self.size // 2

    def bounds(self, grid):
        """West, south, east, north of the input, including halo context."""
        west = grid.west + self.column * grid.cell
        north = grid.north - self.row * grid.cell
        extent = self.size * grid.cell
        return west, north - extent, west + extent, north


@dataclass(frozen=True)
class WindowLattice:
    west: float
    north: float
    cell: float

    def __post_init__(self):
        if (not all(map(isfinite, (self.west, self.north, self.cell))) or self.cell <= 0
                or self.west % self.cell or self.north % self.cell):
            raise ValueError("Grid origin must be on the zero-anchored cell lattice")

    def pixel(self, x, y):
        return floor((self.north - y) / self.cell), floor((x - self.west) / self.cell)

    def owning_window(self, row, column, size):
        if not isinstance(size, int) or size <= 0 or size % 4:
            raise ValueError("Patch size must be a positive multiple of four")
        origin_row = -int(self.north / self.cell)
        origin_column = int(self.west / self.cell)
        core, halo = size // 2, size // 4
        row = (origin_row + row) // core * core - origin_row - halo
        column = (origin_column + column) // core * core - origin_column - halo
        return Window(row, column, size)

    def windows_for_extent(self, height, width, size):
        first = self.owning_window(0, 0, size)
        last = self.owning_window(height - 1, width - 1, size)
        return [
            Window(row, column, size)
            for row in range(first.row, last.row + 1, first.core)
            for column in range(first.column, last.column + 1, first.core)
        ]

    def bounds_for_cells(self, cells, size):
        """Full source footprints of all owning windows reached by these cells."""
        owners = {self.owning_window(row, col, size) for row, col in cells}
        return tuple(window.bounds(self) for window in sorted(owners))

    def uncertainty_cells(self, x, y, radius):
        """Cells with positive-area overlap with the circle, or the point cell at zero."""
        if radius == 0:
            return (self.pixel(x, y),)
        first_row, first_col = self.pixel(x - radius, y + radius)
        last_row, last_col = self.pixel(x + radius, y - radius)
        cells = []
        for row in range(first_row, last_row + 1):
            for col in range(first_col, last_col + 1):
                west = self.west + col * self.cell
                north = self.north - row * self.cell
                dx = max(west - x, x - west - self.cell, 0)
                dy = max(y - north, north - self.cell - y, 0)
                if dx ** 2 + dy ** 2 < radius ** 2:
                    cells.append((row, col))
        return tuple(cells)
