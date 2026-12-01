"""Check the Protocol v2.1 dataset: python -m scripts.dataset_audit

This was added after the first v2.1 results. It describes the dataset and whether more data of the
same kind might help. It does not change the dataset, settings, saved scores or selected model.
The report has no BBMP names or coordinates, but it does include model scores, so location
reviewers must not open it. Verified sites are never trained on or scored. They only affect which nearby
training rows are removed, as in the benchmark. May 2025 data are not used.
"""

import argparse
import json

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from sklearn.metrics import average_precision_score, roc_auc_score

from scripts.hotspot_benchmark import Scene, build_cohort, fit_tabular, split
from scripts.protocol_v2 import OUTPUT, PRIVATE, ROOT, load_config, sha256

FRACTIONS = (0.25, 0.5, 0.75, 1.0)
REPEATS = 10
SEEDS = 10
REPRODUCTION_LIMIT = 0.002  # largest allowed difference from a saved fold-average score
MODELS = ("random_forest", "xgboost")


def smd(a, b):
    """Standardised mean difference. An absolute value above about 0.1 is often called imbalance."""
    pooled = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    return float((a.mean() - b.mean()) / pooled) if pooled > 0 else 0.0


def fold_scores(y, score, folds):
    use = [(y[folds == f], score[folds == f]) for f in np.unique(folds)]
    return (float(np.mean([average_precision_score(a, b) for a, b in use])),
            float(np.mean([roc_auc_score(a, b) for a, b in use])))


def held_out(table, X, names, config, model, fraction=1.0, rng=None):
    """Held-out scores when each area trains on a random fraction of each label.

    `table` must include the verified rows. They are never trained on, but the benchmark removes
    training rows near them. Leaving them out would change the training data.
    """
    y, score = table.y.to_numpy(), np.full(len(table), np.nan)
    for fold in sorted(table.fold.unique()):
        train, test = split(table, fold, config)
        if fraction < 1:
            train = np.concatenate([rng.choice(g, max(2, round(len(g) * fraction)), replace=False)
                                    for g in (train[y[train] == 1], train[y[train] == 0])])
        score[test] = fit_tabular(model, X[train], y[train], names, config)(X[test])
    return score


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.parse_args()
    config = load_config()
    data = pd.read_csv(PRIVATE / "dataset.csv")
    points = pd.read_csv(PRIVATE / "points.csv", dtype={"latitude": str, "longitude": str})
    used = points[points.status == "used"]
    scene = Scene(config)
    names = scene.names
    # Rebuild the unrounded inputs. dataset.csv is rounded, which can change tree splits.
    full, X_full, _ = build_cohort(scene, used.assign(listed_radius_m=pd.to_numeric(used.listed_radius_m)).reset_index(drop=True),
                                   config["support"]["radius_m"])
    if list(full.row_id) != list(data.row_id) or list(full.fold) != list(data.fold):
        raise SystemExit("The rebuilt rows do not match dataset.csv")
    is_main = full.role.isin(["listed", "background"]).to_numpy()
    table = data[is_main].rename(columns={"label": "y", "easting_m": "x", "northing_m": "y_m"}).reset_index(drop=True)
    X, y, folds = X_full[is_main], table.y.to_numpy(), table.fold.to_numpy()
    xy = table[["x", "y_m"]].to_numpy()
    listed, background = y == 1, y == 0

    def evaluate(model, fraction=1.0, rng=None, settings=config, inputs=None, columns=None):
        score = held_out(full, X_full if inputs is None else inputs, columns or names, settings, model, fraction, rng)
        return fold_scores(y, score[is_main], folds)

    # Structure
    cells = data.assign(cell=data.cells.str.split(";")).explode("cell")
    between = cells.drop_duplicates(["row_id", "cell"])
    structure = {
        "rows": len(data), "main_rows": len(table), "missing_inputs": int(data[names].isna().sum().sum()),
        "duplicate_ids": int(data.row_id.duplicated().sum()), "duplicate_main_input_rows": int(table.duplicated(names).sum()),
        "map_cells_repeated_inside_one_place": int(cells.duplicated(["row_id", "cell"]).sum()),
        "map_cells_shared_by_different_rows": int(between.duplicated("cell").sum()),
        "listed_by_area": table[listed].fold.value_counts().sort_index().to_dict(),
        "nearest_listed_to_background_m": round(float(cKDTree(xy[listed]).query(xy[background])[0].min()), 1),
        "nearest_two_listed_places_m": round(float(cKDTree(xy[listed]).query(xy[listed], k=2)[0][:, 1].min()), 1),
        "listed_places_closer_than_200m_to_another": int((cKDTree(xy[listed]).query(xy[listed], k=2)[0][:, 1] < 200).sum()),
    }

    # Location quality, from the printed values only
    decimals = used[["latitude", "longitude"]].map(lambda v: len(v.split(".")[1])).min(axis=1)
    seconds = used[["latitude", "longitude"]].astype(float) * 3600
    arcsecond = ((seconds - seconds.round()).abs() < 0.0006).all(axis=1)
    location = {
        "used_points": len(used), "fewest_decimals_in_either_coordinate": decimals.value_counts().sort_index().to_dict(),
        "points_where_both_coordinates_match_whole_arcseconds": int(arcsecond.sum()),
        "repeated_coordinate_pairs": int(used.duplicated(["latitude", "longitude"]).sum()),
        "listed_radius_m": {k: float(v) for k, v in used.listed_radius_m.describe()[["min", "25%", "50%", "75%", "max"]].items()},
        "points_with_listed_radius_above_support": int((used.listed_radius_m > config["support"]["radius_m"]).sum()),
        "note": "Decimal places and whole arcseconds describe how coordinates were recorded. They do not measure location accuracy.",
    }

    # Are the two groups comparable on the matching variables and on things that are not model inputs?
    main_cells = np.array([c[0] for c in full.cells])
    all_xy = full[["x", "y_m"]].to_numpy()
    centre = np.array([0.5 * (xy[:, 0].min() + xy[:, 0].max()), 0.5 * (xy[:, 1].min() + xy[:, 1].max())])
    extra_full = {"distance_to_any_road_m": scene.any_road[main_cells[:, 0], main_cells[:, 1]],
                  "distance_to_major_road_m": scene.major_road[main_cells[:, 0], main_cells[:, 1]],
                  "distance_from_study_centre_m": np.hypot(*(all_xy - centre).T)}
    extra = {k: v[is_main] for k, v in extra_full.items()}
    balance = {"inputs": {n: round(smd(X[listed, j], X[background, j]), 3) for j, n in enumerate(names)},
               "not_model_inputs": {n: round(smd(v[listed], v[background]), 3) for n, v in extra.items()},
               "listed_places_more_than_30m_from_a_mapped_road": int((extra["distance_to_any_road_m"][listed] > 30).sum()),
               "note": "Positive means listed places have the higher average. Differences in unmatched inputs may be useful signal, not an error."}

    # Can non-input information separate the labels in held-out areas? (0.5 is chance)
    shortcuts = {}
    logistic = {**config, "models": {**config["models"], "logistic_regression": {"features": ["only"], "C": 1.0}}}
    for name, values in extra_full.items():
        shortcuts[name] = round(evaluate("logistic_regression", settings=logistic, inputs=values[:, None].astype("float32"),
                                         columns=["only"])[1], 3)
    shortcuts["coordinates_only_random_forest"] = round(evaluate("random_forest", inputs=all_xy.astype("float32"),
                                                                 columns=["x", "y"])[1], 3)

    # Background places that a related list also calls vulnerable
    other = pd.read_csv(ROOT / config["inputs"]["crosscheck_points"])
    other = other[(other.label_tier == "official_list") & (other.source_list == config["positives"]["crosscheck"]["list"])]
    other_xy = other[["x", "y"]].to_numpy()
    to_other = cKDTree(other_xy).query(xy[background])[0]
    extra_points = cKDTree(used[["x", "y"]].to_numpy()).query(other_xy)[0] > config["positives"]["crosscheck"]["agree_within_m"]
    contamination = {
        "backgrounds": int(background.sum()),
        **{f"backgrounds_within_{m}m_of_an_opencity_vulnerable_point": int((to_other <= m).sum()) for m in (100, 300)},
        "opencity_vulnerable_points_not_near_a_used_bbmp_point": int(extra_points.sum()),
        "note": "OpenCity's list is related to BBMP's list and has no flood dates. It can suggest unlabelled vulnerable places. "
                "It cannot measure how many background places are vulnerable, or show that they flooded.",
    }

    # First, reproduce the saved scores. If they differ, stop before using the results below.
    saved = json.loads((OUTPUT / "results.json").read_text(encoding="utf-8"))["model_comparison"]
    reproduced = {}
    for model in MODELS:
        ap, auc = evaluate(model)
        gap = max(abs(ap - saved[model]["mean_average_precision"]), abs(auc - saved[model]["mean_roc_auc"]))
        reproduced[model] = {"mean_ap": round(ap, 4), "mean_auc": round(auc, 4), "largest_difference_from_saved": round(gap, 5)}
        print("reproduced", model, reproduced[model], flush=True)
        if gap > REPRODUCTION_LIMIT:
            raise SystemExit(f"{model} does not reproduce the saved scores, so the audit was not saved")

    # How much do scores change when only the model's random seed changes?
    seeds = {}
    for model in MODELS:
        runs = np.array([evaluate(model, settings={**config, "seed": config["seed"] + s}) for s in range(SEEDS)])
        seeds[model] = {"seeds": SEEDS, "ap_min_max": [round(float(v), 4) for v in (runs[:, 0].min(), runs[:, 0].max())],
                        "auc_min_max": [round(float(v), 4) for v in (runs[:, 1].min(), runs[:, 1].max())],
                        "mean_ap": round(float(runs[:, 0].mean()), 4), "mean_auc": round(float(runs[:, 1].mean()), 4),
                        "ap_sd": round(float(runs[:, 0].std(ddof=1)), 4), "auc_sd": round(float(runs[:, 1].std(ddof=1)), 4)}
        print("seeds", model, seeds[model], flush=True)

    # Learning curve: would more data of this kind be likely to help? Every fraction, including 100%,
    # averages several model seeds, so it is not compared with one lucky or unlucky run.
    curve = {}
    for model in MODELS:
        curve[model] = []
        for fraction in FRACTIONS:
            runs = []
            for repeat in range(REPEATS):
                rng = np.random.default_rng([config["seed"], repeat, int(fraction * 100)])
                runs.append(evaluate(model, fraction, rng, {**config, "seed": config["seed"] + repeat}))
            runs = np.array(runs)
            counts = [round(int(full.y.to_numpy()[split(full, f, config)[0]].sum()) * fraction) for f in np.unique(folds)]
            curve[model].append({"fraction": fraction, "mean_training_listed_places": round(float(np.mean(counts)), 1), "repeats": REPEATS,
                                 "mean_ap": round(float(runs[:, 0].mean()), 4), "ap_sd": round(float(runs[:, 0].std(ddof=1)), 4),
                                 "mean_auc": round(float(runs[:, 1].mean()), 4), "auc_sd": round(float(runs[:, 1].std(ddof=1)), 4)})
            print(model, curve[model][-1], flush=True)

    report = {
        "protocol": config["version"], "status": "Post-hoc check. The saved v2.1 results and settings are unchanged",
        "structure": structure, "location_recording": location, "balance_standardised_mean_difference": balance,
        "held_out_auc_from_non_input_information": shortcuts, "possible_unlabelled_vulnerable_backgrounds": contamination,
        "saved_score_reproduction": reproduced, "model_seed_variation": seeds, "learning_curve": curve,
        "learning_curve_note": "Each area trains on random subsets. Repeats show subset and model-seed variation; at 100%, only the seed changes. They use the same held-out areas, so they "
                               "are not confidence intervals. The curve cannot show the effect of a different data source.",
        "input_sha256": {"dataset_csv_private": sha256(PRIVATE / "dataset.csv"), "points_csv_private": sha256(PRIVATE / "points.csv"),
                         "code": sha256(ROOT / "scripts/dataset_audit.py")},
    }
    (OUTPUT / "dataset_audit.json").write_text(json.dumps(report, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("structure", "location_recording", "balance_standardised_mean_difference",
                                             "held_out_auc_from_non_input_information", "possible_unlabelled_vulnerable_backgrounds")}, indent=1))


if __name__ == "__main__":
    main()
