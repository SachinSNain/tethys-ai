"""Known-answer checks for the v2.2 augmentation test. Uses made-up data only."""

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd

from scripts.hotspot_augmentation import RULES, decide, extra_backgrounds, jitter
from scripts.protocol_v2 import purge

N = 200


def make_scene():
    valid = np.ones((N, N), bool)
    centre = lambda r, c: np.column_stack([(np.asarray(c) + 0.5) * 30, N * 30 - (np.asarray(r) + 0.5) * 30])
    config = {"backgrounds": {"built_up_bin_edges": [0.5], "major_road_within_m": 100, "min_spacing_m": 200}}
    return SimpleNamespace(valid=valid, domain=valid.copy(), names=["built_up", "row"], centre=centre, config=config,
                           major_road=np.full((N, N), 500.0), folds={"x_cuts": [3000.0], "y_cuts": [[], []]})


def make_table(scene):
    cells = [(50, 20), (150, 20), (100, 60), (100, 150)]
    xy = scene.centre([c[0] for c in cells], [c[1] for c in cells])
    return pd.DataFrame({"y": [1, 0, 1, 1], "fold": [0, 0, 0, 1], "stratum": 0, "x": xy[:, 0], "y_m": xy[:, 1],
                         "cells": [[c] for c in cells]})


def test_jitter():
    scene, rng = make_scene(), np.random.default_rng(1)
    table, focal = make_table(scene), np.stack([np.zeros((N, N)), np.tile(np.arange(N)[:, None], (1, N))]).astype("float32")
    X = np.array([focal[:, c[0][0], c[0][1]] for c in table.cells])
    xy, train = table[["x", "y_m"]].to_numpy(), np.array([0, 1, 2])
    settings = {"max_offset_m": 100, "attempts": 20}
    far, changed = np.ones((N, N), bool), 0
    for _ in range(30):
        moved, unmoved, new = jitter(scene, focal, far, table, X, train, xy[[3]], settings, 1200, rng)
        shift = np.hypot(*(new - xy[train]).T)
        assert unmoved == 0 and shift.max() <= 100 and purge(new, xy[[3]], 1200).all()
        # Inputs must come from the new position, not the old one.
        assert np.allclose(moved[:, 1], (N * 30 - new[:, 1]) / 30 - 0.5)
        changed += (shift > 0).sum()
    assert changed > 30
    far[:] = False  # backgrounds now have no allowed cells, but listed rows still do
    moved, unmoved, new = jitter(scene, focal, far, table, X, train, xy[[3]], settings, 1200, rng)
    assert unmoved == 1 and np.allclose(new[1], xy[1]) and np.allclose(moved[1], X[1])


def test_extra_backgrounds():
    scene, table = make_scene(), make_table(make_scene())
    focal, far = np.zeros((2, N, N), "float32"), np.ones((N, N), bool)
    far[:100] = False
    xy = table[["x", "y_m"]].to_numpy()
    inputs, short, new = extra_backgrounds(scene, focal, far, table, np.array([0, 1, 2]), xy[[3]], 3, 1200, np.random.default_rng(1))
    assert len(inputs) == 6 and short == 0 and purge(new, xy[[3]], 1200).all()
    assert (new[:, 1] < N * 30 - 100 * 30).all() and (new[:, 0] < 3000).all()
    both = np.vstack([new, xy[[1]]])
    gaps = np.hypot(*(both[:, None] - both[None]).transpose(2, 0, 1)) + np.eye(len(both)) * 1e9
    assert gaps.min() >= 200


def test_decision():
    rules = json.loads(RULES.read_text(encoding="utf-8"))
    rule = rules["decision"]
    assert rule["comparisons"] == len(rules["models"]) * (len(rules["variants"]) - 1)
    assert decide(0.02, 0.001, 0.0, rule)
    assert not decide(0.009, 0.001, 0.0, rule)
    assert not decide(0.02, 0.0, 0.0, rule)
    assert not decide(0.02, 0.001, -0.011, rule)


if __name__ == "__main__":
    for test in (test_jitter, test_extra_backgrounds, test_decision):
        test()
        print("passed", test.__name__)
