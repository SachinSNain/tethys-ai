"""Train on v0.3 with the original v0.2 test rows held fixed."""

import json

import numpy as np
import pandas as pd
import torch

from scripts import hotspot_benchmark as modeling
from scripts.benchmark_2015_2021 import compare, same_support_split, scene_and_cohort, settings
from scripts.benchmark_kabir_2015_2021 import BOOTSTRAP_REPEATS, KEYS, paired_block_draws
from scripts.expand_ksndmc_2018_sites import BASE, OUT as DATA
from scripts.protocol_v2 import CONFIG, ROOT, purge, sha256


PREVIOUS = ROOT / "runs/benchmark_2015_2021/v0.2/results.json"
OUT = ROOT / "runs/benchmark_2015_2021/v0.3"


def read_verified(directory, manifest):
    for file, digest in manifest["files"].items():
        if sha256(directory / file) != digest:
            raise ValueError(f"Input hash mismatch: {file}")


def use_expansion(scene, frozen, expanded, tests):
    listed = pd.read_csv(DATA / "added_listed_sites.csv").set_index("row_id")
    groups = expanded.groupby("expansion_group_id")
    if not groups.fold.nunique().eq(1).all():
        raise ValueError("A new site and its backgrounds cross area boundaries.")
    for _, group in groups:
        if len(group) != 4 or group.y.sum() != 1:
            raise ValueError("Each expansion group must contain one listed place and three backgrounds.")

    def row_cells(row):
        if row.role == "listed":
            point = listed.loc[row.row_id]
            cell = (int(point.row), int(point.column))
        elif row.role == "background":
            cell = tuple(map(int, row.row_id.split("-")[1:]))
        else:
            raise ValueError(f"Unexpected expansion role: {row.role}")
        if scene.cell(row.x, row.y_m) != cell or not scene.valid[cell]:
            raise ValueError(f"Expansion row has no valid raster support: {row.row_id}")
        return [cell]

    expanded = expanded.assign(cells=[row_cells(row) for row in expanded.itertuples(index=False)])
    full = pd.concat([frozen, expanded], ignore_index=True)
    splits = {}
    counts = {}
    margin = scene.config["folds"]["purge_chebyshev_m"]
    for fold, (train, test) in tests.items():
        last = np.array([cell for i in test for cell in frozen.cells.iloc[i]])
        eval_cells = scene.centre(last[:, 0], last[:, 1])
        # Match the original tests exactly. Add only expansion rows from other folds
        # that pass the frozen distance rule for both coordinates and full grid support.
        candidates = np.flatnonzero(expanded.fold.to_numpy() != fold)
        first = np.array([expanded.cells.iloc[i][0] for i in candidates])
        candidate_cells = scene.centre(first[:, 0], first[:, 1])
        centres = expanded.iloc[candidates][["x", "y_m"]].to_numpy()
        eligible = purge(candidate_cells, eval_cells, margin) & purge(centres, frozen.iloc[test][["x", "y_m"]], margin)
        additions = candidates[eligible] + len(frozen)
        counts[fold] = {"original_train": len(train), "new_listed_train": int(full.y.iloc[additions].sum()),
                        "new_background_train": int(len(additions) - full.y.iloc[additions].sum()),
                        "total_train": len(train) + len(additions), "original_held_out": len(test)}
        splits[fold] = np.concatenate([train, additions]), test
    return full, splits, counts


def main():
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    manifest_path = DATA / "feature_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    read_verified(DATA, manifest)
    previous = json.loads(PREVIOUS.read_text(encoding="utf-8"))
    predictions_v2 = BASE / "held_out_predictions.csv"
    if sha256(predictions_v2) != previous["reproduction"]["predictions_sha256"]:
        raise ValueError("The archived v0.2 predictions changed.")
    archived_predictions = pd.read_csv(predictions_v2)
    v2 = pd.read_csv(BASE / "dataset.csv")
    source = pd.read_csv(DATA / "dataset.csv")
    frozen = source.loc[source.cohort_partition.eq("frozen_v0.2")].reset_index(drop=True)
    expanded = source.loc[source.cohort_partition.eq("expansion")].reset_index(drop=True)
    pd.testing.assert_frame_equal(frozen[v2.columns], v2, check_exact=True)
    pd.testing.assert_frame_equal(frozen[KEYS], archived_predictions[KEYS], check_exact=True)
    if source.row_id.duplicated().any() or len(source) != len(frozen) + len(expanded):
        raise ValueError("Unexpected count or duplicate row ID in the expanded dataset.")

    scene, original, _, _, _ = scene_and_cohort()
    pd.testing.assert_frame_equal(original[KEYS], frozen[KEYS], check_exact=True)
    tests = {int(fold): same_support_split(scene, original, fold) for fold in sorted(frozen.fold.unique())}
    for fold, (train, test) in tests.items():
        old = previous["sampling"]["rows_by_area"][str(fold)]
        if len(train) != old["train_after_purge"] or len(test) != old["test"]:
            raise ValueError(f"The frozen training or test counts changed in fold {fold}.")
    names, cube, mask, profile = modeling.load_stack(DATA)
    if (names != manifest["feature_names"] or not np.array_equal(scene.valid, mask)
            or profile["transform"] != scene.t or profile["crs"] != scene.profile["crs"]):
        raise ValueError("The expanded grid differs from the frozen model inputs.")
    scene.names, scene.cube, scene.config = names, cube, settings(names)
    original = original.assign(cohort_partition="frozen_v0.2")
    table, splits, counts = use_expansion(scene, original, expanded, tests)
    matrix = pd.concat([frozen, expanded], ignore_index=True)[names].to_numpy(dtype="float32")
    if len(names) != 9 or not np.isfinite(matrix).all():
        raise ValueError("The training matrix must have nine finite features per row.")
    print(f"{len(table)} dataset rows; {len(frozen)} frozen test rows across {len(splits)} folds.", flush=True)
    for fold, count in counts.items():
        print(f"Area {fold + 1}: {count['new_listed_train']} added listed and "
              f"{count['new_background_train']} added background training rows.", flush=True)
    predictions = table.iloc[:len(frozen)][KEYS].copy()
    metrics = {}
    compare("expanded", scene, table, matrix, splits, metrics, predictions)
    if predictions.isna().any().any():
        raise ValueError("At least one frozen test score is missing.")
    prediction_path = DATA / "held_out_predictions.csv"
    predictions.to_csv(prediction_path, index=False, lineterminator="\n")

    control_columns = [f"merged__{name}" for name in scene.config["models"]]
    comparison = pd.concat([predictions, archived_predictions[control_columns]], axis=1)
    draws = paired_block_draws(comparison, list(metrics) + control_columns, scene.config["seed"])
    scores, differences = {}, {}
    for model in scene.config["models"]:
        key, control_key = f"expanded__{model}", f"merged__{model}"
        by_fold = metrics[key]
        score = scores[model] = {
            "ap": float(np.mean([row["average_precision"] for row in by_fold])),
            "auc": float(np.mean([row["roc_auc"] for row in by_fold])),
            "ap_95ci": modeling.interval(draws[key][:, 0]), "auc_95ci": modeling.interval(draws[key][:, 1]),
            "by_fold": by_fold,
        }
        reference = previous["scores"][model]
        delta = draws[key] - draws[control_key]
        differences[model] = {"ap": score["ap"] - reference["ap"], "auc": score["auc"] - reference["auc"],
                              "ap_95ci": modeling.interval(delta[:, 0]), "auc_95ci": modeling.interval(delta[:, 1])}
    report = {
        "version": "benchmark-2015-2021-expanded-v0.3", "period": manifest["period"],
        "status": "Exploratory spatial benchmark; the original held-out rows were retained.",
        "features": names, "counts": manifest["rows"], "added_counts": manifest["added_rows"],
        "evaluated_counts": {role: int(count) for role, count in frozen.role.value_counts().items()},
        "training_by_fold": counts, "label_meaning": manifest["label_meaning"],
        "bootstrap_repeats": BOOTSTRAP_REPEATS, "scores": scores, "paired_differences_from_v0.2": differences,
        "reproduction": {"dataset_sha256": sha256(DATA / "dataset.csv"), "predictor_manifest_sha256": sha256(manifest_path),
                         "predictions_sha256": sha256(prediction_path), "settings_sha256": sha256(CONFIG),
                         "v0.2_predictions_sha256": sha256(predictions_v2), "torch_version": str(torch.__version__)},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    result = OUT / "results.json"
    result.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(result.relative_to(ROOT), flush=True)
    for model, score in scores.items():
        print(f"{model}: AP {score['ap']:.4f} | ROC-AUC {score['auc']:.4f}", flush=True)


if __name__ == "__main__":
    main()
