"""Checks for the combined run. Uses temporary files and trains no models."""

import copy
import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

import scripts.hybrid_run as h
from scripts.protocol_v2 import purge, sha256

RULES = json.loads(h.RULES.read_text(encoding="utf-8"))


def stops(function, text):
    try:
        function()
    except SystemExit as error:
        assert text in str(error), error
        return str(error)
    raise AssertionError(f"Expected it to stop with {text!r}")


def rules_file(folder, change):
    rules = copy.deepcopy(RULES)
    change(rules)
    path = Path(folder) / "rules.json"
    path.write_text(json.dumps(rules))
    return path


def test_labels_and_replacement_rules():
    assert h.run_status(RULES) == "HYBRID"
    with tempfile.TemporaryDirectory() as folder:
        def one(r): r["datasets"]["rain_gauges"]["source"] = "real"
        stops(lambda: h.load_rules(rules_file(folder, one)), "together")

        def everything(r):
            for item in r["datasets"].values():
                item["source"] = "real"
        stops(lambda: h.load_rules(rules_file(folder, everything)), "v3.0 rules first")

        def all_but_one(r):
            everything(r)
            r["datasets"]["low_points"]["source"] = "synthetic"
        assert h.run_status(h.load_rules(rules_file(folder, all_but_one))) == "HYBRID"


def inspections(**change):
    row = {"data_status": "REAL", "record_id": "R1", "site_id": "S1", "event_id": "E1", "event_date": "2023-06-01", "flooded": 1,
           "latitude": 12.97, "longitude": 77.59}
    return pd.DataFrame([{**row, **change}])


def test_real_files_need_acceptance_and_allowed_dates():
    old = h.ROOT
    with tempfile.TemporaryDirectory() as folder:
        try:
            h.ROOT = Path(folder)
            rules = {"real_data_folder": "real"}
            (h.ROOT / "real").mkdir()
            path = h.ROOT / "real/f.csv"
            item = {"id": "H3+H4", "file": "f.csv", "accepted_on": "2026-12-05", "accepted_by": "A", "evidence": "letter", "reuse_terms": "ok"}

            def read(frame, **change):
                frame.to_csv(path, index=False)
                return h.read_real("inspections", {**item, "sha256": sha256(path), **change}, rules)

            assert len(read(inspections())) == 1
            stops(lambda: read(inspections(), evidence=""), "acceptance record")
            stops(lambda: read(inspections(), sha256="0"), "does not match")
            stops(lambda: read(inspections(), file="../f.csv"), "put the real file in")
            stops(lambda: read(inspections(data_status="SYNTHETIC")), "only real records")
            stops(lambda: read(inspections(record_id="SYN-1")), "only real records")
            stops(lambda: read(inspections(flooded=2)), "flooded must be")
            stops(lambda: read(inspections(event_date="01/06/2023")), "YYYY-MM-DD")
            locked = stops(lambda: read(inspections(event_date="2025-05-01", site_id="SECRET")), "was not used")
            assert "SECRET" not in locked
        finally:
            h.ROOT = old


def test_synthetic_rows_are_capped_and_kept_away():
    n, real_rows = 50, 100
    added = pd.DataFrame({"origin": ["added_synthetic"] * 400 + ["added_real"] * 30, "fold": [0, 1] * 215})
    rng = np.random.default_rng(0)
    xy = np.vstack([np.zeros((n, 2)), rng.uniform(0, 20000, (430, 2))])
    avoid = np.array([[10000.0, 10000.0]])
    rows = h.pick_added(added, n, xy, avoid, real_rows, RULES, 1200, np.random.default_rng(1), fold=0)
    chosen = added.iloc[rows - n]
    assert rows.min() >= n and len(set(rows)) == len(rows)
    assert (chosen.origin == "added_synthetic").sum() == real_rows, "synthetic rows must not outnumber real rows"
    real = (added.origin == "added_real") & (added.fold == 1) & purge(xy[n:], avoid, 1200)
    assert (chosen.origin == "added_real").sum() == real.sum(), "accepted real rows are not capped"
    assert (chosen.fold != 0).all() and purge(xy[rows], avoid, 1200).all()


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for test in tests:
        test()
        print("passed", test.__name__)
    print(f"All {len(tests)} combined-run checks passed.")
