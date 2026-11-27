"""The Phase 2 tile grid and the anchored U-Net window lattice."""

from dataclasses import dataclass

from pyproj import Transformer

CRS = "EPSG:32643"
NODATA = -9999.0


@dataclass(frozen=True)
class TileGrid:
    west: int
    north: int
    size: int
    cell: int = 30

    @property
    def transform(self):
        return [self.cell, 0, self.west, 0, -self.cell, self.north]

    @property
    def bounds(self):
        extent = self.size * self.cell
        return [self.west, self.north - extent, self.west + extent, self.north]

    def lonlat_bounds(self):
        project = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
        west, south, east, north = self.bounds
        points = [project.transform(x, y) for x in (west, east) for y in (south, north)]
        longitudes, latitudes = zip(*points)
        return [min(longitudes), min(latitudes), max(longitudes), max(latitudes)]


# Bellandur / Mahadevapura extent proposed in the Lane B source review. It contains the
# 32 x 32 Ecospace pilot tile on the same 30 m lattice.
GRID = TileGrid(west=788280, north=1433430, size=167)
