"""Validate accepted real ward evidence and stage a private coverage report."""

import argparse
from collections import defaultdict
import csv
from datetime import date
from hashlib import sha256
from io import StringIO
from itertools import combinations
import json
from math import isfinite
from pathlib import Path
import re
import tempfile

from shapely import STRtree
from shapely.errors import ShapelyError
from shapely.geometry import Point, shape


ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/raw/ward_reporting"
BASELINE = ROOT / "runs/ward_analysis/v0.3"
FILES = {"H7": "groundwater.csv", "H8": "recharge.csv", "M7": "drain_condition.csv", "M6": "wards.geojson"}
POINT = ("longitude", "latitude")
RECHARGE_CHECKS = ("land_access", "aquifer", "soil", "runoff", "water_quality", "contamination")
FIELDS = {
    "H7": ("well_id", *POINT, "well_type", "season", "depth_m_below_ground"),
    "H8": ("site_id", *POINT, *RECHARGE_CHECKS, "qualified_review"),
    "M7": ("segment_id", "asset_type", "condition_assessment"),
}
ACCEPTANCE = {"file", "source", "sha256", "accepted_on", "accepted_by", "evidence", "reuse_terms",
              "coverage_description", "excludes_locked_flood_data"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def private_file(directory, name):
    path = directory / name
    require(path.resolve() == path, "Private evidence must use regular files within its run directory.")
    return path


def safe_date(value):
    require(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value),
            "Expected a date in YYYY-MM-DD format.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError("Invalid calendar date.") from None


def accepted_file(directory, code, record):
    require(isinstance(record, dict) and set(record) == ACCEPTANCE, f"{code} acceptance record is incomplete.")
    require(record["file"] == FILES[code] and record["source"] == "real"
            and record["excludes_locked_flood_data"] is True, f"{code} requires accepted, real, unlocked data.")
    for key in ("accepted_by", "evidence", "reuse_terms", "coverage_description"):
        value = record[key]
        require(isinstance(value, str) and value.strip(), f"{code} acceptance field {key} is empty.")
    accepted_on = safe_date(record["accepted_on"])
    require(accepted_on <= date.today(), f"{code} acceptance date is in the future.")
    payload = private_file(directory, FILES[code]).read_bytes()
    require(sha256(payload).hexdigest() == record["sha256"], f"{code} checksum mismatch.")
    return payload, accepted_on


def load_boundaries(collection, accepted_on=None):
    official = accepted_on is not None
    require(isinstance(collection, dict) and collection.get("type") == "FeatureCollection"
            and "crs" not in collection and isinstance(collection.get("features"), list),
            "Expected a WGS84 GeoJSON FeatureCollection.")
    if official:
        require(set(collection) == {"type", "features"}, "M6 GeoJSON has unexpected fields.")
    geometries = {}
    for feature in collection["features"]:
        props = feature["properties"]
        key = props["ward_key"]
        require(isinstance(key, str) and re.fullmatch(r"\d+:\d+", key) and key not in geometries,
                "Ward keys must be unique corporation and ward IDs.")
        if official:
            require(set(feature) == {"type", "properties", "geometry"} and feature["type"] == "Feature"
                    and set(props) == {"ward_key", "data_status", "effective_date", "official_name"}
                    and props["data_status"] == "REAL" and isinstance(props["official_name"], str)
                    and props["official_name"].strip() and safe_date(props["effective_date"]) <= accepted_on,
                    "M6 requires real official names, IDs and effective dates.")
            encoded = feature["geometry"]
            require(isinstance(encoded, dict) and set(encoded) == {"type", "coordinates"}
                    and encoded["type"] in {"Polygon", "MultiPolygon"}, "M6 requires polygon geometry.")
        geometry = shape(feature["geometry"])
        w, s, e, n = geometry.bounds
        require(geometry.geom_type in {"Polygon", "MultiPolygon"} and geometry.is_valid and not geometry.is_empty
                and not geometry.has_z and -180 <= w < e <= 180 and -90 <= s < n <= 90,
                "Expected valid, nonempty 2D WGS84 ward polygons.")
        geometries[key] = geometry
    require(geometries, "No ward boundaries were supplied.")
    return geometries


def baseline_boundaries(directory):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    require((manifest["version"], manifest["data_status"]) == ("ward-inputs-v0.3", "real"),
            "Expected the real v0.3 ward boundary source.")
    data = (directory / "ward_inputs.geojson").read_bytes().replace(b"\r\n", b"\n")
    recorded = manifest["output_sha256"]["ward_inputs.geojson"]
    require(recorded in (sha256(data).hexdigest(), sha256(data.replace(b"\n", b"\r\n")).hexdigest()),
            "Saved ward boundary checksum mismatch.")
    wards = load_boundaries(json.loads(data))
    require(len(wards) == manifest["wards"], "Saved ward count does not match its manifest.")
    return wards


def check_official_boundaries(official, reference):
    require(set(official) == set(reference), "M6 needs a reviewed ward-ID crosswalk for a changed cohort.")
    polygons = list(official.values())
    tree = STRtree(polygons)
    for index, (key, geometry) in enumerate(official.items()):
        require(geometry.intersection(reference[key]).area > 0,
                "M6 official ward does not overlap its reference ward.")
        for other in tree.query(geometry, predicate="intersects"):
            if other > index:
                require(geometry.intersection(polygons[other]).area <= 1e-10, "M6 ward polygons overlap.")


def records(payload, code, accepted_on, wards):
    reader = csv.DictReader(StringIO(payload.decode("utf-8-sig"), newline=""))
    expected = {"data_status", "ward_key", "observed_date", *FIELDS[code]}
    require(reader.fieldnames and set(reader.fieldnames) == expected and len(reader.fieldnames) == len(expected),
            f"{code} CSV headers do not match the ward evidence schema.")
    seen = set()
    for row in reader:
        require(set(row) == expected and all(value and value.strip() for value in row.values())
                and row["data_status"] == "REAL", f"{code} contains an incomplete or non-real row.")
        day = safe_date(row["observed_date"])
        require(day <= accepted_on, f"{code} observation date follows acceptance.")
        key = row["ward_key"]
        require(key in wards, f"{code} has a ward ID outside the selected boundary edition.")
        identity = (row[FIELDS[code][0]], day)
        require(identity not in seen, f"{code} has duplicate observation IDs and dates.")
        seen.add(identity)
        if code in {"H7", "H8"}:
            point = Point(*(number(row[field]) for field in POINT))
            require(wards[key].contains(point), f"{code} has a point outside its assigned ward or on the boundary.")
        yield row, day
    require(seen, f"{code} has no evidence rows.")


def number(value):
    try:
        result = float(value)
    except ValueError:
        raise ValueError("A required numeric field is invalid.") from None
    require(isfinite(result), "A required numeric field is not finite.")
    return result


def apply_records(output, observations, code):
    wells = {}
    series = defaultdict(lambda: defaultdict(set))
    latest_sites = {}
    latest_segments = {}
    assignments = {}
    for row, day in observations:
        key = row["ward_key"]
        if code == "H7":
            well, season, kind = row["well_id"], row["season"], row["well_type"]
            location = (key, kind, *(number(row[field]) for field in POINT))
            require(location == wells.setdefault(well, location), "H7 well metadata changes between observations.")
            require(season in {"dry", "pre_monsoon", "monsoon", "post_monsoon"} and
                    0 <= number(row["depth_m_below_ground"]) <= 1000, "H7 season or water depth is invalid.")
            series[key, kind, season][well].add(day.year)
        elif code == "H8":
            fields = (*RECHARGE_CHECKS, "qualified_review")
            require(all(row[field] in {"pass", "fail", "unknown"} for field in fields),
                    "H8 assessment values must be pass, fail or unknown.")
            site = row["site_id"]
            location = (key, *(number(row[field]) for field in POINT))
            require(location == assignments.setdefault(site, location), "H8 site location changes between observations.")
            state = (day, key, all(row[field] == "pass" for field in fields))
            if site not in latest_sites or day > latest_sites[site][0]:
                latest_sites[site] = state
        else:
            require(row["asset_type"] == "existing_stormwater_drain" and row["condition_assessment"]
                    in {"clear", "partly_blocked", "blocked", "damaged", "unknown"},
                    "M7 needs a dated condition assessment of an existing stormwater segment.")
            segment = row["segment_id"]
            require(key == assignments.setdefault(segment, key), "M7 segment has multiple ward IDs.")
            state = (day, key, row["condition_assessment"] != "unknown")
            if segment not in latest_segments or day > latest_segments[segment][0]:
                latest_segments[segment] = state

    for (key, _, _), well_years in series.items():
        ward = output[key]
        if ward["groundwater_evidence"] != "direct_observations":
            ward["groundwater_evidence"] = "insufficient_data"
        if any(wells[left][2:] != wells[right][2:] and len(well_years[left] & well_years[right]) >= 3
               for left, right in combinations(well_years, 2)):
            ward["groundwater_evidence"] = "direct_observations"
    for _, key, passed in latest_sites.values():
        output[key]["recharge_candidates_passing_recorded_checks"] += int(passed)
    for _, key, known in latest_segments.values():
        output[key]["drain_segments_with_known_condition"] += int(known)


def prepare(directory, reference):
    config = json.loads(private_file(directory, "acceptance.json").read_bytes())
    require(isinstance(config, dict) and set(config) == {"version", "datasets"}
            and config["version"] == 1 and isinstance(config["datasets"], dict),
            "Expected the ward evidence acceptance schema version 1.")
    datasets = config["datasets"]
    require(datasets and set(datasets) <= set(FILES), "Select at least one supported ward evidence dataset.")
    accepted = {code: accepted_file(directory, code, item) for code, item in datasets.items()}

    wards = reference
    if "M6" in accepted:
        data, accepted_on = accepted["M6"]
        wards = load_boundaries(json.loads(data), accepted_on)
        check_official_boundaries(wards, reference)
    output = {key: {
        "groundwater_evidence": "regional_evidence",
        "groundwater_stress": "unknown",
        "recharge_candidates_passing_recorded_checks": 0 if "H8" in accepted else None,
        "recharge_status": "needs_site_evidence",
        "drain_segments_with_known_condition": 0 if "M7" in accepted else None,
        "drain_status": "needs_drain_evidence",
    } for key in reference}
    for code in FIELDS:
        if code in accepted:
            data, accepted_on = accepted[code]
            apply_records(output, records(data, code, accepted_on, wards), code)
    return {
        "schema_version": 1,
        "data_status": "real",
        "release_status": "private_provisional",
        "boundary_basis": "accepted_official_M6" if "M6" in accepted else "provisional_GBA_2025_mirror",
        "boundary_intersection_over_union": {
            key: round(wards[key].intersection(reference[key]).area / wards[key].union(reference[key]).area, 6)
            for key in sorted(wards)
        } if "M6" in accepted else None,
        "dataset_sha256": {code: datasets[code]["sha256"] for code in sorted(accepted)},
        "wards": dict(sorted(output.items())),
    }


def stage_report(directory, report):
    destination = private_file(directory, "ward_evidence.json")
    # Publish a complete report without overwriting earlier work, even in concurrent runs.
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        payload = Path(staging) / destination.name
        payload.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
        destination.hardlink_to(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="Private run folder within data/raw/ward_reporting")
    parser.add_argument("--check", action="store_true", help="Validate without writing a report")
    args = parser.parse_args()
    try:
        require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", args.version), "Invalid private run folder name.")
        directory = PRIVATE / args.version
        require(directory.resolve() == directory, "Use a regular project-private run directory.")
        report = prepare(directory, baseline_boundaries(BASELINE))
        if not args.check:
            stage_report(directory, report)
    except (json.JSONDecodeError, UnicodeError, KeyError, TypeError, AttributeError, csv.Error, ShapelyError):
        raise SystemExit("Ward evidence validation failed. Check the input format and required fields.") from None
    except OSError:
        raise SystemExit("A required file is unavailable, or the private output already exists.") from None
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(f"Validated {len(report['dataset_sha256'])} dataset(s) for {len(report['wards'])} wards. "
          f"{'Check only.' if args.check else 'Private ward evidence report staged.'}")


if __name__ == "__main__":
    main()
