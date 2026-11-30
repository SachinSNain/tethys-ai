"""Score the completed location audit: python -m scripts.hotspot_audit

Needs reviewer_a.csv, reviewer_b.csv and agreed.csv in data/raw/protocol_v2/audit/, which Git ignores.
Only the summary result goes to runs/protocol_v2/v0.2/audit_result.json.
location_matches_name must be yes, no or unsure. place_type must be spot, area or unclear.
This checks locations only. It does not show that a place flooded.
"""

import csv
import json
import re

from scripts.protocol_v2 import OUTPUT, PRIVATE, load_config, wilson

MATCH = {"yes", "no", "unsure"}
PLACE = {"spot", "area", "unclear"}


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {r["point_id"]: {k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(handle)}


def kappa(a, b):
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    expected = sum((a.count(v) / n) * (b.count(v) / n) for v in set(a) | set(b))
    return None if expected == 1 else (observed - expected) / (1 - expected)


def check(name, sheet):
    for point, row in sheet.items():
        if row["location_matches_name"].lower() not in MATCH or row["place_type"].lower() not in PLACE:
            raise ValueError(f"{name}: {point} needs valid answers")
        if not row["reviewer"] or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["review_date"]):
            raise ValueError(f"{name}: {point} needs a reviewer name and a YYYY-MM-DD date")


def score(a, b, agreed, rules):
    if not set(a) == set(b) == set(agreed) or len(agreed) != rules["sample_size"]:
        raise ValueError("All three sheets need the same full audit sample")
    for name, sheet in (("reviewer_a", a), ("reviewer_b", b), ("agreed", agreed)):
        check(name, sheet)
    people = [{r["reviewer"].casefold() for r in sheet.values()} for sheet in (a, b)]
    if any(len(p) != 1 for p in people) or people[0] & people[1]:
        raise ValueError("Use one person for each sheet, and two different people overall")
    ids = sorted(agreed)
    pick = lambda sheet, key: [sheet[i][key].lower() for i in ids]
    for key in ("location_matches_name", "place_type"):
        for i, x, y, z in zip(ids, pick(a, key), pick(b, key), pick(agreed, key)):
            if x == y != z:
                raise ValueError(f"{i}: the agreed {key} differs from what both reviewers said")
    final, n = pick(agreed, "location_matches_name"), len(ids)
    wrong, unsure = final.count("no"), final.count("unsure")
    passed = wrong / n <= rules["max_wrong_location_rate"] and unsure / n <= rules["max_unsure_rate"]
    return {
        "points": n, "wrong_location": wrong, "wrong_location_rate": wrong / n, "wrong_location_95ci": wilson(wrong, n),
        "unsure": unsure, "unsure_rate": unsure / n, "unsure_95ci": wilson(unsure, n),
        "place_types": {v: pick(agreed, "place_type").count(v) for v in sorted(PLACE)},
        "agreement": {k: {"share": sum(x == y for x, y in zip(pick(a, k), pick(b, k))) / n, "cohen_kappa": kappa(pick(a, k), pick(b, k))}
                      for k in ("location_matches_name", "place_type")},
        "limits": {k: rules[k] for k in ("max_wrong_location_rate", "max_unsure_rate")},
        "passed": passed,
        "meaning": "Checks whether locations match their names. Does not verify flooding.",
    }


def main():
    folder = PRIVATE / "audit"
    try:
        result = score(*(read(folder / f"{n}.csv") for n in ("reviewer_a", "reviewer_b", "agreed")), load_config()["audit"])
    except ValueError as error:
        raise SystemExit(f"Audit not complete: {error}")
    (OUTPUT / "audit_result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
