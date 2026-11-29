"""Polygon flood-site supports on the zero-anchored 30 m lattice (docs/polygon_site_design.md).

Point supports keep their existing circle rules in `scripts.window_lattice`; nothing here
changes them. A polygon support is a mapped outline (for example a gated complex) with an
edge uncertainty in metres. Four cell sets are derived from it:

- support cells: positive-area overlap with the outline grown by the edge uncertainty.
  They own the U-Net windows and are used for leakage checks.
- evaluation cells: cell centres inside the outline. The site score is their median valid score.
- interior (training) cells: cell centres inside the outline shrunk by the edge uncertainty,
  on a spaced sub-lattice, capped, with weights that sum to one per site.
- blocks touched: 2 km blocks reached by the grown outline, which must share one fold.
"""

from math import ceil, floor, isfinite

from shapely import Polygon, box, get_coordinates
from shapely.geometry import Point
from shapely.validation import explain_validity

POLYGON_MAX_AREA_M2 = 250_000      # 25 ha: a complex or layout, not a neighbourhood
POLYGON_EDGE_LIMIT_M = 50          # same limit as the point cutoff
INTERIOR_SPACING_CELLS = 2         # 60 m between sampled interior cells at 30 m
INTERIOR_CELL_CAP = 16
BUFFER_SEGMENTS = 16


def project_polygon(geojson, transformer):
    """GeoJSON Polygon in EPSG:4326 to a validated shapely Polygon in grid metres."""
    if not isinstance(geojson, dict) or geojson.get("type") != "Polygon":
        raise ValueError("Polygon sites need a single GeoJSON Polygon")
    rings = geojson.get("coordinates")
    if not isinstance(rings, (list, tuple)) or not rings or not all(valid_ring(ring) for ring in rings):
        raise ValueError("Polygon sites need closed rings of finite coordinate pairs")
    if any(not (-180 <= lon <= 180 and -90 <= lat <= 90) for ring in rings for lon, lat in ring):
        raise ValueError("Polygon inventory coordinates must be longitude and latitude in EPSG:4326")
    projected = [[transformer.transform(lon, lat, errcheck=True) for lon, lat in ring] for ring in rings]
    polygon = Polygon(projected[0], projected[1:])
    if not polygon.is_valid or polygon.is_empty:
        raise ValueError(f"Invalid polygon: {explain_validity(polygon)}")
    return polygon


def valid_ring(ring):
    return (isinstance(ring, (list, tuple)) and len(ring) >= 4 and ring[0] == ring[-1]
            and all(isinstance(xy, (list, tuple)) and len(xy) == 2
                    and all(type(value) in (int, float) and isfinite(value) for value in xy) for xy in ring))


def ring_coordinates(polygon):
    """Hashable exterior ring for `SiteSupport.polygon`. Holes are not used for supports."""
    return tuple(map(tuple, get_coordinates(polygon.exterior).tolist()))


def polygon_from_ring(ring):
    if not valid_ring(ring):
        raise ValueError("Polygon sites need a closed ring of finite coordinate pairs")
    return Polygon(ring)


def check_polygon(polygon, edge_m):
    """Return the reason a polygon cannot be a benchmark support, or None."""
    if not isfinite(edge_m) or edge_m < 0:
        raise ValueError("Edge uncertainty must be finite and non-negative")
    if edge_m > POLYGON_EDGE_LIMIT_M:
        return "edge_uncertainty_over_limit"
    if polygon.area > POLYGON_MAX_AREA_M2:
        return "polygon_area_over_limit"
    return None


def _cell_box(lattice, row, column):
    west = lattice.west + column * lattice.cell
    north = lattice.north - row * lattice.cell
    return box(west, north - lattice.cell, west + lattice.cell, north)


def _cell_center(lattice, row, column):
    return Point(lattice.west + (column + 0.5) * lattice.cell, lattice.north - (row + 0.5) * lattice.cell)


def _candidate_cells(lattice, geometry):
    west, south, east, north = geometry.bounds
    first_row, first_col = lattice.pixel(west, north)
    last_row, last_col = lattice.pixel(east, south)
    return ((row, col) for row in range(first_row, last_row + 1) for col in range(first_col, last_col + 1))


def support_cells(lattice, polygon, edge_m):
    grown = polygon.buffer(edge_m, quad_segs=BUFFER_SEGMENTS) if edge_m else polygon
    return tuple(cell for cell in _candidate_cells(lattice, grown)
                 if grown.intersection(_cell_box(lattice, *cell)).area > 0)


def evaluation_cells(lattice, polygon):
    cells = tuple(cell for cell in _candidate_cells(lattice, polygon)
                  if polygon.contains(_cell_center(lattice, *cell)))
    if cells:
        return cells
    point = polygon.representative_point()
    return (lattice.pixel(point.x, point.y),)


def interior_cells(lattice, polygon, edge_m, spacing=INTERIOR_SPACING_CELLS, cap=INTERIOR_CELL_CAP):
    """Spaced, capped training cells whose centres lie in the outline shrunk by the edge.

    The sub-lattice uses global row and column indices, so the choice does not depend on
    the tile. Thinning keeps every k-th cell in row-major order. An empty result means the
    polygon has no reliable interior and supplies no training cells.
    """
    core = polygon.buffer(-edge_m, quad_segs=BUFFER_SEGMENTS) if edge_m else polygon
    if core.is_empty:
        return ()
    origin_row, origin_col = -int(lattice.north / lattice.cell), int(lattice.west / lattice.cell)
    inside = [cell for cell in _candidate_cells(lattice, core)
              if core.contains(_cell_center(lattice, *cell))]
    spaced = [(row, col) for row, col in inside
              if (origin_row + row) % spacing == 0 and (origin_col + col) % spacing == 0]
    if not spaced and inside:
        point = core.representative_point()
        spaced = [min(inside, key=lambda cell: point.distance(_cell_center(lattice, *cell)))]
    if len(spaced) > cap:
        step = ceil(len(spaced) / cap)
        spaced = spaced[::step]
    return tuple(spaced)


def interior_weights(cells):
    return {cell: 1 / len(cells) for cell in cells} if cells else {}


def touched_blocks(polygon, edge_m, block_m):
    grown = polygon.buffer(edge_m, quad_segs=BUFFER_SEGMENTS) if edge_m else polygon
    west, south, east, north = grown.bounds
    blocks = set()
    for bx in range(floor(west / block_m), floor(east / block_m) + 1):
        for by in range(floor(south / block_m), floor(north / block_m) + 1):
            if grown.intersection(box(bx * block_m, by * block_m, (bx + 1) * block_m, (by + 1) * block_m)).area > 0:
                blocks.add(f"{bx}:{by}")
    return tuple(sorted(blocks))
