"""Score the Landsat change maps against AI-interpreted blind reference labels (provisional).

    python -m scripts.score_ai_reference

Reads runs/reference_review_ai/v0.1/labels/batch_*.json (blind labels from review sheets), the
answer key and stratum areas from runs/historical_change/v0.1/reference_review, and the epoch
rasters; writes runs/reference_review_ai/v0.1/accuracy_ai_provisional.json and .md.

These labels were made by AI interpreters that never saw map classes, but they are NOT the
independent human review implementation.md s9.4 requires, and the historical panels come from the
classifier's own Landsat composites. Results are provisional triage, not accuracy.
"""

import csv
import json
import math
from collections import Counter
from pathlib import Path

import rasterio

ROOT = Path(__file__).resolve().parents[1]
H = ROOT / "runs/historical_change/v0.1"
REVIEW = H / "reference_review"
OUT = ROOT / "runs/reference_review_ai/v0.1"
STATE = {0: "absent", 1: "intermittent", 2: "persistent", 255: "unknown"}


def binary(label):
    return {"yes": True, "no": False}.get(str(label).strip().lower())


def wilson(k, n):
    if n == 0:
        return None
    p, z = k / n, 1.96
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(centre - half, 3), round(centre + half, 3)]


def confusion(pairs):
    """pairs: (map_bool, ref_bool) with unclear references already removed."""
    tp = sum(m and r for m, r in pairs)
    fp = sum(m and not r for m, r in pairs)
    fn = sum(not m and r for m, r in pairs)
    tn = sum(not m and not r for m, r in pairs)
    n = len(pairs)
    return {"n": n, "map_yes_ref_yes": tp, "map_yes_ref_no": fp, "map_no_ref_yes": fn, "map_no_ref_no": tn,
            "agreement": round((tp + tn) / n, 3) if n else None,
            "users_accuracy_yes": round(tp / (tp + fp), 3) if tp + fp else None,
            "producers_accuracy_yes": round(tp / (tp + fn), 3) if tp + fn else None}


def main():
    labels = {}
    for path in sorted((OUT / "labels").glob("batch_*.json")):
        for row in json.loads(path.read_text(encoding="utf-8")):
            labels[row["point_id"]] = row
    with open(REVIEW / "reference_key_do_not_share_with_reviewers.csv", encoding="utf-8") as handle:
        key = {r["point_id"]: r for r in csv.DictReader(handle)}
    with open(REVIEW / "stratum_areas.csv", encoding="utf-8") as handle:
        strata = {r["stratum"]: float(r["area_km2"]) for r in csv.DictReader(handle)}
    rasters = {}
    for name in ("water_1988_1992", "water_2023_2025", "built_1988_1992", "built_2023_2025"):
        with rasterio.open(H / f"{name}.tif") as source:
            rasters[name] = source.read(1)
    missing = sorted(set(key) - set(labels))
    rows = []
    for pid, k in key.items():
        if pid not in labels:
            continue
        r, c = int(k["row"]), int(k["col"])
        lab = labels[pid]
        rows.append({"point_id": pid, "stratum": k["stratum"], "water_change": int(k["water_change"]),
                     "built_change": int(k["built_change"]),
                     **{f"map_{n}": STATE[int(rasters[n][r, c])] for n in rasters},
                     **{f"ref_{f}": lab.get(f) for f in ("historical_water", "historical_built", "recent_water",
                                                         "recent_built", "lake_bed_recent")},
                     "confidence": lab.get("confidence"), "note": lab.get("note")})
    result = {"status": "PROVISIONAL: AI-interpreted blind labels, not independent human review (implementation.md s9.4)",
              "labelled_points": len(rows), "missing_labels": missing,
              "confidence_counts": dict(Counter(r["confidence"] for r in rows)), "layers": {}, "change": {}}
    # Epoch layers: persistent = mapped yes, absent = mapped no, intermittent and unclear excluded.
    for layer, ref in (("water_1988_1992", "historical_water"), ("water_2023_2025", "recent_water"),
                       ("built_1988_1992", "historical_built"), ("built_2023_2025", "recent_built")):
        pairs, excluded = [], Counter()
        for r in rows:
            m, v = r[f"map_{layer}"], binary(r[f"ref_{ref}"])
            if m == "intermittent":
                excluded["map_intermittent"] += 1
            elif v is None:
                excluded["reference_unclear"] += 1
            else:
                pairs.append((m == "persistent", v))
        result["layers"][layer] = confusion(pairs) | {"excluded": dict(excluded),
                                                      "note": "unweighted sample counts (strata over-sample rare classes)"}
    # Change strata: does the reference support the mapped transition?
    expect = {
        "stable water": lambda h, rcnt: h is True and rcnt is True,
        "water gain": lambda h, rcnt: h is False and rcnt is True,
        "water loss, built-up now": lambda h, rcnt: h is True and rcnt is False,
        "water loss, other now": lambda h, rcnt: h is True and rcnt is False,
    }
    for stratum, rule in expect.items():
        sub = [r for r in rows if r["stratum"] == stratum]
        decided = [r for r in sub if binary(r["ref_historical_water"]) is not None and binary(r["ref_recent_water"]) is not None]
        hits = [r for r in decided if rule(binary(r["ref_historical_water"]), binary(r["ref_recent_water"]))]
        lake = [r for r in sub if binary(r["ref_lake_bed_recent"]) is True and binary(r["ref_recent_water"]) is False]
        result["change"][stratum] = {"points": len(sub), "decided": len(decided), "supported": len(hits),
                                     "users_accuracy": round(len(hits) / len(decided), 3) if decided else None,
                                     "wilson_95": wilson(len(hits), len(decided)),
                                     "lake_bed_with_non_open_surface_recent": len(lake)}
    for stratum, cls in (("new built-up", "new"), ("stable built-up", "stable"), ("built-up to non-built", "loss")):
        sub = [r for r in rows if r["stratum"] == stratum]
        decided = [r for r in sub if binary(r["ref_historical_built"]) is not None and binary(r["ref_recent_built"]) is not None]
        rule = {"new": lambda h, n: h is False and n is True, "stable": lambda h, n: h and n,
                "loss": lambda h, n: h is True and n is False}[cls]
        hits = [r for r in decided if rule(binary(r["ref_historical_built"]), binary(r["ref_recent_built"]))]
        result["change"][stratum] = {"points": len(sub), "decided": len(decided), "supported": len(hits),
                                     "users_accuracy": round(len(hits) / len(decided), 3) if decided else None,
                                     "wilson_95": wilson(len(hits), len(decided))}
    # Stratified (area-weighted) estimate of truly lost open water and truly new built-up, with standard errors.
    total = sum(strata.values())
    for target, test in (("open_water_lost_km2", lambda r: binary(r["ref_historical_water"]) is True and binary(r["ref_recent_water"]) is False),
                         ("new_built_up_km2", lambda r: binary(r["ref_historical_built"]) is False and binary(r["ref_recent_built"]) is True)):
        estimate, variance, used = 0.0, 0.0, 0
        for stratum, area in strata.items():
            sub = [r for r in rows if r["stratum"] == stratum]
            if not sub:
                continue
            p = sum(bool(test(r)) for r in sub) / len(sub)
            w = area / total
            estimate += w * p
            if len(sub) > 1:
                variance += w * w * p * (1 - p) / (len(sub) - 1)
            used += len(sub)
        result.setdefault("area_estimates", {})[target] = {
            "estimate": round(estimate * total, 2), "se": round(math.sqrt(variance) * total, 2),
            "ci95": [round((estimate - 1.96 * math.sqrt(variance)) * total, 2), round((estimate + 1.96 * math.sqrt(variance)) * total, 2)],
            "points_used": used, "method": "stratified estimator over the sample strata (unclear labels counted as not meeting the test)"}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "accuracy_ai_provisional.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    with open(OUT / "point_comparison_ai_provisional.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
