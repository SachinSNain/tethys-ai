"""Apply signed-off status changes to observations already in the flood inventory (workstream F).

python -m scripts.apply_signoff_status_changes --signoff data/evidence/signoffs/<file>.json

scripts.merge_signed_off_candidates only appends new observations. Some signed-off records are
already in the inventory with a holding status (for example pending_geocode_review). This script
changes only their `benchmark_status` and appends to their `review_note`, under the same gates as
the merge: an accepted review by an agent other than the proposer, a point of 50 m or less,
benchmark confidence, a 2022-2024 date and registered sources. An unreviewed duplicate can also
be superseded by an independently reviewed replacement already in the inventory for the same
event and date. Every other line keeps its layout.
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


def check_review(candidate, eid):
    review = candidate.get("review") or {}
    if review.get("decision") not in REVIEW_ACCEPTED or review.get("reviewer") in (None, candidate.get("proposer")):
        raise ValueError(f"{eid}: needs an accepted review by an agent other than the proposer")


def check(row, change, sources, observations):
    eid = row["evidence_id"]
    if row["benchmark_status"] != change["from_status"]:
        raise ValueError(f"{eid}: inventory status is {row['benchmark_status']}, not {change['from_status']}")
    if change["to_status"] == "superseded":
        replacement = observations.get(change["replacement_evidence_id"])
        if (row["benchmark_status"] in {REVIEWED_STATUS, "superseded"}
                or not replacement or replacement["benchmark_status"] != REVIEWED_STATUS
                or any(row[key] != replacement[key] for key in ("event_id", "event_date_ist"))):
            raise ValueError(f"{eid}: superseding requires an unreviewed row and a reviewed replacement for the same event and date")
        check_review(load_candidate(change["candidate_file"], replacement["evidence_id"]), eid)
        return
    if change["to_status"] != REVIEWED_STATUS:
        raise ValueError(f"{eid}: unsupported status transition to {change['to_status']}")
    check_review(load_candidate(change["candidate_file"], eid), eid)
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
    observations = {row["evidence_id"]: row for row in expected["observations"]}
    lines = raw.split("\n")
    for change in signoff["status_changes"]:
        eid = change["evidence_id"]
        row = observations[eid]
        check(row, change, sources, observations)
        row["benchmark_status"] = change["to_status"]
        row["review_note"] = f"{row['review_note']} {change['review_note_append']}".strip()
        if row["benchmark_status"] == "superseded":
            replacement = observations[change["replacement_evidence_id"]]
            row["review_note"] += f" Superseded by {replacement['evidence_id']} (site {replacement['site_id']})."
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
    print("changed:", changed)


if __name__ == "__main__":
    main()
