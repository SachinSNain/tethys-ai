"""Build the cleaned official-hotspot list, test areas and location audit sheets for Protocol v2.

    python -m scripts.hotspot_inventory

These are official hotspots, not verified flood events. The source lists give no flood dates, and
the accuracy of their locations is unknown until the audit is complete. This never changes the
verified inventory or reads May 2025 evidence. Completed audit sheets are never overwritten.
"""

import csv
import hashlib
import json
from collections import Counter

import numpy as np

from scripts.protocol_v2 import (
    CONFIG, OUTPUT, ROOT, block_of, fold_of, group_points, load_config, make_folds, sha256, verified_sites,
)

AUDIT_FIELDS = ["audit_no", "hotspot_id", "name", "ward_name", "latitude", "longitude", "map_link",
                "location_matches_name", "place_type", "distance_error_m", "evidence_link", "reviewer", "review_date", "notes"]


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build(config):
    rules, inputs = config["positives"], config["inputs"]
    with (ROOT / inputs["official_points"]).open(encoding="utf-8", newline="") as handle:
        source = [r for r in csv.DictReader(handle)
                  if r["label_tier"] == "official_list" and r["source_list"] in rules["source_lists"]]
    rows = []
    for r in source:
        name = " ".join(r["name"].split())
        # The published IDs repeat (190 are "None"), so use a stable ID from the content.
        key = f"{r['source_list']}|{float(r['lon']):.7f}|{float(r['lat']):.7f}|{name}"
        lower = name.lower()
        rows.append({
            "hotspot_id": "OH-" + hashlib.sha256(key.encode()).hexdigest()[:10],
            "source_list": r["source_list"], "name": name, "ward_name": r["ward_name"], "ward_no": r["ward_no"],
            "longitude": float(r["lon"]), "latitude": float(r["lat"]), "x": float(r["x"]), "y": float(r["y"]),
            "cell_valid": r["cell_valid"] == "True",
            "area_name_flag": any(k in lower for k in rules["area_name_keywords"]),
            "water_name_flag": any(k in lower for k in rules["water_name_keywords"]),
            "evidence_level": "official_hotspot_undated",
        })
    rows.sort(key=lambda r: r["hotspot_id"])
    if len({r["hotspot_id"] for r in rows}) != len(rows):
        raise SystemExit("Hotspot IDs are not unique")

    verified = np.array(list(verified_sites(ROOT / inputs["verified_inventory"]).values()))
    groups = group_points([(r["x"], r["y"]) for r in rows], rules["group_within_m"])
    members = {}
    for row, group in zip(rows, groups):
        members.setdefault(group, []).append(row)
    places = []
    for group in members.values():
        xy = np.array([(r["x"], r["y"]) for r in group])
        nearest = float(min(np.hypot(*(verified - p).T).min() for p in xy))
        place = {"place_id": "PL-" + group[0]["hotspot_id"][3:], "x": float(xy[:, 0].mean()), "y": float(xy[:, 1].mean()),
                 "nearest_verified_m": round(nearest, 1),
                 "role": "reserved_near_verified" if nearest <= rules["reserve_within_m_of_verified"] else "development"}
        places.append(place)
        for r in group:
            r.update(place_id=place["place_id"], role=place["role"], nearest_verified_m=place["nearest_verified_m"])
    f = config["folds"]
    development = [p for p in places if p["role"] == "development"]
    folds = make_folds([(p["x"], p["y"]) for p in development], f["columns"], f["rows"], f["block_m"])
    for place, fold in zip(places, fold_of([(p["x"], p["y"]) for p in places], folds)):
        place["fold"], place["block_id"] = int(fold), block_of(place["x"], place["y"], f["block_m"])
    by_place = {p["place_id"]: p for p in places}
    for r in rows:
        r["fold"], r["block_id"] = by_place[r["place_id"]]["fold"], by_place[r["place_id"]]["block_id"]
    return rows, places, folds


def audit_sample(rows, size, seed):
    """Random sample in proportion to each list and fold, using largest remainders."""
    pool = [r for r in rows if r["role"] == "development"]
    strata = {}
    for r in pool:
        strata.setdefault((r["source_list"], r["fold"]), []).append(r)
    keys = sorted(strata)
    quota = {k: size * len(strata[k]) / len(pool) for k in keys}
    take = {k: int(quota[k]) for k in keys}
    for k in sorted(keys, key=lambda k: (-(quota[k] - take[k]), k))[:size - sum(take.values())]:
        take[k] += 1
    rng = np.random.default_rng(seed)
    chosen = [strata[k][i] for k in keys for i in rng.choice(len(strata[k]), take[k], replace=False)]
    return [chosen[i] for i in rng.permutation(len(chosen))]


def main():
    config = load_config()
    rows, places, folds = build(config)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    fields = ["hotspot_id", "place_id", "source_list", "name", "ward_name", "ward_no", "longitude", "latitude", "x", "y",
              "cell_valid", "role", "fold", "block_id", "nearest_verified_m", "area_name_flag", "water_name_flag",
              "evidence_level"]
    write_csv(OUTPUT / "hotspots.csv", fields, rows)
    (OUTPUT / "hotspots.geojson").write_text(json.dumps({"type": "FeatureCollection", "name": "official_hotspots_undated", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["longitude"], r["latitude"]]},
         "properties": {k: r[k] for k in fields if k not in ("longitude", "latitude", "x", "y")}} for r in rows]},
        ensure_ascii=False) + "\n", encoding="utf-8")
    (OUTPUT / "folds.json").write_text(json.dumps({"crs": "EPSG:32643", **folds}, indent=2) + "\n", encoding="utf-8")

    sample = audit_sample(rows, config["audit"]["sample_size"], config["seed"])
    sheet = [{"audit_no": i, **r, "map_link": f"https://www.google.com/maps?q={r['latitude']:.7f},{r['longitude']:.7f}"}
             for i, r in enumerate(sample, 1)]
    audit = OUTPUT / "audit"
    audit.mkdir(exist_ok=True)
    for name in ("reviewer_a.csv", "reviewer_b.csv", "agreed.csv"):
        path = audit / name
        if path.exists():
            with path.open(encoding="utf-8", newline="") as handle:
                old = list(csv.DictReader(handle))
            if any(r["location_matches_name"].strip() or r["reviewer"].strip() for r in old):
                print(f"kept {name}: it already has answers")
                continue
        write_csv(path, AUDIT_FIELDS, sheet)

    development = [p for p in places if p["role"] == "development"]
    summary = {
        "protocol": config["version"], "evidence_level": "official hotspots, undated; not verified flood events",
        "points": len(rows), "points_by_list": dict(sorted(Counter(r["source_list"] for r in rows).items())),
        "places": len(places), "development_places": len(development),
        "reserved_places_near_verified": len(places) - len(development),
        "verified_sites": len(verified_sites(ROOT / config["inputs"]["verified_inventory"])),
        "development_places_by_fold": dict(sorted(Counter(p["fold"] for p in development).items())),
        "development_blocks": len({p["block_id"] for p in development}),
        "points_with_valid_cell": sum(r["cell_valid"] for r in rows),
        "flags_are_keyword_hints_only": {"area_name": sum(r["area_name_flag"] for r in rows),
                                         "water_name": sum(r["water_name_flag"] for r in rows)},
        "audit_points": len(sheet),
        "audit_points_by_list": dict(sorted(Counter(r["source_list"] for r in sample).items())),
        "audit_status": "not started", "holdout": config["holdout"],
        "source_kml_sha256": json.loads((ROOT / config["inputs"]["official_points_summary"]).read_text(encoding="utf-8"))["input_sha256"],
        "input_sha256": {"config": sha256(CONFIG), "official_points": sha256(ROOT / config["inputs"]["official_points"]),
                         "verified_inventory": sha256(ROOT / config["inputs"]["verified_inventory"])},
    }
    (OUTPUT / "inventory_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
