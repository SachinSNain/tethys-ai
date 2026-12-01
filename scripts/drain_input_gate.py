"""Check 2021 OSM drain coverage without labels or scores: python -m scripts.drain_input_gate

Limits: docs/drain_input_gate.md, committed before this script was run.
"""

import json

import numpy as np
from pyproj import Transformer
import shapely
from shapely.geometry import box, shape

from scripts.protocol_v2 import OUTPUT, ROOT, load_config, sha256

DRAINS = ROOT / "runs/phase2/v0.3/drains_osm_snapshot.geojson"
OUT = ROOT / "runs/drain_input_gate/v0.1"
OFFICIAL_KM = 842  # CAG Karnataka Report 2 of 2021, Chapter 1, page 1 of its PDF: primary and secondary drains
LIMITS = {"length_share": 0.8, "lowest_area_density_ratio": 0.5, "wards_without_drain_share": 0.05}
NEAR_M = 500


def area_boxes(folds, bounds):
    """The six test areas as rectangles, numbered the same way as fold_of."""
    west, south, east, north = bounds
    xs = [west, *folds["x_cuts"], east]
    out = {}
    for c in range(len(xs) - 1):
        ys = [south, *folds["y_cuts"][c], north]
        for r in range(len(ys) - 1):
            out[c * (len(ys) - 1) + r] = box(xs[c], ys[r], xs[c + 1], ys[r + 1])
    return out


def assess(lines, wards, folds):
    city = shapely.union_all(wards)
    network = shapely.intersection(shapely.union_all(lines), city)  # the union counts overlapping sections once
    west, south, east, north = city.bounds
    areas = {}
    for number, rectangle in area_boxes(folds, (west - 1, south - 1, east + 1, north + 1)).items():
        land = shapely.intersection(city, rectangle)
        km, km2 = shapely.intersection(network, rectangle).length / 1000, land.area / 1e6
        areas[number] = {"drain_km": round(km, 2), "land_km2": round(km2, 2), "km_per_km2": km / km2}
    total = network.length / 1000
    if not np.isclose(sum(a["drain_km"] for a in areas.values()), total, atol=0.1):
        raise ValueError("The area lengths do not add up to the total")
    density = total / (city.area / 1e6)
    missing = float(np.mean([shapely.distance(w, network) > NEAR_M for w in wards]))
    values = {"length_share": total / OFFICIAL_KM,
              "lowest_area_density_ratio": min(a["km_per_km2"] for a in areas.values()) / density,
              "wards_without_drain_share": missing}
    passed = {"length_share": values["length_share"] >= LIMITS["length_share"],
              "lowest_area_density_ratio": values["lowest_area_density_ratio"] >= LIMITS["lowest_area_density_ratio"],
              "wards_without_drain_share": values["wards_without_drain_share"] <= LIMITS["wards_without_drain_share"]}
    return {"mapped_km_in_wards": round(total, 2), "city_km_per_km2": round(density, 4),
            "areas": {k: {**v, "km_per_km2": round(v["km_per_km2"], 4)} for k, v in sorted(areas.items())},
            "values": {k: round(v, 4) for k, v in values.items()}, "limits": LIMITS,
            "checks_passed": {k: bool(v) for k, v in passed.items()}, "passed": bool(all(passed.values()))}


def self_test():
    wards = [box(0, 0, 1000, 1000), box(1000, 0, 2000, 1000)]
    line = shapely.linestrings([[0, 500], [2000, 500]])
    folds = {"x_cuts": [1000], "y_cuts": [[], []]}
    result = assess([line, line], wards, folds)
    assert result["mapped_km_in_wards"] == 2.0, "repeated lines must be counted once"
    assert result["values"]["lowest_area_density_ratio"] == 1 and not result["passed"]
    half = assess([shapely.linestrings([[0, 500], [400, 500]])], wards, folds)
    assert half["values"]["lowest_area_density_ratio"] == 0 and half["values"]["wards_without_drain_share"] == 0.5


def main():
    self_test()
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    project = lambda g: shapely.transform(shape(g), lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1])))
    features = json.loads(DRAINS.read_text(encoding="utf-8"))["features"]
    wards_path = ROOT / load_config()["inputs"]["wards"]
    wards = [shapely.make_valid(project(f["geometry"])) for f in json.loads(wards_path.read_text(encoding="utf-8"))["features"]]
    folds_path = OUTPUT / "folds.json"
    result = assess([project(f["geometry"]) for f in features], wards, json.loads(folds_path.read_text(encoding="utf-8")))
    kinds = {}
    for f in features:
        kind = f["properties"].get("waterway", "unknown")
        kinds[kind] = kinds.get(kind, 0) + 1
    result = {"status": "Label-free check. Limits set before measuring", "official_km": OFFICIAL_KM,
              "official_source": "CAG Karnataka Report 2 of 2021, Chapter 1 (cites BBMP's Chief Engineer, Storm Water Drains)",
              "features_in_snapshot": len(features), "waterway_types_in_snapshot": kinds, **result,
              "note": "Wards are the 2025 boundaries. The official total covers the BBMP area, so the areas may differ slightly. "
                      "Length and density do not show that the same drains were mapped.",
              "sha256": {"drains": sha256(DRAINS), "wards": sha256(wards_path), "folds": sha256(folds_path),
                         "rules": sha256(ROOT / "docs/drain_input_gate.md"), "code": sha256(ROOT / "scripts/drain_input_gate.py")}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "result.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
