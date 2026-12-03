"""Train the merged 2015–2021 v0.2 predictors on the frozen six-area benchmark cohort."""

import json

import numpy as np
import pandas as pd
import torch

from scripts import hotspot_benchmark as benchmark
from scripts.benchmark_2015_2021 import DATA as BASE, OUTPUT as BASE_REPORT, compare, same_support_split, scene_and_cohort, settings
from scripts.merge_kabir_2015_2021 import OUT as DATA
from scripts.protocol_v2 import CONFIG, ROOT, sha256


OUT = ROOT / "runs/benchmark_2015_2021/v0.2"
KEYS = ["row_id", "role", "fold", "block_id", "y"]
BOOTSTRAP_REPEATS = 500


def weighted_curves(y, score, weights):
    # Collapse tied scores before evaluating either metric. Multiplicities implement resampling.
    order = np.argsort(-score, kind="stable")
    sorted_score = score[order]
    start = np.r_[0, np.flatnonzero(sorted_score[1:] != sorted_score[:-1]) + 1]
    positives = np.add.reduceat(weights[:, order] * y[order], start, axis=1)
    negatives = np.add.reduceat(weights[:, order] * (1 - y[order]), start, axis=1)
    tp = positives.cumsum(axis=1)
    retrieved = tp + negatives.cumsum(axis=1)
    precision = np.divide(tp, retrieved, out=np.zeros_like(tp, dtype=float), where=retrieved > 0)
    ap = (precision * positives).sum(axis=1) / tp[:, -1]
    auc = ((tp - positives / 2) * negatives).sum(axis=1) / (tp[:, -1] * negatives.sum(axis=1))
    return np.column_stack([ap, auc])


def paired_block_draws(predictions, columns, seed):
    rng = np.random.default_rng(seed)
    draws = {name: np.zeros((BOOTSTRAP_REPEATS, 2)) for name in columns}
    fold_count = predictions.fold.nunique()
    for _, fold in predictions.groupby("fold", sort=True):
        y = fold.y.to_numpy()
        _, blocks = np.unique(fold.block_id, return_inverse=True)
        n_blocks = int(blocks.max()) + 1
        weights = np.empty((BOOTSTRAP_REPEATS, len(y)), dtype=int)
        for i in range(BOOTSTRAP_REPEATS):
            while True:
                counts = np.bincount(rng.integers(n_blocks, size=n_blocks), minlength=n_blocks)[blocks]
                if 0 < counts @ y < counts.sum():
                    weights[i] = counts
                    break
        for name in columns:
            score = fold[name].to_numpy()
            direct = benchmark.fold_metrics(y, score)
            unit = weighted_curves(y, score, np.ones((1, len(y)), int))[0]
            np.testing.assert_allclose(unit, [direct["average_precision"], direct["roc_auc"]], atol=1e-12)
            draws[name] += weighted_curves(y, score, weights) / fold_count
    return draws


def main():
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    manifest_path = DATA / "feature_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for name, expected in manifest["files"].items():
        if sha256(DATA / name) != expected:
            raise ValueError(f"Merged input hash mismatch: {name}")
    baseline = json.loads((BASE_REPORT / "results.json").read_text(encoding="utf-8"))
    baseline_path = BASE / "held_out_predictions.csv"
    if sha256(baseline_path) != baseline["reproduction"]["predictions_sha256"]:
        raise ValueError("Archived v0.1 predictions do not match the result manifest.")
    archived = pd.read_csv(baseline_path)
    merged = pd.read_csv(DATA / "dataset.csv")

    scene, table, _, _, _ = scene_and_cohort()
    pd.testing.assert_frame_equal(table[KEYS], merged[KEYS], check_exact=True)
    pd.testing.assert_frame_equal(table[KEYS], archived[KEYS], check_exact=True)
    names, cube, mask, profile = benchmark.load_stack(DATA)
    if (not np.array_equal(scene.valid, mask) or scene.profile["transform"] != profile["transform"]
            or scene.profile["crs"] != profile["crs"] or names != manifest["feature_names"]):
        raise ValueError("The merged stack does not match the frozen spatial support.")
    scene.cube, scene.names, scene.config = cube, names, settings(names)
    features = merged[names].to_numpy(dtype="float32")
    if len(names) != 9 or not np.isfinite(features).all():
        raise ValueError("Expected nine finite predictor values for every row.")
    splits = {int(fold): same_support_split(scene, table, fold) for fold in sorted(table.fold.unique())}
    for fold, (train, test) in splits.items():
        previous = baseline["sampling"]["rows_by_area"][str(fold)]
        if len(train) != previous["train_after_purge"] or len(test) != previous["test"] or table.y.iloc[train].nunique() < 2:
            raise ValueError(f"The purged training or test cohort changed for area {fold}.")

    labels = {str(k): int(v) for k, v in table.role.value_counts().items()}
    print(f"Training on {len(table)} rows ({labels}), {len(names)} features and {len(splits)} folds.", flush=True)
    metrics = {}
    predicted = table[KEYS].copy()
    compare("merged", scene, table, features, splits, metrics, predicted)
    if predicted.isna().any().any():
        raise ValueError("At least one held-out score is missing.")
    prediction_path = DATA / "held_out_predictions.csv"
    predicted.to_csv(prediction_path, index=False, lineterminator="\n")

    old_columns = [f"combined__{name}" for name in scene.config["models"]]
    comparison = pd.concat([predicted, archived[old_columns]], axis=1)
    draws = paired_block_draws(comparison, list(metrics) + old_columns, scene.config["seed"])
    scores, differences = {}, {}
    for model in scene.config["models"]:
        key, old_key = f"merged__{model}", f"combined__{model}"
        values = metrics[key]
        score = scores[model] = {
            "ap": float(np.mean([m["average_precision"] for m in values])),
            "auc": float(np.mean([m["roc_auc"] for m in values])),
            "ap_95ci": benchmark.interval(draws[key][:, 0]),
            "auc_95ci": benchmark.interval(draws[key][:, 1]), "by_fold": values,
        }
        reference = baseline["scores"][old_key]
        delta = draws[key] - draws[old_key]
        differences[model] = {
            "ap": score["ap"] - reference["ap"], "auc": score["auc"] - reference["auc"],
            "ap_95ci": benchmark.interval(delta[:, 0]), "auc_95ci": benchmark.interval(delta[:, 1]),
        }
    report = {
        "version": "benchmark-2015-2021-kabir-v0.2", "period": manifest["period"],
        "status": "Exploratory retrospective benchmark using observed and estimated predictors.",
        "features": names, "counts": labels, "label_meaning": baseline["label_meaning"],
        "sampling": baseline["sampling"], "bootstrap_repeats": BOOTSTRAP_REPEATS,
        "limits": ["The 2022 drainage archive is projected to earlier years using simulated availability.",
                   "Missing rainfall totals are estimated using local and regional climate normals.",
                   "The scores assess ranking of BBMP-listed places against backgrounds with unknown flood status."],
        "scores": scores, "paired_differences_from_v0.1": differences,
        "reproduction": {"dataset_sha256": sha256(DATA / "dataset.csv"),
                         "predictions_sha256": sha256(prediction_path),
                         "predictor_manifest_sha256": sha256(manifest_path),
                         "baseline_predictions_sha256": sha256(baseline_path),
                         "settings_sha256": sha256(CONFIG), "torch_version": str(torch.__version__)},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    output = OUT / "results.json"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(output.relative_to(ROOT), flush=True)
    for model, score in scores.items():
        print(f"{model}: AP {score['ap']:.4f} | ROC-AUC {score['auc']:.4f}", flush=True)


if __name__ == "__main__":
    main()
