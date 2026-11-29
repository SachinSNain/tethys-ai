"""Apply signed-off status upgrades to observations already in the flood inventory (workstream F).

python -m scripts.apply_signoff_status_changes --signoff data/evidence/signoffs/<file>.json

scripts.merge_signed_off_candidates only appends new observations. Some signed-off records are
already in the inventory with a holding status (for example pending_geocode_review). This script
changes only their `benchmark_status` and appends to their `review_note`, under the same gates as
the merge: an accepted review by an agent other than the proposer, a point of 50 m or less,
benchmark confidence, a 2022-2024 date and registered sources. It edits the file text in place so
every other line keeps its layout, then checks that nothing else changed.
"""

import argparse
import csv
import json
from datetime import date
from pathlib import Path

from scripts.audit_benchmark import BENCHMARK_CONFIDENCE, FIRST_DATE, LAST_DATE, POINT_LIMIT_M, REVIEWED_STATUS

REVIEW_ACCEPTED = {"accept", "accept_with_changes"}


def load_candidate(path, evidence_id):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data["records"] if isinstance(data, dict) else data
    return next(r for r in rows if r["evidence_id"] == evidence_id)


def check(row, change, candidate, sources):
    eid = row["evidence_id"]
    review = candidate.get("review") or {}
    if review.get("decision") not in REVIEW_ACCEPTED or review.get("reviewer") in (None, candidate.get("proposer")):
        raise ValueError(f"{eid}: needs an accepted review by an agent other than the proposer")
    if row["benchmark_status"] != change["from_status"]:
        raise ValueError(f"{eid}: inventory status is {row['benchmark_status']}, not {change['from_status']}")
    if change["to_status"] != REVIEWED_STATUS:
        raise ValueError(f"{eid}: only upgrades to {REVIEWED_STATUS} are supported")
    if row["confidence"] not in BENCHMARK_CONFIDENCE:
        raise ValueError(f"{eid}: confidence {row['confidence']} is not benchmark-eligible")
    if not 0 <= float(row["positional_uncertainty_m"]) <= POINT_LIMIT_M:
        raise ValueError(f"{eid}: point uncertainty exceeds {POINT_LIMIT_M} m")
    if not FIRST_DATE <= date.fromisoformat(row["event_date_ist"]) <= LAST_DATE:
        raise ValueError(f"{eid}: date outside 2022-2024")
    missing = sorted(set(row["source_ids"] + [row["location_source_id"]]) - sources)
    if missing:
        raise ValueError(f"{eid}: register these sources first: {missing}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--signoff", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, default=Path("data/interim/flood_inventory.json"))
    parser.add_argument("--sources", type=Path, default=Path("configs/sources.csv"))
    args = parser.parse_args()
    signoff = json.loads(args.signoff.read_text(encoding="utf-8"))
    raw = args.inventory.read_text(encoding="utf-8")
    before = json.loads(raw)
    with args.sources.open(encoding="utf-8", newline="") as handle:
        sources = {r["source_id"] for r in csv.DictReader(handle)}
    expected = json.loads(raw)
    lines = raw.split("\n")
    for change in signoff["status_changes"]:
        eid = change["evidence_id"]
        index = next(i for i, r in enumerate(expected["observations"]) if r["evidence_id"] == eid)
        row = expected["observations"][index]
        check(row, change, load_candidate(change["candidate_file"], eid), sources)
        row["benchmark_status"] = change["to_status"]
        row["review_note"] = f"{row['review_note']} {change['review_note_append']}".strip()
        start = next(i for i, line in enumerate(lines) if line.strip() == f'"evidence_id": {json.dumps(eid, ensure_ascii=False)},')
        end = next(i for i in range(start, len(lines)) if lines[i].strip().startswith("}"))
        for i in range(start, end):
            stripped = lines[i].lstrip()
            pad = lines[i][: len(lines[i]) - len(stripped)]
            comma = "," if stripped.endswith(",") else ""
            if stripped.startswith('"benchmark_status":'):
                lines[i] = f'{pad}"benchmark_status": {json.dumps(row["benchmark_status"])}{comma}'
            elif stripped.startswith('"review_note":'):
                lines[i] = f'{pad}"review_note": {json.dumps(row["review_note"], ensure_ascii=False)}{comma}'
    text = "\n".join(lines)
    if json.loads(text) != expected:
        raise ValueError("Text edit does not reproduce the expected inventory")
    changed = [b["evidence_id"] for a, b in zip(before["observations"], expected["observations"]) if a != b]
    args.inventory.write_text(text, encoding="utf-8")
    print("upgraded:", changed)


if __name__ == "__main__":
    main()
