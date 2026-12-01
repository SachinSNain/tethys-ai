"""Known-answer checks for ward screening. Uses made-up wards only."""

import json

import numpy as np
import pandas as pd

from scripts.ward_screening import RULES, screen

rules = json.loads(RULES.read_text(encoding="utf-8"))


def wards():
    return pd.DataFrame({"ward_key": list("abcdefghi"), "extent_share": [1.0] * 8 + [0.5], "scored_share": [1.0] * 9,
                         "high_class_share": [.8, .7, .6, .5, .4, .3, .2, .1, .9],
                         "exposed_population": [800, 700, 600, 500, 400, 300, 200, 100, 900.0],
                         "unit_category": ["Over-exploited"] * 9})


def test_ranks_and_eligibility():
    out, limit, cutoff = screen(wards(), rules)
    assert not out.eligible[8] and pd.isna(out.screening_rank[8]) and pd.isna(out.dual_stress_regional[8])
    assert list(out.screening_rank[:8]) == list(range(1, 9)) and cutoff == 2
    assert out.dual_stress_regional.sum() == 2 and out.always_top_quarter.sum() == 2
    assert (out.best_rank[:8] == out.worst_rank[:8]).all()


def test_missing_data_cannot_raise_a_rank():
    table = wards()
    table.loc[0, "exposed_population"] = np.nan
    out, *_ = screen(table, rules)
    assert not out.eligible[0] and pd.isna(out.screening_rank[0])


def test_weights_and_groundwater():
    table = wards()
    table.loc[:7, "exposed_population"] = table.exposed_population[:8].to_numpy()[::-1]
    out, *_ = screen(table, rules)
    assert out.best_rank[0] == 1 and out.worst_rank[0] == 8 and not out.always_top_quarter[0]
    table["unit_category"] = ["Safe"] * 4 + [None] * 5
    out, *_ = screen(table, rules)
    assert out.dual_stress_regional.sum() == 0 and out.dual_stress_regional[4:].isna().all()


if __name__ == "__main__":
    for test in (test_ranks_and_eligibility, test_missing_data_cannot_raise_a_rank, test_weights_and_groundwater):
        test()
        print("passed", test.__name__)
