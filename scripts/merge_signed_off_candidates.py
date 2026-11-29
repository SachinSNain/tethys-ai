"""Merge signed-off candidate records into the working flood inventory (workstream F).

python -m scripts.merge_signed_off_candidates --signoff data/evidence/signoffs/signoff_2026-11-29.json

A record is merged only when its candidate file carries a second review of `accept` or
`accept_with_changes`, the sign-off file records `accept`, and every source and location
source is already registered in configs/sources.csv. Existing observations are never
changed, except that `--event-windows` may add an `event_window_ist` to a whole storm group.
"""

import argparse
import csv
from datetime import date
import json
import re
from pathlib import Path

from scripts.audit_benchmark import BENCHMARK_CONFIDENCE, FIRST_DATE, LAST_DATE, POINT_LIMIT_M, REVIEWED_STATUS

INVENTORY_FIELDS = (
    "evidence_id", "site_id", "event_id", "event_date_ist", "event_window_ist", "place",
    "source_ids", "draft_evidence_ids", "location_source_id", "location_source_version",
    "longitude", "latitude", "geometry_role", "positional_uncertainty_m", "observed_condition",
    "mechanism", "confidence", "benchmark_status", "review_note", "pilot_sample",
)
REVIEW_ACCEPTED = {"accept", "accept_with_changes"}
EXCLUDED_MECHANISMS = {"fluvial", "sewage"}


def load_records(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {row["evidence_id"]: row for row in (data["records"] if isinstance(data, dict) else data)}


def registered_sources(path):
    with Path(path).open(encoding="utf-8", newline="") as handle:
        return {row["source_id"] for row in csv.DictReader(handle)}


def window(row):
    first, last = row.get("event_window_ist") or (row["event_date_ist"],) * 2
    first, last, day = date.fromisoformat(first), date.fromisoformat(last), date.fromisoformat(row["event_date_ist"])
    if not (FIRST_DATE <= first <= day <= last <= LAST_DATE):
        raise ValueError(f"{row['evidence_id']}: event window must contain the date and lie in 2022–2024")
    return [first.isoformat(), last.isoformat()]


def inventory_row(candidate, decision, sources):
    review = candidate.get("review") or {}
    evidence_id = candidate["evidence_id"]
    if review.get("decision") not in REVIEW_ACCEPTED or review.get("reviewer") in (None, candidate.get("proposer")):
        raise ValueError(f"{evidence_id}: needs an accepted review by an agent other than the proposer")
    if decision.get("decision") != "accept":
        raise ValueError(f"{evidence_id}: not accepted at sign-off")
    if candidate["proposed_status"] != REVIEWED_STATUS:
        raise ValueError(f"{evidence_id}: only {REVIEWED_STATUS} proposals can enter the reviewed cohort")
    if candidate["confidence"] not in BENCHMARK_CONFIDENCE or candidate["mechanism"] in EXCLUDED_MECHANISMS:
        raise ValueError(f"{evidence_id}: fails the confidence or mechanism gate")
    if not 0 <= candidate["positional_uncertainty_m"] <= POINT_LIMIT_M:
        raise ValueError(f"{evidence_id}: point uncertainty exceeds {POINT_LIMIT_M} m")
    fields = decision["inventory_fields"]
    row = {
        "evidence_id": evidence_id,
        "site_id": candidate["site_id"],
        "event_id": candidate["event_id"],
        "event_date_ist": candidate["event_date_ist"],
        "event_window_ist": window(candidate),
        "source_ids": [source["source_id"] for source in candidate["sources"]],
        "draft_evidence_ids": [],
        "longitude": candidate["longitude"],
        "latitude": candidate["latitude"],
        "positional_uncertainty_m": candidate["positional_uncertainty_m"],
        "confidence": candidate["confidence"],
        "benchmark_status": REVIEWED_STATUS,
        "pilot_sample": False,
        **fields,
    }
    missing = [key for key in INVENTORY_FIELDS if key not in row]
    if missing:
        raise ValueError(f"{evidence_id}: sign-off is missing {missing}")
    unregistered = sorted(set(row["source_ids"] + [row["location_source_id"]]) - sources)
    if unregistered:
        raise ValueError(f"{evidence_id}: register these sources first: {unregistered}")
    return {key: row[key] for key in INVENTORY_FIELDS}


def merge(inventory, signoff, sources, event_windows=None):
    """Append signed-off rows and give each touched storm group one date window.

    Only groups named in `event_windows` or receiving a new row are touched, and only rows
    without an `event_window_ist` gain one. Existing free-text windows are left as written.
    """
    observations = inventory["observations"]
    known = {row["evidence_id"] for row in observations}
    windows = {event_id: window({"evidence_id": event_id, "event_date_ist": bounds[0],
                                 "event_window_ist": bounds})
               for event_id, bounds in (event_windows or {}).items()}
    for event_id in windows:
        if not any(row["event_id"] == event_id for row in observations):
            raise ValueError(f"No observations in storm group {event_id}")
    added = []
    for decision in signoff["decisions"]:
        candidate = load_records(decision["candidate_file"])[decision["evidence_id"]]
        if candidate["evidence_id"] in known:
            raise ValueError(f"{candidate['evidence_id']} is already in the inventory")
        row = inventory_row(candidate, decision, sources)
        if windows.setdefault(row["event_id"], row["event_window_ist"]) != row["event_window_ist"]:
            raise ValueError(f"{row['evidence_id']}: event window disagrees with its storm group")
        observations.append(row)
        known.add(row["evidence_id"])
        added.append(row["evidence_id"])
    for row in observations:
        if row["event_id"] in windows:
            if isinstance(row.get("event_window_ist"), list) and row["event_window_ist"] != windows[row["event_id"]]:
                raise ValueError(f"{row['evidence_id']}: event window disagrees with its storm group")
            if not row.get("event_window_ist"):
                row["event_window_ist"] = window(dict(row, event_window_ist=windows[row["event_id"]]))
    return added


def dumps(value, indent):
    """Two-space JSON with lists of scalars kept on one line, as in the inventory file."""
    text = json.dumps(value, indent=2, ensure_ascii=False)
    text = re.sub(r"\[\s*\n\s*((?:[^\[\]{}\n]+,\s*\n\s*)*[^\[\]{}\n]+)\n\s*\]",
                  lambda m: "[" + re.sub(r",\s*\n\s*", ", ", m.group(1)) + "]", text)
    return text.replace("\n", "\n" + " " * indent)


def render(raw, inventory, original_count):
    """Edit the inventory text in place so hand-formatted records keep their layout.

    Windows are inserted after each matching event_date_ist line, new observations are
    appended, and the result must parse to exactly the merged inventory.
    """
    old = {row["evidence_id"]: row for row in json.loads(raw)["observations"]}
    text = raw
    for row in inventory["observations"][:original_count]:
        if row.get("event_window_ist") and not old[row["evidence_id"]].get("event_window_ist"):
            pattern = re.compile(r'(\n(\s*)"evidence_id": "' + re.escape(row["evidence_id"])
                                 + r'",(?:\n[^\n]*)*?\n\s*"event_date_ist": "[^"]+",)')
            text, count = pattern.subn(lambda m: m.group(1) + "\n" + m.group(2) + '"event_window_ist": '
                                       + json.dumps(row["event_window_ist"]) + ",", text, count=1)
            if count != 1:
                raise ValueError(f"Could not place the window for {row['evidence_id']}")
    new_rows = inventory["observations"][original_count:]
    if new_rows:
        tail = "\n  ]\n}\n"
        if not text.endswith(tail):
            raise ValueError("Unexpected end of inventory file")
        blocks = ",\n".join("    " + dumps(row, 4) for row in new_rows)
        text = text[: -len(tail)] + ",\n" + blocks + tail
    if json.loads(text) != inventory:
        raise ValueError("Text edit does not reproduce the merged inventory")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--signoff", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, default=Path("data/interim/flood_inventory.json"))
    parser.add_argument("--sources", type=Path, default=Path("configs/sources.csv"))
    parser.add_argument("--event-window", action="append", default=[], metavar="EVENT_ID:FIRST:LAST",
                        help="Record an event_window_ist for every observation in a storm group")
    args = parser.parse_args()
    windows = {}
    for item in args.event_window:
        event_id, first, last = item.rsplit(":", 2)
        windows[event_id] = [first, last]
    raw = args.inventory.read_text(encoding="utf-8")
    inventory = json.loads(raw)
    original_count = len(inventory["observations"])
    signoff = json.loads(args.signoff.read_text(encoding="utf-8"))
    try:
        added = merge(inventory, signoff, registered_sources(args.sources), windows)
        text = render(raw, inventory, original_count)
    except (KeyError, ValueError) as error:
        parser.error(str(error))
    args.inventory.write_text(text, encoding="utf-8")
    print(f"Merged {len(added)} observations: {', '.join(added)}")


if __name__ == "__main__":
    main()
