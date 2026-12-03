"""Compare observed-only and observed-plus-scenario predictors on identical 2015–2021 rows."""

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import rasterio
import torch

from scripts import hotspot_benchmark as benchmark
from scripts.prepare_2015_2021_benchmark import END, OBSERVED, OUT as DATA, START
from scripts.protocol_v2 import CONFIG, PRIVATE, ROOT, fold_of, load_config, make_folds, purge, sha256


OUTPUT = ROOT / "runs/benchmark_2015_2021/v0.1"


def settings(names):
    config = load_config()
    config["models"]["logistic_regression"]["features"] = list(names)
    priors = ["worldcover_water_distance"]
    if "mean_estimated_drain_distance_m" in names:
        priors.append("mean_estimated_drain_distance_m")
    config["models"]["hydro_unet"]["priors"] = priors
    return config


def same_support_split(scene, table, fold):
    train, test = benchmark.split(table, fold, scene.config)
    distance = scene.config["folds"]["purge_chebyshev_m"]
    # Some listed places contain several points. Apply the gap to the full grid support.
    held_out_cells = np.array([cell for i in test for cell in table.cells.iloc[i]])
    held_out_xy = scene.centre(held_out_cells[:, 0], held_out_cells[:, 1])
    keep = []
    for i in train:
        cells = np.array(table.cells.iloc[i])
        keep.append(purge(scene.centre(cells[:, 0], cells[:, 1]), held_out_xy, distance).all())
    return train[np.asarray(keep, dtype=bool)], test


def scene_and_cohort():
    manifest_file = DATA / "feature_manifest.json"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    if manifest["period"] != [START, END]:
        raise ValueError("Predictor manifest has an unexpected period.")
    for file, digest in manifest["files"].items():
        if sha256(DATA / file) != digest:
            raise ValueError(f"Predictor hash mismatch for {file}")
    scene = benchmark.Scene.__new__(benchmark.Scene)
    scene.names, scene.cube, scene.valid, scene.profile = benchmark.load_stack(DATA)
    scene.t = scene.profile["transform"]
    scene.config = settings(scene.names)
    scene._focal = {}
    # Backgrounds match built-up share. No older road or verified flood inventory is loaded.
    scene.major_road = np.full(scene.valid.shape, np.inf, dtype="float32")
    scene.domain = scene.valid & (scene.cube[scene.names.index("worldcover_water_distance")] > 0)
    scene.verified = {}

    points = pd.read_csv(PRIVATE / "points.csv")
    points = points.loc[points.status.eq("used")].copy()
    points["role"] = "development"
    if points.empty or not points.source_row.str.startswith("BBMP2020-").all():
        raise ValueError("The benchmark expects the prepared BBMP 2020–21 labels.")
    centres = points.groupby("place_id")[["x", "y"]].mean()
    folds = scene.config["folds"]
    scene.folds = make_folds(centres, folds["columns"], folds["rows"], folds["block_m"])
    centres["fold"] = fold_of(centres, scene.folds)
    points["fold"] = points.place_id.map(centres["fold"])
    table, matrix, shortfalls = benchmark.build_cohort(scene, points, scene.config["support"]["radius_m"])
    if not np.isfinite(matrix).all() or table.row_id.duplicated().any() or table.fold.nunique() != 6:
        raise ValueError("Cohort validation failed.")
    if any(g.y.nunique() < 2 for _, g in table.groupby("fold")):
        raise ValueError("Every geographic fold must contain both row types.")
    return scene, table, matrix, shortfalls, manifest_file


def compare(variant, scene, table, features, splits, metrics, predicted):
    model_settings = settings(scene.names)
    patches = benchmark.Patches(scene, model_settings["support"]["radius_m"])
    for fold, (train, test) in splits.items():
        for model in model_settings["models"]:
            score, _ = benchmark.fit_predict(model, scene, table, features, train, test, patches, model_settings)
            if not np.isfinite(score).all():
                raise ValueError(f"Nonfinite scores for {variant}/{fold}/{model}")
            key = f"{variant}__{model}"
            predicted.loc[test, key] = score
            metrics.setdefault(key, []).append({"fold": fold, **benchmark.fold_metrics(table.y.to_numpy()[test], score)})
            print(f"{variant} | area {fold + 1}/6 | {model}", flush=True)


def main():
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    scene, table, features, shortfalls, manifest_file = scene_and_cohort()
    print(f"Prepared {len(table)} rows on {int(scene.valid.sum()):,} available grid cells.", flush=True)
    splits = {int(fold): same_support_split(scene, table, fold) for fold in sorted(table.fold.unique())}
    for fold, (train, _) in splits.items():
        if table.y.iloc[train].nunique() < 2:
            raise ValueError(f"The purge left only one class in training area {fold}.")
    predicted = table[["row_id", "role", "fold", "block_id", "y"]].copy()
    metrics = {}

    observed_indices = [scene.names.index(name) for name in OBSERVED]
    observed = SimpleNamespace(names=OBSERVED, cube=scene.cube[observed_indices], config=settings(OBSERVED))
    compare("observed", observed, table, features[:, observed_indices], splits, metrics, predicted)
    compare("combined", scene, table, features, splits, metrics, predicted)
    if predicted.isna().any().any():
        raise ValueError("At least one held-out score is missing.")

    scores = {}
    draws = benchmark.bootstrap(predicted, list(metrics), 500, scene.config["seed"])
    for key, values in metrics.items():
        scores[key] = {"ap": float(np.mean([m["average_precision"] for m in values])),
                       "auc": float(np.mean([m["roc_auc"] for m in values])),
                       "ap_95ci": benchmark.interval(draws[key][:, 0]), "auc_95ci": benchmark.interval(draws[key][:, 1]),
                       "by_fold": values}
    differences = {}
    for name in scene.config["models"]:
        observed_key, combined_key = f"observed__{name}", f"combined__{name}"
        differences[name] = {
            "ap": scores[combined_key]["ap"] - scores[observed_key]["ap"],
            "auc": scores[combined_key]["auc"] - scores[observed_key]["auc"],
            "ap_95ci": benchmark.interval(draws[combined_key][:, 0] - draws[observed_key][:, 0]),
            "auc_95ci": benchmark.interval(draws[combined_key][:, 1] - draws[observed_key][:, 1]),
        }

    # Place identifiers and coordinates stay local. Aggregate scores can be shared.
    full = pd.concat([table.drop(columns="cells"), pd.DataFrame(features, columns=scene.names)], axis=1)
    inputs, predictions = DATA / "dataset.csv", DATA / "held_out_predictions.csv"
    full.to_csv(inputs, index=False, lineterminator="\n")
    predicted.to_csv(predictions, index=False, lineterminator="\n")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    report = {
        "version": "benchmark-2015-2021-v0.1", "period": [START, END],
        "status": "Exploratory retrospective comparison including synthetic scenario estimates",
        "label_period": "BBMP vulnerable-place list for 2020–21",
        "label_meaning": "Listed vulnerability versus matched locations with unknown flooding status",
        "limits": ["The drainage template is a 2022 map projected into the scenario years.",
                   "Bengaluru rainfall fields are scenario estimates anchored to regional IMD data and a local normal.",
                   "2021 predictors may overlap or postdate publication of the BBMP list.",
                   "The scores test geographic discrimination of listed places, not observed floods or future-event performance."],
        "coverage": {"valid_cells": int(scene.valid.sum()), "grid": str(manifest_file.relative_to(ROOT))},
        "features": {"observed": OBSERVED, "combined": scene.names},
        "counts": {role: int(n) for role, n in table.role.value_counts().items()},
        "sampling": {"matching": "Built-up bins within each held-out area", "background_shortfalls": shortfalls,
                     "support_m": scene.config["support"]["radius_m"], "purge_m": scene.config["folds"]["purge_chebyshev_m"],
                     "fold_geometry": scene.folds,
                     "rows_by_area": {fold: {"train_after_purge": len(train), "test": len(test)}
                                      for fold, (train, test) in splits.items()}},
        "scores": scores, "paired_differences_combined_minus_observed": differences,
        "reproduction": {"baseline_settings_sha256": sha256(CONFIG), "predictor_manifest_sha256": sha256(manifest_file),
                         "private_point_sha256": sha256(PRIVATE / "points.csv"),
                         "dataset_sha256": sha256(inputs), "predictions_sha256": sha256(predictions),
                         "torch_version": str(torch.__version__)},
    }
    result = OUTPUT / "results.json"
    result.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {result.relative_to(ROOT)}", flush=True)
    for key, item in scores.items():
        print(f"{key}: AP {item['ap']:.4f} | AUC {item['auc']:.4f}", flush=True)


if __name__ == "__main__":
    main()
