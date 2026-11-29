"""Check separation between two development partitions on the common metre grid."""

from dataclasses import dataclass
from math import hypot, isfinite


@dataclass(frozen=True)
class SiteSupport:
    site_id: str
    block_id: str
    x: float
    y: float
    uncertainty_m: float
    evidence_ids: tuple[str, ...] = ()
    source_polygon_ids: tuple[str, ...] = ()
    # Bounding boxes use west, south, east, north and include all model context.
    windows: tuple[tuple[float, float, float, float], ...] = ()
    # Exterior ring in grid metres for a polygon site; empty for a point site. For a
    # polygon, uncertainty_m is the edge uncertainty and x, y is a representative point.
    polygon: tuple[tuple[float, float], ...] = ()

    def __post_init__(self):
        if not self.site_id or not self.block_id:
            raise ValueError("Each support requires a site and block ID")
        if not all(map(isfinite, (self.x, self.y, self.uncertainty_m))) or self.uncertainty_m < 0:
            raise ValueError("Projected coordinates and uncertainty must be finite")
        for west, south, east, north in self.windows:
            if not all(map(isfinite, (west, south, east, north))) or west >= east or south >= north:
                raise ValueError("Window bounds must be finite and ordered")
        if self.polygon:
            from scripts.site_geometry import valid_ring

            if not valid_ring(self.polygon):
                raise ValueError("Polygon supports need a closed ring of finite coordinate pairs")


def separation(a, b):
    """Edge-to-edge distance between two supports after subtracting both uncertainties.

    Two points keep the original circle formula exactly. A polygon uses its outline.
    """
    if not a.polygon and not b.polygon:
        return hypot(a.x - b.x, a.y - b.y) - a.uncertainty_m - b.uncertainty_m
    from shapely import Point, Polygon

    def core(support):
        return Polygon(support.polygon) if support.polygon else Point(support.x, support.y)

    # GEOS can return a value just below an exact embargo measurement.
    return round(max(0, core(a).distance(core(b)) - a.uncertainty_m - b.uncertainty_m), 6)


def windows_overlap(a, b):
    """Return whether raster rectangles share area. Adjacent cell edges are allowed."""
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def fold_groups(site_ids, linked_groups):
    """Return connected components of sites that must share a fold."""
    groups = {site: {site} for site in site_ids}
    for link in linked_groups:
        members = set().union(*(groups[site] for site in link))
        for site in members:
            groups[site] = members
    return sorted({tuple(sorted(group)) for group in groups.values()})


def split_violations(train, evaluation, embargo_m=200):
    """Return cross-partition violations for point or polygon supports and full windows.

    Pass the actual source windows from the inference lattice for either an outer or
    inner split. Source polygon IDs prevent reuse of the same polygon across folds.
    """
    if not train or not evaluation:
        raise ValueError("Both partitions must contain sites")
    if not isfinite(embargo_m) or embargo_m < 0:
        raise ValueError("Embargo distance must be finite and non-negative")

    shared = {}
    for key in ("site_id", "block_id"):
        overlap = {getattr(s, key) for s in train} & {getattr(s, key) for s in evaluation}
        if overlap:
            shared[key] = sorted(overlap)
    for key in ("evidence_ids", "source_polygon_ids"):
        overlap = {value for s in train for value in getattr(s, key)} & {
            value for s in evaluation for value in getattr(s, key)
        }
        if overlap:
            shared[key] = sorted(overlap)

    embargo_pairs, window_pairs = [], []
    for a in train:
        for b in evaluation:
            if separation(a, b) < embargo_m:
                embargo_pairs.append((a.site_id, b.site_id))
            if any(windows_overlap(x, y) for x in a.windows for y in b.windows):
                window_pairs.append((a.site_id, b.site_id))
    if embargo_pairs:
        shared["embargo_pairs"] = embargo_pairs
    if window_pairs:
        shared["window_pairs"] = window_pairs
    return shared
