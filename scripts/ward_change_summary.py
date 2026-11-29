"""Ward historical change summaries and RQ3 overlay preparation (implementation.md s9.5-9.6, s10.1).

    python -m scripts.ward_change_summary [--drains runs/phase2/v0.3/drains_osm_snapshot.geojson]

Reads the Landsat v0.1 change rasters, the repaired ward geometries from the ward v0.1 run and
the flood inventory (all read-only) and writes runs/ward_change/v0.1/. Areas use exact
fractional overlap of each 30 m Landsat cell with each ward (10 x 10 subcells per cell).
Everything here inherits the Landsat products' status: provisional and not accuracy assessed.
"""

import argparse
import csv
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import rasterio
import shapely
from pyproj import Transformer
from rasterio.features import rasterize
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
LANDSAT = ROOT / "runs/historical_change/v0.1"
WARDS = ROOT / "runs/ward_analysis/v0.1/ward_inputs.geojson"
INVENTORY = ROOT / "data/interim/flood_inventory.json"
OUTPUT = ROOT / "runs/ward_change/v0.1"
VERSION = "ward-change-v0.1"
CELL_KM2 = 0.0009
SUB = 10
WATER = {1: "stable_water", 2: "water_gain", 3: "water_loss_built_now", 4: "water_loss_other_now",
         5: "water_intermittent_or_uncertain", 6: "stable_non_water"}
BUILT = {1: "stable_built", 2: "new_built", 3: "built_to_non_built_review", 4: "stable_non_built",
         5: "built_intermittent_or_uncertain", 6: "water_in_an_epoch"}
BUFFERS_M = (25, 50, 100)


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def read(name):
    with rasterio.open(LANDSAT / name) as source:
        return source.read(1), source.transform


def project_geometry(geometry, transformer):
    return shapely.transform(geometry, lambda c: np.column_stack(transformer.transform(c[:, 0], c[:, 1])))


def cell_fractions(geometry, transform, shape_):
    """Fraction of each raster cell covered by the geometry, on the bounding window only."""
    minx, miny, maxx, maxy = geometry.bounds
    c0 = max(int(math.floor((minx - transform.c) / transform.a)), 0)
    c1 = min(int(math.ceil((maxx - transform.c) / transform.a)), shape_[1])
    r0 = max(int(math.floor((transform.f - maxy) / -transform.e)), 0)
    r1 = min(int(math.ceil((transform.f - miny) / -transform.e)), shape_[0])
    if c1 <= c0 or r1 <= r0:
        return None, (slice(0, 0), slice(0, 0))
    fine = rasterize([geometry], out_shape=((r1 - r0) * SUB, (c1 - c0) * SUB), dtype="uint8",
                     transform=rasterio.Affine(transform.a / SUB, 0, transform.c + c0 * transform.a,
                                               0, transform.e / SUB, transform.f + r0 * transform.e))
    frac = fine.reshape(r1 - r0, SUB, c1 - c0, SUB).mean(axis=(1, 3))
    return frac, (slice(r0, r1), slice(c0, c1))


def ward_rows(features, layers, transform, to_utm):
    rows = []
    wc, bc, wh, wr, bh, br, footprint = layers
    for feature in features:
        key = feature["properties"]["ward_key"]
        geometry = project_geometry(shape(feature["geometry"]), to_utm)
        frac, window = cell_fractions(geometry, transform, wc.shape)
        area = geometry.area / 1e6
        row = {"ward_key": key, "corporation_id": feature["properties"].get("corporation_id"),
               "ward_id": feature["properties"].get("ward_id"), "ward_area_km2": round(area, 4)}
        if frac is None:
            row.update({"landsat_grid_km2": 0.0, "common_valid_km2": 0.0, "common_valid_fraction_of_ward": 0.0})
            rows.append(row)
            continue
        valid = footprint[window]

        def km2(mask):
            return float((frac * mask).sum() * CELL_KM2)

        covered = km2(np.ones_like(valid))
        valid_km2 = km2(valid)
        row.update({"landsat_grid_km2": round(covered, 4), "common_valid_km2": round(valid_km2, 4),
                    "common_valid_fraction_of_ward": round(valid_km2 / area, 4) if area else None})
        for code, name in WATER.items():
            row[f"{name}_km2"] = round(km2((wc[window] == code) & valid), 4)
        for code, name in BUILT.items():
            row[f"{name}_km2"] = round(km2((bc[window] == code) & valid), 4)
        for tag, array in (("1988_1992", wh), ("2023_2025", wr)):
            row[f"persistent_open_water_{tag}_km2"] = round(km2((array[window] == 2) & valid), 4)
        for tag, array in (("1988_1992", bh), ("2023_2025", br)):
            row[f"persistent_built_{tag}_km2"] = round(km2((array[window] == 2) & valid), 4)
            row[f"persistent_built_{tag}_share_of_valid"] = round(km2((array[window] == 2) & valid) / valid_km2, 4) \
                if valid_km2 else None
        former = (wc[window] == 3) | (wc[window] == 4)
        possible = (wh[window] == 1) & (wr[window] == 0)
        row["mapped_former_open_water_km2"] = round(km2(former & valid), 4)
        row["possible_former_water_km2"] = round(km2(possible & valid), 4)
        row["status"] = "provisional_not_accuracy_assessed" if valid_km2 else "no_landsat_coverage"
        rows.append(row)
    return rows


def site_overlay(observations, layers, transform, drains_utm, to_utm):
    wc, wh, wr, footprint = layers
    former = np.isin(wc, (3, 4))
    possible_former = (wh == 1) & (wr == 0)
    tree = shapely.STRtree(drains_utm) if drains_utm else None
    sites = {}
    for o in observations:
        sites.setdefault(o["site_id"], []).append(o)
    rows = []
    for site, obs in sorted(sites.items()):
        reviewed = any(o["benchmark_status"] == "pending_benchmark_freeze" for o in obs)
        located = [o for o in obs if o.get("longitude") is not None and o.get("latitude") is not None]
        if not located:
            row = {"site_id": site, "reviewed_positive": reviewed, "observations": len(obs), "max_uncertainty_m": None,
                   "inside_landsat_grid": False, "valid_change_support": False, "geocode": "withheld or unresolved"}
            rows.append(row)
            continue
        obs = located
        # One geometry per site: every observation's point and uncertainty circle.
        points = [shapely.Point(*to_utm.transform(o["longitude"], o["latitude"])) for o in obs]
        circles = shapely.union_all([p.buffer(max(o["positional_uncertainty_m"], 0.01), 32) for p, o in zip(points, obs)])
        frac, window = cell_fractions(circles, transform, wc.shape)
        point_cells = []
        for p in points:
            c = int((p.x - transform.c) // transform.a)
            r = int((transform.f - p.y) // -transform.e)
            point_cells.append((r, c) if 0 <= r < wc.shape[0] and 0 <= c < wc.shape[1] else None)
        inside = all(pc is not None for pc in point_cells) and frac is not None
        support = (frac > 0) if inside else None
        valid_support = inside and bool(footprint[window][support].all())
        row = {"site_id": site, "reviewed_positive": reviewed, "observations": len(obs),
               "max_uncertainty_m": max(o["positional_uncertainty_m"] for o in obs),
               "inside_landsat_grid": inside, "valid_change_support": valid_support,
               "former_water_exact": None, "former_water_possible": None,
               "possible_former_water_exact": None, "possible_former_water_possible": None}
        if inside:
            row["former_water_exact"] = any(bool(former[pc]) for pc in point_cells)
            row["former_water_possible"] = bool(former[window][support].any())
            row["possible_former_water_exact"] = any(bool(possible_former[pc]) for pc in point_cells)
            row["possible_former_water_possible"] = bool(possible_former[window][support].any())
        for buffer in BUFFERS_M:
            if tree is None:
                row[f"drain_{buffer}m_exact"] = row[f"drain_{buffer}m_possible"] = None
                continue
            near_points = any(len(tree.query(p, predicate="dwithin", distance=buffer)) for p in points)
            near_circle = len(tree.query(circles, predicate="dwithin", distance=buffer)) > 0
            row[f"drain_{buffer}m_exact"] = bool(near_points)
            row[f"drain_{buffer}m_possible"] = bool(near_circle)
        rows.append(row)
    return rows


def summarise(rows, layers, drains_raster_fractions):
    wc, footprint = layers
    out = {}
    for cohort, keep in (("reviewed_sites", lambda r: r["reviewed_positive"]), ("all_inventory_sites", lambda r: True)):
        cohort_rows = [r for r in rows if keep(r)]
        eligible = [r for r in cohort_rows if r["valid_change_support"]]
        entry = {"sites": len(cohort_rows), "denominator_valid_change_support": len(eligible),
                 "excluded_outside_or_unknown": len(cohort_rows) - len(eligible)}
        for field in ("former_water_exact", "former_water_possible", "possible_former_water_exact",
                      "possible_former_water_possible"):
            entry[field] = sum(bool(r[field]) for r in eligible)
        for buffer in BUFFERS_M:
            for kind in ("exact", "possible"):
                key = f"drain_{buffer}m_{kind}"
                values = [r[key] for r in eligible if r[key] is not None]
                entry[key] = sum(values) if values else None
                if values:
                    both = sum(bool(r["former_water_" + kind]) and bool(r[key]) for r in eligible)
                    one = sum(bool(r["former_water_" + kind]) != bool(r[key]) for r in eligible)
                    entry[f"former_water_and_drain_{buffer}m_{kind}"] = {"both": both, "one": one,
                                                                         "neither": len(eligible) - both - one}
        out[cohort] = entry
    valid = footprint.sum()
    out["area_context"] = {
        "common_valid_km2": round(float(valid) * CELL_KM2, 3),
        "mapped_former_open_water_share_of_valid": round(float((np.isin(wc, (3, 4)) & footprint).sum() / valid), 5),
        "note": "Share of the common valid footprint that is mapped former open water: the overlap a "
                "randomly placed point would have. Matched-location comparison (s9.6) is not done yet.",
    } | drains_raster_fractions
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drains", type=Path, default=ROOT / "runs/phase2/v0.3/drains_osm_snapshot.geojson")
    args = parser.parse_args()
    args.drains = args.drains if args.drains.is_absolute() else (ROOT / args.drains).resolve()
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    wc, transform = read("water_change.tif")
    bc, _ = read("built_change.tif")
    wh, _ = read("water_1988_1992.tif")
    wr, _ = read("water_2023_2025.tif")
    bh, _ = read("built_1988_1992.tif")
    br, _ = read("built_2023_2025.tif")
    footprint = read("common_valid_footprint.tif")[0] == 1
    features = json.loads(WARDS.read_text(encoding="utf-8"))["features"]
    rows = ward_rows(features, (wc, bc, wh, wr, bh, br, footprint), transform, to_utm)

    drains_utm, drains_note = [], "unavailable: no citywide dated drain layer found"
    if args.drains.exists():
        collection = json.loads(args.drains.read_text(encoding="utf-8"))
        crs = (collection.get("crs") or {}).get("properties", {}).get("name", "EPSG:4326")
        project = None if "32643" in crs else to_utm
        drains_utm = [project_geometry(shape(f["geometry"]), project) if project else shape(f["geometry"])
                      for f in collection["features"]]
        drains_note = f"{len(drains_utm)} OSM drain/stream lines from {args.drains.relative_to(ROOT).as_posix()} " \
                      "(snapshot 2021-01-01; completeness unverified; sensitivity layer per implementation.md s2)"
    observations = json.loads(INVENTORY.read_text(encoding="utf-8"))["observations"]
    if any(o["event_date_ist"] >= "2025-01-01" for o in observations):
        raise SystemExit("Holdout-period evidence found in the development inventory")
    sites = site_overlay(observations, (wc, wh, wr, footprint), transform, drains_utm, to_utm)

    drain_context = {}
    if drains_utm:
        lines = shapely.union_all(drains_utm)
        for buffer in BUFFERS_M:
            zone = lines.buffer(buffer)
            frac, window = cell_fractions(zone, transform, wc.shape)
            valid_km2 = float(footprint.sum()) * CELL_KM2
            drain_context[f"drain_{buffer}m_share_of_valid"] = round(
                float((frac * footprint[window]).sum() * CELL_KM2) / valid_km2, 5) if frac is not None else None
    summary = summarise(sites, (wc, footprint), drain_context)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(k for r in rows for k in r))
    table = pa.Table.from_pylist([{k: r.get(k) for k in fields} for r in rows])
    table = table.replace_schema_metadata({"version": VERSION, "data_status": "real",
                                           "release_status": "provisional", "accuracy": "not assessed"})
    pq.write_table(table, OUTPUT / "ward_change.parquet")
    for name, data in (("ward_change.csv", rows), ("site_overlay.csv", sites)):
        keys = list(dict.fromkeys(k for r in data for k in r))
        with open(OUTPUT / name, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=keys, lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    (OUTPUT / "overlay_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")

    covered = [r for r in rows if r.get("common_valid_km2")]
    checks = {
        "wards": len(rows), "wards_with_landsat_coverage": len(covered),
        "max_relative_difference_ward_area_vs_grid_overlap": round(max(
            abs(r["landsat_grid_km2"] - r["ward_area_km2"]) / r["ward_area_km2"] for r in covered
            if r["common_valid_fraction_of_ward"] and r["common_valid_fraction_of_ward"] > 0.999) if covered else 0, 5),
        "water_classes_sum_to_valid_area": max(abs(sum(r[f"{n}_km2"] for n in WATER.values()) - r["common_valid_km2"])
                                               for r in covered) < 1e-3,
        "built_classes_sum_to_valid_area": max(abs(sum(r[f"{n}_km2"] for n in BUILT.values()) - r["common_valid_km2"])
                                               for r in covered) < 1e-3,
    }
    manifest = {
        "version": VERSION, "data_status": "real", "release_status": "provisional",
        "accuracy_status": "not assessed: Landsat reference sample unlabelled",
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "meaning": "Mapped dry-season open water and built-up change; 'former open water' is mapped loss of "
                   "persistent open water and may include weed-covered lakes. Not lake loss or encroachment.",
        "area_method": f"exact fractional overlap, {SUB}x{SUB} subcells per 30 m Landsat cell, EPSG:32643",
        "drains": drains_note,
        "inputs": {p: sha256(ROOT / p) for p in (
            "runs/historical_change/v0.1/water_change.tif", "runs/historical_change/v0.1/built_change.tif",
            "runs/historical_change/v0.1/common_valid_footprint.tif", "runs/ward_analysis/v0.1/ward_inputs.geojson",
            "data/interim/flood_inventory.json")} | ({args.drains.relative_to(ROOT).as_posix(): sha256(args.drains)}
                                                     if args.drains.exists() else {}),
        "code": {"scripts/ward_change_summary.py": sha256(ROOT / "scripts/ward_change_summary.py")},
        "checks": checks,
        "outputs": {n: sha256(OUTPUT / n) for n in ("ward_change.parquet", "ward_change.csv", "site_overlay.csv",
                                                    "overlay_summary.json")},
    }
    (OUTPUT / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(json.dumps({"checks": checks, "summary": summary}, indent=1))


if __name__ == "__main__":
    main()
