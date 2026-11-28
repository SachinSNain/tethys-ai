"""Extract dated water areas and mapped drainage lines from a Geofabrik snapshot."""

from datetime import datetime, timezone

import numpy as np
import osmium
from pyproj import Transformer

from scripts.phase2_grid import CRS

WATERWAYS = ("river", "stream", "canal", "drain")


def parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def snapshot_timestamp(path):
    reader = osmium.io.Reader(str(path))
    try:
        header = reader.header()
        value = header.get("osmosis_replication_timestamp") or header.get("timestamp")
    finally:
        reader.close()
    if not value:
        raise RuntimeError("The extract header has no data timestamp")
    return parse_time(value)


def ring_area(ring):
    x, y = ring[:, 0], ring[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))


def overlaps(points, bbox):
    west, south, east, north = bbox
    return not (points[:, 0].max() < west or points[:, 0].min() > east
                or points[:, 1].max() < south or points[:, 1].min() > north)


def extract(path, lonlat_bbox, cutoff):
    """Return projected water areas and drainage lines that intersect the bounding box.

    Every kept element must be last edited no later than the cutoff.
    """
    header_time = snapshot_timestamp(path)
    if header_time > cutoff:
        raise RuntimeError(f"Snapshot data run to {header_time}, after the cutoff {cutoff}")
    project = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)

    def projected(nodes):
        lonlat = np.array([(node.lon, node.lat) for node in nodes])
        return lonlat, np.column_stack(project.transform(lonlat[:, 0], lonlat[:, 1]))

    areas, lines, latest = [], [], header_time.replace(year=1971)

    def checked_time(element):
        nonlocal latest
        stamp = element.timestamp.astimezone(timezone.utc)
        if stamp > cutoff:
            raise RuntimeError("The snapshot holds an element edited after the cutoff")
        latest = max(latest, stamp)
        return stamp.isoformat()

    keys = osmium.filter.KeyFilter("natural", "landuse", "waterway")
    processor = (osmium.FileProcessor(str(path))
                 .with_areas(osmium.filter.KeyFilter("natural", "landuse"))
                 .with_filter(keys))
    for element in processor:
        tags = dict(element.tags)
        if element.is_area():
            if not (tags.get("natural") == "water" or tags.get("landuse") == "reservoir"):
                continue
            polygons, touches, size = [], False, 0.0
            for outer in element.outer_rings():
                lonlat, ring = projected(outer)
                touches = touches or overlaps(lonlat, lonlat_bbox)
                rings = [ring]
                size += ring_area(ring)
                for inner in element.inner_rings(outer):
                    hole = projected(inner)[1]
                    rings.append(hole)
                    size -= ring_area(hole)
                polygons.append(rings)
            if touches:
                areas.append({
                    "osm_type": "way" if element.from_way() else "relation",
                    "osm_id": element.orig_id(), "version": element.version,
                    "timestamp": checked_time(element), "area_m2": size,
                    "tags": tags, "polygons": polygons,
                })
        elif element.is_way() and tags.get("waterway") in WATERWAYS:
            if not all(node.location.valid() for node in element.nodes):
                continue
            lonlat, points = projected(element.nodes)
            if overlaps(lonlat, lonlat_bbox):
                lines.append({
                    "osm_type": "way", "osm_id": element.id, "version": element.version,
                    "timestamp": checked_time(element), "tags": tags, "points": points,
                })
    return {"areas": areas, "lines": lines, "header_timestamp": header_time.isoformat(),
            "latest_element_timestamp": latest.isoformat()}


def select_water(areas, rules, minimum_area):
    selected = []
    for area in areas:
        tags = area["tags"]
        if tags.get("water") in rules["exclude_water_values"]:
            continue
        if any(tags.get(key) == value for key, value in rules["exclude_tags"].items()):
            continue
        if area["area_m2"] >= minimum_area:
            selected.append(area)
    return selected


def area_geometry(area):
    return {"type": "MultiPolygon",
            "coordinates": [[ring.tolist() for ring in rings] for rings in area["polygons"]]}


def surface_drains(lines):
    return [line for line in lines if line["tags"].get("tunnel", "no") == "no"]
