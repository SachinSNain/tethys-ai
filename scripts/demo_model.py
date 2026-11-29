"""DEMONSTRATION model run: train on official + synthetic labels, test on the verified sites.

    python -m scripts.demo_model [--skip-unet] [--epochs 12]

COURSE DEMONSTRATION ONLY: not the benchmark. Labels come from runs/demo_labels/v0.1 (see its
README). Two training setups are compared:
  official            BBMP/KSRSAC official-list points only (real, undated)
  official_synthetic  official-list points plus the synthetic derived points
Synthetic points were chosen as the lowest tpi_90m cells near each official point. tpi_90m is also
a model input, so the second setup partly re-learns that rule; the comparison shows by how much.

Leakage control: training labels within EXCLUDE_M of any verified site are dropped; backgrounds
are random valid cells at least EXCLUDE_M from every label of every tier.
Test: each verified site's cell score is ranked against EVAL_BACKGROUNDS separate random valid
cells (also EXCLUDE_M from all labels). Reported per site (percentile) and overall (ROC AUC,
14 sites, bootstrap 95% interval). Internal 5-fold spatial-block CV on the training labels is
also reported for the tabular models.
Models: logistic regression, random forest, XGBoost, FT-Transformer (GPU), Hydro U-Net (GPU).
Baselines: -tpi_90m (sunken ground) and -water_distance (near lake/tank basins).
Writes runs/demo_model/v0.1/ (citywide demonstration maps as GeoTIFF, metrics, per-site scores).
"""

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import torch
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from scripts.neural_models import FTTransformer, HydroUNet, NumericTransform, weighted_bce

ROOT = Path(__file__).resolve().parents[1]
STACK = ROOT / "runs/phase2/v0.3"
LABELS = ROOT / "runs/demo_labels/v0.1/demo_labels.parquet"
OUT = ROOT / "runs/demo_model/v0.1"
SEED = 20261130
EXCLUDE_M = 300
BG_PER_POSITIVE = 3
EVAL_BACKGROUNDS = 2000
BLOCK_M = 2000
PATCH = 64
TAG = "DEMONSTRATION ONLY - trained on official-list and synthetic labels; not a validated flood-risk map"


def load_stack():
    manifest = json.loads((STACK / "feature_manifest.json").read_text(encoding="utf-8"))
    names = manifest["feature_names"]
    with rasterio.open(STACK / "predictors_30m.tif") as src:
        x = src.read().astype("float32")
        profile = src.profile
        nodata = src.nodata
    with rasterio.open(STACK / "valid_mask_30m.tif") as src:
        valid = src.read(1) == 1
    if nodata is not None:
        x[x == nodata] = np.nan
    return names, x, valid, profile


def far_from(points_rc, rc, metres):
    """Boolean per rc row: farther than `metres` from every point (cells are 30 m)."""
    if len(points_rc) == 0:
        return np.ones(len(rc), bool)
    lim = (metres / 30.0) ** 2
    out = np.ones(len(rc), bool)
    for start in range(0, len(rc), 20000):
        chunk = rc[start:start + 20000, None, :].astype("float32")
        d2 = ((chunk - points_rc[None, :, :].astype("float32")) ** 2).sum(-1)
        out[start:start + 20000] = (d2 > lim).all(1)
    return out


def sample_cells(valid, avoid_rc, n, rng):
    rows, cols = np.nonzero(valid)
    picks = []
    while sum(len(p) for p in picks) < n:
        i = rng.choice(len(rows), size=min(len(rows), n * 3), replace=False)
        rc = np.stack([rows[i], cols[i]], 1)
        picks.append(rc[far_from(avoid_rc, rc, EXCLUDE_M)])
    rc = np.concatenate(picks)
    _, keep = np.unique(rc, axis=0, return_index=True)
    return rc[np.sort(keep)][:n]


def auc_ci(pos, neg, rng, reps=2000):
    y = np.r_[np.ones(len(pos)), np.zeros(len(neg))]
    s = np.r_[pos, neg]
    auc = roc_auc_score(y, s)
    boots = []
    for _ in range(reps):
        p = rng.choice(pos, len(pos)); q = rng.choice(neg, len(neg))
        boots.append(roc_auc_score(np.r_[np.ones(len(p)), np.zeros(len(q))], np.r_[p, q]))
    return round(float(auc), 3), [round(float(np.percentile(boots, 2.5)), 3), round(float(np.percentile(boots, 97.5)), 3)]


def tabular_models():
    return {
        "logistic_regression": lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced")),
        "random_forest": lambda: RandomForestClassifier(n_estimators=400, min_samples_leaf=3, class_weight="balanced",
                                                       n_jobs=-1, random_state=SEED),
        "xgboost": lambda: XGBClassifier(n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.8,
                                        colsample_bytree=0.8, random_state=SEED, n_jobs=-1, eval_metric="logloss"),
    }


def fill(xrows, med):
    return np.where(np.isfinite(xrows), xrows, med)


def train_ft(Xtr, ytr, names, device, epochs, rng):
    torch.manual_seed(SEED)
    tr = torch.tensor(Xtr)
    transform = NumericTransform.fit(tr, names)
    model = FTTransformer(len(names)).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    Xt = transform.apply(tr, names).to(device)
    yt = torch.tensor(ytr, dtype=torch.float32, device=device)
    w = torch.where(yt == 1, (yt == 0).sum() / (yt == 1).sum(), torch.ones_like(yt))
    for _ in range(epochs * 4):
        perm = torch.randperm(len(Xt), device=device)
        for b in range(0, len(Xt), 256):
            i = perm[b:b + 256]
            loss = weighted_bce(model(Xt[i]), yt[i], w[i])
            opt.zero_grad(); loss.backward(); opt.step()
    model.eval()

    def predict(X):
        out = []
        with torch.no_grad():
            for b in range(0, len(X), 65536):
                xb = transform.apply(torch.tensor(X[b:b + 65536]), names).to(device)
                out.append(torch.sigmoid(model(xb)).cpu().numpy())
        return np.concatenate(out)
    return predict


def train_unet(cube, names, train_rc, train_y, device, epochs):
    """Fully convolutional training: 64-cell patches centred on each label, loss on labelled cells only."""
    torch.manual_seed(SEED)
    nb, nr, nc = cube.shape
    flat = cube.reshape(nb, -1).T
    med = np.nanmedian(flat[np.isfinite(flat).all(1)], 0)
    q1, q3 = np.nanpercentile(flat[np.isfinite(flat).all(1)], [25, 75], 0)
    scale = np.where(q3 - q1 > 0, q3 - q1, 1.0)
    norm = ((np.where(np.isfinite(cube), cube, med[:, None, None]) - med[:, None, None]) / scale[:, None, None]).astype("float32")
    label = np.full((nr, nc), -1, np.int8)
    label[train_rc[:, 0], train_rc[:, 1]] = train_y
    pad = PATCH // 2
    normp = np.pad(norm, ((0, 0), (pad, pad), (pad, pad)), constant_values=0)
    labp = np.pad(label, ((pad, pad), (pad, pad)), constant_values=-1)
    priors = [names.index(n) for n in ("tpi_90m", "tpi_300m", "water_distance")]
    model = HydroUNet(nb, priors, width=24).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    pos_w = float((train_y == 0).sum() / max((train_y == 1).sum(), 1))
    order = np.arange(len(train_rc))
    rng = np.random.default_rng(SEED)
    for _ in range(epochs):
        rng.shuffle(order)
        model.train()
        for b in range(0, len(order), 16):
            idx = order[b:b + 16]
            xs = np.stack([normp[:, r:r + PATCH, c:c + PATCH] for r, c in train_rc[idx]])
            ys = np.stack([labp[r:r + PATCH, c:c + PATCH] for r, c in train_rc[idx]]).astype("int64")
            xt = torch.tensor(xs, device=device); yt = torch.tensor(ys, device=device)
            wt = torch.where(yt == 1, torch.tensor(pos_w, device=device), torch.tensor(1.0, device=device))
            with torch.autocast("cuda", enabled=device == "cuda"):
                logits = model(xt)
            loss = weighted_bce(logits.float(), yt, wt)
            if loss is None:
                continue
            opt.zero_grad(); loss.backward(); opt.step()
    model.eval()
    tile, halo = 256, 32
    full = np.zeros((nr, nc), "float32")
    big = np.pad(norm, ((0, 0), (halo, halo + tile), (halo, halo + tile)), constant_values=0)
    with torch.no_grad():
        for r0 in range(0, nr, tile):
            for c0 in range(0, nc, tile):
                xb = torch.tensor(big[None, :, r0:r0 + tile + 2 * halo, c0:c0 + tile + 2 * halo], device=device)
                pr = torch.sigmoid(model(xb))[0, halo:halo + tile, halo:halo + tile].cpu().numpy()
                h, w = min(tile, nr - r0), min(tile, nc - c0)
                full[r0:r0 + h, c0:c0 + w] = pr[:h, :w]
    return full


def write_map(path, arr, profile, valid, note):
    p = profile.copy()
    p.update(count=1, dtype="float32", nodata=-9999.0, compress="deflate")
    out = np.where(valid, arr, -9999.0).astype("float32")
    with rasterio.open(path, "w", **p) as dst:
        dst.write(out, 1)
        dst.update_tags(STATUS=TAG, NOTE=note)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-unet", action="store_true")
    ap.add_argument("--epochs", type=int, default=12)
    args = ap.parse_args()
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    names, cube, valid, profile = load_stack()
    labels = pd.read_parquet(LABELS)
    labels = labels[labels.cell_valid].copy()
    rc_all = labels[["row", "col"]].to_numpy()
    ver = labels[labels.label_tier == "verified"]
    ver_rc = ver[["row", "col"]].to_numpy()
    near_ver = ~far_from(ver_rc, rc_all, EXCLUDE_M)
    labels["dropped_near_verified"] = near_ver & (labels.label_tier != "verified").to_numpy()
    feats = cube.reshape(len(names), -1).T
    get = lambda rc: feats[rc[:, 0] * cube.shape[2] + rc[:, 1]]
    eval_bg = sample_cells(valid, rc_all, EVAL_BACKGROUNDS, np.random.default_rng(SEED + 1))
    all_valid_idx = np.flatnonzero(valid.ravel())
    device = "cuda" if torch.cuda.is_available() else "cpu"
    (OUT / "maps").mkdir(parents=True, exist_ok=True)
    results, site_rows = {}, []
    med = np.nanmedian(feats[all_valid_idx], 0)

    def evaluate(setup, model, ver_scores, bg_scores, extra=None):
        pct = [(bg_scores < s).mean() * 100 for s in ver_scores]
        auc, ci = auc_ci(np.asarray(ver_scores), np.asarray(bg_scores), np.random.default_rng(SEED + 2))
        results.setdefault(setup, {})[model] = {"verified_auc": auc, "verified_auc_95ci": ci,
            "median_site_percentile": round(float(np.median(pct)), 1),
            "sites_in_top_10pct": int(sum(p >= 90 for p in pct)), "sites_in_top_25pct": int(sum(p >= 75 for p in pct)),
            **(extra or {})}
        for (_, v), p, s in zip(ver.iterrows(), pct, ver_scores):
            site_rows.append({"setup": setup, "model": model, "site": v["label_id"].split(":", 1)[1], "score": round(float(s), 4), "percentile": round(p, 1)})

    # Baselines (no training)
    for bname, col, sign in (("baseline_sunken_ground(-tpi_90m)", "tpi_90m", -1), ("baseline_near_basin(-water_distance)", "water_distance", -1)):
        j = names.index(col)
        evaluate("baselines", bname, sign * get(ver_rc)[:, j], sign * get(eval_bg)[:, j])

    for setup, tiers in (("official", ("official_list",)), ("official_synthetic", ("official_list", "synthetic_derived"))):
        pos = labels[labels.label_tier.isin(tiers) & ~labels.dropped_near_verified]
        pos_rc = pos[["row", "col"]].to_numpy()
        pos_rc = np.unique(pos_rc, axis=0)
        bg_rc = sample_cells(valid, rc_all, len(pos_rc) * BG_PER_POSITIVE, np.random.default_rng(SEED + 3))
        tr_rc = np.r_[pos_rc, bg_rc]
        ytr = np.r_[np.ones(len(pos_rc)), np.zeros(len(bg_rc))].astype(int)
        Xtr = fill(get(tr_rc), med)
        blocks = (tr_rc[:, 0] * 30 // BLOCK_M) * 1000 + (tr_rc[:, 1] * 30 // BLOCK_M)
        ub = np.unique(blocks); np.random.default_rng(SEED).shuffle(ub)
        fold_of = {b: i % 5 for i, b in enumerate(ub)}
        folds = np.array([fold_of[b] for b in blocks])
        results.setdefault(setup, {})["_training"] = {"positives": int(len(pos_rc)), "backgrounds": int(len(bg_rc)),
            "dropped_within_300m_of_verified": int(labels[labels.label_tier.isin(tiers)].dropped_near_verified.sum())}
        for mname, make in tabular_models().items():
            oof = np.zeros(len(ytr))
            for k in range(5):
                m = make().fit(Xtr[folds != k], ytr[folds != k])
                oof[folds == k] = m.predict_proba(Xtr[folds == k])[:, 1]
            m = make().fit(Xtr, ytr)
            full = np.full(valid.size, np.nan, "float32")
            for b in range(0, len(all_valid_idx), 400000):
                idx = all_valid_idx[b:b + 400000]
                full[idx] = m.predict_proba(fill(feats[idx], med))[:, 1]
            evaluate(setup, mname, full[ver_rc[:, 0] * cube.shape[2] + ver_rc[:, 1]], full[eval_bg[:, 0] * cube.shape[2] + eval_bg[:, 1]],
                     {"spatial_cv_auc_on_training_labels": round(float(roc_auc_score(ytr, oof)), 3),
                      "spatial_cv_pr_auc": round(float(average_precision_score(ytr, oof)), 3)})
            write_map(OUT / "maps" / f"{setup}__{mname}.tif", full.reshape(valid.shape), profile, valid, f"{setup} / {mname}")
            if mname == "xgboost":
                imp = dict(zip(names, [round(float(v), 4) for v in m.feature_importances_]))
                results[setup]["_xgboost_feature_importance"] = imp
            print(f"[{time.time()-t0:6.0f}s] {setup} {mname} done", flush=True)
        predict = train_ft(Xtr.astype("float32"), ytr, names, device, args.epochs, rng)
        full = np.full(valid.size, np.nan, "float32")
        full[all_valid_idx] = predict(fill(feats[all_valid_idx], med).astype("float32"))
        evaluate(setup, "ft_transformer", full[ver_rc[:, 0] * cube.shape[2] + ver_rc[:, 1]], full[eval_bg[:, 0] * cube.shape[2] + eval_bg[:, 1]])
        write_map(OUT / "maps" / f"{setup}__ft_transformer.tif", full.reshape(valid.shape), profile, valid, f"{setup} / ft_transformer")
        print(f"[{time.time()-t0:6.0f}s] {setup} ft_transformer done", flush=True)
        if not args.skip_unet:
            umap = train_unet(cube, names, tr_rc, ytr, device, args.epochs)
            evaluate(setup, "hydro_unet", umap[ver_rc[:, 0], ver_rc[:, 1]], umap[eval_bg[:, 0], eval_bg[:, 1]])
            write_map(OUT / "maps" / f"{setup}__hydro_unet.tif", umap, profile, valid, f"{setup} / hydro_unet")
            print(f"[{time.time()-t0:6.0f}s] {setup} hydro_unet done", flush=True)

    meta = {"status": TAG, "device": device, "gpu": torch.cuda.get_device_name(0) if device == "cuda" else None,
            "seed": SEED, "exclude_m": EXCLUDE_M, "backgrounds_per_positive": BG_PER_POSITIVE, "eval_backgrounds": int(len(eval_bg)),
            "verified_test_sites": int(len(ver_rc)), "features": names, "epochs": args.epochs, "runtime_s": round(time.time() - t0),
            "how_to_read": "verified_auc: chance is 0.5. With only 14 test sites the 95% interval is wide. Percentile: where each verified site's cell ranks among random valid cells (100 = highest predicted susceptibility)."}
    (OUT / "metrics.json").write_text(json.dumps({"meta": meta, "results": results}, indent=1), encoding="utf-8")
    pd.DataFrame(site_rows).to_csv(OUT / "verified_site_scores.csv", index=False)
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
