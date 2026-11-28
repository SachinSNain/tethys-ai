"""Named OpenStreetMap features in the citywide extent, from the pinned 2021-01-01 snapshot.

    python -m scripts.osm_gazetteer

Writes runs/evidence_geocoding/v0.1/osm2021_gazetteer.parquet: one row per named node, way or
area with its tags of interest, centroid, area and outline (WKT, EPSG:32643). Used to geocode
flood reports locally; the snapshot predates the 2022-2024 events, so a reviewer confirms
event-period geometry with the OSM history API before a record is accepted.
"""

import hashlib
import json
from pathlib import Path

import osmium
import pyarrow as pa
import pyarrow.parquet as pq
import shapely
from pyproj import Transformer
from shapely.geometry import LineString, MultiPolygon, Point, Polygon

ROOT = Path(__file__).resolve().parents[1]
OSM = ROOT / "data/raw/phase2/v02/osm/india-210101.osm.pbf"
GRID = json.loads((ROOT / "runs/phase2/v0.3/grid.json").read_text(encoding="utf-8"))
OUTPUT = ROOT / "runs/evidence_geocoding/v0.1"
KEEP = ("highway", "tunnel", "bridge", "railway", "landuse", "building", "place", "amenity", "shop", "leisure",
        "natural", "water", "waterway", "residential", "name:en", "alt_name", "old_name", "addr:street")


def main():
    project = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    to_lonlat = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)
    west, south, east, north = GRID["bounds"]
    lon0, lat0 = to_lonlat.transform(west, south)
    lon1, lat1 = to_lonlat.transform(east, north)
    inside = lambda lon, lat: lon0 <= lon <= lon1 and lat0 <= lat <= lat1
    rows = []

    def add(element, kind, geometry):
        tags = dict(element.tags)
        centroid = geometry.centroid
        rows.append({"name": tags["name"], "osm_type": kind,
                     "osm_id": element.orig_id() if kind == "area" else element.id,
                     "area_from": ("way" if element.from_way() else "relation") if kind == "area" else None,
                     "version": element.version, "timestamp": element.timestamp.isoformat(),
                     "tags": json.dumps({k: tags[k] for k in KEEP if k in tags}, ensure_ascii=False),
                     "x": centroid.x, "y": centroid.y, "lon": to_lonlat.transform(centroid.x, centroid.y)[0],
                     "lat": to_lonlat.transform(centroid.x, centroid.y)[1], "area_m2": geometry.area,
                     "length_m": geometry.length if kind == "way" else None, "wkt": geometry.wkt})

    processor = (osmium.FileProcessor(str(OSM)).with_locations().with_areas()
                 .with_filter(osmium.filter.KeyFilter("name")))
    for element in processor:
        try:
            if element.is_node():
                if inside(element.location.lon, element.location.lat):
                    add(element, "node", Point(project.transform(element.location.lon, element.location.lat)))
            elif element.is_area():
                polygons = []
                for outer in element.outer_rings():
                    ring = [project.transform(n.lon, n.lat) for n in outer]
                    holes = [[project.transform(n.lon, n.lat) for n in inner] for inner in element.inner_rings(outer)]
                    polygons.append(Polygon(ring, holes))
                geometry = MultiPolygon(polygons) if len(polygons) > 1 else polygons[0]
                lon, lat = to_lonlat.transform(geometry.centroid.x, geometry.centroid.y)
                if inside(lon, lat):
                    add(element, "area", shapely.make_valid(geometry))
            elif element.is_way():
                coords = [(n.lon, n.lat) for n in element.nodes]
                if len(coords) > 1 and any(inside(lon, lat) for lon, lat in coords):
                    add(element, "way", LineString([project.transform(lon, lat) for lon, lat in coords]))
        except (osmium.InvalidLocationError, ValueError, IndexError, shapely.errors.GEOSException):
            continue
    OUTPUT.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows).replace_schema_metadata(
        {"source": "osm_geofabrik_india_210101", "snapshot": "2021-01-01T21:42:03Z", "crs": "EPSG:32643"}),
        OUTPUT / "osm2021_gazetteer.parquet")
    print(len(rows), "named features")


if __name__ == "__main__":
    main()
