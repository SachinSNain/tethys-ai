"""Measure how BBMP places overlap mapped former water and drains: python -m scripts.hotspot_overlap

Run scripts.hotspot_benchmark first, because it creates the matched backgrounds.

Results are provisional. The Landsat change map still needs independent human accuracy review, OSM
drains are incomplete, and BBMP points are not confirmed floods. Overlap does not show that lake
loss or a drain caused flooding.
"""

import json

import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from shapely.geometry import shape

from scripts.protocol_v2 import OUTPUT, PRIVATE, ROOT, load_config, sha256, wilson

FORMER_WATER = ROOT / "runs/historical_change/v0.1/vectors/former_water.geojson"
DRAINS = ROOT / "runs/phase2/v0.3/drains_osm_snapshot.geojson"
DRAIN_BUFFERS_M = (25, 50, 100)


def rate(flags):
    count, total = int(np.sum(flags)), len(flags)
    return {"count": count, "of": total, "share": round(count / total, 4) if total else None,
            "share_95ci_wilson": [None if v is None else round(v, 4) for v in wilson(count, total)]}


def flags(points, water, drains, radius):
    """`points` has one list of shapely points per place. A place counts if any of its points does."""
    near = lambda tree, distance: np.array([
        any(len(tree.query(p, predicate="dwithin", distance=distance)) > 0 for p in place) for place in points])
    return {"former_water_at_point": near(water, 0), f"former_water_within_{radius}m": near(water, radius),
            **{f"drain_within_{b}m_of_point": near(drains, b) for b in DRAIN_BUFFERS_M}}


def matched_permutation(flag, listed, strata, repeats, seed):
    """Difference in share after matching, with labels shuffled only inside each stratum.

    Strata without both groups are left out. Each stratum is weighted by its number of listed places.
    """
    groups = [np.flatnonzero(strata == s) for s in np.unique(strata)]
    groups = [g for g in groups if listed[g].any() and (~listed[g]).any()]
    weights = np.array([listed[g].sum() for g in groups], float)

    def statistic(labels):
        return float(np.average([flag[g][labels[g]].mean() - flag[g][~labels[g]].mean() for g in groups], weights=weights))

    observed, rng, extreme = statistic(listed), np.random.default_rng(seed), 0
    for _ in range(repeats):
        shuffled = listed.copy()
        for g in groups:
            shuffled[g] = rng.permutation(shuffled[g])
        extreme += abs(statistic(shuffled)) >= abs(observed) - 1e-12
    return {"matched_difference": round(observed, 4), "p_value_two_sided": round((extreme + 1) / (repeats + 1), 4),
            "listed_places_used": int(weights.sum()), "listed_places_without_a_match": int(listed.sum() - weights.sum())}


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
    points = pd.read_csv(PRIVATE / "points.csv")
    points = points[points.status == "used"]
    shapes = lambda table: [[shapely.Point(x, y) for x, y in zip(p.x, p.y)] for _, p in table.groupby("place_id", sort=True)]
    subsets = {"all_bbmp_places": points, "severe_points": points[points.severity == "severe"],
               "listed_radius_up_to_200m": points[points.listed_radius_m <= 200]}
    result = {name: {k: rate(v) for k, v in flags(shapes(g), water, drains, radius).items()} for name, g in subsets.items()}

    dataset = pd.read_csv(PRIVATE / "dataset.csv")
    listed_ids = dataset[dataset.role == "listed"].row_id
    backgrounds = dataset[dataset.role == "background"]
    development = points[points.place_id.isin(set(listed_ids))]
    order = sorted(set(development.place_id))
    listed_flags = flags(shapes(development), water, drains, radius)
    background_flags = flags([[shapely.Point(x, y)] for x, y in zip(backgrounds.easting_m, backgrounds.northing_m)], water, drains, radius)
    result["matched_backgrounds"] = {k: rate(v) for k, v in background_flags.items()}
    info = dataset.set_index("row_id")
    strata = np.array([f"{info.fold[i]}:{info.stratum[i]}" for i in order] +
                      [f"{f}:{s}" for f, s in zip(backgrounds.fold, backgrounds.stratum)])
    listed = np.array([True] * len(order) + [False] * len(backgrounds))
    tests = {k: matched_permutation(np.concatenate([listed_flags[k], background_flags[k]]), listed, strata,
                                    config["overlap"]["permutations"], config["seed"]) for k in listed_flags}
    inputs = {"former_water": sha256(FORMER_WATER), "drains": sha256(DRAINS), "points_csv_private": sha256(PRIVATE / "points.csv"),
              "dataset_csv_private": sha256(PRIVATE / "dataset.csv")}
    report = {
        "protocol": config["version"], "result_status": "provisional",
        "unit": "BBMP places. Points within 100 m are grouped, and a place counts if any of its points does",
        "former_water_period": "Mapped open water in 1988-1992 that was no longer mapped in 2023-2025",
        "limits": ["The Landsat map still needs independent human accuracy review",
                   "Mapped drains are incomplete, so drain rates may be too low",
                   f"Check audit_result.json for the location audit. The {radius} m result shows sensitivity, not confirmed overlap",
                   "BBMP places are not confirmed floods. Backgrounds have unknown flood status and are limited to places near "
                   "roads and outside mapped water, so the rates are descriptive only",
                   "BBMP's drain department made the list, so places near drains may be more likely to be included. Drain overlap "
                   "does not test whether drains cause flooding",
                   "The permutation test matches area, built-up level and major-road group. It does not account for all "
                   "spatial clustering, so p-values may be too small. Five overlap measures are tested without adjustment",
                   "Intervals treat places as independent, so they may be too narrow",
                   "Overlap does not prove the cause"],
        "results": result, "matched_permutation_tests": tests, "input_sha256": inputs,
    }
    (OUTPUT / "overlap.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("permutation tests", {k: (v["matched_difference"], v["p_value_two_sided"]) for k, v in tests.items()})
    for name, values in result.items():
        print(name, {k: f"{v['count']}/{v['of']}" for k, v in values.items()})


if __name__ == "__main__":
    main()
