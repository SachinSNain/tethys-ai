"""Known-answer checks for Protocol v2: python -m scripts.test_protocol_v2"""

import copy
from types import SimpleNamespace

import numpy as np
import pandas as pd
import torch

from scripts import bbmp_points, hotspot_audit
from scripts.hotspot_benchmark import (
    Patches, best_threshold, bootstrap, build_cohort, disk, exact_shapley, fit_tabular, fit_unet, focal_mean, grad_cam, sample_backgrounds, select, split,
    verified_check,
)
from scripts.hotspot_diagnostics import variogram, vif
from scripts.hotspot_inventory import audit_sample, build, clean
from scripts.hotspot_overlap import matched_permutation
from scripts.protocol_v2 import ROOT, block_of, fold_of, group_points, load_config, make_folds, purge, wilson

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
                          "role": ["listed", "listed", "background", "verified", "verified_background"]})
    train, evaluation = split(table, 0, CONFIG)
    assert evaluation.tolist() == [0] and train.tolist() == [1, 2], "verified rows must never be used for training"


def test_verified_rows_take_part_in_purge():
    """Dropping verified rows before split() changes the training data, so the full table is needed."""
    config = {"folds": {"purge_chebyshev_m": 1200}}
    table = pd.DataFrame({"role": ["listed", "background", "verified", "listed"], "fold": [0, 0, 1, 1],
                          "x": [0.0, 9000.0, 1000.0, 20000.0], "y_m": [0.0] * 4})
    train, evaluation = split(table, 1, config)
    assert list(train) == [1] and list(evaluation) == [2, 3]
    early = table[table.role != "verified"].reset_index(drop=True)
    assert list(split(early, 1, config)[0]) == [0, 1]


def source_row(i, section, lat, lon, name="Place", remark="", radius=100):
    return {"source_row": f"T-{i}", "section": section, "subsection": "", "severity": "moderate", "number": i, "name": name,
            "latitude": lat, "longitude": lon, "listed_radius_m": radius, "remark": remark}


def test_parser():
    text = "\n".join([
        "EAST ZONE", "a) Severely Vulnerable Places",
        "    1     First place                  13.0111111              77.6111111                150            De-silted     878.000",
        "b) Moderately Vulnerable Places",
        "    1     Short latitude road          12.98                   77.5555555                50             Already tackled",
        "    2     Page heading overlap         12.922222               77.622222                 150radius (m)  RSD         (m)",
        "    3     Metres suffix                12.933333               77.533333                 200M           Already tackled",
        "    4     No coordinates                                                                              tackled"])
    rows = bbmp_points.parse(text)
    assert [(r["severity"], r["number"]) for r in rows] == [("severe", 1), ("moderate", 1), ("moderate", 2), ("moderate", 3), ("moderate", 4)]
    assert [r["listed_radius_m"] for r in rows] == [150, 50, 150, 200, ""]
    assert rows[1]["latitude"] == "12.98" and rows[4]["latitude"] == "" and "tackled" in rows[4]["remark"]
    assert rows[0]["remark"] == "De-silted", "the RL column is not part of the remark"


def test_bad_coordinates_are_excluded_not_fixed():
    rows = [source_row(i, "East", f"12.9{70 + i}", f"77.6{10 + i}") for i in range(6)]
    rows += [source_row(10, "East", "12.8308333", "77.6577778"), source_row(11, "East", "", ""),
             source_row(12, "East", "12.975", "77.615", remark="Low lying area, already tackled", name="Near lake")]
    out = {r["source_row"]: r for r in clean(rows, CONFIG)}
    assert out["T-10"]["status"] == "excluded" and "too far" in out["T-10"]["exclusion_reason"]
    assert out["T-10"]["latitude"] == "12.8308333", "printed coordinates must never be changed"
    assert out["T-11"]["exclusion_reason"] == "no coordinates" and out["T-0"]["status"] == "used"
    assert all(out["T-12"][k] for k in ("low_lying_flag", "tackled_flag", "water_name_flag"))


def test_real_list():
    if not (ROOT / CONFIG["inputs"]["bbmp_pdf"]["file"]).exists():
        print("  the BBMP PDF is not here; run scripts.bbmp_points to check the real list")
        return
    rows, places, folds = build(CONFIG)
    used = [r for r in rows if r["status"] == "used"]
    assert len(rows) == 209 and len(used) == 189 and sum(p["role"] == "development" for p in places) == 171
    assert len({r["point_id"] for r in rows}) == 209 and all("place_id" not in r for r in rows if r["status"] == "excluded")
    spread = 0
    for place in {r["place_id"] for r in used}:
        members = [r for r in used if r["place_id"] == place]
        assert len({(r["fold"], r["role"]) for r in members}) == 1
        centre = np.mean([(r["x"], r["y"]) for r in members], axis=0)
        spread = max(spread, *(np.hypot(r["x"] - centre[0], r["y"] - centre[1]) for r in members))
    # Patches of grouped members must also stay apart, so check the real spread on both sides.
    assert CONFIG["folds"]["purge_chebyshev_m"] > CONFIG["models"]["hydro_unet"]["patch_cells"] * 30 + spread + 60, spread
    limit = CONFIG["positives"]["reserve_within_m_of_verified"]
    assert all((p["role"] == "reserved_near_verified") == (p["nearest_verified_m"] <= limit) for p in places)
    sample = audit_sample(rows, 40, 42)
    assert len({r["point_id"] for r in sample}) == 40 and {r["role"] for r in sample} == {"development"}
    assert [r["point_id"] for r in sample] == [r["point_id"] for r in audit_sample(list(reversed(rows)), 40, 42)]


def test_backgrounds_stay_outside_listed_radius():
    size = 160
    config = copy.deepcopy(CONFIG)
    config["backgrounds"].update(per_positive=20, per_verified_site=5, min_spacing_m=60)
    cube = np.random.default_rng(3).uniform(0.3, 0.35, (9, size, size)).astype("float32")
    centre = lambda r, c: np.column_stack([(np.asarray(c) + 0.5) * 30, size * 30 - (np.asarray(r) + 0.5) * 30])
    scene = SimpleNamespace(config=config, cube=cube, valid=np.ones((size, size), bool), domain=np.ones((size, size), bool),
                            names=[f"f{i}" for i in range(7)] + ["built_up", "water_distance"],
                            major_road=np.full((size, size), 500.0), verified={"site": (600.0, 600.0)},
                            folds={"x_cuts": [], "y_cuts": [[]]}, focal=lambda radius: cube, centre=centre,
                            cell=lambda x, y: (int((size * 30 - y) // 30), int(x // 30)))
    points = pd.DataFrame([{"place_id": "big", "x": 2400.0, "y": 2400.0, "listed_radius_m": 1000.0, "role": "development", "fold": 0},
                           {"place_id": "none", "x": 4400.0, "y": 4400.0, "listed_radius_m": np.nan, "role": "reserved", "fold": 0}])
    table, features, _ = build_cohort(scene, points, 100)
    background = table[table.y == 0]
    gap = lambda x, y: np.hypot(background.x - x, background.y_m - y).min()
    assert len(background) == 25 and len(features) == len(table)
    assert gap(2400, 2400) >= 1000 and gap(4400, 4400) >= 300 and gap(600, 600) >= 300
    assert set(table.role) == {"listed", "background", "verified", "verified_background"}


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


def test_exact_shapley():
    rng = np.random.default_rng(5)
    rows, reference = rng.normal(size=(4, 3)), rng.normal(size=(6, 3))
    weights = np.array([2.0, -1.0, 0.0])
    values = exact_shapley(lambda A: A @ weights, rows, reference)
    assert np.allclose(values, (rows - reference.mean(axis=0)) * weights), "known answer for a linear model"
    product = exact_shapley(lambda A: A[:, 0] * A[:, 1], np.array([[1.0, 1.0, 5.0]]), np.zeros((1, 3)))
    assert np.allclose(product, [[0.5, 0.5, 0.0]]), "two interacting features share the effect"


def test_diagnostics_and_permutation():
    rng = np.random.default_rng(6)
    X = rng.normal(size=(4000, 3))
    assert all(abs(v - 1) < 0.01 for v in vif(X))
    correlated = np.column_stack([X[:, 0], X[:, 0] + X[:, 1], X[:, 2]])
    assert abs(vif(correlated)[0] - 2) < 0.15 and vif(np.column_stack([X[:, 0], X[:, 0] * 3]))[0] is None
    xy = rng.uniform(0, 10000, (500, 2))
    smooth = variogram(xy, np.sin(xy[:, 0] / 3000), 1000, 5000)
    assert smooth[0]["semivariance"] < 0.2 * smooth[-1]["semivariance"]
    strata = np.repeat(["a", "b", "only_listed"], [40, 40, 5])
    listed = np.concatenate([np.arange(40) < 10, np.arange(40) < 10, np.ones(5, bool)])
    strong = matched_permutation(listed.copy(), listed, strata, 200, 0)
    assert strong["matched_difference"] == 1 and strong["p_value_two_sided"] < 0.01
    assert strong["listed_places_used"] == 20 and strong["listed_places_without_a_match"] == 5
    # A difference explained only by the stratum must not count.
    confounded = matched_permutation(strata == "a", listed, strata, 200, 0)
    assert confounded["matched_difference"] == 0 and confounded["p_value_two_sided"] == 1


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
    blank = lambda who: {f"BP-{i}": {"location_matches_name": "yes", "place_type": "spot", "reviewer": who,
                                    "review_date": "2026-12-01"} for i in range(10)}
    a, b, agreed = blank("A"), blank("B"), blank("A and B")
    result = hotspot_audit.score(a, b, agreed, rules)
    assert result["passed"] and result["wrong_location_rate"] == 0
    a["BP-0"]["location_matches_name"] = agreed["BP-0"]["location_matches_name"] = "no"
    result = hotspot_audit.score(a, b, agreed, rules)
    assert result["passed"] and result["agreement"]["location_matches_name"]["share"] == 0.9
    a["BP-1"]["location_matches_name"] = agreed["BP-1"]["location_matches_name"] = "no"
    assert not hotspot_audit.score(a, b, agreed, rules)["passed"], "2 of 10 wrong is over the limit"
    agreed["BP-5"]["location_matches_name"] = "no"
    raises(lambda: hotspot_audit.score(a, b, agreed, rules), "differs from what both reviewers said")
    raises(lambda: hotspot_audit.score(blank("A"), blank(" a ".strip()), blank("x"), rules), "two different people")
    empty = blank("A")
    empty["BP-3"]["location_matches_name"] = ""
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
