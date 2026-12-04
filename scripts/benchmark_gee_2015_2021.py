"""v0.4: add the Earth Engine layers to the friend's v0.3 benchmark and compare on identical rows.

    python -m scripts.benchmark_gee_2015_2021

Uses the v0.3 dataset unchanged (data/raw/benchmark_2015_2021/v0.3/dataset.csv): the same 736
rows, test areas, 1.2 km gap, expansion rule, model settings and paired block bootstrap. The
Earth Engine layers come from scripts.gee_features_2015_2021. Each new feature is the mean over
valid 30 m cells within the same 100 m support used for the other features.

First it reruns v0.3's own nine features as a check: the tabular scores should match the saved v0.3
results. Then it adds all new features, and each group of them on its own, and compares every
variant with v0.3 on the same held-out rows.

The U-Net is not rerun: it needs the friend's raster stack, which is not in this workspace.
Labels are BBMP-listed places versus backgrounds with unknown flood status, not confirmed floods.
"""

import json
import time

import numpy as np
import pandas as pd
import rasterio
import torch

from scripts import hotspot_benchmark as modeling
from scripts.benchmark_2015_2021 import settings
from scripts.benchmark_kabir_2015_2021 import BOOTSTRAP_REPEATS, KEYS, paired_block_draws
from scripts.protocol_v2 import CONFIG, PRIVATE, ROOT, purge, sha256

DATASET = ROOT / "data/raw/benchmark_2015_2021/v0.3/dataset.csv"
V03 = ROOT / "runs/benchmark_2015_2021/v0.3/results.json"
GEE = ROOT / "data/raw/gee_2015_2021/v0.1"
MASK = ROOT / "runs/phase2/v0.3/valid_mask_30m.tif"
DATA = ROOT / "data/raw/benchmark_2015_2021/v0.4"
OUT = ROOT / "runs/benchmark_2015_2021/v0.4"
BASE = ["ndvi", "ndbi", "mndwi", "built_up", "worldcover_water_distance", "mean_estimated_drain_distance_m",
        "mean_taluk_annual_rain_mm", "mean_taluk_swm_rain_mm", "mean_estimated_major_drain_distance_m"]
MODELS = ["logistic_regression", "random_forest", "xgboost", "ft_transformer"]
SKIP = {"alos_landform_class"}  # a class code; averaging it over the support has no meaning
GROUPS = ["chirps", "imerg", "terrain", "water", "urban", "soil"]
CELL = 30.0


def load_gee():
    manifest = json.loads((GEE / "manifest.json").read_text(encoding="utf-8"))
    names, bands, groups = [], [], {}
    for name, layer in manifest["layers"].items():
        if name in SKIP:
            continue
        path = ROOT / layer["file"]
        if sha256(path) != layer["sha256"]:
            raise ValueError(f"Earth Engine layer changed since export: {name}")
        with rasterio.open(path) as src:
            band = src.read(1).astype("float32")
            band[band == src.nodata] = np.nan
            transform = src.transform
        names.append(name)
        bands.append(band)
        groups.setdefault(layer["group"], []).append(name)
    with rasterio.open(MASK) as src:
        valid = src.read(1) == 1
    return names, np.stack(bands), valid, transform, groups, sha256(GEE / "manifest.json")


def row_cells(table, points, transform):
    """Grid cells of each row's support, rebuilt as the original scripts made them."""
    to_cell = lambda x, y: (int((transform.f - y) // CELL), int((x - transform.c) // CELL))
    used = points[points.status.eq("used")]
    by_place = {p: [to_cell(x, y) for x, y in zip(g.x, g.y)] for p, g in used.groupby("place_id")}
    cells = []
    for row in table.itertuples(index=False):
        if row.role == "background":
            cells.append([tuple(map(int, row.row_id.split("-")[1:]))])
        elif row.cohort_partition == "frozen_v0.2":
            cells.append(by_place[row.row_id])
        else:
            cells.append([to_cell(row.x, row.y_m)])
    return cells


def splits_for(table, cells, valid, transform, gap):
    """Match benchmark_2015_2021.same_support_split and the v0.3 expansion rule."""
    centre = lambda rc: np.column_stack([transform.c + (rc[:, 1] + 0.5) * CELL, transform.f - (rc[:, 0] + 0.5) * CELL])
    frozen = np.flatnonzero(table.cohort_partition.eq("frozen_v0.2"))
    expanded = np.flatnonzero(table.cohort_partition.eq("expansion"))
    xy = table[["x", "y_m"]].to_numpy()
    out = {}
    for fold in sorted(table.fold.unique()):
        test = frozen[table.fold.to_numpy()[frozen] == fold]
        pool = frozen[table.fold.to_numpy()[frozen] != fold]
        pool = pool[purge(xy[pool], xy[test], gap)]
        held = centre(np.array([c for i in test for c in cells[i]]))
        keep = [purge(centre(np.array(cells[i])), held, gap).all() for i in pool]
        train = pool[np.asarray(keep, bool)]
        cand = expanded[table.fold.to_numpy()[expanded] != fold]
        first = centre(np.array([cells[i][0] for i in cand]))
        ok = purge(first, held, gap) & purge(xy[cand], xy[test], gap)
        out[int(fold)] = (np.concatenate([train, cand[ok]]), test, len(train))
    return out


def main():
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    t0 = time.time()
    table = pd.read_csv(DATASET)
    v03 = json.loads(V03.read_text(encoding="utf-8"))
    if sha256(DATASET) != v03["reproduction"]["dataset_sha256"]:
        raise ValueError("dataset.csv is not the saved v0.3 dataset")
    points = pd.read_csv(PRIVATE / "points.csv")
    names, cube, valid, transform, groups, gee_manifest_sha = load_gee()
    cells = row_cells(table, points, transform)
    config = settings(BASE)
    radius = config["support"]["radius_m"]
    # Layers are NaN outside the v0.3 mask, so this is the mean of valid cells within the support,
    # even where the centre cell itself is outside the mask (2 of 736 rows).
    focal = modeling.focal_mean(cube, np.ones(valid.shape, bool), radius)
    centre_outside = int(sum(not any(valid[r, c] for r, c in cs) for cs in cells))
    new = np.stack([np.nanmean([focal[:, r, c] for r, c in cs], axis=0) for cs in cells]).astype("float32")
    gee = pd.DataFrame(new, columns=names)
    missing = gee.isna().sum()
    print(f"{len(table)} rows; {len(names)} Earth Engine features; rows missing a value: {missing[missing > 0].to_dict()}", flush=True)

    splits = splits_for(table, cells, valid, transform, config["folds"]["purge_chebyshev_m"])
    for fold, (train, test, original) in splits.items():
        saved = v03["training_by_fold"][str(fold)]
        if (original, len(train), len(test)) != (saved["original_train"], saved["total_train"], saved["original_held_out"]):
            raise ValueError(f"Area {fold}: split does not match v0.3 ({original}, {len(train)}, {len(test)}) vs {saved}")
    print("Splits match v0.3 in all six areas.", flush=True)

    full = pd.concat([table, gee], axis=1)
    variants = {"v0.3_features": BASE, "plus_all_gee": BASE + names}
    variants.update({f"plus_{g}": BASE + groups[g] for g in GROUPS if g in groups})
    frozen = table.cohort_partition.eq("frozen_v0.2").to_numpy()
    predictions = table.loc[frozen, KEYS].reset_index(drop=True)
    metrics = {}
    y = full.y.to_numpy()
    for variant, cols in variants.items():
        cfg = settings(cols)
        X = full[cols].to_numpy(dtype="float32")
        for fold, (train, test, _) in splits.items():
            for model in MODELS:
                if model == "ft_transformer":
                    score = modeling.fit_ft(X[train], y[train], cols, cfg)(X[test])
                else:
                    score = modeling.fit_tabular(model, X[train], y[train], cols, cfg)(X[test])
                key = f"{variant}__{model}"
                rows = np.searchsorted(np.flatnonzero(frozen), test)
                predictions.loc[rows, key] = score
                metrics.setdefault(key, []).append({"fold": fold, **modeling.fold_metrics(y[test], score)})
        print(f"{variant}: done ({time.time() - t0:.0f}s)", flush=True)
    if predictions.isna().any().any():
        raise ValueError("A held-out score is missing")

    draws = paired_block_draws(predictions, list(metrics), config["seed"])
    scores, diffs, check = {}, {}, {}
    for key, values in metrics.items():
        scores[key] = {"ap": float(np.mean([v["average_precision"] for v in values])),
                       "auc": float(np.mean([v["roc_auc"] for v in values])),
                       "ap_95ci": modeling.interval(draws[key][:, 0]), "auc_95ci": modeling.interval(draws[key][:, 1]),
                       "by_fold": values}
    for model in MODELS:
        base = f"v0.3_features__{model}"
        saved = v03["scores"][model]
        check[model] = {"rerun_ap": round(scores[base]["ap"], 4), "saved_ap": round(saved["ap"], 4),
                        "rerun_auc": round(scores[base]["auc"], 4), "saved_auc": round(saved["auc"], 4)}
        for variant in variants:
            if variant == "v0.3_features":
                continue
            key = f"{variant}__{model}"
            delta = draws[key] - draws[base]
            diffs[key] = {"ap": scores[key]["ap"] - scores[base]["ap"], "auc": scores[key]["auc"] - scores[base]["auc"],
                          "ap_95ci": modeling.interval(delta[:, 0]), "auc_95ci": modeling.interval(delta[:, 1])}

    DATA.mkdir(parents=True, exist_ok=True)
    data_path, pred_path = DATA / "dataset.csv", DATA / "held_out_predictions.csv"
    full.to_csv(data_path, index=False, lineterminator="\n")
    predictions.to_csv(pred_path, index=False, lineterminator="\n")
    report = {
        "version": "benchmark-2015-2021-gee-v0.4",
        "status": "Exploratory. Same rows, splits and settings as v0.3, with Earth Engine features added",
        "label_meaning": "BBMP 2020-21 and KSNDMC 2018 listed places versus backgrounds with unknown flood status. Not confirmed floods",
        "counts": {"rows": int(len(table)), "evaluated": {k: int(v) for k, v in table.loc[frozen, "role"].value_counts().items()},
                   "features_v0.3": len(BASE), "features_added": len(names)},
        "feature_groups": groups, "left_out": sorted(SKIP),
        "not_rerun": "hydro_unet needs the friend's raster stack, which is not in this workspace",
        "support": f"Mean over valid 30 m cells within {radius} m, as for the v0.3 features",
        "rows_with_centre_outside_v0.3_mask": centre_outside,
        "rerun_check_against_saved_v0.3": check,
        "scores": scores, "paired_differences_from_v0.3_features": diffs,
        "bootstrap_repeats": BOOTSTRAP_REPEATS,
        "reproduction": {"v0.3_dataset_sha256": sha256(DATASET), "points_sha256": sha256(PRIVATE / "points.csv"),
                         "gee_manifest_sha256": gee_manifest_sha, "settings_sha256": sha256(CONFIG),
                         "dataset_sha256": sha256(data_path), "predictions_sha256": sha256(pred_path),
                         "torch_version": str(torch.__version__)},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(check, indent=1))
    for variant in variants:
        print(variant.ljust(16), " | ".join(f"{m[:6]} AUC {scores[f'{variant}__{m}']['auc']:.3f} AP {scores[f'{variant}__{m}']['ap']:.3f}" for m in MODELS))
    print(f"total {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
