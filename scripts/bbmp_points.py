"""Read BBMP's 2020-21 vulnerable points from the original PDF.

    python -m scripts.bbmp_points

The rows are places BBMP's Storm Water Drain department called vulnerable. They are not confirmed
floods. Coordinates are copied as printed and are never corrected or guessed. Reuse terms are not
confirmed, so the table is written only to data/raw/, which Git ignores.
"""

import csv
import hashlib
import re
import urllib.request
from collections import Counter

from pypdf import PdfReader

from scripts.protocol_v2 import PRIVATE, ROOT, load_config

SECTIONS = {
    "EAST ZONE": "East", "WEST ZONE": "West", "SOUTH ZONE": "South", "K-valley": "K-valley",
    "YELAHANKA ZONE": "Yelahanka", "MAHADEVAPURA CONSTITUENCY": "Mahadevapura", "KR PURAM CONSTITUENCY": "KR Puram",
    "BOMMANAHALLI ZONE": "Bommanahalli", "SWD RR NAGARA": "RR Nagara", "DASARAHALLI ZONE": "Dasarahalli",
}
SUBSECTIONS = {"RRN CONSTITUENCY": "RRN", "YPR CONSTITUENCY": "YPR"}
# Wrapped names whose first line is printed above the row number. Other wrapped lines are printed below it.
NAME_STARTS_ABOVE = ("Upstreams of Devi", "Cheluvadipalya Near by", "Sony Signal to Maharaja", "Kogilu cross behind",
                     "Ward non160 RR nagar")
# The page heading overlaps this row's remark, so its first line is printed above the row.
REMARK_ABOVE = {("West", "moderate", 3): "Already tackled no flood occurred"}
# Counts read from the PDF. The June 2020 article reports 211: two more than the PDF, both in RR Nagara.
EXPECTED = {
    ("East", "severe"): 5, ("East", "moderate"): 15, ("West", "severe"): 5, ("West", "moderate"): 33,
    ("South", "severe"): 3, ("South", "moderate"): 7, ("K-valley", "severe"): 10, ("K-valley", "moderate"): 19,
    ("Yelahanka", "severe"): 4, ("Yelahanka", "moderate"): 7, ("Mahadevapura", "severe"): 6, ("Mahadevapura", "moderate"): 14,
    ("KR Puram", "severe"): 5, ("KR Puram", "moderate"): 7, ("Bommanahalli", "severe"): 12, ("Bommanahalli", "moderate"): 7,
    ("RR Nagara", "severe"): 8, ("RR Nagara", "moderate"): 29, ("Dasarahalli", "moderate"): 13,
}
EXPECTED_WITH_COORDINATES = 201
FIELDS = ["source_row", "section", "subsection", "severity", "number", "name", "latitude", "longitude", "listed_radius_m", "remark"]
COORDINATES = re.compile(r"(?<![\d.])(1[2-4]\.\d{2,})\s+(77\.\d{2,})(?![\d.])")


def fetch_pdf(config):
    source = config["inputs"]["bbmp_pdf"]
    path = ROOT / source["file"]
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(source["url"], headers={"User-Agent": "research-download/1.0"})
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != source["sha256"]:
            raise SystemExit("The downloaded PDF is not the recorded version; nothing was saved")
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
        raise SystemExit(f"{path.name} is not the recorded version")
    return path


def parse(text):
    rows, section, subsection, severity, pending = [], None, "", None, ""
    for line in text.splitlines():
        clean = " ".join(line.split())
        if not clean or clean.startswith(("Sl. No.", "BRUHUT", "STORM WATER DRAIN", "List of vulnerable", "Latitude")):
            continue
        if clean in SECTIONS:
            section, subsection, severity = SECTIONS[clean], "", None
            continue
        if clean in SUBSECTIONS:
            subsection = SUBSECTIONS[clean]
            continue
        heading = re.match(r"[ab]\) (Severely|Moderately) Vulnerable Places", clean)
        if heading:
            severity = "severe" if heading[1] == "Severely" else "moderate"
            subsection = "" if severity == "moderate" else subsection
            continue
        if clean.startswith(NAME_STARTS_ABOVE):
            pending = re.split(r" {3,}", line.strip())[0]
            continue
        match = re.match(r"\s{0,12}(\d{1,2})\s{2,}(\S.*)$", line)
        if not match or section is None or severity is None:
            # A wrapped line. Text that starts on the left belongs to the name of the row above.
            indent = len(line) - len(line.lstrip())
            if rows and section and not clean.startswith("radius (m)") and 0 < indent < 40:
                rows[-1]["name"] = f"{rows[-1]['name']} {re.split(r' {3,}', line.strip())[0]}"
            continue
        # The repeated page heading is printed over some values, for example "150radius (m)".
        body = re.sub(r"radius \(m\)|\(m\)", " ", match[2])
        row = {"section": section, "subsection": subsection, "severity": severity, "number": int(match[1])}
        point = COORDINATES.search(body)
        if point:
            name, tail = body[:point.start()], body[point.end():].strip()
            radius = re.match(r"(\d{1,4})(?:\s*M\b)?(?![\d.])", tail)
            row.update(latitude=point[1], longitude=point[2], listed_radius_m=int(radius[1]) if radius else "")
            remark = tail[radius.end():] if radius else tail
        else:
            parts = re.split(r" {3,}", body.strip())
            name, rest = parts[0], " ".join(parts[1:])
            radius = re.match(r"(\d{2,4})(?![\d.])", rest)
            row.update(latitude="", longitude="", listed_radius_m=int(radius[1]) if radius else "")
            remark = rest[radius.end():] if radius else rest
        remark = re.sub(r"\s+\d{3}(?:\.\d+)?\s*$", "", " " + " ".join(remark.split())).strip()  # drop the RL column
        above = REMARK_ABOVE.get((section, severity, row["number"]))
        row.update(name=" ".join(f"{pending} {name}".split()), remark="; ".join(v for v in (above, remark) if v))
        pending = ""
        rows.append(row)
    for i, row in enumerate(rows, 1):
        row["name"] = " ".join(row["name"].split())
        row["source_row"] = f"BBMP2020-{i:03d}"
    return rows


def check(rows):
    counts = Counter((r["section"], r["severity"]) for r in rows)
    if dict(counts) != EXPECTED:
        raise SystemExit(f"Unexpected counts: {set(counts.items()) ^ set(EXPECTED.items())}")
    numbers = {}
    for r in rows:
        numbers.setdefault((r["section"], r["subsection"], r["severity"]), []).append(r["number"])
    for key, values in numbers.items():
        if values != list(range(1, len(values) + 1)):
            raise SystemExit(f"Row numbers have a gap or repeat in {key}: {values}")
    found = sum(bool(r["latitude"]) for r in rows)
    if found != EXPECTED_WITH_COORDINATES:
        raise SystemExit(f"Expected {EXPECTED_WITH_COORDINATES} rows with coordinates, found {found}")


def load(config):
    text = "\n".join(page.extract_text(extraction_mode="layout") for page in PdfReader(fetch_pdf(config)).pages)
    rows = parse(text)
    check(rows)
    return rows


def main():
    config = load_config()
    rows = load(config)
    path = PRIVATE / "bbmp_2020_rows.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} rows, {sum(bool(r['latitude']) for r in rows)} with coordinates, "
          f"{dict(Counter(r['severity'] for r in rows))}. Saved to {path.relative_to(ROOT)} (not in Git)")


if __name__ == "__main__":
    main()
