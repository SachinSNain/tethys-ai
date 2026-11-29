"""Catalogue of underpasses, road tunnels and railway underbridges in the v0.3 study area (OSM, 1 Jan 2022).

    python -m scripts.osm_structures

Most Bengaluru flood reports name an underpass or "railway underbridge" without a map pin, and
many of those structures carry no name in OSM. This lists every candidate structure from the
dated Geofabrik southern-zone-220101 snapshot (2022-01-01, before every 2022-2024 event in scope),
so both agents can resolve a report to a structure, then confirm the event-period version with the
OSM history API as the plan requires. Each structure gets its midpoint, portal-to-midpoint length,
nearest named roads and rail, and its coverage on the v0.3 predictor grid: centre cell valid, and
valid input cells in its owning 32- and 64-cell windows (same lattice as scripts/window_lattice.py).

Kinds:
  road_tunnel          highway way with tunnel=yes/building_passage/culvert excluded (underpass)
  road_under_rail      highway way with layer<0 crossing a railway, not tagged tunnel
  rail_bridge          railway=rail way with bridge=yes (a road passes beneath: railway underbridge)

Writes runs/evidence_geocoding/v0.1/structures_osm2022.csv and .geojson.
"""

import csv
import json
from pathlib import Path

import numpy as np
import osmium
import rasterio
import shapely
from pyproj import Transformer
from shapely.geometry import LineString, mapping

from scripts.window_lattice import WindowLattice

ROOT = Path(__file__).resolve().parents[1]
OSM = ROOT / "data/raw/phase2/v02/osm/southern-zone-220101.osm.pbf"
STACK = ROOT / "runs/phase2/v0.3"
OUT = ROOT / "runs/evidence_geocoding/v0.1"
BBOX = (77.40, 12.78, 77.82, 13.20)  # lon/lat, a margin around the v0.3 grid
SKIP_HIGHWAY = {"footway", "path", "steps", "cycleway", "bridleway", "corridor", "proposed", "construction", "platform"}


def layer(tags):
    try:
        return int(float(tags.get("layer", "0")))
    except ValueError:
        return 0


class Collector(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.structures, self.roads, self.rails = [], [], []

    def way(self, w):
        tags = dict(w.tags)
        try:
            coords = [(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        if len(coords) < 2:
            return
        xs, ys = zip(*coords)
        if max(xs) < BBOX[0] or min(xs) > BBOX[2] or max(ys) < BBOX[1] or min(ys) > BBOX[3]:
            return
        hw, rw = tags.get("highway"), tags.get("railway")
        record = {"osm_id": w.id, "version": w.version, "timestamp": w.timestamp.isoformat(),
                  "name": tags.get("name") or tags.get("name:en") or "", "coords": coords, "tags": tags}
        if hw and hw not in SKIP_HIGHWAY:
            if tags.get("name"):
                self.roads.append(record)
            if tags.get("tunnel") in ("yes", "building_passage") and tags.get("tunnel") != "culvert":
                self.structures.append(record | {"kind": "road_tunnel"})
            elif layer(tags) < 0:
                self.structures.append(record | {"kind": "road_under_rail"})
        if rw == "rail":
            self.rails.append(record)
            if tags.get("bridge") in ("yes", "viaduct"):
                self.structures.append(record | {"kind": "rail_bridge"})


def main():
    handler = Collector()
    handler.apply_file(str(OSM), locations=True, idx="flex_mem")
    to_utm = Transformer.from_crs(4326, 32643, always_xy=True)

    def utm_line(coords):
        x, y = to_utm.transform(*zip(*coords))
        return LineString(list(zip(x, y)))

    with rasterio.open(STACK / "valid_mask_30m.tif") as source:
        valid = source.read(1) == 1
        west, north = source.transform.c, source.transform.f
    lattice = WindowLattice(west, north, 30.0)
    rows, cols = valid.shape

    def window_valid(r, c, size):
        w = lattice.owning_window(r, c, size)
        r0, c0 = w.row, w.column
        block = valid[max(r0, 0):max(min(r0 + size, rows), 0), max(c0, 0):max(min(c0 + size, cols), 0)]
        inside = r0 >= 0 and c0 >= 0 and r0 + size <= rows and c0 + size <= cols
        return int(block.sum()), inside

    road_lines = [(r["name"], utm_line(r["coords"])) for r in handler.roads]
    rail_lines = [utm_line(r["coords"]) for r in handler.rails]
    road_tree = shapely.STRtree([g for _, g in road_lines])
    rail_tree = shapely.STRtree(rail_lines) if rail_lines else None
    out, features = [], []
    for s in handler.structures:
        line = utm_line(s["coords"])
        if s["kind"] == "road_under_rail" and (rail_tree is None or not len(rail_tree.query(line, predicate="intersects"))):
            continue  # a sunken road that does not pass under a railway is not an underbridge
        mid = line.interpolate(0.5, normalized=True)
        r, c = lattice.pixel(mid.x, mid.y)
        inside = 0 <= r < rows and 0 <= c < cols
        v32, in32 = window_valid(r, c, 32) if inside else (0, False)
        v64, in64 = window_valid(r, c, 64) if inside else (0, False)
        near = sorted({road_lines[i][0] for i in road_tree.query(mid.buffer(60)) if road_lines[i][0] and road_lines[i][0] != s["name"]})
        lon, lat = to_utm.transform(mid.x, mid.y, direction="INVERSE")
        row = {"kind": s["kind"], "osm_way": s["osm_id"], "version_2022_01_01": s["version"], "way_timestamp": s["timestamp"],
               "name": s["name"], "highway": s["tags"].get("highway", ""), "length_m": round(line.length, 1),
               "lon": round(lon, 6), "lat": round(lat, 6), "x": round(mid.x, 1), "y": round(mid.y, 1),
               "roads_within_60m": "; ".join(near[:6]), "inside_v03": inside,
               "centre_valid": bool(inside and valid[r, c]), "row": r, "col": c,
               "valid_32": v32, "window32_inside": in32, "valid_64": v64, "window64_inside": in64}
        out.append(row)
        features.append({"type": "Feature", "properties": row,
                         "geometry": mapping(shapely.transform(line, lambda a: np.column_stack(to_utm.transform(a[:, 0], a[:, 1], direction="INVERSE"))))})
    out.sort(key=lambda r: (r["kind"], r["lat"], r["lon"]))
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "structures_osm2022.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(out[0]))
        writer.writeheader()
        writer.writerows(out)
    (OUT / "structures_osm2022.geojson").write_text(json.dumps({
        "type": "FeatureCollection", "name": "structures_osm2022",
        "snapshot": "Geofabrik southern-zone-220101 (2022-01-01)", "features": features}), encoding="utf-8")
    inside = [r for r in out if r["inside_v03"]]
    print(len(out), "structures;", len(inside), "inside v0.3;",
          sum(r["centre_valid"] for r in inside), "centre valid;",
          sum(r["valid_64"] == 4096 for r in inside), "with a fully valid 64-cell window;",
          {k: sum(r["kind"] == k for r in inside) for k in ("road_tunnel", "road_under_rail", "rail_bridge")})


if __name__ == "__main__":
    main()
