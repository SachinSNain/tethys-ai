"""Clean the BBMP 2020-21 list and create places, test areas and location audit sheets.

    python -m scripts.hotspot_inventory

These are BBMP-identified vulnerable points, not confirmed floods. Point names and coordinates go to
data/raw/protocol_v2/, which Git ignores, until reuse terms are confirmed. Git keeps only counts and
test-area boundaries. The verified inventory is never changed, and May 2025 evidence is never read.
Completed audit sheets are never overwritten.
"""

import csv
import hashlib
import json
from collections import Counter
from math import dist

import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import shape

from scripts import bbmp_points
from scripts.protocol_v2 import (
    CONFIG, OUTPUT, PRIVATE, ROOT, block_of, fold_of, group_points, load_config, make_folds, sha256, verified_sites,
)

AUDIT_FIELDS = ["audit_no", "point_id", "name", "section", "latitude", "longitude", "map_link",
                "location_matches_name", "place_type", "distance_error_m", "evidence_link", "reviewer", "review_date", "notes"]
POINT_FIELDS = ["point_id", "place_id", "source_row", "section", "subsection", "severity", "name", "latitude", "longitude",
                "listed_radius_m", "remark", "x", "y", "status", "exclusion_reason", "role", "fold", "block_id",
                "nearest_verified_m", "low_lying_flag", "tackled_flag", "water_name_flag", "crosscheck_agrees"]


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def ward_union(config):
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    features = json.loads((ROOT / config["inputs"]["wards"]).read_text(encoding="utf-8"))["features"]
    return shapely.union_all([shapely.make_valid(shapely.transform(
        shape(f["geometry"]), lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1])))) for f in features])


def clean(source, config):
    """Mark each source row as used or excluded. Every row is kept, with its reason."""
    rules = config["positives"]
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    wards = ward_union(config)
    with (ROOT / config["inputs"]["crosscheck_points"]).open(encoding="utf-8", newline="") as handle:
        other = np.array([(float(r["x"]), float(r["y"])) for r in csv.DictReader(handle)
                          if r["source_list"] == rules["crosscheck"]["list"] and r["label_tier"] == "official_list"])
    rows = []
    for r in source:
        key = "|".join((r["source_row"], r["name"], r["latitude"], r["longitude"]))
        text = f"{r['name']} {r['remark']}".lower()
        has = lambda words: any(w in text for w in rules["sensitivity_flags"][words])
        row = {**r, "point_id": "BP-" + hashlib.sha256(key.encode()).hexdigest()[:10], "status": "used", "exclusion_reason": "",
               "low_lying_flag": has("low_lying_words"), "tackled_flag": has("tackled_words"), "water_name_flag": has("water_words")}
        if r["latitude"]:
            row["x"], row["y"] = to_utm.transform(float(r["longitude"]), float(r["latitude"]))
        else:
            row.update(status="excluded", exclusion_reason="no coordinates")
        rows.append(row)
    medians = {s: np.median([(r["x"], r["y"]) for r in rows if r["section"] == s and "x" in r], axis=0)
               for s in {r["section"] for r in rows}}
    for r in rows:
        if "x" not in r:
            continue
        if dist((r["x"], r["y"]), medians[r["section"]]) > rules["max_km_from_section_median"] * 1000:
            r.update(status="excluded", exclusion_reason="coordinates too far from their BBMP section")
        elif not shapely.contains_xy(wards, r["x"], r["y"]):
            r.update(status="excluded", exclusion_reason="outside the project's ward area")
        r["crosscheck_agrees"] = bool(np.hypot(*(other - (r["x"], r["y"])).T).min() <= rules["crosscheck"]["agree_within_m"])
    if len({r["point_id"] for r in rows}) != len(rows):
        raise SystemExit("Point IDs are not unique")
    return rows


def build(config, source=None):
    rules = config["positives"]
    rows = clean(source if source is not None else bbmp_points.load(config), config)
    used = [r for r in rows if r["status"] == "used"]
    verified = np.array(list(verified_sites(ROOT / config["inputs"]["verified_inventory"]).values()))
    members = {}
    for row, group in zip(used, group_points([(r["x"], r["y"]) for r in used], rules["group_within_m"])):
        members.setdefault(group, []).append(row)
    places = []
    for group in members.values():
        xy = np.array([(r["x"], r["y"]) for r in group])
        nearest = float(min(np.hypot(*(verified - p).T).min() for p in xy))
        place = {"place_id": "PL-" + min(r["point_id"] for r in group)[3:], "x": float(xy[:, 0].mean()), "y": float(xy[:, 1].mean()),
                 "nearest_verified_m": round(nearest, 1),
                 "role": "reserved_near_verified" if nearest <= rules["reserve_within_m_of_verified"] else "development"}
        places.append(place)
        for r in group:
            r.update(place_id=place["place_id"], role=place["role"], nearest_verified_m=place["nearest_verified_m"])
    f = config["folds"]
    development = [p for p in places if p["role"] == "development"]
    folds = make_folds([(p["x"], p["y"]) for p in development], f["columns"], f["rows"], f["block_m"])
    by_place = {}
    for place, fold in zip(places, fold_of([(p["x"], p["y"]) for p in places], folds)):
        place["fold"], place["block_id"] = int(fold), block_of(place["x"], place["y"], f["block_m"])
        by_place[place["place_id"]] = place
    for r in used:
        r["fold"], r["block_id"] = by_place[r["place_id"]]["fold"], by_place[r["place_id"]]["block_id"]
    return rows, places, folds


def audit_sample(rows, size, seed):
    """Random sample in proportion to each severity group and test area, using largest remainders."""
    pool = [r for r in rows if r.get("role") == "development"]
    strata = {}
    for r in sorted(pool, key=lambda r: r["point_id"]):
        strata.setdefault((r["severity"], r["fold"]), []).append(r)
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
    audit = PRIVATE / "audit"
    audit.mkdir(parents=True, exist_ok=True)
    write_csv(PRIVATE / "points.csv", POINT_FIELDS, rows)
    (OUTPUT / "folds.json").write_text(json.dumps({"crs": "EPSG:32643", **folds}, indent=2) + "\n", encoding="utf-8")
    sample = audit_sample(rows, config["audit"]["sample_size"], config["seed"])
    sheet = [{"audit_no": i, **r, "map_link": f"https://www.google.com/maps?q={r['latitude']},{r['longitude']}"}
             for i, r in enumerate(sample, 1)]
    for name in ("reviewer_a.csv", "reviewer_b.csv", "agreed.csv"):
        path = audit / name
        if path.exists():
            with path.open(encoding="utf-8-sig", newline="") as handle:
                if any((r.get("location_matches_name") or "").strip() or (r.get("reviewer") or "").strip()
                       for r in csv.DictReader(handle)):
                    print(f"kept {name}: it already has answers")
                    continue
        write_csv(path, AUDIT_FIELDS, sheet)

    used = [r for r in rows if r["status"] == "used"]
    development = [p for p in places if p["role"] == "development"]
    summary = {
        "protocol": config["version"], "label_meaning": config["positives"]["meaning"],
        "source_rows": len(rows), "source_rows_by_severity": dict(sorted(Counter(r["severity"] for r in rows).items())),
        "source_rows_reported_in_article": 211,
        "difference_from_article": "The PDF has two fewer rows, both in RR Nagara (37 rather than 39)",
        "excluded_rows": dict(sorted(Counter(r["exclusion_reason"] for r in rows if r["status"] == "excluded").items())),
        "used_points": len(used), "used_points_by_severity": dict(sorted(Counter(r["severity"] for r in used).items())),
        "places": len(places), "development_places": len(development),
        "reserved_places_near_verified": len(places) - len(development),
        "verified_sites": len(verified_sites(ROOT / config["inputs"]["verified_inventory"])),
        "development_places_by_fold": dict(sorted(Counter(p["fold"] for p in development).items())),
        "development_blocks": len({p["block_id"] for p in development}),
        "used_points_flagged": {k: sum(bool(r[k]) for r in used) for k in ("low_lying_flag", "tackled_flag", "water_name_flag")},
        "used_points_within_100m_of_opencity_flood_vulnerable": sum(bool(r["crosscheck_agrees"]) for r in used),
        "crosscheck_note": config["positives"]["crosscheck"]["use"],
        "audit_points": len(sheet), "audit_points_by_severity": dict(sorted(Counter(r["severity"] for r in sample).items())),
        "audit_status": "run scripts.hotspot_audit to check",
        "private_files": "Point names, coordinates, the model table and audit sheets stay in data/raw/protocol_v2/ until reuse terms are confirmed",
        "holdout": config["holdout"],
        "sha256": {"pdf": config["inputs"]["bbmp_pdf"]["sha256"], "config": sha256(CONFIG),
                   "points_csv_private": sha256(PRIVATE / "points.csv"),
                   "verified_inventory": sha256(ROOT / config["inputs"]["verified_inventory"]),
                   "crosscheck_points": sha256(ROOT / config["inputs"]["crosscheck_points"])},
    }
    (OUTPUT / "inventory_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
