"""Ward groundwater evidence from the CGWB Aquifer Management Plan of Bengaluru City (NAQUIM 2.0, 2025).

    python -m scripts.groundwater_evidence

Reads the report (source cgwb_bengaluru_aquifer) and the repaired ward geometries from the ward
v0.1 run, and writes runs/groundwater/v0.1/. Status follows implementation.md s10.1:
direct_observations needs at least two wells and three comparable years in a ward. The report's
well tables cover 2023 and 2024 only, so wards receive regional_evidence from the city-wide
GWRA 2024 assessment unit, and their wells are listed as supporting, insufficient-years data.
Ward-name lists in the report use the older BBMP scheme and are not joined by name.
"""

import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import shapely
from pypdf import PdfReader
from shapely.geometry import Point, shape

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data/raw/pilot/cgwb_bengaluru_aquifer_1957.pdf"
WARDS = ROOT / "runs/ward_analysis/v0.1/ward_inputs.geojson"
OUTPUT = ROOT / "runs/groundwater/v0.1"
VERSION = "groundwater-evidence-v0.1"
UNIT = {
    "unit_id": "cgwb_gwra2024_bengaluru_city",
    "name": "Bengaluru city (BBMP area, about 711 km2)",
    "assessment": "Dynamic Ground Water Resources Assessment, Karnataka 2024 (GWRA 2024), as reported by CGWB",
    "stage_of_extraction_pct": 242.08, "category": "Over-exploited",
    "annual_recharge_mcm": 91.89, "annual_extraction_mcm": 200.21,
    "statement": "Stage of groundwater extraction in the city: 242.08 % (Overexploited)",
}
ANNEXES = {"Annexure 4": "dugwell_2023_2024", "Annexure 5": "borewell_piezometer_2023",
           "Annexure 6": "borewell_piezometer_2024"}
COORD = re.compile(r"(1[23]\.\d{2,})\s+(7[67]\.\d{2,})")


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def pages(reader):
    return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]


def find_page(texts, needle):
    return next((n for n, t in texts if needle in t), None)


def wells(texts):
    """Rows of Annexures 4-6 that carry decimal-degree coordinates."""
    rows, current = [], None
    for number, text in texts:
        for line in text.splitlines():
            heading = next((k for k in ANNEXES if line.strip().startswith(k + ":")), None)
            if heading:
                current = heading
                continue
            if line.strip().startswith(("Annexure 7", "Annexure 3")):
                current = None
            if current is None:
                continue
            match = COORD.search(line)
            if not match:
                continue
            lat, lon = float(match.group(1)), float(match.group(2))
            if not (12.7 < lat < 13.3 and 77.3 < lon < 77.9):
                continue
            rows.append({"annex": current, "table": ANNEXES[current], "page": number,
                         "latitude": lat, "longitude": lon,
                         "label": line[:match.start()].strip(), "values_after_coordinates": line[match.end():].strip()})
    return rows


def main():
    reader = PdfReader(REPORT)
    texts = pages(reader)
    unit_pages = sorted({n for n, t in texts if "242.08" in t})
    if not unit_pages or not all(find_page(texts, s) for s in ("91.89", "200.21")):
        raise SystemExit("The GWRA 2024 figures were not found in the report text")
    well_rows = wells(texts)
    features = json.loads(WARDS.read_text(encoding="utf-8"))["features"]
    geometries = [shape(f["geometry"]) for f in features]
    keys = [f["properties"]["ward_key"] for f in features]
    tree = shapely.STRtree(geometries)
    for row in well_rows:
        hits = [keys[i] for i in tree.query(Point(row["longitude"], row["latitude"]), predicate="intersects")]
        row["ward_key"] = hits[0] if len(hits) == 1 else None
        row["ward_match"] = "inside one ward" if len(hits) == 1 else "outside wards" if not hits else "on a boundary"
    duplicates = {}
    for row in well_rows:
        duplicates.setdefault((row["table"], row["latitude"], row["longitude"]), []).append(row["label"])
    union_area = shapely.union_all([shapely.make_valid(g) for g in geometries])
    ward_rows = []
    for key in keys:
        own = [w for w in well_rows if w["ward_key"] == key]
        ward_rows.append({
            "ward_key": key, "groundwater_status": "regional_evidence", "groundwater_unit_id": UNIT["unit_id"],
            "unit_category": UNIT["category"], "unit_stage_of_extraction_pct": UNIT["stage_of_extraction_pct"],
            "unit_assessment": "GWRA 2024", "wells_2023_2024_in_ward": len(own),
            "dugwells_in_ward": sum(w["table"] == "dugwell_2023_2024" for w in own),
            "borewells_piezometers_in_ward": sum(w["table"] != "dugwell_2023_2024" for w in own),
            "direct_observation_status": "insufficient_years (2023-2024 only; rule needs 2 wells and 3 years)",
            "source_id": "cgwb_bengaluru_aquifer", "source_pages_pdf": ";".join(map(str, unit_pages)),
        })
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, data in (("wells_annex_4_6.csv", well_rows), ("ward_groundwater.csv", ward_rows)):
        with open(OUTPUT / name, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(dict.fromkeys(k for r in data for k in r)), lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    table = pa.Table.from_pylist(ward_rows).replace_schema_metadata(
        {"version": VERSION, "data_status": "real", "release_status": "provisional"})
    pq.write_table(table, OUTPUT / "ward_groundwater.parquet")
    summary = {
        "version": VERSION, "data_status": "real", "release_status": "provisional",
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": {"id": "cgwb_bengaluru_aquifer", "file": REPORT.relative_to(ROOT).as_posix(), "sha256": sha256(REPORT),
                   "title": "Aquifer Management Plan of Bengaluru City, Karnataka (NAQUIM 2.0, AAP 2023-24, 2024-25)",
                   "pages": len(texts)},
        "assessment_unit": UNIT | {"pdf_pages": unit_pages},
        "unit_to_ward_mapping": {
            "rule": "All 369 GBA 2025 wards lie in the city assessment unit, whose area the report gives as about 711 km2.",
            "ward_union_km2_check": "The ward table's areas sum to 716.4 km2 (0.8% above the unit area); the unit "
                                    "boundary is not published with the report, so fringe wards are assumed inside.",
        },
        "wells": {"rows_with_coordinates": len(well_rows),
                  "by_table": {t: sum(w["table"] == t for w in well_rows) for t in ANNEXES.values()},
                  "inside_one_ward": sum(w["ward_match"] == "inside one ward" for w in well_rows),
                  "outside_wards": sum(w["ward_match"] == "outside wards" for w in well_rows),
                  "shared_coordinates": {f"{k[0]} {k[1]},{k[2]}": v for k, v in duplicates.items() if len(v) > 1}},
        "ward_status_counts": {"regional_evidence": len(ward_rows), "direct_observations": 0},
        "wards_with_any_2023_2024_well": sum(r["wells_2023_2024_in_ward"] > 0 for r in ward_rows),
        "not_joined": ["Table 10 (wards vulnerable to groundwater scarcity) and Annexure 16 (wards prioritised for "
                       "recharge) name wards in the older BBMP scheme; implementation.md s2 forbids joining by name.",
                       "Annexure 15 lists frequently flood-prone locations: an undated official list for the "
                       "inventory owner to review, not development evidence."],
        "dual_stress": "Groundwater stress is supported for every ward by the city unit, but the dual-stress count "
                       "also needs ward susceptibility, which does not exist yet.",
        "code": {"scripts/groundwater_evidence.py": sha256(ROOT / "scripts/groundwater_evidence.py")},
    }
    summary["outputs"] = {n: sha256(OUTPUT / n) for n in ("wells_annex_4_6.csv", "ward_groundwater.csv",
                                                          "ward_groundwater.parquet")}
    (OUTPUT / "manifest.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("assessment_unit", "wells", "wards_with_any_2023_2024_well")}, indent=1))


if __name__ == "__main__":
    main()
