"""Prepare a reproducible positive-versus-background sampling manifest."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date
from functools import cache
from hashlib import sha256
from itertools import combinations
import json
from math import floor, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.audit_benchmark import BLOCK_SIZE_M, EMBARGO_M, FIRST_DATE, LAST_DATE, POINT_LIMIT_M, WINDOW_SIZES
from scripts.benchmark_splits import SiteSupport, separation, split_violations, windows_overlap
from scripts import site_geometry
from scripts.window_lattice import WindowLattice


STRATUM_FIELDS = ("catchment_id", "built_up_class", "road_class")
POLICY_VERSION = "matched-background-v1"
GRID_CELL_M = 30


@dataclass(frozen=True)
class SamplingSite:
    site_id: str
    label_type: str
    stratum: tuple[str, ...]
    supports: tuple[SiteSupport, ...]

    @property
    def block(self):
        return self.supports[0].block_id

    @property
    def touched_blocks(self):
        """Blocks reached by any support; a point site touches only its own block."""
        blocks = {self.block}
        for support in self.supports:
            if support.polygon:
                blocks.update(site_geometry.touched_blocks(
                    site_geometry.polygon_from_ring(support.polygon), support.uncertainty_m, BLOCK_SIZE_M))
        return blocks


def read_sites(rows):
    sites = {}
    background_cells = set()
    evidence_ids = set()
    for row in rows:
        site_id, label = row["site_id"], row["label_type"]
        if not isinstance(site_id, str) or not site_id or site_id in sites:
            raise ValueError(f"Missing or duplicate site ID: {site_id!r}")
        stratum = tuple(row[field] for field in STRATUM_FIELDS)
        if not all(isinstance(value, str) and value.strip() for value in stratum):
            raise ValueError(f"{site_id} needs a complete matching stratum")
        if label == "positive":
            supports = []
            for observation in row["observations"]:
                event_date = date.fromisoformat(observation["event_date_ist"])
                if not FIRST_DATE <= event_date <= LAST_DATE:
                    raise ValueError(f"{site_id} is outside the development period")
                evidence = observation["evidence_id"]
                if not evidence or evidence in evidence_ids:
                    raise ValueError(f"Missing or duplicate evidence ID: {evidence!r}")
                evidence_ids.add(evidence)
                support = point_support(site_id, observation, evidence)
                if support.polygon:
                    reason = site_geometry.check_polygon(
                        site_geometry.polygon_from_ring(support.polygon), support.uncertainty_m)
                    if reason:
                        raise ValueError(f"{evidence} fails the polygon gate: {reason}")
                elif support.uncertainty_m > POINT_LIMIT_M:
                    raise ValueError(f"{evidence} exceeds the {POINT_LIMIT_M} m point cutoff")
                supports.append(support)
            if not supports or len({s.block_id for s in supports}) != 1:
                raise ValueError(f"{site_id} needs evidence assigned to a single block")
        elif label == "background":
            if "observations" in row:
                raise ValueError(f"{site_id} is a background candidate and cannot carry event outcomes")
            support = point_support(site_id, row)
            cell = floor(support.x / GRID_CELL_M), floor(support.y / GRID_CELL_M)
            if cell in background_cells:
                raise ValueError(f"More than one background candidate in grid cell {cell}")
            background_cells.add(cell)
            supports = [support]
        else:
            raise ValueError(f"Unsupported label type for {site_id}: {label!r}")
        sites[site_id] = SamplingSite(site_id, label, stratum, tuple(supports))
    if not sites:
        raise ValueError("At least one site is required")
    return sorted(sites.values(), key=lambda site: site.site_id)


def point_support(site_id, row, evidence=None):
    """Point support from x, y, or polygon support from a projected exterior ring.

    A polygon's block and x, y come from its representative point unless x, y are given.
    """
    ring = ()
    if row.get("polygon") is not None:
        polygon = site_geometry.polygon_from_ring(row["polygon"])
        if not polygon.is_valid or polygon.is_empty:
            raise ValueError(f"{site_id} has an invalid polygon")
        ring = site_geometry.ring_coordinates(polygon)
        anchor = polygon.representative_point()
        x, y = row.get("x", anchor.x), row.get("y", anchor.y)
    else:
        x, y = row["x"], row["y"]
    block = f"{floor(x / BLOCK_SIZE_M)}:{floor(y / BLOCK_SIZE_M)}"
    return SiteSupport(site_id, block, x, y, row.get("uncertainty_m", 0),
                       (evidence,) if evidence else (), tuple(row.get("source_polygon_ids", ())),
                       polygon=ring)


def check_polygon_folds(sites, folds, label):
    """A polygon reaching another assigned fold's block must be merged or reserved first."""
    fold_of = {block: name for name, blocks in folds.items() for block in blocks}
    for site in sites:
        reached = {fold_of[block] for block in site.touched_blocks if block in fold_of}
        if len(reached) > 1:
            raise ValueError(f"{label}: {site.site_id} crosses folds {sorted(reached)}; "
                             "merge its blocks into one fold or reserve the site")


def check_positive_folds(sites, folds, full_windows, label):
    fold_of = {block: name for name, blocks in folds.items() for block in blocks}
    positives = defaultdict(list)
    for site in sites:
        if site.label_type == "positive":
            positives[fold_of[site.block]].extend(
                replace(support, windows=tuple(bounds for size in WINDOW_SIZES
                                               for bounds in full_windows(support, size)))
                for support in site.supports
            )
    for left, right in combinations(sorted(positives), 2):
        violations = split_violations(positives[left], positives[right], embargo_m=EMBARGO_M)
        if violations:
            raise ValueError(f"{label}: positive supports in {left}/{right} must share a fold: {violations}")


def fold_blocks(mapping, expected_blocks, label):
    if len(mapping) < 2:
        raise ValueError(f"{label} needs at least two folds")
    seen = set()
    folds = {}
    for name, blocks in sorted(mapping.items()):
        block_set = set(blocks)
        if not name or not block_set or len(block_set) != len(blocks) or seen & block_set:
            raise ValueError(f"{label} has an empty or repeated fold or block")
        seen.update(block_set)
        folds[name] = block_set
    if not expected_blocks <= seen:
        raise ValueError(f"{label} leaves candidate blocks unassigned: {sorted(expected_blocks - seen)}")
    return folds


def partition_rows(sites, reference_sites, partition, outer, inner, settings, evaluation_conflict=None):
    positives = Counter(site.stratum for site in sites if site.label_type == "positive")
    exclusion_support = [s for site in reference_sites if site.label_type == "positive"
                         for s in site.supports]
    seed = settings["sampling_seed"]
    candidates = defaultdict(list)
    records = {}
    policy = "training_only"
    if partition == "evaluation":
        policy = "outer_evaluation_development" if inner is None else "inner_evaluation_parent"

    def rank(site_id):
        key = json.dumps((seed, outer, inner, partition, site_id), ensure_ascii=True)
        return sha256(key.encode("utf-8")).digest(), site_id

    for site in sites:
        is_positive = site.label_type == "positive"
        row = {
            "site_id": site.site_id, "block_id": site.block, "label_type": site.label_type,
            "partition": partition, "outer_fold": outer, "inner_fold": inner,
            "split_version": settings["split_version"], "sampling_seed": seed,
            "exclusion_policy": policy,
            "eligible": is_positive, "weight": 1.0 if is_positive else 0.0,
            "exclusion_reason": None,
            "geometry_key": site.site_id,
            "evidence_ids": sorted(e for support in site.supports for e in support.evidence_ids),
            **dict(zip(STRATUM_FIELDS, site.stratum)),
        }
        records[site.site_id] = row
        if is_positive:
            continue
        point = site.supports[0]
        if any(separation(point, ref) < settings["positive_exclusion_m"] for ref in exclusion_support):
            row["exclusion_reason"] = "near_eligible_flood_support"
        elif not positives[site.stratum]:
            row["exclusion_reason"] = "no_matching_positive_in_partition"
        elif evaluation_conflict is not None and evaluation_conflict(point):
            row["exclusion_reason"] = "cross_partition_support_conflict"
        else:
            candidates[site.stratum].append(site.site_id)
    for stratum, ids in candidates.items():
        quota = positives[stratum] * settings["backgrounds_per_positive"]
        for position, site_id in enumerate(sorted(ids, key=rank)):
            selected = position < quota
            records[site_id].update(
                eligible=selected, weight=float(selected),
                exclusion_reason=None if selected else "matched_stratum_quota",
            )
    shortfalls = []
    for stratum, positive_count in sorted(positives.items()):
        target = positive_count * settings["backgrounds_per_positive"]
        available = len(candidates[stratum])
        if available < target:
            shortfalls.append({"stratum": dict(zip(STRATUM_FIELDS, stratum)),
                               "requested": target, "available": available})
    return list(records.values()), shortfalls


def sampling_plan(data, seed=42, ratio=1, exclusion=100, *, separate_evaluation_backgrounds=False,
                  enforce_positive_fold_groups=False):
    if isinstance(ratio, bool) or not isinstance(ratio, int) or ratio < 1 or not isfinite(exclusion) or exclusion <= 0:
        raise ValueError("Sampling ratio and exclusion distance must be positive")
    if data["data_status"] not in {"fixture", "real"} or data["crs"] != "EPSG:32643":
        raise ValueError("Expected fixture or real data in EPSG:32643")
    if not data["split_version"] or not data["candidate_domain_id"]:
        raise ValueError("A split version and candidate domain ID are required")
    sites = read_sites(data["sites"])
    occupied = {site.block for site in sites}
    outer = fold_blocks(data["outer_folds"], occupied, "Outer design")
    check_polygon_folds(sites, outer, "Outer design")
    has_polygons = any(support.polygon for site in sites for support in site.supports)
    inner_designs = data.get("inner_folds", {})
    if inner_designs.keys() - outer.keys():
        raise ValueError("Inner design references an unknown outer fold")
    settings = {
        "policy_version": POLICY_VERSION, "split_version": data["split_version"],
        "sampling_seed": seed, "backgrounds_per_positive": ratio,
        "positive_exclusion_m": exclusion, "matching_fields": STRATUM_FIELDS,
        "candidate_domain_id": data["candidate_domain_id"],
        "cross_partition_embargo_m": EMBARGO_M, "window_sizes_cells": WINDOW_SIZES,
    }
    if separate_evaluation_backgrounds:
        settings["policy_version"] = "matched-background-v2"
        settings["evaluation_background_rule"] = "exclude_conflicts_with_selected_training_supports"
    if enforce_positive_fold_groups:
        settings["positive_fold_rule"] = "keep spatially linked positive supports together"
    if has_polygons:
        settings["polygon_rules"] = {
            "design_note": "docs/polygon_site_design.md",
            "max_area_m2": site_geometry.POLYGON_MAX_AREA_M2,
            "edge_uncertainty_limit_m": site_geometry.POLYGON_EDGE_LIMIT_M,
            "interior_spacing_cells": site_geometry.INTERIOR_SPACING_CELLS,
            "interior_cell_cap": site_geometry.INTERIOR_CELL_CAP,
            "distance": "edge to edge, minus both uncertainties",
        }
    rows, checks = [], []
    lattice = WindowLattice(0, 0, GRID_CELL_M)

    @cache
    def windows(support, size):
        if support.polygon:
            cells = site_geometry.support_cells(
                lattice, site_geometry.polygon_from_ring(support.polygon), support.uncertainty_m)
        else:
            cells = lattice.uncertainty_cells(support.x, support.y, support.uncertainty_m)
        return lattice.bounds_for_cells(cells, size)

    if enforce_positive_fold_groups:
        check_positive_folds(sites, outer, windows, "Outer design")

    def conflicts_with_training(candidate, training):
        return any(separation(candidate, support) < EMBARGO_M
                   or any(windows_overlap(left, right) for size in WINDOW_SIZES
                          for left in windows(candidate, size) for right in windows(support, size))
                   for support in training)

    def sample_pair(train, evaluation, reference, outer_name, inner_name):
        selected = {}
        shortfalls = {}
        counts = {}
        for partition, group, scope in (("train", train, train),
                                        ("evaluation", evaluation, reference)):
            evaluation_conflict = None
            if separate_evaluation_backgrounds and partition == "evaluation":
                def evaluation_conflict(candidate):
                    return conflicts_with_training(candidate, selected["train"])

            output, shortfalls[partition] = partition_rows(
                group, scope, partition, outer_name, inner_name, settings, evaluation_conflict,
            )
            rows.extend(output)
            accepted = {r["site_id"] for r in output if r["eligible"]}
            selected[partition] = [s for site in group if site.site_id in accepted for s in site.supports]
            counts[partition] = dict(sorted(Counter(r["label_type"] for r in output if r["eligible"]).items()))
        violations = (split_violations(selected["train"], selected["evaluation"], embargo_m=EMBARGO_M)
                      if selected["train"] and selected["evaluation"] else {})
        footprint_conflicts = {
            str(size): sorted({
                (a.site_id, b.site_id) for a in selected["train"] for b in selected["evaluation"]
                if any(windows_overlap(left, right)
                       for left in windows(a, size) for right in windows(b, size))
            }) for size in WINDOW_SIZES
        }
        checks.append({
            "outer_fold": outer_name, "inner_fold": inner_name, "counts": counts,
            "shortfalls": shortfalls, "point_split_violations": violations,
            "window_overlap_pairs": footprint_conflicts,
            "both_classes_in_each_partition": all(set(group) == {"positive", "background"}
                                                  for group in counts.values()),
        })

    for outer_name, blocks in outer.items():
        train = [site for site in sites if site.block not in blocks]
        evaluation = [site for site in sites if site.block in blocks]
        sample_pair(train, evaluation, sites, outer_name, None)
        if outer_name in inner_designs:
            parent_blocks = set().union(*(v for k, v in outer.items() if k != outer_name))
            inner = fold_blocks(inner_designs[outer_name], {s.block for s in train},
                                f"Inner design for {outer_name}")
            check_polygon_folds(train, inner, f"Inner design for {outer_name}")
            if enforce_positive_fold_groups:
                check_positive_folds(train, inner, windows, f"Inner design for {outer_name}")
            for inner_name, inner_blocks in inner.items():
                if not inner_blocks <= parent_blocks:
                    raise ValueError(f"Inner fold {outer_name}/{inner_name} includes a held-out block")
                sample_pair([s for s in train if s.block not in inner_blocks],
                            [s for s in train if s.block in inner_blocks], train, outer_name, inner_name)
    refit, shortfall = partition_rows(sites, sites, "refit", None, None, settings)
    rows.extend(refit)
    return rows, {
        "data_status": data["data_status"], "release_status": "provisional",
        "benchmark_status": "unavailable" if data["data_status"] == "fixture" else "incomplete",
        "settings": settings, "partition_checks": checks,
        "refit_shortfalls": shortfall,
        "scope": ("Point and polygon supports and U-Net windows." if has_polygons else "Point supports and U-Net windows.")
                 + " Predictor validity and observation opportunity come from the upstream candidate domain.",
    }


def write_manifest(data_path, output_dir, seed=42, ratio=1, exclusion=100, *,
                   separate_evaluation_backgrounds=False, enforce_positive_fold_groups=False):
    import pyarrow as pa
    import pyarrow.parquet as pq

    raw = data_path.read_bytes()
    rows, report = sampling_plan(json.loads(raw), seed, ratio, exclusion,
                                 separate_evaluation_backgrounds=separate_evaluation_backgrounds,
                                 enforce_positive_fold_groups=enforce_positive_fold_groups)
    schema = pa.schema([
        ("site_id", pa.string()), ("block_id", pa.string()), ("label_type", pa.string()),
        ("partition", pa.string()), ("outer_fold", pa.string()), ("inner_fold", pa.string()),
        ("split_version", pa.string()), ("sampling_seed", pa.int64()), ("exclusion_policy", pa.string()),
        ("eligible", pa.bool_()), ("weight", pa.float64()), ("exclusion_reason", pa.string()),
        ("geometry_key", pa.string()), ("evidence_ids", pa.list_(pa.string())),
        *((field, pa.string()) for field in STRATUM_FIELDS),
    ], metadata={key: report[key] for key in ("data_status", "release_status", "benchmark_status")})
    table = pa.Table.from_pylist(rows, schema=schema)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = output_dir / "sampling_manifest.parquet"
    report_path = output_dir / "sampling_report.json"
    with TemporaryDirectory(dir=output_dir) as staging_dir:
        staged_manifest = Path(staging_dir) / manifest.name
        staged_report = Path(staging_dir) / report_path.name
        pq.write_table(table, staged_manifest)
        report.update(input_sha256=sha256(raw).hexdigest(), rows=len(rows),
                      sampling_manifest_sha256=sha256(staged_manifest.read_bytes()).hexdigest())
        staged_report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        staged_manifest.replace(manifest)
        staged_report.replace(report_path)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--ratio", type=int, default=1)
    parser.add_argument("--exclusion-m", type=float, default=100)
    parser.add_argument("--separate-evaluation-backgrounds", action="store_true",
                        help="Apply the embargo and full window checks before ranking evaluation backgrounds.")
    parser.add_argument("--enforce-positive-fold-groups", action="store_true",
                        help="Reject outer or inner folds that split spatially linked positive sites.")
    args = parser.parse_args()
    try:
        path = write_manifest(args.input, args.output_dir, args.seed, args.ratio, args.exclusion_m,
                              separate_evaluation_backgrounds=args.separate_evaluation_backgrounds,
                              enforce_positive_fold_groups=args.enforce_positive_fold_groups)
    except (KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(path)


if __name__ == "__main__":
    main()
