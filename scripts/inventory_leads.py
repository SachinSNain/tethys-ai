"""Inventory review aids: BBMP flood-prone locations from the CGWB report and a pending-geocode worklist.

    python -m scripts.inventory_leads

Writes runs/inventory_leads/v0.1/. The flood inventory is read only; nothing here changes its
status. The BBMP list (CGWB report, Annexure 15) is undated, so under implementation.md s3.1 it
can enter the mapped inventory and overlay analysis but not development evidence by itself.
"""

import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data/raw/pilot/cgwb_bengaluru_aquifer_1957.pdf"
INVENTORY = ROOT / "data/interim/flood_inventory.json"
OUTPUT = ROOT / "runs/inventory_leads/v0.1"
ZONES = ("Bommanahalli", "Dasarahalli", "Dasrahalli", "Mahadevapura", "Mahadevpura", "Rajarajeshwari Nagar",
         "RRnagara", "RR Nagara", "RR Nagar", "Yelahanka", "East", "West", "South")
STOP = {"road", "main", "near", "the", "and", "cross", "layout", "nagar", "nagara", "junction", "underpass",
        "railway", "bridge", "circle", "outer", "ring", "of", "to", "in", "at", "area", "kere", "lake", "flyover"}


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def zone_pattern(zone):
    return re.compile(r"\b" + r"\s*".join(map(re.escape, zone)) + r"\b", re.I)


def bbmp_locations():
    reader = PdfReader(REPORT)
    block, pages = [], []
    active = False
    def heading(text, label):
        # Real headings start a line; the table of contents repeats them with dot leaders.
        return next((line for line in text.splitlines()
                     if line.strip().startswith(label) and ".." not in line and "…" not in line), None)

    for number, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        if not active and heading(text, "Annexure 15:"):
            active = True
            text = text[text.index(heading(text, "Annexure 15:")):]
        elif active and heading(text, "Annexure 16:"):
            block.append(text[:text.index(heading(text, "Annexure 16:"))])
            pages.append(number)
            break
        if active:
            block.append(text)
            pages.append(number)
    joined = "\n".join(block)
    body = joined.split("Flood  Prone area Names", 1)[-1]
    parts = re.split(r"(?m)^\s*(\d{1,3}) (\d{1,3}) ", body)
    rows = []
    for i in range(1, len(parts) - 2, 3):
        serial, ward_no, rest = parts[i], parts[i + 1], " ".join(parts[i + 2].split())
        rest = re.sub(r"^\d{1,3}\s*$", "", rest)
        zone, ward_name, place = None, rest, ""
        for candidate in ZONES:
            match = zone_pattern(candidate).search(rest)
            if match:
                zone, ward_name, place = candidate, rest[:match.start()].strip(), rest[match.end():].strip()
                break
        rows.append({"serial": int(serial), "bbmp_ward_no_198_scheme": int(ward_no), "ward_name_report": ward_name,
                     "zone_report": zone, "flood_prone_place": place or rest, "source_id": "cgwb_bengaluru_aquifer",
                     "source_note": "CGWB report Annexure 15, credited to BBMP; undated",
                     "pdf_pages": f"{pages[0]}-{pages[-1]}", "status": "undated_official_lead",
                     "geocode": "not attempted"})
    return rows, pages


def tokens(text):
    return {t for t in re.findall(r"[a-z]{4,}", (text or "").casefold()) if t not in STOP}


def main():
    locations, pages = bbmp_locations()
    observations = json.loads(INVENTORY.read_text(encoding="utf-8"))["observations"]
    pending = [o for o in observations if o["benchmark_status"] in
               ("ambiguous_geocode", "pending_geocode_review", "pending_event_corroboration")]
    if any(o["event_date_ist"] >= "2025-01-01" for o in observations):
        raise SystemExit("Holdout-period evidence found in the development inventory")
    worklist = []
    for o in pending:
        place_tokens = tokens(o["place"]) | tokens(o.get("site_id", "").replace("-", " "))
        matches = [loc for loc in locations
                   if place_tokens & (tokens(loc["flood_prone_place"]) | tokens(loc["ward_name_report"]))]
        needs = {"ambiguous_geocode": "choose between mapped candidates or find a report that locates the water",
                 "pending_geocode_review": "second review of the proposed point and its uncertainty",
                 "pending_event_corroboration": "a second dated source for the event"}[o["benchmark_status"]]
        worklist.append({
            "evidence_id": o["evidence_id"], "site_id": o["site_id"], "event_date_ist": o["event_date_ist"],
            "place": o["place"], "benchmark_status": o["benchmark_status"],
            "has_point": o.get("longitude") is not None, "positional_uncertainty_m": o.get("positional_uncertainty_m"),
            "geocode_candidates": len(o.get("geocode_candidates") or []), "next_step": needs,
            "bbmp_list_name_matches": "; ".join(f"#{m['serial']} {m['flood_prone_place']} (ward {m['bbmp_ward_no_198_scheme']} "
                                               f"{m['ward_name_report']})" for m in matches[:4]),
            "source_ids": ";".join(o["source_ids"]),
        })
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, data in (("bbmp_flood_prone_locations.csv", locations), ("pending_geocode_worklist.csv", worklist)):
        with open(OUTPUT / name, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(dict.fromkeys(k for r in data for k in r)), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    manifest = {
        "version": "inventory-leads-v0.1", "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "review aids only; the inventory is unchanged",
        "bbmp_list": {"rows": len(locations), "pdf_pages": pages, "zones_parsed": sum(bool(r["zone_report"]) for r in locations),
                      "ward_numbers": "BBMP 198-ward scheme (report); not joined to GBA 2025 wards by name or number"},
        "worklist": {"observations": len(worklist),
                     "by_status": {s: sum(w["benchmark_status"] == s for w in worklist)
                                   for s in sorted({w["benchmark_status"] for w in worklist})},
                     "with_bbmp_name_match": sum(bool(w["bbmp_list_name_matches"]) for w in worklist),
                     "matching": "shared place-name words (4+ letters, common road words removed): a prompt for "
                                 "a reviewer, not a geocode or corroboration"},
        "inputs": {"report": sha256(REPORT), "inventory": sha256(INVENTORY)},
        "code": {"scripts/inventory_leads.py": sha256(ROOT / "scripts/inventory_leads.py")},
    }
    manifest["outputs"] = {n: sha256(OUTPUT / n) for n in ("bbmp_flood_prone_locations.csv", "pending_geocode_worklist.csv")}
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(json.dumps(manifest, indent=1))


if __name__ == "__main__":
    main()
