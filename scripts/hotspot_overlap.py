"""Measure hotspot overlap with mapped former water and drains: python -m scripts.hotspot_overlap

Results are provisional. The Landsat change map still needs independent human accuracy review, OSM
drains are incomplete, and the hotspot list is undated. Overlap does not show that lake loss or a
drain caused flooding. If the benchmark cohort exists, its matched backgrounds are reported too.
"""

import json

import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from shapely.geometry import shape

from scripts.protocol_v2 import OUTPUT, ROOT, load_config, sha256, wilson

FORMER_WATER = ROOT / "runs/historical_change/v0.1/vectors/former_water.geojson"
DRAINS = ROOT / "runs/phase2/v0.3/drains_osm_snapshot.geojson"
DRAIN_BUFFERS_M = (25, 50, 100)


def rate(flags):
    count, total = int(np.sum(flags)), len(flags)
    return {"count": count, "of": total, "share": round(count / total, 4) if total else None,
            "share_95ci_wilson": [None if v is None else round(v, 4) for v in wilson(count, total)]}


def measure(points, water, drains, radius):
    """`points` has one list of shapely points per place. A place counts if any of its points does."""
    near = lambda tree, distance: np.array([
        any(len(tree.query(p, predicate="dwithin", distance=distance)) > 0 for p in place) for place in points])
    out = {"former_water_at_point": rate(near(water, 0)),
           f"former_water_within_{radius}m": rate(near(water, radius))}
    for buffer in DRAIN_BUFFERS_M:
        out[f"drain_within_{buffer}m_of_point"] = rate(near(drains, buffer))
    return out


def main():
    config = load_config()
    radius = config["support"]["radius_m"]
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    water_json = json.loads(FORMER_WATER.read_text(encoding="utf-8"))
    if "32643" not in water_json["crs"]["properties"]["name"]:
        raise SystemExit("Expected former water in EPSG:32643")
    water = shapely.STRtree([shapely.make_valid(shape(f["geometry"])) for f in water_json["features"]])
    drains = shapely.STRtree([shapely.transform(shape(f["geometry"]), lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1])))
                              for f in json.loads(DRAINS.read_text(encoding="utf-8"))["features"]])
    hotspots = pd.read_csv(OUTPUT / "hotspots.csv")
    groups = {"all_hotspot_places": hotspots,
              **{f"{name}_list": g for name, g in hotspots.groupby("source_list")},
              "names_without_area_keywords": hotspots[~hotspots.area_name_flag]}
    result = {name: measure([[shapely.Point(x, y) for x, y in zip(p.x, p.y)] for _, p in g.groupby("place_id")],
                            water, drains, radius) for name, g in groups.items()}
    inputs = {"former_water": sha256(FORMER_WATER), "drains": sha256(DRAINS), "hotspots": sha256(OUTPUT / "hotspots.csv")}
    cohort = OUTPUT / "cohort.csv"
    if cohort.exists():
        table = pd.read_csv(cohort)
        backgrounds = table[table.role == "background"]
        result["matched_backgrounds"] = measure([[shapely.Point(x, y)] for x, y in zip(backgrounds.x, backgrounds.y_m)],
                                                water, drains, radius)
        inputs["cohort"] = sha256(cohort)
    report = {
        "protocol": config["version"], "result_status": "provisional",
        "unit": "Hotspot places. Points within 100 m are grouped, and a place counts if any of its points does",
        "former_water_period": "Mapped open water in 1988-1992 that was no longer mapped in 2023-2025",
        "limits": ["The Landsat map still needs independent human accuracy review",
                   "Mapped drains are incomplete, so drain rates may be too low",
                   f"Hotspot locations have not passed the audit. The {radius} m result shows sensitivity, not confirmed overlap",
                   "Hotspots are undated. Matched backgrounds have unknown flood status and are limited to places near roads "
                   "and outside mapped water, so differences between the rates are descriptive only",
                   "Intervals treat places as independent, so they may be too narrow",
                   "Overlap does not prove the cause"],
        "results": result, "input_sha256": inputs,
    }
    (OUTPUT / "overlap.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, values in result.items():
        print(name, {k: f"{v['count']}/{v['of']}" for k, v in values.items()})


if __name__ == "__main__":
    main()
