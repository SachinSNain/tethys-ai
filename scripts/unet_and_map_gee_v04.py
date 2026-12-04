"""v0.4 follow-up: rerun the U-Net, and draw a city map from the 36-feature Random Forest.

    python -m scripts.unet_and_map_gee_v04

Needs the friend's v0.3 raster stack in data/raw/benchmark_2015_2021/v0.3/ and the Earth Engine
layers. Same rows and splits as scripts.benchmark_gee_2015_2021. The U-Net is first rerun on the
friend's 9 maps as a check against the saved v0.3 score, then on all 36 maps.

The map shows similarity to listed vulnerable places. It is not a flood probability or forecast.
Earlier results.json files are left unchanged.
"""

import json
import time

import numpy as np
import pandas as pd
import rasterio
import torch
from rasterio.features import rasterize
from shapely.geometry import shape
import shapely
from pyproj import Transformer

from scripts import benchmark_gee_2015_2021 as gee
from scripts import hotspot_benchmark as modeling
from scripts.benchmark_2015_2021 import settings
from scripts.benchmark_kabir_2015_2021 import KEYS, paired_block_draws
from scripts.protocol_v2 import PRIVATE, ROOT, sha256

STACK = gee.DATASET.parent
OUT = gee.OUT
WARDS = ROOT / "runs/ward_analysis/v0.3/ward_inputs.geojson"
HIGH, MEDIUM = 0.10, 0.20


def main():
    torch.set_num_threads(4)
    torch.use_deterministic_algorithms(True)
    t0 = time.time()
    v03 = json.loads(gee.V03.read_text(encoding="utf-8"))
    manifest = json.loads((STACK / "feature_manifest.json").read_text(encoding="utf-8"))
    for name in ("predictors_30m.tif", "valid_mask_30m.tif", "dataset.csv"):
        if sha256(STACK / name) != manifest["files"][name]:
            raise ValueError(f"{name} differs from the v0.3 manifest")
    base_names, base_cube, mask, profile = modeling.load_stack(STACK)
    assert base_names == gee.BASE
    gee_names, gee_cube, _, transform, _, gee_sha = gee.load_gee()
    assert transform == profile["transform"]
    names36 = base_names + gee_names
    cube36 = np.concatenate([base_cube, gee_cube])
    cube36[:, ~mask] = np.nan

    table = pd.read_csv(gee.DATASET)
    points = pd.read_csv(PRIVATE / "points.csv")
    cells = gee.row_cells(table, points, transform)
    splits = gee.splits_for(table, cells, mask, transform, settings(base_names)["folds"]["purge_chebyshev_m"])
    full = pd.read_csv(gee.DATA / "dataset.csv")
    pd.testing.assert_frame_equal(full[KEYS], table[KEYS])

    frozen = table.cohort_partition.eq("frozen_v0.2").to_numpy()
    predictions = table.loc[frozen, KEYS].reset_index(drop=True)
    with_cells = table.assign(cells=cells)
    y = table.y.to_numpy()
    metrics = {}
    for variant, names, cube in (("v0.3_maps", base_names, base_cube), ("plus_all_gee", names36, cube36)):
        cfg = settings(names)
        scene = modeling.Scene.__new__(modeling.Scene)
        scene.names, scene.cube, scene.config = names, cube, cfg
        patches = modeling.Patches(scene, cfg["support"]["radius_m"])
        for fold, (train, test, _) in splits.items():
            score, _fit = modeling.fit_predict("hydro_unet", scene, with_cells, None, train, test, patches, cfg)
            key = f"{variant}__hydro_unet"
            predictions.loc[np.searchsorted(np.flatnonzero(frozen), test), key] = score
            metrics.setdefault(key, []).append({"fold": fold, **modeling.fold_metrics(y[test], score)})
            print(f"U-Net {variant}: area {fold + 1}/6 done ({time.time() - t0:.0f}s)", flush=True)
        del patches

    seed = settings(base_names)["seed"]
    draws = paired_block_draws(predictions, list(metrics), seed)
    scores = {k: {"ap": float(np.mean([v["average_precision"] for v in vs])),
                  "auc": float(np.mean([v["roc_auc"] for v in vs])),
                  "ap_95ci": modeling.interval(draws[k][:, 0]), "auc_95ci": modeling.interval(draws[k][:, 1]),
                  "by_fold": vs} for k, vs in metrics.items()}
    a, b = "plus_all_gee__hydro_unet", "v0.3_maps__hydro_unet"
    delta = draws[a] - draws[b]
    saved = v03["scores"]["hydro_unet"]
    report = {
        "version": "benchmark-2015-2021-gee-v0.4-unet",
        "status": "Exploratory follow-up to v0.4, run after the friend's raster stack arrived",
        "check_against_saved_v0.3": {"rerun_auc": round(scores[b]["auc"], 4), "saved_auc": round(saved["auc"], 4),
                                     "rerun_ap": round(scores[b]["ap"], 4), "saved_ap": round(saved["ap"], 4)},
        "scores": scores,
        "difference_36_minus_9_maps": {"auc": scores[a]["auc"] - scores[b]["auc"], "ap": scores[a]["ap"] - scores[b]["ap"],
                                       "auc_95ci": modeling.interval(delta[:, 1]), "ap_95ci": modeling.interval(delta[:, 0])},
        "reproduction": {"stack_sha256": sha256(STACK / "predictors_30m.tif"), "gee_manifest_sha256": gee_sha,
                         "torch_version": str(torch.__version__)},
    }
    (OUT / "results_unet.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    predictions.to_csv(gee.DATA / "held_out_predictions_unet.csv", index=False, lineterminator="\n")
    print(json.dumps(report["check_against_saved_v0.3"]))
    for k, s in scores.items():
        print(k, f"AUC {s['auc']:.4f} AP {s['ap']:.4f}")
    print("difference", report["difference_36_minus_9_maps"], flush=True)

    # ---- City map from the 36-feature Random Forest, fitted on all 736 rows -----------------
    cfg = settings(names36)
    model = modeling.fit_tabular("random_forest", full[names36].to_numpy(dtype="float32"), y, names36, cfg)
    radius = cfg["support"]["radius_m"]
    # Same support as training: friend layers use their own mask; Earth Engine layers average every finite cell.
    focal = np.concatenate([modeling.focal_mean(base_cube, mask, radius),
                            modeling.focal_mean(gee_cube, np.ones(mask.shape, bool), radius)])
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    features = json.loads(WARDS.read_text(encoding="utf-8"))["features"]
    shapes = [shapely.make_valid(shapely.transform(shape(f["geometry"]),
              lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1])))) for f in features]
    ward = rasterize([(g, i + 1) for i, g in enumerate(shapes)], out_shape=mask.shape, transform=transform, dtype="int16")
    inside = mask & (ward > 0)
    rows, cols = np.nonzero(inside)
    score = np.full(mask.shape, np.nan, dtype="float32")
    for s in range(0, len(rows), 200000):
        r, c = rows[s:s + 200000], cols[s:s + 200000]
        score[r, c] = model(focal[:, r, c].T)
    values = score[inside]
    high_cut, medium_cut = np.quantile(values, [1 - HIGH, 1 - HIGH - MEDIUM])
    classes = np.zeros(mask.shape, dtype="uint8")
    classes[inside] = 1
    classes[inside & (score >= medium_cut)] = 2
    classes[inside & (score >= high_cut)] = 3
    tags = {"STATUS": "Exploratory similarity to listed vulnerable places; not flood probability",
            "VERSION": "benchmark-2015-2021-gee-v0.4", "MODEL": "random_forest, 36 features",
            "CLASSES": "1 low, 2 medium (next 20%), 3 high (top 10% of ward cells)"}
    for name, array, dtype, nodata in (("susceptibility_score.tif", np.where(inside, score, -9999), "float32", -9999),
                                       ("susceptibility_class.tif", classes, "uint8", 0)):
        out = {**profile, "count": 1, "dtype": dtype, "nodata": nodata, "compress": "deflate"}
        out.pop("predictor", None)
        with rasterio.open(OUT / name, "w", **out) as dst:
            dst.write(array.astype(dtype), 1)
            dst.update_tags(**tags)
    records = []
    for i, f in enumerate(features):
        cell = inside & (ward == i + 1)
        n = int(cell.sum())
        records.append({"ward_key": f["properties"]["ward_key"], "corporation": f["properties"].get("corporation"),
                        "ward_id": f["properties"].get("ward_id"), "ward_name": f["properties"].get("ward_name_source"),
                        "scored_cells": n, "mean_relative_score": round(float(score[cell].mean()), 5) if n else None,
                        "high_class_share": round(float((classes[cell] == 3).mean()), 5) if n else None})
    pd.DataFrame(records).to_csv(OUT / "ward_susceptibility.csv", index=False, lineterminator="\n")
    (OUT / "map_manifest.json").write_text(json.dumps({
        "model": "random_forest", "features": names36, "trained_rows": int(len(full)), "ward_cells_scored": int(inside.sum()),
        "meaning": tags["STATUS"], "high_cut": float(high_cut), "medium_cut": float(medium_cut), "wards": len(records),
        "files": {n: sha256(OUT / n) for n in ("susceptibility_score.tif", "susceptibility_class.tif", "ward_susceptibility.csv")}},
        indent=1) + "\n", encoding="utf-8")
    print(f"map: {int(inside.sum()):,} ward cells scored, {len(records)} wards; total {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
