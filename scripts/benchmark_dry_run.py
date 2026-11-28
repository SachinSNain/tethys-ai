"""Exploratory real-data dry run of the benchmark path: candidate domain -> sampler -> folds -> baselines.

    python -m scripts.benchmark_dry_run [--stack runs/phase2/v0.3]

Writes runs/benchmark_dry_run/v0.1/. Six reviewed positive sites cannot support any performance
claim: the metrics exist only to show that every handoff runs on real rows. Nothing here is a
frozen benchmark. The inventory is read only and May 2025 evidence is never used.
"""

import argparse
import hashlib
import io
import json
import subprocess
import sys
from datetime import datetime, timezone
from math import floor
from pathlib import Path

import joblib
import numpy as np
import osmium
import pyarrow as pa
import pyarrow.parquet as pq
import rasterio
import shapely
from pyproj import Transformer
from shapely.geometry import LineString, shape
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from scripts.osm_snapshot import parse_time, snapshot_timestamp

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "data/interim/flood_inventory.json"
WARDS = ROOT / "runs/ward_analysis/v0.1/ward_inputs.geojson"
OSM = ROOT / "data/raw/phase2/v02/osm/india-210101.osm.pbf"
CRITERIA = ROOT / "configs/phase2_v02_validation.json"
OUTPUT = ROOT / "runs/benchmark_dry_run/v0.1"
VERSION = "benchmark-dry-run-v0.1"
SEED = 42
BACKGROUND_CANDIDATES = 3000
BACKGROUNDS_PER_POSITIVE = 3  # implementation.md s3.3 allows 1-3 per positive
ROAD_DISTANCE_M = 30
MAJOR = {"motorway", "trunk", "primary", "secondary", "tertiary", "motorway_link", "trunk_link",
         "primary_link", "secondary_link", "tertiary_link"}
MINOR = {"residential", "unclassified", "service", "living_street"}
LOGISTIC_SUBSET = ("elevation", "slope", "built_up", "water_distance")


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def roads(bounds_utm):
    """Dated OSM roads (2021-01-01 snapshot) intersecting the stack, as projected lines with a class."""
    cutoff = parse_time(json.loads(CRITERIA.read_text(encoding="utf-8"))["osm_snapshot"]["latest_allowed_timestamp"])
    if snapshot_timestamp(OSM) > cutoff:
        raise SystemExit("OSM snapshot is newer than the predictor cutoff")
    to_lonlat = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    west, south, east, north = bounds_utm
    lon0, lat0 = to_lonlat.transform(west, south)
    lon1, lat1 = to_lonlat.transform(east, north)
    out = []
    processor = osmium.FileProcessor(str(OSM)).with_locations().with_filter(osmium.filter.KeyFilter("highway"))
    for element in processor:
        if not element.is_way():
            continue
        kind = element.tags.get("highway")
        if kind not in MAJOR | MINOR:
            continue
        try:
            coords = [(n.lon, n.lat) for n in element.nodes]
        except osmium.InvalidLocationError:
            continue
        lons = [c[0] for c in coords]
        lats = [c[1] for c in coords]
        if max(lons) < lon0 or min(lons) > lon1 or max(lats) < lat0 or min(lats) > lat1 or len(coords) < 2:
            continue
        if element.timestamp.astimezone(cutoff.tzinfo) > cutoff:
            raise SystemExit("A road element is newer than the cutoff")
        xs, ys = to_utm.transform(lons, lats)
        out.append((LineString(zip(xs, ys)), "major_road" if kind in MAJOR else "minor_road"))
    return out


def built_class(value):
    return "low_built" if value < 1 / 3 else "mid_built" if value < 2 / 3 else "high_built"


def nearest_seed_folds(blocks, seeds):
    """Assign each 2 km block to the fold of its nearest seed site (block centre distance)."""
    folds = {}
    for block in sorted(blocks):
        bx, by = (int(v) * 2000 + 1000 for v in block.split(":"))
        fold = min(seeds, key=lambda s: (s[0] - bx) ** 2 + (s[1] - by) ** 2)[2]
        folds.setdefault(fold, []).append(block)
    return folds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stack", type=Path, default=ROOT / "runs/phase2/v0.3")
    args = parser.parse_args()
    stack_dir = args.stack if args.stack.is_absolute() else ROOT / args.stack
    manifest = json.loads((stack_dir / "feature_manifest.json").read_text(encoding="utf-8"))
    names = manifest["feature_names"]
    with rasterio.open(stack_dir / "predictors_30m.tif") as source:
        values, transform, bounds = source.read(), source.transform, source.bounds
    with rasterio.open(stack_dir / "valid_mask_30m.tif") as source:
        valid = source.read(1) == 1
    height, width = valid.shape
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)

    def cell_of(x, y):
        return int((transform.f - y) // -transform.e), int((x - transform.c) // transform.a)

    # Candidate domain: valid predictors, inside wards, off mapped water, within 30 m of a 2021 road.
    wards = shapely.union_all([shapely.make_valid(shapely.transform(
        shape(f["geometry"]), lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1]))))
        for f in json.loads(WARDS.read_text(encoding="utf-8"))["features"]])
    print("reading 2021 OSM roads", flush=True)
    road_lines = roads(tuple(bounds))
    tree = shapely.STRtree([line for line, _ in road_lines])
    rows_idx, cols_idx = np.nonzero(valid & (values[names.index("water_distance")] > 0))
    xs = transform.c + (cols_idx + 0.5) * transform.a
    ys = transform.f + (rows_idx + 0.5) * transform.e
    inside = shapely.contains_xy(wards, xs, ys)
    xs, ys, rows_idx, cols_idx = xs[inside], ys[inside], rows_idx[inside], cols_idx[inside]
    points = shapely.points(xs, ys)
    near = tree.query(points, predicate="dwithin", distance=ROAD_DISTANCE_M)
    on_road = np.zeros(len(points), bool)
    on_road[np.unique(near[0])] = True
    domain_cells = int(on_road.sum())
    rng = np.random.default_rng(SEED)
    chosen = np.sort(rng.choice(np.flatnonzero(on_road), min(BACKGROUND_CANDIDATES, domain_cells), replace=False))

    def road_class(point):
        hits = tree.query(point, predicate="dwithin", distance=ROAD_DISTANCE_M)
        classes = {road_lines[i][1] for i in hits}
        return "major_road" if "major_road" in classes else "minor_road" if classes else "no_road_within_30m"

    built = values[names.index("built_up")]
    sites = []
    for i in chosen:
        r, c = rows_idx[i], cols_idx[i]
        sites.append({"site_id": f"bg-{r:04d}-{c:04d}", "label_type": "background",
                      "x": float(xs[i]), "y": float(ys[i]), "catchment_id": "unvalidated_single_domain",
                      "built_up_class": built_class(float(built[r, c])), "road_class": road_class(points[i])})
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))["observations"]
    reviewed = [o for o in inventory if o["benchmark_status"] == "pending_benchmark_freeze"]
    if any(o["event_date_ist"] >= "2025-01-01" for o in reviewed):
        raise SystemExit("Holdout-period evidence among reviewed positives")
    positives = {}
    for o in reviewed:
        x, y = to_utm.transform(o["longitude"], o["latitude"])
        positives.setdefault(o["site_id"], []).append({"evidence_id": o["evidence_id"], "event_date_ist": o["event_date_ist"],
                                                      "x": x, "y": y, "uncertainty_m": o["positional_uncertainty_m"]})
    seeds = []
    for site_id, obs in sorted(positives.items()):
        x, y = np.mean([o["x"] for o in obs]), np.mean([o["y"] for o in obs])
        r, c = cell_of(x, y)
        sites.append({"site_id": site_id, "label_type": "positive", "observations": obs,
                      "catchment_id": "unvalidated_single_domain", "built_up_class": built_class(float(built[r, c])),
                      "road_class": road_class(shapely.Point(x, y))})
        seeds.append((x, y, site_id))
    # Three outer folds of two reviewed sites each, west to east; inner folds split the four training sites.
    seeds.sort()
    outer_of = {s[2]: f"fold_{i // 2 + 1}" for i, s in enumerate(seeds)}
    blocks = {f"{floor(s['x'] / 2000)}:{floor(s['y'] / 2000)}" if s["label_type"] == "background" else
              f"{floor(s['observations'][0]['x'] / 2000)}:{floor(s['observations'][0]['y'] / 2000)}" for s in sites}
    outer = nearest_seed_folds(blocks, [(x, y, outer_of[sid]) for x, y, sid in seeds])
    inner = {}
    for fold, fold_blocks in outer.items():
        training = [s for s in seeds if outer_of[s[2]] != fold]
        inner_of = {s[2]: f"inner_{i // 2 + 1}" for i, s in enumerate(training)}
        train_blocks = blocks - set(fold_blocks)
        inner[fold] = nearest_seed_folds(train_blocks, [(x, y, inner_of[sid]) for x, y, sid in training])
    sampler_input = {"data_status": "real", "crs": "EPSG:32643", "split_version": VERSION,
                     "candidate_domain_id": "roads30m-validv03-wards-nowater-v0", "sites": sites,
                     "outer_folds": outer, "inner_folds": inner}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "sampler_input.json").write_text(json.dumps(sampler_input, indent=1), encoding="utf-8")
    completed = subprocess.run([sys.executable, "-m", "scripts.sample_backgrounds", "--input", str(OUTPUT / "sampler_input.json"),
                                "--output-dir", str(OUTPUT), "--ratio", str(BACKGROUNDS_PER_POSITIVE)], cwd=ROOT, capture_output=True, text=True)
    if completed.returncode:
        raise SystemExit(f"Sampler failed:\n{completed.stderr[-3000:]}")
    sampling = pq.read_table(OUTPUT / "sampling_manifest.parquet").to_pylist()
    report = json.loads((OUTPUT / "sampling_report.json").read_text(encoding="utf-8"))

    # Features at each site's point cell (positives: median over their observation cells).
    feature_rows = {}
    for s in sites:
        pts = s["observations"] if s["label_type"] == "positive" else [s]
        cells = [cell_of(p["x"], p["y"]) for p in pts]
        feature_rows[s["site_id"]] = np.nanmedian(np.stack([values[:, r, c] for r, c in cells]), axis=0)
    folds_out, predictions = [], []
    for fold in sorted(outer):
        part = [r for r in sampling if r["outer_fold"] == fold and r["inner_fold"] is None and r["eligible"]]
        train = [r for r in part if r["partition"] == "train"]
        test = [r for r in part if r["partition"] == "evaluation"]
        X = np.stack([feature_rows[r["site_id"]] for r in train])
        y = np.array([r["label_type"] == "positive" for r in train], int)
        Xt = np.stack([feature_rows[r["site_id"]] for r in test]) if test else np.empty((0, len(names)))
        yt = np.array([r["label_type"] == "positive" for r in test], int)
        logistic_cols = [names.index(n) for n in LOGISTIC_SUBSET if n in names]
        models = {
            "logistic": (make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                       LogisticRegression(random_state=SEED, max_iter=1000, class_weight="balanced")), logistic_cols),
            "random_forest": (make_pipeline(SimpleImputer(strategy="median"), RandomForestClassifier(
                n_estimators=400, min_samples_leaf=2, class_weight="balanced", random_state=SEED, n_jobs=-1)), list(range(len(names)))),
            "xgboost": (make_pipeline(SimpleImputer(strategy="median"), XGBClassifier(
                tree_method="hist", n_estimators=200, max_depth=3, learning_rate=0.05, subsample=0.8,
                colsample_bytree=0.8, random_state=SEED, n_jobs=4)), list(range(len(names)))),
        }
        metrics = {}
        for name, (model, cols) in models.items():
            model.fit(X[:, cols], y)
            scores = model.predict_proba(Xt[:, cols])[:, 1] if len(Xt) else np.array([])
            buffer = io.BytesIO()
            joblib.dump(model, buffer)
            buffer.seek(0)
            reload_ok = bool(len(Xt) == 0 or np.allclose(joblib.load(buffer).predict_proba(Xt[:, cols])[:, 1], scores))
            both = len(set(yt)) == 2
            metrics[name] = {"average_precision": float(average_precision_score(yt, scores)) if both else None,
                             "roc_auc": float(roc_auc_score(yt, scores)) if both else None,
                             "features": [names[c] for c in cols], "reload_verified": reload_ok}
            predictions += [{"outer_fold": fold, "site_id": r["site_id"], "label_type": r["label_type"], "model": name,
                             "score": float(sc)} for r, sc in zip(test, scores)]
        folds_out.append({"outer_fold": fold, "train_positive": int(y.sum()), "train_background": int((1 - y).sum()),
                          "evaluation_positive": int(yt.sum()), "evaluation_background": int((1 - yt).sum()),
                          "exploratory_metrics": metrics})
    pq.write_table(pa.Table.from_pylist(predictions).replace_schema_metadata(
        {"data_status": "real", "release_status": "exploratory", "benchmark_status": "unavailable"}),
        OUTPUT / "oof_predictions_exploratory.parquet")
    checks = report["partition_checks"]
    summary = {
        "version": VERSION, "data_status": "real", "release_status": "exploratory",
        "benchmark_status": "unavailable: 6 reviewed positive sites; metrics show the path runs, not model skill",
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "stack": {"dir": stack_dir.relative_to(ROOT).as_posix(), "version": manifest.get("stack_version"),
                  "manifest_sha256": sha256(stack_dir / "feature_manifest.json"), "features": names},
        "candidate_domain": {"id": sampler_input["candidate_domain_id"],
                             "rule": "valid v0.3 predictors, inside the GBA ward union, water_distance > 0, cell centre "
                                     f"within {ROAD_DISTANCE_M} m of a 2021-01-01 OSM road (major or minor class)",
                             "cells": domain_cells, "background_candidates_drawn": len(chosen),
                             "observation_opportunity": "road proximity is a proxy; reporting density is not modelled",
                             "catchment_field": "single placeholder value: no validated catchments exist (flow bands failed)"},
        "folds": {"outer": {k: len(v) for k, v in outer.items()}, "positives_per_outer_fold": dict(
            (f, sorted(s for s, of in outer_of.items() if of == f)) for f in sorted(outer))},
        "sampler": {"rows": report["rows"], "manifest_sha256": report["sampling_manifest_sha256"],
                    "partitions_with_embargo_pairs": sum(bool(c["point_split_violations"].get("embargo_pairs")) for c in checks),
                    "partitions_with_64_cell_window_overlaps": sum(bool(c["window_overlap_pairs"].get("64")) for c in checks),
                    "shortfalls": sum(len(v) for c in checks for v in c["shortfalls"].values()),
                    "refit_shortfalls": report["refit_shortfalls"]},
        "folds_detail": folds_out,
        "code": {"scripts/benchmark_dry_run.py": sha256(ROOT / "scripts/benchmark_dry_run.py")},
        "inputs": {"inventory": sha256(INVENTORY), "osm_snapshot": sha256(OSM), "wards": sha256(WARDS)},
    }
    (OUTPUT / "dry_run_report.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("candidate_domain", "folds", "sampler")}, indent=1))
    for f in folds_out:
        print(f["outer_fold"], {m: (round(v["average_precision"], 3) if v["average_precision"] is not None else None)
                                for m, v in f["exploratory_metrics"].items()}, f"pos {f['evaluation_positive']} bg {f['evaluation_background']}")


if __name__ == "__main__":
    main()
