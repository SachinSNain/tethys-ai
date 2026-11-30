"""Run the Protocol v2 comparison: python -m scripts.hotspot_benchmark [--skip-neural] [--skip-sensitivity]

Needs the v0.3 stack (scripts.rebuild_predictors_v03) and hotspot files (scripts.hotspot_inventory).
Each place is scored by models trained in other areas. Training rows within the purge distance of
any evaluation row are removed, so U-Net input patches cannot overlap. Verified sites are never
trained on. They are scored by their own area's held-out model. May 2025 evidence is never read.

Settings are fixed in configs/protocol_v2.json; there is no tuning. Scores are relative, not flood
probabilities. Results stay provisional until the team approves the protocol and the audit passes.
"""

import argparse
import csv
import json
import time
from collections import Counter

import numpy as np
import pandas as pd
import rasterio
import shapely
import torch
from pyproj import Transformer
from rasterio.features import rasterize
from scipy.ndimage import convolve, distance_transform_edt
from shapely.geometry import shape
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, cohen_kappa_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import DMatrix, XGBClassifier

from scripts.neural_models import FTTransformer, HydroUNet, NumericTransform, weighted_bce
from scripts.protocol_v2 import CONFIG, OUTPUT, ROOT, block_of, fold_of, load_config, purge, sha256, verified_sites

CELL = 30
TABULAR = ("logistic_regression", "random_forest", "xgboost")
NEURAL = ("ft_transformer", "hydro_unet")
BASELINES = {"baseline_built_up": ("built_up", 1), "baseline_low_ground": ("tpi_90m", -1),
             "baseline_near_lake": ("water_distance", -1)}
ROAD_CACHE = ROOT / "data/raw/phase2/v02/roads_2021_v03_grid.npz"


# --- Inputs -------------------------------------------------------------------------------------

def load_stack(folder):
    manifest = json.loads((folder / "feature_manifest.json").read_text(encoding="utf-8"))
    with rasterio.open(folder / "predictors_30m.tif") as source:
        cube, profile, nodata = source.read().astype("float32"), source.profile, source.nodata
        if list(source.descriptions) != manifest["feature_names"]:
            raise SystemExit("Stack bands do not match the manifest order")
    with rasterio.open(folder / "valid_mask_30m.tif") as source:
        valid = source.read(1) == 1
    cube[:, ~valid] = np.nan
    cube[cube == nodata] = np.nan
    return manifest["feature_names"], cube, valid, profile


def road_distances(profile, shape_):
    """Distance in metres from each cell to any 2021 road and to a major road."""
    if ROAD_CACHE.exists():
        with np.load(ROAD_CACHE) as data:
            if data["any_road"].shape == shape_:
                return data["any_road"], data["major_road"]
    from scripts.benchmark_dry_run import roads
    print("reading dated 2021 roads (a few minutes)", flush=True)
    t, (h, w) = profile["transform"], shape_
    lines = roads((t.c, t.f - h * CELL, t.c + w * CELL, t.f))
    out = []
    for keep in (lambda kind: True, lambda kind: kind == "major_road"):
        burned = rasterize([(line, 1) for line, kind in lines if keep(kind)], out_shape=shape_, transform=t,
                           dtype="uint8", all_touched=True)
        out.append((distance_transform_edt(burned == 0) * CELL).astype("float32"))
    ROAD_CACHE.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(ROAD_CACHE, any_road=out[0], major_road=out[1])
    return out


def disk(radius_m):
    """Offsets of cells whose centres are within radius_m of the centre cell."""
    n = int(radius_m // CELL)
    r, c = np.mgrid[-n:n + 1, -n:n + 1]
    return np.hypot(r, c) * CELL <= radius_m


def focal_mean(cube, valid, radius_m):
    """Mean of finite values around each cell, so every kind of point uses the same support."""
    kernel = disk(radius_m).astype("float32")
    out = np.full_like(cube, np.nan)
    for i, band in enumerate(cube):
        finite = np.isfinite(band)
        count = convolve(finite.astype("float32"), kernel, mode="constant")
        total = convolve(np.where(finite, band, 0).astype("float32"), kernel, mode="constant")
        out[i] = np.where(valid & (count > 0.5), total / np.maximum(count, 1), np.nan)
    return out


class Scene:
    def __init__(self, config):
        self.config = config
        self.names, self.cube, self.valid, self.profile = load_stack(ROOT / config["inputs"]["stack"])
        self.t = self.profile["transform"]
        self.any_road, self.major_road = road_distances(self.profile, self.valid.shape)
        to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
        wards = json.loads((ROOT / config["inputs"]["wards"]).read_text(encoding="utf-8"))["features"]
        self.wards = [(f["properties"], shapely.make_valid(shapely.transform(
            shape(f["geometry"]), lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1]))))) for f in wards]
        in_wards = rasterize([(g, 1) for _, g in self.wards], out_shape=self.valid.shape, transform=self.t, dtype="uint8") == 1
        water = self.cube[self.names.index("water_distance")]
        self.domain = (self.valid & in_wards & (water > 0)
                       & (self.any_road <= config["backgrounds"]["max_road_distance_m"]))
        self.verified = verified_sites(ROOT / config["inputs"]["verified_inventory"])
        self.folds = json.loads((OUTPUT / "folds.json").read_text(encoding="utf-8"))
        self._focal = {}

    def focal(self, radius):
        if radius not in self._focal:
            self._focal.clear()  # keep one radius in memory
            self._focal[radius] = focal_mean(self.cube, self.valid, radius)
        return self._focal[radius]

    def cell(self, x, y):
        return int((self.t.f - y) // CELL), int((x - self.t.c) // CELL)

    def centre(self, rows, cols):
        return np.column_stack([self.t.c + (np.asarray(cols) + 0.5) * CELL, self.t.f - (np.asarray(rows) + 0.5) * CELL])


# --- Cohort -------------------------------------------------------------------------------------

def sample_backgrounds(pool, pool_xy, strata, needed, avoid, spacing, rng):
    """Random cells that match `needed` per stratum and are at least `spacing` from `avoid` and each other."""
    avoid = np.asarray(avoid, float).reshape(-1, 2)
    chosen, shortfall = [], {}
    for stratum in sorted(needed):
        options, got = np.flatnonzero(strata == stratum), 0
        for i in rng.permutation(options):
            if got == needed[stratum]:
                break
            if len(avoid) and np.hypot(*(avoid - pool_xy[i]).T).min() < spacing:
                continue
            avoid = np.vstack([avoid, pool_xy[i]])
            chosen.append(i)
            got += 1
        if got < needed[stratum]:
            shortfall[str(stratum)] = needed[stratum] - got
    return pool[chosen], shortfall


def build_cohort(scene, hotspots, radius, matched=True, keep=lambda r: True, avoid_low_lying=False):
    """One row per place, background or verified site. `role` controls how each row is used."""
    config, bg = scene.config, scene.config["backgrounds"]
    focal = scene.focal(radius)
    built = focal[scene.names.index("built_up")]
    edges = bg["built_up_bin_edges"]

    def stratum(rows, cols):
        if not matched:
            return np.zeros(len(rows), int)
        major = scene.major_road[rows, cols] <= bg["major_road_within_m"]
        return np.digitize(np.nan_to_num(built[rows, cols]), edges) * 2 + major

    rows = []
    development = hotspots[(hotspots.role == "development") & hotspots.apply(keep, axis=1)]
    for place, group in development.groupby("place_id", sort=True):
        cells = [c for c in (scene.cell(x, y) for x, y in zip(group.x, group.y)) if scene.valid[c]]
        if cells:
            rows.append({"row_id": place, "role": "hotspot", "y": 1, "x": group.x.mean(), "y_m": group.y.mean(),
                         "cells": cells, "fold": int(group.fold.iloc[0])})
    for site, (x, y) in scene.verified.items():
        if not scene.valid[scene.cell(x, y)]:
            raise SystemExit(f"{site} has no valid predictors")
        rows.append({"row_id": site, "role": "verified", "y": 1, "x": x, "y_m": y, "cells": [scene.cell(x, y)],
                     "fold": int(fold_of([(x, y)], scene.folds)[0])})

    # Keep backgrounds away from every included-list hotspot and verified site, even unused ones.
    blocked = np.ones(scene.valid.shape, bool)
    exclusions = [tuple(p) for p in hotspots[["x", "y"]].to_numpy()] + list(scene.verified.values())
    if avoid_low_lying:
        table = pd.read_csv(ROOT / config["inputs"]["official_points"])
        exclusions += [tuple(p) for p in table[table.source_list == "low_lying"][["x", "y"]].to_numpy()]
    for x, y in exclusions:
        blocked[scene.cell(x, y)] = False
    # One extra cell covers the offset between a point and its cell centre.
    far = distance_transform_edt(blocked) * CELL >= bg["min_distance_to_positive_or_verified_m"] + CELL
    pool = np.column_stack(np.nonzero(scene.domain & far if matched else scene.valid & far))
    pool_xy = scene.centre(pool[:, 0], pool[:, 1])
    pool_fold, pool_stratum = fold_of(pool_xy, scene.folds), stratum(pool[:, 0], pool[:, 1])
    rng, shortfalls, taken = np.random.default_rng(config["seed"]), {}, []
    for role, source, ratio in (("background", "hotspot", bg["per_positive"]),
                                ("verified_background", "verified", bg["per_verified_site"])):
        for fold in sorted({r["fold"] for r in rows if r["role"] == source}):
            positives = [r for r in rows if r["role"] == source and r["fold"] == fold]
            main_cells = np.array([r["cells"][0] for r in positives])
            needed = {int(k): v * ratio for k, v in Counter(stratum(main_cells[:, 0], main_cells[:, 1]).tolist()).items()}
            inside = np.flatnonzero(pool_fold == fold)
            cells, short = sample_backgrounds(pool[inside], pool_xy[inside], pool_stratum[inside], needed, taken,
                                              bg["min_spacing_m"], rng)
            if short:
                shortfalls[f"{role}:fold_{fold}"] = short
            xy = scene.centre(cells[:, 0], cells[:, 1])
            taken += [tuple(p) for p in xy]
            rows += [{"row_id": f"BG-{r}-{c}", "role": role, "y": 0, "x": x, "y_m": y, "cells": [(int(r), int(c))], "fold": fold}
                     for (r, c), (x, y) in zip(cells, xy)]
    table = pd.DataFrame(rows)
    table["block_id"] = [block_of(x, y, config["folds"]["block_m"]) for x, y in zip(table.x, table.y_m)]
    features = np.stack([np.nanmean([focal[:, r, c] for r, c in cells], axis=0) for cells in table.cells]).astype("float32")
    return table, features, shortfalls


def split(table, fold, config):
    """Training and evaluation row numbers for one held-out area."""
    xy = table[["x", "y_m"]].to_numpy()
    evaluation = np.flatnonzero(table.fold == fold)
    candidates = np.flatnonzero((table.fold != fold) & table.role.isin(["hotspot", "background"]))
    return candidates[purge(xy[candidates], xy[evaluation], config["folds"]["purge_chebyshev_m"])], evaluation


# --- Models -------------------------------------------------------------------------------------

def fit_tabular(name, X, y, names, config):
    p, seed = config["models"][name], config["seed"]
    median = np.nanmedian(X, axis=0)
    fill = lambda A: np.where(np.isfinite(A), A, median)
    columns = [names.index(n) for n in p["features"]] if name == "logistic_regression" else list(range(len(names)))
    if name == "logistic_regression":
        model = make_pipeline(StandardScaler(), LogisticRegression(C=p["C"], class_weight="balanced", max_iter=2000, random_state=seed))
    elif name == "random_forest":
        model = RandomForestClassifier(n_estimators=p["n_estimators"], min_samples_leaf=p["min_samples_leaf"],
                                       max_features=p["max_features"], class_weight="balanced", n_jobs=-1, random_state=seed)
    else:
        model = XGBClassifier(**p, objective="binary:logistic", tree_method="hist", random_state=seed, n_jobs=4,
                              scale_pos_weight=float((y == 0).sum() / (y == 1).sum()))
    model.fit(fill(X)[:, columns], y)
    predict = lambda A: model.predict_proba(fill(A)[:, columns])[:, 1]
    predict.model, predict.fill = model, fill
    return predict


def fit_ft(X, y, names, config):
    p = config["models"]["ft_transformer"]
    torch.manual_seed(config["seed"])
    rows, target = torch.tensor(X), torch.tensor(y, dtype=torch.float32)
    transform = NumericTransform.fit(rows, names)
    model, inputs = FTTransformer(len(names)), transform.apply(rows, names)
    weight = torch.where(target == 1, (target == 0).sum() / (target == 1).sum(), torch.tensor(1.0))
    optimiser = torch.optim.AdamW(model.parameters(), lr=p["lr"], weight_decay=p["weight_decay"])
    for _ in range(p["epochs"]):
        for batch in torch.randperm(len(inputs)).split(p["batch_size"]):
            loss = weighted_bce(model(inputs[batch]), target[batch], weight[batch])
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
    model.eval()

    def predict(A):
        with torch.no_grad():
            return np.concatenate([torch.sigmoid(model(transform.apply(b, names))).numpy()
                                   for b in torch.tensor(np.asarray(A, "float32")).split(65536)])
    return predict


class Patches:
    """Square input patches. Each place's target is the cells in its support, never unknown pixels."""

    def __init__(self, scene, radius):
        self.size = scene.config["models"]["hydro_unet"]["patch_cells"]
        half = self.size // 2
        self.cube = np.pad(scene.cube, ((0, 0), (half, half), (half, half)), constant_values=np.nan)
        self.support = np.zeros((self.size, self.size), bool)
        d = disk(radius)
        n = d.shape[0] // 2
        self.support[half - n:half + n + 1, half - n:half + n + 1] = d

    def get(self, cells):
        # Padding shifts a cell by half a patch, so the cell ends up at index size // 2.
        return np.stack([self.cube[:, r:r + self.size, c:c + self.size] for r, c in cells])


def fit_unet(patches, table, train, names, config):
    """Fit on training patches only. Medians and scales come from those patches too."""
    p = config["models"]["hydro_unet"]
    torch.manual_seed(config["seed"])
    rng = np.random.default_rng(config["seed"])
    cells = [table.cells.iloc[i][0] for i in train]
    y = table.y.to_numpy()[train]
    raw = patches.get(cells)
    flat = np.moveaxis(raw, 1, 0).reshape(raw.shape[1], -1)
    low, median, high = np.nanquantile(flat, [0.25, 0.5, 0.75], axis=1)
    scale = np.where(high > low, high - low, 1)

    def prepare(A):
        A = np.where(np.isfinite(A), A, median[None, :, None, None])
        return ((A - median[None, :, None, None]) / scale[None, :, None, None]).astype("float32")

    X, support = prepare(raw), torch.tensor(patches.support)
    positive_weight = float((y == 0).sum() / (y == 1).sum())
    model = HydroUNet(len(names), [names.index(n) for n in p["priors"]], width=p["width"])
    optimiser = torch.optim.AdamW(model.parameters(), lr=p["lr"], weight_decay=p["weight_decay"])
    for _ in range(p["epochs"]):
        order = rng.permutation(len(X))
        for start in range(0, len(order), p["batch_size"]):
            i = order[start:start + p["batch_size"]]
            turns, flip = int(rng.integers(4)), bool(rng.integers(2))
            batch = np.rot90(X[i], turns, (2, 3))
            mask = torch.rot90(support, turns, (0, 1))
            if flip:
                batch, mask = batch[..., ::-1], mask.flip(1)
            label = torch.tensor(y[i])[:, None, None].expand(-1, patches.size, patches.size)
            target = torch.where(mask[None], label, torch.tensor(-1))
            weight = torch.where(target == 1, positive_weight, 1.0)
            loss = weighted_bce(model(torch.tensor(batch.copy())), target, weight)
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
    model.eval()

    def predict_raw(A):
        out = []
        with torch.no_grad():
            for start in range(0, len(A), 64):
                scores = torch.sigmoid(model(torch.tensor(prepare(A[start:start + 64]))))
                out.append(scores[:, support].mean(dim=1).numpy())
        return np.concatenate(out)

    predict_raw.model, predict_raw.prepare, predict_raw.support = model, prepare, support
    return predict_raw


def grad_cam(predict, raw):
    """Grad-CAM for the mean support logit, at the last decoder block. Returns one map per patch."""
    store = {}
    layer = predict.model.fine_decoder
    hooks = [layer.register_forward_hook(lambda m, i, o: store.__setitem__("a", o)),
             layer.register_full_backward_hook(lambda m, gi, go: store.__setitem__("g", go[0]))]
    try:
        logits = predict.model(torch.tensor(predict.prepare(raw)))
        predict.model.zero_grad()
        logits[:, predict.support].mean(dim=1).sum().backward()
        cam = torch.relu((store["g"].mean(dim=(2, 3), keepdim=True) * store["a"]).sum(dim=1)).detach().numpy()
    finally:
        for hook in hooks:
            hook.remove()
    total = cam.sum(axis=(1, 2), keepdims=True)
    return np.divide(cam, total, out=np.zeros_like(cam), where=total > 0)


def fit_predict(name, scene, table, X, train, rows, patches, config):
    """Fit one model on `train` and score `rows`. Returns the scores and fitted predictor."""
    y = table.y.to_numpy()
    if name == "hydro_unet":
        predict = fit_unet(patches, table, train, scene.names, config)
        # A grouped place can have several points. Average their patch scores.
        owners, cells = zip(*[(k, cell) for k, i in enumerate(rows) for cell in table.cells.iloc[i]])
        scores = predict(patches.get(cells))
        return np.array([scores[np.array(owners) == k].mean() for k in range(len(rows))]), predict
    if name == "ft_transformer":
        predict = fit_ft(X[train], y[train], scene.names, config)
    else:
        predict = fit_tabular(name, X[train], y[train], scene.names, config)
    return predict(X[rows]), predict


# --- Metrics ------------------------------------------------------------------------------------

def best_threshold(y, score):
    """Highest threshold with the best F1."""
    options = np.unique(score)
    f1 = [f1_score(y, score >= t, zero_division=0) for t in options]
    return float(options[np.flatnonzero(np.isclose(f1, max(f1)))[-1]])


def fold_metrics(y, score):
    return {"positives": int(y.sum()), "backgrounds": int((1 - y).sum()), "positive_rate": float(y.mean()),
            "average_precision": float(average_precision_score(y, score)), "roc_auc": float(roc_auc_score(y, score))}


def bootstrap(pred, models, repeats, seed):
    """Resample 2 km blocks within each area. Returns the fold-mean AP and AUC for each repeat."""
    rng, draws = np.random.default_rng(seed), {m: [] for m in models}
    data = [g for _, g in pred.groupby("fold", sort=True)]
    grouped = [[g.index[g.block_id == b].to_numpy() for b in sorted(g.block_id.unique())] for g in data]
    y_all = pred.y.to_numpy()
    for _ in range(repeats):
        picks = []
        for blocks in grouped:
            while True:
                idx = np.concatenate([blocks[i] for i in rng.integers(len(blocks), size=len(blocks))])
                if 0 < y_all[idx].sum() < len(idx):
                    picks.append(idx)
                    break
        for m in models:
            s = pred[m].to_numpy()
            draws[m].append((np.mean([average_precision_score(y_all[i], s[i]) for i in picks]),
                             np.mean([roc_auc_score(y_all[i], s[i]) for i in picks])))
    return {m: np.array(v) for m, v in draws.items()}


def interval(values):
    return [round(float(v), 4) for v in np.percentile(values, [2.5, 97.5])]


def verified_check(pred, models, repeats, seed):
    """Rank each verified site against matched backgrounds in its own held-out area.

    Sites in an area with no such backgrounds cannot be ranked. They are left out and counted.
    """
    sites = pred[pred.role == "verified"]
    usable = set(pred[pred.role == "verified_background"].fold)
    missing = sorted(sites[~sites.fold.isin(usable)].row_id)
    sites = sites[sites.fold.isin(usable)]
    if sites.empty:
        raise SystemExit("No verified site has comparison backgrounds in its area")
    result, percentiles = {}, {}
    for m in models:
        values = []
        for _, site in sites.iterrows():
            reference = pred[(pred.role == "verified_background") & (pred.fold == site.fold)][m].to_numpy()
            values.append(float(((reference < site[m]).mean() + 0.5 * (reference == site[m]).mean())))
        values = np.array(values)
        rng = np.random.default_rng(seed)
        boot = [values[rng.integers(len(values), size=len(values))].mean() for _ in range(repeats)]
        result[m] = {"sites": len(values), "sites_without_backgrounds": missing, "mean_rank_share": round(float(values.mean()), 4), "mean_rank_share_95ci": interval(boot),
                     "sites_in_top_quarter": int((values >= 0.75).sum())}
        percentiles[m] = dict(zip(sites.row_id, np.round(values, 4).tolist()))
    return result, percentiles


def select(summary, rule):
    """Choose the simplest eligible model within the margin of the best mean AP."""
    eligible = [m for m in rule["map_eligible"] if m in summary]
    best = max(summary[m]["mean_average_precision"] for m in eligible)
    close = {m for m in eligible if best - summary[m]["mean_average_precision"] <= rule["equivalence_margin"]}
    for tier in rule["simplicity_order"]:
        options = [m for m in tier if m in close]
        if options:
            return max(options, key=lambda m: (summary[m]["mean_average_precision"], summary[m]["mean_roc_auc"], -tier.index(m)))
    raise ValueError("No eligible model")


# --- Runs ---------------------------------------------------------------------------------------

def cross_validate(scene, table, X, models, config, patches=None, thresholds=False, explain=False, log=print):
    """Held-out scores for every row. Thresholds come from a separate inner area, never the outer one."""
    folds = sorted(table.fold.unique())
    pred = table[["row_id", "role", "y", "fold", "block_id"]].copy()
    for m in (*models, *BASELINES):
        pred[m] = np.nan
    decisions, sizes, importance, shap_rows, cams = {m: [] for m in models}, {}, {m: [] for m in models}, [], []
    y = table.y.to_numpy()
    rng = np.random.default_rng(config["seed"])
    for fold in folds:
        train, evaluation = split(table, fold, config)
        sizes[int(fold)] = {"train_hotspots": int(y[train].sum()), "train_backgrounds": int((1 - y[train]).sum()),
                            "evaluation": {k: int(v) for k, v in table.role.iloc[evaluation].value_counts().items()}}
        for b, (feature, sign) in BASELINES.items():
            pred.loc[evaluation, b] = sign * X[evaluation, scene.names.index(feature)]
        main = evaluation[table.role.iloc[evaluation].isin(["hotspot", "background"]).to_numpy()]
        for m in models:
            scores, predict = fit_predict(m, scene, table, X, train, evaluation, patches, config)
            pred.loc[evaluation, m] = scores
            if thresholds:
                inner = folds[(folds.index(fold) + 1) % len(folds)]
                calibrate = train[table.fold.to_numpy()[train] == inner]
                rest = train[table.fold.to_numpy()[train] != inner]
                xy = table[["x", "y_m"]].to_numpy()
                rest = rest[purge(xy[rest], xy[calibrate], config["folds"]["purge_chebyshev_m"])]
                inner_scores, _ = fit_predict(m, scene, table, X, rest, calibrate, patches, config)
                cut = best_threshold(y[calibrate], inner_scores)
                yes = pred.loc[main, m].to_numpy() >= cut
                decisions[m].append({"fold": int(fold), "inner_area": int(inner), "threshold": cut,
                    "f1": f1_score(y[main], yes, zero_division=0), "precision": precision_score(y[main], yes, zero_division=0),
                    "recall": recall_score(y[main], yes, zero_division=0),
                    "specificity_against_background": float((~yes[y[main] == 0]).mean()),
                    "cohen_kappa": cohen_kappa_score(y[main], yes)})
            if explain:
                base = average_precision_score(y[main], pred.loc[main, m])
                raw = patches.get([table.cells.iloc[i][0] for i in main]) if m == "hydro_unet" else None
                if raw is not None:
                    base = average_precision_score(y[main], predict(raw))
                for j, feature in enumerate(scene.names):
                    drops = []
                    for _ in range(3 if raw is not None else 10):
                        order = rng.permutation(len(main))
                        shuffled = (raw if raw is not None else X[main]).copy()
                        shuffled[:, j] = shuffled[order, j]
                        drops.append(base - average_precision_score(y[main], predict(shuffled)))
                    importance[m].append({"fold": int(fold), "feature": feature, "ap_drop": float(np.mean(drops))})
                if m == "xgboost":
                    filled = predict.fill(X[main])
                    parts = predict.model.get_booster().predict(DMatrix(filled), pred_contribs=True)
                    margin = predict.model.predict(filled, output_margin=True)
                    if not np.allclose(parts.sum(axis=1), margin, atol=1e-3):
                        raise RuntimeError("TreeSHAP values do not add up to the model output")
                    shap_rows += [{"fold": int(fold), "feature": n, "mean_abs_log_odds": float(v)}
                                  for n, v in zip(scene.names, np.abs(parts[:, :-1]).mean(axis=0))]
                if m == "hydro_unet":
                    shown = np.flatnonzero(y[main] == 1)
                    order = shown[np.argsort(pred.loc[main[shown], m].to_numpy())]
                    for kind, group in (("lowest_scoring_hotspots", order[:5]), ("highest_scoring_hotspots", order[-5:])):
                        for k, cam in zip(group, grad_cam(predict, raw[group])):
                            cams.append({"fold": int(fold), "group": kind, "row_id": table.row_id.iloc[main[k]],
                                         "grad_cam_share_in_support": float(cam[patches.support].sum()),
                                         "support_area_share": float(patches.support.mean())})
        log(f"area {fold} finished")
    return pred, decisions, sizes, importance, shap_rows, cams


def summarise(pred, models, config, decisions=None, intervals=True):
    main = pred[pred.role.isin(["hotspot", "background"])].reset_index(drop=True)
    draws = bootstrap(main, models, config["bootstrap_repeats"], config["seed"]) if intervals else {}
    out = {}
    for m in models:
        folds = {int(f): fold_metrics(g.y.to_numpy(), g[m].to_numpy()) for f, g in main.groupby("fold")}
        out[m] = {"mean_average_precision": round(float(np.mean([v["average_precision"] for v in folds.values()])), 4),
                  "mean_roc_auc": round(float(np.mean([v["roc_auc"] for v in folds.values()])), 4),
                  "mean_positive_rate": round(float(np.mean([v["positive_rate"] for v in folds.values()])), 4),
                  "folds": folds}
        if intervals:
            out[m]["average_precision_95ci"] = interval(draws[m][:, 0])
            out[m]["roc_auc_95ci"] = interval(draws[m][:, 1])
        if decisions and decisions.get(m):
            keys = ("f1", "precision", "recall", "specificity_against_background", "cohen_kappa")
            out[m]["threshold_metrics_fold_mean"] = {k: round(float(np.mean([d[k] for d in decisions[m]])), 4) for k in keys}
            out[m]["threshold_details"] = decisions[m]
    return out, draws


def write_map(scene, table, X, model, config):
    """Fit the selected model on all development rows away from verified sites. Write a relative map."""
    xy = table[["x", "y_m"]].to_numpy()
    train = np.flatnonzero(table.role.isin(["hotspot", "background"]))
    train = train[purge(xy[train], xy[(table.role == "verified").to_numpy()], config["folds"]["purge_chebyshev_m"])]
    focal = scene.focal(config["support"]["radius_m"])
    index = np.flatnonzero(scene.valid.ravel())
    y = table.y.to_numpy()
    predict = (fit_ft if model == "ft_transformer" else lambda *a: fit_tabular(model, *a))(X[train], y[train], scene.names, config)
    rows = focal.reshape(len(scene.names), -1)
    score = np.full(scene.valid.size, np.nan, "float32")
    for start in range(0, len(index), 200000):
        i = index[start:start + 200000]
        score[i] = predict(rows[:, i].T)
    score = score.reshape(scene.valid.shape)
    ward_cells = rasterize([(g, 1) for _, g in scene.wards], out_shape=scene.valid.shape, transform=scene.t, dtype="uint8") == 1
    inside = scene.valid & ward_cells
    high, medium = (float(np.quantile(score[inside], q)) for q in (0.9, 0.7))
    classes = np.where(inside, np.where(score >= high, 3, np.where(score >= medium, 2, 1)), 0).astype("uint8")
    base = {k: v for k, v in scene.profile.items() if k in ("crs", "transform", "width", "height")}
    tags = {"STATUS": "PROVISIONAL relative susceptibility; not flood probability", "PROTOCOL": config["version"], "MODEL": model}
    for name, array, dtype, nodata in (("susceptibility_score.tif", np.where(inside, score, -9999), "float32", -9999),
                                       ("susceptibility_class.tif", classes, "uint8", 0)):
        with rasterio.open(OUTPUT / name, "w", driver="GTiff", count=1, dtype=dtype, nodata=nodata, compress="deflate", **base) as dst:
            dst.write(array.astype(dtype), 1)
            dst.update_tags(**tags)
    ids = rasterize([(g, i + 1) for i, (_, g) in enumerate(scene.wards)], out_shape=scene.valid.shape, transform=scene.t, dtype="int32")
    records = []
    for i, (properties, _) in enumerate(scene.wards):
        cells = (ids == i + 1) & inside
        n = int(cells.sum())
        identity = {k: v for k, v in properties.items() if k in ("ward_key", "corporation", "ward_id", "ward_name_source")}
        records.append({"ward_order": i, **identity, "scored_cells": n,
                        "mean_relative_score": round(float(score[cells].mean()), 5) if n else None,
                        "high_class_share": round(float((classes[cells] == 3).mean()), 5) if n else None})
    pd.DataFrame(records).to_csv(OUTPUT / "ward_susceptibility.csv", index=False, lineterminator="\n")
    return {"model": model, "training_hotspots": int(y[train].sum()), "training_backgrounds": int((1 - y[train]).sum()),
            "classes": "High: top 10% of scored ward cells. Medium: next 20%. Low: the rest. Ties can change the exact shares.",
            "cutoffs": {"high": high, "medium": medium},
            "actual_shares": {k: round(float((classes[inside] == v).mean()), 5) for k, v in (("high", 3), ("medium", 2), ("low", 1))},
            "files": {n: sha256(OUTPUT / n) for n in ("susceptibility_score.tif", "susceptibility_class.tif")}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--skip-neural", action="store_true")
    parser.add_argument("--skip-sensitivity", action="store_true")
    args = parser.parse_args()
    started = time.time()
    log = lambda text: print(f"[{time.time() - started:5.0f}s] {text}", flush=True)
    torch.use_deterministic_algorithms(True)
    config = load_config()
    scene = Scene(config)
    hotspots = pd.read_csv(OUTPUT / "hotspots.csv")
    models = [m for m in config["models"] if not (args.skip_neural and m in NEURAL)]
    everything = [*models, *BASELINES]
    radius = config["support"]["radius_m"]
    table, X, shortfalls = build_cohort(scene, hotspots, radius)
    log(f"cohort {dict(table.role.value_counts())}; background shortfalls {shortfalls or 'none'}")

    patches = Patches(scene, radius) if "hydro_unet" in models else None
    pred, decisions, sizes, importance, shap_rows, cams = cross_validate(
        scene, table, X, models, config, patches, thresholds=True, explain=True, log=log)
    del patches
    summary, draws = summarise(pred, everything, config, decisions)
    verified, site_ranks = verified_check(pred, everything, config["bootstrap_repeats"], config["seed"])
    ranked = sorted((m for m in models), key=lambda m: -summary[m]["mean_average_precision"])
    trees = max(("random_forest", "xgboost"), key=lambda m: summary[m]["mean_average_precision"])
    paired = {f"{m}_minus_{reference}": {
        "ap_difference": round(summary[m]["mean_average_precision"] - summary[reference]["mean_average_precision"], 4),
        "ap_difference_95ci": interval(draws[m][:, 0] - draws[reference][:, 0]),
        "auc_difference": round(summary[m]["mean_roc_auc"] - summary[reference]["mean_roc_auc"], 4),
        "auc_difference_95ci": interval(draws[m][:, 1] - draws[reference][:, 1])}
        for reference in (trees, "baseline_low_ground", "baseline_built_up") for m in models if m != reference}

    sensitivity = {}
    if not args.skip_sensitivity:
        variants = {
            **{f"support_{r}m": {"radius": r} for r in config["support"]["sensitivity_radii_m"]},
            "no_area_names": {"keep": lambda r: not r.area_name_flag},
            "no_water_names": {"keep": lambda r: not r.water_name_flag},
            "flood_prone_list_only": {"keep": lambda r: r.source_list == "flood_prone"},
            "backgrounds_avoid_low_lying_list": {"avoid_low_lying": True},
            "unmatched_citywide_backgrounds_easier_test": {"matched": False},
        }
        for name, options in variants.items():
            options = dict(options)
            t, features, short = build_cohort(scene, hotspots, options.pop("radius", radius), **options)
            counts = t[t.role == "hotspot"].fold.value_counts()
            p, *_ = cross_validate(scene, t, features, TABULAR, config, log=lambda text: None)
            result, _ = summarise(p, [*TABULAR, *BASELINES], config, intervals=False)
            sensitivity[name] = {"hotspot_places": int((t.role == "hotspot").sum()), "fewest_hotspots_in_an_area": int(counts.min()),
                                 "background_shortfalls": short,
                                 "results": {m: {k: v[k] for k in ("mean_average_precision", "mean_roc_auc")} for m, v in result.items()}}
            log(f"sensitivity {name} finished")

    chosen = select(summary, config["selection"])
    map_info = write_map(scene, table, X, chosen, config)
    pred.round(6).to_csv(OUTPUT / "held_out_predictions.csv", index=False, lineterminator="\n")
    cohort = table.drop(columns="cells").assign(cells=[";".join(f"{r}:{c}" for r, c in v) for v in table.cells])
    cohort.round(3).to_csv(OUTPUT / "cohort.csv", index=False, lineterminator="\n")
    explanations = {
        "meaning": "Associations with the official hotspot list, not causes of flooding. Related features share importance. "
                   "AP-drop sizes are comparable within a model.",
        "permutation_importance_mean_ap_drop": {m: dict(sorted(((f, round(float(g.ap_drop.mean()), 5)) for f, g in
            pd.DataFrame(v).groupby("feature")), key=lambda kv: -kv[1])) for m, v in importance.items()},
        "permutation_importance_by_fold": importance,
        "xgboost_treeshap_mean_abs_log_odds": dict(sorted(((f, round(float(g.mean_abs_log_odds.mean()), 5)) for f, g in
            pd.DataFrame(shap_rows).groupby("feature")), key=lambda kv: -kv[1])),
        "xgboost_treeshap_by_fold": shap_rows,
        "unet_grad_cam": {"target": "mean logit over the support", "layer": "fine_decoder",
                          "meaning": "Share of Grad-CAM inside the support. Compare with the support's share of the patch area",
                          "examples": cams},
    }
    (OUTPUT / "explanations.json").write_text(json.dumps(explanations, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    audit = OUTPUT / "audit/audit_result.json"
    audit_passed = audit.exists() and json.loads(audit.read_text(encoding="utf-8"))["passed"]
    report = {
        "protocol": config["version"], "benchmark": config["name"],
        "result_status": "provisional: team approval not recorded by this script; "
                         + ("location audit passed" if audit_passed else "location audit not passed or not complete"),
        "label_meaning": "Undated official hotspots against matched backgrounds with unknown flood status",
        "score_meaning": "Relative similarity to listed hotspots, not flood probability",
        "cohort": {"roles": {k: int(v) for k, v in table.role.value_counts().items()}, "background_shortfalls": shortfalls,
                   "by_area": sizes},
        "hotspot_comparison": summary, "ranking_by_mean_ap": ranked, "best_tree_model": trees, "paired_differences": paired,
        "verified_site_check": {
            "note": "Secondary check. These sites were used in earlier demo tests and are mostly underpasses. mean_rank_share is the "
                    "average share of matched backgrounds in the same area that score lower than the site (0.5 = chance). "
                    "It was not used to select the model. Its interval resamples sites and treats them as independent.",
            "results": verified, "site_rank_share": site_ranks},
        "sensitivity_tabular_models_only": sensitivity,
        "selection": {"model": chosen, "rule": config["selection"]}, "map": map_info,
        "threshold_note": "Thresholds were chosen in an inner area, then used with a model refitted on more data. "
                          "Treat these metrics as approximate.",
        "interval_note": "Intervals resample 2 km blocks within each area. They do not cover new labels, retraining or seed changes.",
        "holdout": config["holdout"],
        "input_sha256": {"config": sha256(CONFIG), "hotspots": sha256(OUTPUT / "hotspots.csv"), "folds": sha256(OUTPUT / "folds.json"),
                         "verified_inventory": sha256(ROOT / config["inputs"]["verified_inventory"]),
                         "predictors": sha256(ROOT / config["inputs"]["stack"] / "predictors_30m.tif"),
                         "code": {n: sha256(ROOT / "scripts" / n) for n in ("protocol_v2.py", "hotspot_benchmark.py", "neural_models.py")}},
        "runtime_s": round(time.time() - started),
    }
    (OUTPUT / "results.json").write_text(json.dumps(report, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    for m in sorted(everything, key=lambda m: -summary[m]["mean_average_precision"]):
        s = summary[m]
        print(f"{m:24s} AP {s['mean_average_precision']:.3f} {s['average_precision_95ci']}  AUC {s['mean_roc_auc']:.3f} "
              f"{s['roc_auc_95ci']}  verified rank {verified[m]['mean_rank_share']:.3f}")
    log(f"selected for the map: {chosen}")


if __name__ == "__main__":
    main()
