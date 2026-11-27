"""Run three CPU baselines on the same deliberately synthetic spatial folds."""

import argparse
from dataclasses import replace
import io
import json
from pathlib import Path

import joblib
import numpy as np
import sklearn
import xgboost
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from scripts.benchmark_splits import SiteSupport, split_violations


SEED = 42
FEATURES = ("slope", "hand", "twi", "built_up", "water_distance", "ndvi")
LABEL_TYPE = {1: "fixture_positive", 0: "fixture_background"}


def fixture():
    rng = np.random.default_rng(SEED)
    sites = []
    for block in range(3):
        for row in range(18):
            x = 780000 + 6000 * block + 30 * (row % 6)
            y = 1430000 + 30 * (row // 6)
            bounds = (x - 960, y - 960, x + 960, y + 960)
            key = f"fixture-{block}-{row}"
            sites.append(SiteSupport(key, f"block-{block}", x, y, 30, (f"{key}-evidence",),
                                     windows=(bounds,)))
    labels = np.tile([0, 0, 1], 18)
    features = rng.normal(0, 1, (len(sites), len(FEATURES)))
    features[:, 1] -= labels * 0.7
    features[:, 3] += labels * 0.7
    features[::7, 2] = np.nan
    return sites, features, labels


def check_rejection(train_site, held_site):
    x, y = train_site.x + 300, train_site.y
    collision = replace(
        held_site, site_id=train_site.site_id, block_id=train_site.block_id,
        evidence_ids=train_site.evidence_ids, x=x, y=y,
        windows=((x - 960, y - 960, x + 960, y + 960),),
    )
    train_site = replace(train_site, source_polygon_ids=("fixture-polygon",))
    collision = replace(collision, source_polygon_ids=train_site.source_polygon_ids)
    assert set(split_violations([train_site], [collision])) == {
        "site_id", "block_id", "evidence_ids", "source_polygon_ids", "window_pairs",
    }
    nearer = replace(collision, x=train_site.x + 225)
    assert split_violations([train_site], [nearer])["embargo_pairs"]


def models():
    return {
        "logistic": (make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                   LogisticRegression(random_state=SEED)), slice(0, 4)),
        "random_forest": (make_pipeline(SimpleImputer(strategy="median"),
                                       RandomForestClassifier(n_estimators=32, min_samples_leaf=5,
                                                              random_state=SEED, n_jobs=1)), slice(None)),
        "xgboost": (make_pipeline(SimpleImputer(strategy="median"),
                                  XGBClassifier(tree_method="hist", n_estimators=24, max_depth=4,
                                                learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                                                random_state=SEED, n_jobs=1)), slice(None)),
    }


def run_fold(block, sites, features, labels):
    test = np.array([site.block_id == block for site in sites])
    train = ~test
    violations = split_violations([s for s, keep in zip(sites, train) if keep],
                                  [s for s, keep in zip(sites, test) if keep])
    if violations:
        raise RuntimeError(f"Fixture split is invalid: {violations}")

    predictions, metrics = {}, {}
    for name, (model, columns) in models().items():
        train_features, eval_features = features[train, columns], features[test, columns]
        model.fit(train_features, labels[train])
        np.testing.assert_allclose(model[0].statistics_, np.nanmedian(train_features, axis=0))
        scores = model.predict_proba(eval_features)[:, 1]
        if not np.isfinite(scores).all():
            raise RuntimeError(f"Non-finite fixture scores from {name}")
        bundle = io.BytesIO()
        joblib.dump(model, bundle)
        bundle.seek(0)
        np.testing.assert_allclose(joblib.load(bundle).predict_proba(eval_features)[:, 1], scores)
        predictions[name] = scores
        metrics[name] = {
            "feature_names": FEATURES[columns],
            "average_precision": average_precision_score(labels[test], scores),
            "roc_auc": roc_auc_score(labels[test], scores),
            "reload_verified": True,
        }
    return {
        "evaluation_block": block,
        "training_sites": [s.site_id for s, keep in zip(sites, train) if keep],
        "evaluation_sites": [
            {"site_id": site.site_id, "label_type": LABEL_TYPE[label],
             "scores": {name: float(values[i]) for name, values in predictions.items()}}
            for i, (site, label) in enumerate(zip((s for s, keep in zip(sites, test) if keep), labels[test]))
        ],
        "positive_rate": float(labels[test].mean()),
        "fixture_metrics": metrics,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("runs/benchmark_fixture/baselines.json"))
    args = parser.parse_args()
    sites, features, labels = fixture()
    check_rejection(sites[0], sites[-1])
    report = {
        "data_status": "fixture", "release_status": "provisional", "benchmark_status": "unavailable",
        "seed": SEED, "embargo_m": 200, "full_window_cells": 64, "grid_cell_m": 30,
        "versions": {"scikit_learn": sklearn.__version__, "xgboost": xgboost.__version__},
        "folds": [run_fold(block, sites, features, labels) for block in sorted({s.block_id for s in sites})],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Three CPU baselines passed across three synthetic folds. Fixture report: {args.output}")


if __name__ == "__main__":
    main()
