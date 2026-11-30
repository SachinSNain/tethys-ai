"""Known-answer checks for Protocol v2: python -m scripts.test_protocol_v2"""

import copy
from types import SimpleNamespace

import numpy as np
import pandas as pd
import torch

from scripts import hotspot_audit
from scripts.hotspot_benchmark import (
    Patches, best_threshold, bootstrap, disk, fit_tabular, fit_unet, focal_mean, grad_cam, sample_backgrounds, select, split,
    verified_check,
)
from scripts.hotspot_inventory import audit_sample, build
from scripts.protocol_v2 import block_of, fold_of, group_points, load_config, make_folds, purge, wilson

CONFIG = load_config()


def raises(function, text):
    try:
        function()
    except ValueError as error:
        assert text in str(error), error
    else:
        raise AssertionError(f"Expected an error about {text!r}")


def test_groups_and_folds():
    groups = group_points([(0, 0), (90, 0), (180, 0), (400, 0)], 100)
    assert groups[0] == groups[1] == groups[2] != groups[3]
    xy = np.random.default_rng(1).uniform(0, 24000, (300, 2))
    folds = make_folds(xy, 3, 2, 2000)
    labels = fold_of(xy, folds)
    assert set(labels) == set(range(6)) and np.bincount(labels).min() >= 25
    owner = {}
    for (x, y), label in zip(xy, labels):
        assert owner.setdefault(block_of(x, y, 2000), label) == label, "a block crosses areas"


def test_purge_separates_patches():
    """A purged training patch can never share a cell with an evaluation patch."""
    distance = CONFIG["folds"]["purge_chebyshev_m"]
    size = CONFIG["models"]["hydro_unet"]["patch_cells"]
    spread = CONFIG["positives"]["group_within_m"]  # a grouped place's members can sit this far from its mean
    assert distance > size * 30 + spread + 30
    train = np.array([[0, 0], [distance - 1, 0], [distance, 0], [0, distance]])
    assert purge(train, [[0, 0]], distance).tolist() == [False, False, True, True]
    table = pd.DataFrame({"x": [0, 1300, 5000, 5000, 5000], "y_m": [0.0] * 5, "fold": [0, 1, 1, 1, 1],
                          "role": ["hotspot", "hotspot", "background", "verified", "verified_background"]})
    train, evaluation = split(table, 0, CONFIG)
    assert evaluation.tolist() == [0] and train.tolist() == [1, 2], "verified rows must never be used for training"


def test_real_hotspots():
    rows, places, folds = build(CONFIG)
    assert len(rows) == 261 and {r["source_list"] for r in rows} == {"flood_vulnerable", "flood_prone"}
    assert len({r["hotspot_id"] for r in rows}) == 261
    for place in {r["place_id"] for r in rows}:
        members = [r for r in rows if r["place_id"] == place]
        assert len({(r["fold"], r["role"]) for r in members}) == 1
        centre = np.mean([(r["x"], r["y"]) for r in members], axis=0)
        assert max(np.hypot(r["x"] - centre[0], r["y"] - centre[1]) for r in members) <= 100
    limit = CONFIG["positives"]["reserve_within_m_of_verified"]
    assert all((p["role"] == "reserved_near_verified") == (p["nearest_verified_m"] <= limit) for p in places)
    sample = audit_sample(rows, 40, 42)
    assert len({r["hotspot_id"] for r in sample}) == 40 and {r["role"] for r in sample} == {"development"}
    assert [r["hotspot_id"] for r in sample] == [r["hotspot_id"] for r in audit_sample(rows, 40, 42)]


def test_support_and_patch_alignment():
    cube = np.zeros((1, 80, 80), "float32")
    cube[0, 40, 50] = 1
    valid = np.ones((80, 80), bool)
    mean = focal_mean(cube, valid, 100)[0]
    assert np.isclose(mean[40, 50], 1 / disk(100).sum()) and mean[40, 54] == 0 and mean[40, 53] > 0
    valid[0, 0] = False
    assert np.isnan(focal_mean(cube, valid, 100)[0, 0, 0])
    scene = SimpleNamespace(cube=cube, config=CONFIG)
    patches = Patches(scene, 100)
    half = patches.size // 2
    for cell in ((40, 50), (0, 0), (79, 79)):
        cube[0] = 0
        cube[0][cell] = 1
        patch = Patches(scene, 100).get([cell])[0, 0]
        assert patch.shape == (patches.size, patches.size) and patch[half, half] == 1
    assert patches.support[half, half] and patches.support.sum() == disk(100).sum()


def test_backgrounds():
    xy = np.array([(x * 100.0, 0.0) for x in range(20)])
    pool = np.column_stack([np.zeros(20, int), np.arange(20)])
    strata = np.array([0, 1] * 10)
    cells, short = sample_backgrounds(pool, xy, strata, {0: 2, 1: 50}, [(0, 0)], 200, np.random.default_rng(0))
    chosen = xy[cells[:, 1]]
    gaps = np.abs(chosen[:, None, 0] - chosen[None, :, 0])[~np.eye(len(chosen), dtype=bool)]
    assert gaps.min() >= 200 and np.abs(chosen[:, 0]).min() >= 200
    assert (cells[:, 1] % 2 == 0).sum() == 2 and short["1"] > 0


def test_models():
    rng = np.random.default_rng(0)
    names = ["elevation", "slope", "tpi_90m", "tpi_300m", "ndvi", "ndbi", "mndwi", "built_up", "water_distance"]
    X = rng.normal(size=(120, 9)).astype("float32")
    y = (X[:, 2] < -0.4).astype(int)
    X[0, 0] = np.nan
    for name in ("logistic_regression", "random_forest", "xgboost"):
        scores = fit_tabular(name, X, y, names, CONFIG)(X)
        assert scores[y == 1].mean() > scores[y == 0].mean() + 0.2, name
    config = copy.deepcopy(CONFIG)
    config["models"]["hydro_unet"].update(epochs=1, width=8)
    cube = rng.normal(size=(9, 100, 100)).astype("float32")
    cells = [(int(r), int(c)) for r, c in rng.integers(0, 100, (24, 2))]
    table = pd.DataFrame({"cells": [[c] for c in cells], "y": [0, 1] * 12})
    patches = Patches(SimpleNamespace(cube=cube, config=config), 100)
    train = np.arange(16)
    raw = patches.get(cells)
    first = fit_unet(patches, table, train, names, config)(raw)
    # Labels on held-out rows must not affect the fitted model.
    table.loc[16:, "y"] = 1 - table.loc[16:, "y"]
    predict = fit_unet(patches, table, train, names, config)
    assert np.array_equal(first, predict(raw)), "held-out labels changed the model"
    cam = grad_cam(predict, raw[:3])
    assert cam.shape == (3, 32, 32) and (cam >= 0).all()
    assert all(np.isclose(total, 1) or total == 0 for total in cam.sum(axis=(1, 2)))
    assert not predict.model.fine_decoder._forward_hooks


def test_metrics_and_selection():
    assert best_threshold(np.array([0, 0, 1, 1]), np.array([0.1, 0.2, 0.8, 0.9])) == 0.8
    entry = lambda ap, auc=0.7: {"mean_average_precision": ap, "mean_roc_auc": auc}
    rule = CONFIG["selection"]
    assert select({"logistic_regression": entry(0.50), "random_forest": entry(0.509)}, rule) == "logistic_regression"
    assert select({"logistic_regression": entry(0.48), "random_forest": entry(0.50), "xgboost": entry(0.505),
                   "ft_transformer": entry(0.506), "hydro_unet": entry(0.9)}, rule) == "xgboost"
    pred = pd.DataFrame({"fold": [0] * 8, "block_id": list("aabbccdd"), "y": [0, 1] * 4, "m": [0.1, 0.9] * 4})
    draws = bootstrap(pred, ["m"], 20, 0)["m"]
    assert draws.shape == (20, 2) and np.allclose(draws, 1)
    check = pd.DataFrame({"row_id": ["s", "b1", "b2", "other"], "role": ["verified"] + ["verified_background"] * 3,
                          "fold": [0, 0, 0, 1], "m": [0.5, 0.4, 0.5, 0.9]})
    result, ranks = verified_check(check, ["m"], 20, 0)
    assert ranks["m"]["s"] == 0.75 and result["m"]["sites"] == 1, "use only backgrounds in the same area, with half for ties"
    alone = pd.concat([check, pd.DataFrame({"row_id": ["alone"], "role": ["verified"], "fold": [5], "m": [0.9]})])
    result, ranks = verified_check(alone, ["m"], 20, 0)
    assert result["m"]["sites_without_backgrounds"] == ["alone"] and list(ranks["m"]) == ["s"]


def test_audit():
    rules = {**CONFIG["audit"], "sample_size": 10}
    blank = lambda who: {f"OH-{i}": {"location_matches_name": "yes", "place_type": "spot", "reviewer": who,
                                    "review_date": "2026-12-01"} for i in range(10)}
    a, b, agreed = blank("A"), blank("B"), blank("A and B")
    result = hotspot_audit.score(a, b, agreed, rules)
    assert result["passed"] and result["wrong_location_rate"] == 0
    a["OH-0"]["location_matches_name"] = agreed["OH-0"]["location_matches_name"] = "no"
    result = hotspot_audit.score(a, b, agreed, rules)
    assert result["passed"] and result["agreement"]["location_matches_name"]["share"] == 0.9
    a["OH-1"]["location_matches_name"] = agreed["OH-1"]["location_matches_name"] = "no"
    assert not hotspot_audit.score(a, b, agreed, rules)["passed"], "2 of 10 wrong is over the limit"
    agreed["OH-5"]["location_matches_name"] = "no"
    raises(lambda: hotspot_audit.score(a, b, agreed, rules), "differs from what both reviewers said")
    raises(lambda: hotspot_audit.score(blank("A"), blank(" a ".strip()), blank("x"), rules), "two different people")
    empty = blank("A")
    empty["OH-3"]["location_matches_name"] = ""
    raises(lambda: hotspot_audit.score(empty, blank("B"), blank("x"), rules), "needs valid answers")
    low, high = wilson(0, 40)
    assert low == 0 and 0.08 < high < 0.10


def main():
    torch.use_deterministic_algorithms(True)
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for test in tests:
        test()
        print("passed", test.__name__)
    print(f"All {len(tests)} Protocol v2 checks passed.")


if __name__ == "__main__":
    main()
