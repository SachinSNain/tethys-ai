"""HYBRID v0.2: real + SYNTHETIC training with class balancing, source weighting and nested tuning.

    python -m scripts.hybrid_tuned --check
    python -m scripts.hybrid_tuned --model xgboost        (one model; run each model, in any order)
    python -m scripts.hybrid_tuned --summarise            (after all five models)

Development run only. Rules: configs/hybrid_run_v0_2.json. Every choice is made by leave-one-area-out
validation inside the training areas, on real rows only. The held-out real test area is scored once,
after the choice. Two setups come from the same tuning: tuned_real_only (synthetic weight 0) and
tuned_hybrid (synthetic weight chosen). Their difference is the effect of the synthetic data.
Reviewed flood sites are never trained on or scored. May 2025 records are never used.
"""

import argparse
import itertools
import json
import os
import time

import numpy as np
import pandas as pd
import torch
from rasterio.features import rasterize
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from scripts import hotspot_benchmark as hb
from scripts import hybrid_run as h1
from scripts import synthetic_dry_run as syn
from scripts.neural_models import FTTransformer, HydroUNet, NumericTransform, weighted_bce
from scripts.protocol_v2 import OUTPUT as V21, PRIVATE, ROOT, load_config, purge, sha256

RULES = ROOT / "configs/hybrid_run_v0_2.json"
MODELS = ("logistic_regression", "random_forest", "xgboost", "ft_transformer", "hydro_unet")
TIE = 0.002


# --- Data: the same preparation as HYBRID v0.1 -----------------------------------------------------

def prepare(rules):
    config = load_config()
    scene = hb.Scene(config)
    wards = rasterize([(g, 1) for _, g in scene.wards], out_shape=scene.valid.shape, transform=scene.t, dtype="uint8") == 1
    scene.inside = scene.valid & wards
    points = pd.read_csv(PRIVATE / "points.csv")
    points = points[points.status == "used"].reset_index(drop=True)
    real, X9, _ = hb.build_cohort(scene, points, config["support"]["radius_m"])
    saved = pd.read_csv(V21 / "held_out_predictions.csv")
    if list(saved.row_id) != list(real.row_id):
        raise SystemExit("The rebuilt v2.1 rows do not match the saved predictions")
    tables, layers, rejected = h1.load_data(scene, rules)
    real_places = np.vstack([points[["x", "y"]].to_numpy(), real.loc[real.role.isin(["listed", "background", "verified"]), ["x", "y_m"]].to_numpy()])
    added, removed = h1.added_rows(scene, tables, rules, real_places)
    focal = syn.add_layers(scene, layers)
    rows_of = lambda t: np.stack([np.nanmean(np.stack([focal[:, r, c] for r, c in cells]), axis=0) for cells in t.cells]).astype("float32")
    X_real, X_added = rows_of(real), rows_of(added)
    if not np.allclose(X_real[:, :len(X9[0])], X9, equal_nan=True, atol=1e-4) or not np.isfinite(X_added).all():
        raise SystemExit("The combined inputs failed their checks")
    del focal
    table = pd.concat([real.assign(origin="real"), added], ignore_index=True)
    X, n, xy = np.vstack([X_real, X_added]), len(real), table[["x", "y_m"]].to_numpy()
    distance, seed = config["folds"]["purge_chebyshev_m"], config["seed"]
    plan = {}
    for fold in sorted(real.fold.unique()):
        train, evaluation = hb.split(real, fold, config)
        test = evaluation[real.role.iloc[evaluation].isin(["listed", "background"]).to_numpy()]
        extra = h1.pick_added(added, n, xy, xy[evaluation], len(train), rules, distance, np.random.default_rng([seed, 77, int(fold)]), fold)
        both = np.concatenate([train, extra])
        assert purge(xy[both], xy[evaluation], distance).all(), "a training row is too close to an evaluation row"
        assert not table.role.iloc[both].str.startswith("verified").any(), "a reviewed site is in training"
        assert (table.origin.iloc[test] == "real").all() and not set(both) & set(test), "the test rows are wrong"
        plan[int(fold)] = (train, extra, test)
    return dict(config=config, scene=scene, real=real, saved=saved, table=table, X=X, xy=xy, plan=plan,
                distance=distance, removed=removed, rejected=rejected)


def inner_splits(d, train, extra, outer):
    """Leave-one-area-out inside the outer training rows. Validation rows are real listed/background rows only."""
    t, xy, dist = d["table"], d["xy"], d["distance"]
    splits = []
    for g in sorted(set(t.fold.iloc[train]) - {outer}):
        val = train[t.fold.iloc[train].to_numpy() == g]
        y = t.y.to_numpy()[val]
        if not 0 < y.sum() < len(y):
            continue
        rest = train[t.fold.iloc[train].to_numpy() != g]
        rest = rest[purge(xy[rest], xy[val], dist)]
        syn_rows = extra[(t.fold.iloc[extra].to_numpy() != g) & purge(xy[extra], xy[val], dist)]
        assert (t.origin.iloc[val] == "real").all() and not set(val) & set(rest) | set(syn_rows) & set(val)
        splits.append((g, rest, syn_rows, val))
    if len(splits) < 3:
        raise SystemExit(f"Area {outer}: fewer than three usable inner areas")
    return splits


# --- Weights and inputs -----------------------------------------------------------------------------

def row_weights(t, rows, w):
    """Classes count equally inside each source; synthetic total = w x real total. w=0 drops synthetic rows."""
    origin, y = (t.origin.to_numpy()[rows] == "real"), t.y.to_numpy()[rows]
    keep = origin | (w > 0)
    rows, origin, y = rows[keep], origin[keep], y[keep]
    weight = np.zeros(len(rows))
    n_real, n_syn = origin.sum(), (~origin).sum()
    for mask, scale in ((origin, 1.0), (~origin, w * n_real / max(n_syn, 1))):
        for c in (0, 1):
            m = mask & (y == c)
            if m.any():
                weight[m] = scale * mask.sum() / (2 * m.sum())
    return rows, weight


def columns(choice, names, config):
    if choice == "v2_1_four":
        return [names.index(n) for n in config["models"]["logistic_regression"]["features"]]
    return list(range(9 if choice == "base_nine" else len(names)))


def candidates(model, tuning):
    grid = dict(tuning["grids"][model])
    weights = grid.pop("synthetic_weight", tuning["synthetic_weight"])
    strategies = grid.pop("strategy", ["weighted"])
    pre = grid.pop("pretrain_epochs", None)
    grid.pop("note", None)
    keys = list(grid)
    out = []
    for values in itertools.product(*(grid[k] for k in keys)):
        p = dict(zip(keys, values))
        for s in strategies:
            for w in (weights if s == "weighted" else [1.0]):
                out.append({**p, "strategy": s, "synthetic_weight": w, **({"pretrain_epochs": pre} if s != "weighted" else {})})
    return out


# --- Model fitting ----------------------------------------------------------------------------------

def fit_tab(model, p, X, y, sw, names, config):
    cols, seed = columns(p["inputs"], names, config), config["seed"]
    median = np.nanmedian(X, axis=0)
    fill = lambda A: np.where(np.isfinite(A), A, median)[:, cols]
    if model == "logistic_regression":
        est = make_pipeline(StandardScaler(), LogisticRegression(C=p["C"], max_iter=2000, random_state=seed))
        est.fit(fill(X), y, logisticregression__sample_weight=sw)
    elif model == "random_forest":
        est = RandomForestClassifier(n_estimators=p["n_estimators"], min_samples_leaf=p["min_samples_leaf"],
                                     max_features=p["max_features"], n_jobs=-1, random_state=seed)
        est.fit(fill(X), y, sample_weight=sw)
    else:
        est = XGBClassifier(n_estimators=p["n_estimators"], max_depth=p["max_depth"], learning_rate=p["learning_rate"],
                            subsample=p["subsample"], colsample_bytree=p["colsample_bytree"], objective="binary:logistic",
                            tree_method="hist", random_state=seed, n_jobs=4)
        est.fit(fill(X), y, sample_weight=sw)
    return lambda A: est.predict_proba(fill(A))[:, 1]


def _epochs(model, opt, batches_of, epochs):
    for _ in range(epochs):
        for inputs, target, weight in batches_of():
            loss = weighted_bce(model(inputs), target, weight)
            if loss is None:
                continue
            opt.zero_grad()
            loss.backward()
            opt.step()


def fit_ft(p, X, y, sw, names, config, stages):
    """stages: list of (row mask, epochs). Weighted = one stage; pretrain = synthetic stage then real stage."""
    q = config["models"]["ft_transformer"]
    torch.manual_seed(config["seed"])
    rows = torch.tensor(X)
    transform = NumericTransform.fit(rows, names)
    inputs, target, weight = transform.apply(rows, names), torch.tensor(y, dtype=torch.float32), torch.tensor(sw, dtype=torch.float32)
    model = FTTransformer(len(names))
    opt = torch.optim.AdamW(model.parameters(), lr=q["lr"], weight_decay=q["weight_decay"])
    for mask, epochs in stages:
        idx = torch.tensor(np.flatnonzero(mask))
        _epochs(model, opt, lambda: ((inputs[b], target[b], weight[b]) for b in idx[torch.randperm(len(idx))].split(q["batch_size"])), epochs)
    model.eval()

    def predict(A):
        with torch.no_grad():
            return torch.sigmoid(model(transform.apply(torch.tensor(np.asarray(A, "float32")), names))).numpy()
    return predict


def fit_unet(patches, t, rows, sw, names, config, stages):
    q = config["models"]["hydro_unet"]
    torch.manual_seed(config["seed"])
    rng = np.random.default_rng(config["seed"])
    raw = patches.get([t.cells.iloc[i][0] for i in rows])
    flat = np.moveaxis(raw, 1, 0).reshape(raw.shape[1], -1)
    low, median, high = np.nanquantile(flat, [0.25, 0.5, 0.75], axis=1)
    scale = np.where(high > low, high - low, 1)
    prep = lambda A: ((np.where(np.isfinite(A), A, median[None, :, None, None]) - median[None, :, None, None]) / scale[None, :, None, None]).astype("float32")
    X, y, support = prep(raw), t.y.to_numpy()[rows], torch.tensor(patches.support)
    del raw, flat
    model = HydroUNet(len(names), [names.index(n) for n in q["priors"]], width=q["width"])
    opt = torch.optim.AdamW(model.parameters(), lr=q["lr"], weight_decay=q["weight_decay"])

    def batches(idx):
        order = rng.permutation(idx)
        for s in range(0, len(order), q["batch_size"]):
            i = order[s:s + q["batch_size"]]
            turns, flip = int(rng.integers(4)), bool(rng.integers(2))
            batch, mask = np.rot90(X[i], turns, (2, 3)), torch.rot90(support, turns, (0, 1))
            if flip:
                batch, mask = batch[..., ::-1], mask.flip(1)
            label = torch.tensor(y[i])[:, None, None].expand(-1, patches.size, patches.size)
            target = torch.where(mask[None], label, torch.tensor(-1))
            weight = torch.tensor(sw[i], dtype=torch.float32)[:, None, None].expand_as(target).clone()
            yield torch.tensor(batch.copy()), target, weight

    for mask, epochs in stages:
        _epochs(model, opt, lambda idx=np.flatnonzero(mask): batches(idx), epochs)
    model.eval()

    def predict_rows(score_rows):
        owners, cells = zip(*[(k, c) for k, i in enumerate(score_rows) for c in t.cells.iloc[i]])
        out = []
        A = patches.get(cells)
        with torch.no_grad():
            for s in range(0, len(A), 64):
                out.append(torch.sigmoid(model(torch.tensor(prep(A[s:s + 64]))))[:, support].mean(dim=1).numpy())
        scores, owners = np.concatenate(out), np.array(owners)
        return np.array([scores[owners == k].mean() for k in range(len(score_rows))])
    return predict_rows


def fit_and_score(model, p, d, real_rows, syn_rows, score_rows, patches):
    t, X, names, config = d["table"], d["X"], d["scene"].names, d["config"]
    w = p["synthetic_weight"]
    if p["strategy"] == "weighted":
        rows, sw = row_weights(t, np.concatenate([real_rows, syn_rows]), w)
        is_real = t.origin.to_numpy()[rows] == "real"
        n_epochs = config["models"][model]["epochs"] if model in hb.NEURAL else None
        stages = [(np.ones(len(rows), bool), n_epochs)]
    else:  # pretrain on synthetic rows, then fine-tune on real rows; each stage balanced on its own
        r_rows, r_sw = row_weights(t, real_rows, 0)
        s_rows, s_sw = row_weights(t, syn_rows, 1.0)
        rows, sw = np.concatenate([s_rows, r_rows]), np.concatenate([s_sw, r_sw])
        is_real = np.r_[np.zeros(len(s_rows), bool), np.ones(len(r_rows), bool)]
        stages = [(~is_real, p["pretrain_epochs"]), (is_real, config["models"][model]["epochs"])]
    y = t.y.to_numpy()[rows]
    if model == "hydro_unet":
        return fit_unet(patches, t, rows, sw, names, config, stages)(score_rows)
    if model == "ft_transformer":
        return fit_ft(p, X[rows], y, sw, names, config, stages)(X[score_rows])
    return fit_tab(model, p, X[rows], y, sw, names, config)(X[score_rows])


def choose(cands, inner_ap, allowed):
    """Best mean inner AP; within TIE prefer lower synthetic weight, then earlier in the list."""
    idx = [i for i in range(len(cands)) if allowed(cands[i])]
    best = max(inner_ap[i] for i in idx)
    close = [i for i in idx if best - inner_ap[i] <= TIE]
    weight = lambda c: c["synthetic_weight"] if c["strategy"] == "weighted" else 1.0
    return min(close, key=lambda i: (weight(cands[i]), i))


# --- Stages -----------------------------------------------------------------------------------------

def run_model(model, d, rules, out, log):
    path = out / f"predictions_{model}.csv"
    if path.exists():
        raise SystemExit(f"{path.name} already exists. Use a new version instead of replacing results")
    cands = candidates(model, rules["tuning"])
    patches = hb.Patches(d["scene"], d["config"]["support"]["radius_m"]) if model == "hydro_unet" else None
    t, pred, choices = d["table"], [], {}
    for fold, (train, extra, test) in d["plan"].items():
        splits = inner_splits(d, train, extra, fold)
        inner_ap = []
        for c in cands:
            aps = [average_precision_score(t.y.to_numpy()[val], fit_and_score(model, c, d, rest, syn_rows, val, patches))
                   for _, rest, syn_rows, val in splits]
            inner_ap.append(float(np.mean(aps)))
        pick_real = choose(cands, inner_ap, lambda c: c["strategy"] == "weighted" and c["synthetic_weight"] == 0)
        pick_hyb = choose(cands, inner_ap, lambda c: True)
        row = {"row_id": t.row_id.to_numpy()[test], "fold": fold, "y": t.y.to_numpy()[test]}
        for name, i in (("tuned_real_only", pick_real), ("tuned_hybrid", pick_hyb)):
            row[name] = fit_and_score(model, cands[i], d, train, extra, test, patches)
        pred.append(pd.DataFrame(row))
        choices[fold] = {"tuned_real_only": {**cands[pick_real], "inner_ap": round(inner_ap[pick_real], 4)},
                         "tuned_hybrid": {**cands[pick_hyb], "inner_ap": round(inner_ap[pick_hyb], 4)},
                         "inner_areas": [int(g) for g, *_ in splits], "candidates": len(cands)}
        log(f"{model} area {fold}: real-only pick {cands[pick_real]} | hybrid pick {cands[pick_hyb]}")
    out.mkdir(parents=True, exist_ok=True)
    frame = pd.concat(pred, ignore_index=True)
    frame.insert(0, "data_status", "HYBRID")
    frame.to_csv(path, index=False, float_format="%.6f")
    (out / f"choices_{model}.json").write_text(json.dumps(choices, indent=1, default=float) + "\n", encoding="utf-8")


def summarise(d, rules, out):
    real, saved, config = d["real"], d["saved"], d["config"]
    pred = real[["row_id", "role", "y", "fold", "block_id"]].copy()
    test_ids = set()
    for m in MODELS:
        p = pd.read_csv(out / f"predictions_{m}.csv").set_index("row_id")
        test_ids |= set(p.index)
        pred[f"v2_1:{m}"] = saved[m].to_numpy()
        for s in ("tuned_real_only", "tuned_hybrid"):
            pred[f"{s}:{m}"] = pred.row_id.map(p[s])
    pred = pred[pred.row_id.isin(test_ids)].reset_index(drop=True)
    if pred.isna().any().any() or len(pred) != 680:
        raise SystemExit("Predictions are missing or the test rows are wrong")
    cols = [c for c in pred if ":" in c]
    summary, draws = hb.summarise(pred, cols, config)
    keys = ("mean_average_precision", "average_precision_95ci", "mean_roc_auc", "roc_auc_95ci")
    results = {}
    for c in cols:
        s, m = c.split(":")
        results.setdefault(s, {})[m] = {k: summary[c][k] for k in keys}
    change = {}
    for a, b in (("tuned_hybrid", "tuned_real_only"), ("tuned_real_only", "v2_1"), ("tuned_hybrid", "v2_1")):
        for m in MODELS:
            x, z = f"{a}:{m}", f"{b}:{m}"
            change.setdefault(f"{a}_minus_{b}", {})[m] = {
                "ap_change": round(summary[x]["mean_average_precision"] - summary[z]["mean_average_precision"], 4),
                "ap_change_95ci": hb.interval(draws[x][:, 0] - draws[z][:, 0]),
                "auc_change": round(summary[x]["mean_roc_auc"] - summary[z]["mean_roc_auc"], 4),
                "auc_change_95ci": hb.interval(draws[x][:, 1] - draws[z][:, 1])}
    old = json.loads((V21 / "results.json").read_text(encoding="utf-8"))["model_comparison"]
    for m in MODELS:
        if abs(summary[f"v2_1:{m}"]["mean_average_precision"] - old[m]["mean_average_precision"]) > 1e-3:
            raise SystemExit(f"The saved v2.1 {m} scores could not be matched")
    choices = {m: json.loads((out / f"choices_{m}.json").read_text(encoding="utf-8")) for m in MODELS}
    report = {"data_status": "HYBRID", "version": rules["version"], "warning": rules["meaning"],
              "test_rows": "Only the 680 real v2.1 listed and background rows. Background flood status is unknown",
              "results": results, "changes": change,
              "synthetic_weight_chosen": {m: {f: c["tuned_hybrid"]["strategy"] + ":" + str(c["tuned_hybrid"]["synthetic_weight"])
                                              for f, c in choices[m].items()} for m in MODELS},
              "limits": ["The synthetic pattern was written after v2.1 results were seen, so any gain may come from that assumption.",
                         "Four inputs have synthetic values at real places.",
                         "The real test areas had already been seen in v2.1 and HYBRID v0.1. Results are exploratory.",
                         "No map was made in v0.2. Do not use these scores to choose a real model, input or dataset."],
              "sha256": {"rules": sha256(RULES), "code": sha256(__file__), "hybrid_v0_1_code": sha256(h1.__file__),
                         "synthetic_code": sha256(syn.__file__), "benchmark_code": sha256(hb.__file__),
                         "v2_1_predictions": sha256(V21 / "held_out_predictions.csv"), "real_dataset_private": sha256(PRIVATE / "dataset.csv"),
                         "synthetic_manifest": sha256(syn.DATA / "SYNTHETIC_manifest.json"),
                         **{f"predictions_{m}": sha256(out / f"predictions_{m}.csv") for m in MODELS}}}
    (out / "results.json").write_text(json.dumps(report, indent=1, default=float) + "\n", encoding="utf-8")
    print(json.dumps({"results": results, "changes": change, "picked": report["synthetic_weight_chosen"]}, indent=1))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--model", choices=MODELS)
    group.add_argument("--summarise", action="store_true")
    args = parser.parse_args()
    rules, start = h1.load_rules(RULES), time.time()
    if h1.run_status(rules) != "HYBRID":
        raise SystemExit("v0.2 is a HYBRID development run. Real-only training needs the v3.0 rules")
    out = ROOT / rules["output"]
    log = lambda text: print(f"[{time.time() - start:6.0f}s] {text}", flush=True)
    log("*** HYBRID v0.2 DEVELOPMENT RUN. NOT A PROJECT RESULT ***")
    torch.use_deterministic_algorithms(True)
    if os.environ.get("TORCH_THREADS"):
        torch.set_num_threads(int(os.environ["TORCH_THREADS"]))
    d = prepare(rules)
    if args.check:
        for fold, (train, extra, test) in d["plan"].items():
            splits = inner_splits(d, train, extra, fold)
            print(fold, {"real_train": len(train), "synthetic": len(extra), "test": len(test),
                         "inner": [(int(g), len(r), len(s), len(v)) for g, r, s, v in splits]})
        print({m: len(candidates(m, rules["tuning"])) for m in MODELS})
        return
    if args.summarise:
        if (out / "results.json").exists():
            raise SystemExit("results.json already exists. Use a new version")
        summarise(d, rules, out)
        return
    run_model(args.model, d, rules, out, log)
    log(f"{args.model} finished")


if __name__ == "__main__":
    main()
