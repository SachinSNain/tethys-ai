"""Audit development flood points and inference-window support before cohort freeze."""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import date
from hashlib import file_digest, sha256
from itertools import combinations
import json
from math import floor, isfinite
from pathlib import Path

import numpy as np
from pyproj import CRS, Transformer
import rasterio
from rasterio.windows import from_bounds

from scripts.benchmark_splits import SiteSupport, fold_groups, split_violations, windows_overlap
from scripts import site_geometry
from scripts.window_lattice import WindowLattice


FIRST_DATE = date(2022, 1, 1)
LAST_DATE = date(2024, 12, 31)
POINT_LIMIT_M = 50
EMBARGO_M = 200
BLOCK_SIZE_M = 2000
WINDOW_SIZES = (32, 64)
REVIEWED_STATUS = "pending_benchmark_freeze"
BENCHMARK_CONFIDENCE = {"official", "corroborated"}
MIN_VALID_CONTEXT_PERCENT = 98


def validate_observations(observations):
    seen = set()
    for row in observations:
        evidence_id = row["evidence_id"]
        if not evidence_id or evidence_id in seen or not row["site_id"] or not row["event_id"]:
            raise ValueError(f"Missing site, event or unique evidence ID for {evidence_id!r}")
        seen.add(evidence_id)
        event_date = date.fromisoformat(row["event_date_ist"])
        if not FIRST_DATE <= event_date <= LAST_DATE:
            raise ValueError(f"{evidence_id} falls outside the 2022–2024 development period")


def spatial_grid(grid):
    crs = CRS.from_user_input(grid["crs"])
    scale_x, skew_x, west, skew_y, scale_y, north = grid["crs_transform"]
    cell = grid["cell_size_m"]
    if (not crs.is_projected or any(a.unit_conversion_factor != 1 for a in crs.axis_info)
            or (scale_x, skew_x, skew_y, scale_y) != (cell, 0, 0, -cell)
            or not all(map(isfinite, (cell, west, north))) or cell <= 0):
        raise ValueError("Expected a north-up square-cell grid in projected metres")
    return Transformer.from_crs("EPSG:4326", crs, always_xy=True), west, north, cell


def check_point(row):
    lon, lat, radius = (row.get(key) for key in ("longitude", "latitude", "positional_uncertainty_m"))
    if lon is None and lat is None and radius is None:
        return False
    finite = all(isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v)
                 for v in (lon, lat, radius))
    if not finite or not (-180 <= lon <= 180 and -90 <= lat <= 90 and radius >= 0):
        raise ValueError(f"Invalid or incomplete point for {row['evidence_id']}")
    return radius <= POINT_LIMIT_M


def is_polygon(row):
    """Polygon sites opt in with geometry_type "polygon" and a polygon_lonlat outline."""
    return row.get("geometry_type") == "polygon"


def check_polygon_row(row, transformer):
    """Return (projected polygon, rejection reason or None) for a polygon observation."""
    edge = row.get("positional_uncertainty_m")
    if not row.get("polygon_lonlat") or not isinstance(edge, (int, float)) or isinstance(edge, bool):
        raise ValueError(f"Polygon site needs polygon_lonlat and an edge uncertainty: {row['evidence_id']}")
    polygon = site_geometry.project_polygon(row["polygon_lonlat"], transformer)
    return polygon, site_geometry.check_polygon(polygon, edge)


def make_polygon_support(row, polygon):
    anchor = polygon.representative_point()
    block = f"{floor(anchor.x / BLOCK_SIZE_M)}:{floor(anchor.y / BLOCK_SIZE_M)}"
    return SiteSupport(
        row["site_id"], block, anchor.x, anchor.y, row["positional_uncertainty_m"],
        (row["evidence_id"],), tuple(row.get("source_polygon_ids", ())),
        polygon=site_geometry.ring_coordinates(polygon),
    )


def make_support(row, transformer):
    x, y = transformer.transform(row["longitude"], row["latitude"], errcheck=True)
    block = f"{floor(x / BLOCK_SIZE_M)}:{floor(y / BLOCK_SIZE_M)}"
    return SiteSupport(
        row["site_id"], block, x, y, row["positional_uncertainty_m"],
        (row["evidence_id"],), tuple(row.get("source_polygon_ids", ())),
    )


def centered_window(pixel, size, grid):
    """Reproduce the previous audit geometry for the pilot comparison report."""
    _, west, north, cell = grid
    row, column = pixel
    # The point cell is at index size // 2 in the cross-window array.
    left = west + (column - size // 2) * cell
    top = north - (row - size // 2) * cell
    return left, top - size * cell, left + size * cell, top


def spatial_conflicts(points):
    conflicts = defaultdict(dict)
    for a, b in combinations(sorted(points, key=lambda point: point[0].site_id), 2):
        support_a, pixel_a, cells_a, windows_a, reviewed_a = a
        support_b, pixel_b, cells_b, windows_b, reviewed_b = b
        if support_a.site_id == support_b.site_id:
            continue
        pair = (support_a.site_id, support_b.site_id)
        checks = set(split_violations([support_a], [support_b], embargo_m=EMBARGO_M))
        if pixel_a is not None and pixel_a == pixel_b:
            checks.add("shared_point_cell")
        if cells_a & cells_b:
            checks.add("shared_uncertainty_cell")
        for size in WINDOW_SIZES:
            if any(windows_overlap(left, right) for left in windows_a[size] for right in windows_b[size]):
                checks.add(f"anchored_{size}_cell_window_overlap")
        for check in sorted(checks):
            conflicts[pair][check] = conflicts[pair].get(check, False) or (reviewed_a and reviewed_b)
    return [
        {"site_ids": pair, "checks": sorted(checks),
         "checks_using_two_reviewed_observations": sorted(k for k, v in checks.items() if v)}
        for pair, checks in sorted(conflicts.items())
    ]


def mask_coverage(masks, bounds, cell):
    """Count unique valid cells in an aligned rectangle, including across tile seams."""
    west, south, east, north = bounds
    valid = np.zeros((round((north - south) / cell), round((east - west) / cell)), dtype=bool)
    for mask in masks:
        left, bottom = max(west, mask.bounds.left), max(south, mask.bounds.bottom)
        right, top = min(east, mask.bounds.right), min(north, mask.bounds.top)
        if left >= right or bottom >= top:
            continue
        window = from_bounds(left, bottom, right, top, mask.transform).round_offsets().round_lengths()
        target_row, target_col = round((north - top) / cell), round((left - west) / cell)
        values = mask.read(1, window=window, masked=True)
        valid[target_row:target_row + values.shape[0], target_col:target_col + values.shape[1]] |= (
            (values == 1).filled(False)
        )
    return {"valid_pixels": int(valid.sum()), "total_pixels": int(valid.size)}


def window_entries(windows, masks, coverage_cache, cell):
    entries_by_size = {}
    for size, footprints in windows.items():
        entries = []
        for bounds in footprints:
            entry = {"bounds_m": bounds}
            if masks:
                if bounds not in coverage_cache:
                    coverage_cache[bounds] = mask_coverage(masks, bounds, cell)
                entry["predictor_validity"] = coverage_cache[bounds]
            entries.append(entry)
        entries_by_size[str(size)] = entries
    return entries_by_size


def cell_valid(masks, lattice, pixel, cell):
    row, column = pixel
    left, top = lattice.west + column * cell, lattice.north - row * cell
    return bool(mask_coverage(masks, (left, top - cell, left + cell, top), cell)["valid_pixels"])


def validate_masks(masks, grid_description, cell):
    crs = CRS.from_user_input(grid_description["crs"])
    for mask in masks:
        scale_x, skew_x, west, skew_y, scale_y, north = tuple(mask.transform)[:6]
        if (mask.crs is None or CRS.from_user_input(mask.crs) != crs or mask.count != 1
                or (scale_x, skew_x, skew_y, scale_y) != (cell, 0, 0, -cell)
                or west % cell or north % cell):
            raise ValueError(f"Mask must have one band on the audit grid: {mask.name}")


def passes_valid_context(windows):
    return bool(windows) and all(
        100 * window["predictor_validity"]["valid_pixels"]
        >= MIN_VALID_CONTEXT_PERCENT * window["predictor_validity"]["total_pixels"]
        for window in windows
    )


def audit(inventory, grid_description, masks=(), *, report_fold_groups=False, valid_context=False):
    observations = inventory["observations"]
    validate_observations(observations)
    transformer, west, north, cell = spatial_grid(grid_description)
    if grid_description.get("lattice_origin_m", [0, 0]) != [0, 0]:
        raise ValueError("Expected a zero-anchored inference lattice")
    lattice = WindowLattice(west, north, cell)
    validate_masks(masks, grid_description, cell)
    if valid_context and not masks:
        raise ValueError("The valid-context rule requires a predictor mask")
    coverage_cache = {}
    site_statuses = defaultdict(set)
    event_sites = defaultdict(set)
    reviewed_events = defaultdict(set)
    reviewed_blocks = defaultdict(set)
    rows, points = [], []
    polygon_rows = 0
    for row in observations:
        status, confidence = row["benchmark_status"], row["confidence"]
        site_id, event_id = row["site_id"], row["event_id"]
        reviewed = status == REVIEWED_STATUS
        if is_polygon(row):
            polygon_rows += 1
            polygon, reason = check_polygon_row(row, transformer)
            if reviewed and (reason or confidence not in BENCHMARK_CONFIDENCE):
                raise ValueError(f"Reviewed observation fails polygon or evidence gate: {row['evidence_id']}")
            site_statuses[status].add(site_id)
            event_sites[event_id].add(site_id)
            result = {key: row[key] for key in ("evidence_id", "site_id", "event_id", "confidence")}
            result.update(inventory_status=status, reviewed_positive_candidate=reviewed,
                          support_type="polygon", polygon_area_m2=round(polygon.area, 1),
                          polygon_rejection_reason=reason)
            if reason is None:
                support = make_polygon_support(row, polygon)
                edge = support.uncertainty_m
                cells = set(site_geometry.support_cells(lattice, polygon, edge))
                evaluation = site_geometry.evaluation_cells(lattice, polygon)
                interior = site_geometry.interior_cells(lattice, polygon, edge)
                windows = {size: lattice.bounds_for_cells(cells, size) for size in WINDOW_SIZES}
                points.append((support, None, cells, windows, reviewed))
                result.update(diagnostic_block_id=support.block_id,
                              diagnostic_row_col=lattice.pixel(support.x, support.y),
                              touched_block_ids=list(site_geometry.touched_blocks(polygon, edge, BLOCK_SIZE_M)),
                              uncertainty_cell_count=len(cells),
                              evaluation_cell_count=len(evaluation),
                              interior_training_cells=[list(cell) for cell in interior],
                              interior_cell_weight=1 / len(interior) if interior else None)
                result["inference_windows"] = window_entries(windows, masks, coverage_cache, cell)
                if masks:
                    result["evaluation_cells_valid"] = sum(
                        cell_valid(masks, lattice, c, cell) for c in evaluation)
                    result["interior_cells_valid"] = sum(
                        cell_valid(masks, lattice, c, cell) for c in interior)
                if reviewed:
                    reviewed_events[event_id].add(site_id)
                    reviewed_blocks[support.block_id].add(site_id)
            rows.append(result)
            continue
        point_in_range = check_point(row)
        if reviewed and (not point_in_range or confidence not in BENCHMARK_CONFIDENCE):
            raise ValueError(f"Reviewed observation fails point or evidence gate: {row['evidence_id']}")
        site_statuses[status].add(site_id)
        event_sites[event_id].add(site_id)
        result = {key: row[key] for key in ("evidence_id", "site_id", "event_id", "confidence")}
        result.update(inventory_status=status, reviewed_positive_candidate=reviewed)
        if point_in_range:
            support = make_support(row, transformer)
            pixel = lattice.pixel(support.x, support.y)
            cells = set(lattice.uncertainty_cells(support.x, support.y, support.uncertainty_m))
            windows = {size: lattice.bounds_for_cells(cells, size) for size in WINDOW_SIZES}
            points.append((support, pixel, cells, windows, reviewed))
            result.update(diagnostic_block_id=support.block_id, diagnostic_row_col=pixel)
            result["uncertainty_cell_count"] = len(cells)
            result["inference_windows"] = window_entries(windows, masks, coverage_cache, cell)
            if masks:
                result["point_cell_valid"] = cell_valid(masks, lattice, pixel, cell)
            if reviewed:
                reviewed_events[event_id].add(site_id)
                reviewed_blocks[support.block_id].add(site_id)
        rows.append(result)

    report = {
        "data_status": "real",
        "release_status": "provisional",
        "benchmark_status": "incomplete",
        "scope": "Development flood-only point inventory. Windows use the inference lattice and include the full halo. Mask coverage, when supplied, counts valid predictor cells without padding.",
        "cohort_status": "Positive candidates only. Comparison sites and real fold assignments are pending.",
        "parameters": {
            "development_dates_inclusive": [FIRST_DATE.isoformat(), LAST_DATE.isoformat()],
            "point_limit_m": POINT_LIMIT_M,
            "embargo_m": EMBARGO_M,
            "diagnostic_block_m": BLOCK_SIZE_M,
            "block_origin_projected_m": [0, 0],
            "window_sizes_cells": WINDOW_SIZES,
            "lattice_origin_projected_m": [0, 0],
            "core_and_halo_cells": {str(size): {"core": size // 2, "halo_per_side": size // 4}
                                    for size in WINDOW_SIZES},
            "uncertainty_cell_rule": "positive-area intersection with the support circle, or point cell at zero radius",
            "predictor_masks_supplied": len(masks),
            "grid_crs": grid_description["crs"],
            "grid_transform": grid_description["crs_transform"],
            **({"polygon_rules": {
                "design_note": "docs/polygon_site_design.md",
                "max_area_m2": site_geometry.POLYGON_MAX_AREA_M2,
                "edge_uncertainty_limit_m": site_geometry.POLYGON_EDGE_LIMIT_M,
                "support_cell_rule": "positive-area intersection with the outline grown by the edge uncertainty",
                "evaluation_cell_rule": "cell centre inside the outline; site score is the median valid score",
                "interior_cell_rule": "cell centre inside the outline shrunk by the edge uncertainty, even global rows and columns, at most 16, equal weights summing to one",
            }} if polygon_rows else {}),
        },
        "counts": {
            "observations": len(rows),
            "provisional_site_ids": len({r["site_id"] for r in rows}),
            "reviewed_positive_observations": sum(r["reviewed_positive_candidate"] for r in rows),
            "reviewed_positive_sites": len(site_statuses[REVIEWED_STATUS]),
            "covered_dry_comparisons_in_inventory": 0,
            "background_samples_in_inventory": 0,
            "observations_by_inventory_status": dict(sorted(Counter(r["inventory_status"] for r in rows).items())),
            "sites_by_inventory_status": {status: len(sites) for status, sites in sorted(site_statuses.items()) if sites},
        },
        "events": [
            {"event_id": event, "provisional_sites": len(sites),
             "reviewed_positive_site_ids": sorted(reviewed_events[event])}
            for event, sites in sorted(event_sites.items())
        ],
        "reviewed_site_ids_by_diagnostic_block": {
            block: sorted(sites) for block, sites in sorted(reviewed_blocks.items())
        },
        "point_conflicts": spatial_conflicts(points),
        "observations": sorted(rows, key=lambda row: row["evidence_id"]),
    }
    if masks:
        reviewed = [row for row in rows if row["reviewed_positive_candidate"]]
        report["reviewed_coverage"] = {
            "site_ids_with_a_valid_point_cell": sorted({
                row["site_id"] for row in reviewed if row.get("point_cell_valid")
            }),
            **({"polygon_site_ids_with_valid_evaluation_and_interior_cells": sorted({
                row["site_id"] for row in reviewed if row.get("support_type") == "polygon"
                and row.get("evaluation_cells_valid") and row.get("interior_cells_valid")
            })} if polygon_rows else {}),
            "site_ids_with_full_context_for_all_reviewed_observations": {
                str(size): sorted(set(site_statuses[REVIEWED_STATUS]) - {
                    row["site_id"] for row in reviewed
                    if any(window["predictor_validity"]["valid_pixels"] != size ** 2
                           for window in row["inference_windows"][str(size)])
                }) for size in WINDOW_SIZES
            },
        }
    if report_fold_groups:
        links = [sites for sites in reviewed_blocks.values()]
        links.extend(conflict["site_ids"] for conflict in report["point_conflicts"]
                     if conflict["checks_using_two_reviewed_observations"])
        report["reviewed_fold_groups"] = fold_groups(site_statuses[REVIEWED_STATUS], links)
    if valid_context:
        report["parameters"]["valid_context_rule"] = {
            "min_valid_window_percent": MIN_VALID_CONTEXT_PERCENT,
            "point_requires_valid_centre": True,
            "polygon_requires_valid_evaluation_cells": True,
        }
        for row in reviewed:
            valid_target = row.get("evaluation_cells_valid", 0) > 0 if row.get("support_type") == "polygon" else row["point_cell_valid"]
            row["passes_valid_context"] = {
                str(size): valid_target and passes_valid_context(row["inference_windows"][str(size)])
                for size in WINDOW_SIZES
            }
        report["reviewed_coverage"]["site_ids_passing_valid_context_for_all_reviewed_observations"] = {
            str(size): sorted(set(site_statuses[REVIEWED_STATUS]) - {
                row["site_id"] for row in reviewed if not row["passes_valid_context"][str(size)]
            }) for size in WINDOW_SIZES
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=Path("data/interim/flood_inventory.json"))
    parser.add_argument("--grid", type=Path, default=Path("runs/pilot/pilot.json"))
    parser.add_argument("--mask", type=Path, action="append", default=[],
                        help="Aligned 0/1 predictor validity GeoTIFF. Repeat for multiple tiles.")
    parser.add_argument("--output", type=Path, default=Path("runs/benchmark_audit/eligibility.json"))
    parser.add_argument("--report-fold-groups", action="store_true",
                        help="Report indivisible groups of reviewed sites for fold assignment.")
    parser.add_argument("--valid-context", action="store_true",
                        help="Report eligibility allowing up to 2%% masked context per owning window.")
    args = parser.parse_args()
    inventory_raw, grid_raw = args.inventory.read_bytes(), args.grid.read_bytes()
    grid = json.loads(grid_raw)
    try:
        mask_hashes = {}
        for path in args.mask:
            with path.open("rb") as handle:
                mask_hashes[str(path)] = file_digest(handle, "sha256").hexdigest()
        with ExitStack() as files:
            masks = [files.enter_context(rasterio.open(path)) for path in args.mask]
            report = audit(json.loads(inventory_raw), grid.get("grid", grid), masks,
                           report_fold_groups=args.report_fold_groups, valid_context=args.valid_context)
    except (ValueError, OSError, rasterio.errors.RasterioError) as error:
        parser.error(str(error))
    report["input_sha256"] = {
        "inventory": sha256(inventory_raw).hexdigest(),
        "grid": sha256(grid_raw).hexdigest(),
        "masks": mask_hashes,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
