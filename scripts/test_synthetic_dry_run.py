"""Checks for the SYNTHETIC practice run. Uses temporary files and trains no models."""

import json
import re
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

import scripts.synthetic_dry_run as s


def stops(function, text):
    try:
        function()
    except SystemExit as error:
        assert text in str(error), error
    else:
        raise AssertionError(f"Expected it to stop with {text!r}")


def test_only_marked_rows_are_read():
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        s.save_table("drain_condition", pd.DataFrame({"segment_id": ["a"], "condition": [0.5], "encroachment_record": ["unknown"]}), folder)
        assert len(s.read_table("drain_condition", folder)) == 1
        path = folder / "SYNTHETIC_drain_condition.csv"
        path.write_text(path.read_text().replace("\nSYNTHETIC,", "\nreal,"))
        stops(lambda: s.read_table("drain_condition", folder), "must be marked SYNTHETIC")


def test_missing_values_cannot_give_a_score():
    weights = s.CFG["ranking"]["drain_weights"]
    full = dict.fromkeys(weights, 1.0)
    assert np.isclose(s.weighted(full, weights), 1)
    assert np.isnan(s.weighted({**full, "condition": np.nan}, weights))
    assert all(np.isclose(sum(s.CFG["ranking"][k].values()), 1) for k in ("drain_weights", "recharge_weights"))


def test_groundwater_needs_enough_wells_and_years():
    def well(name, ward, years):
        return [{"well_id": name, "ward": ward, "synthetic_year": y, "season": "pre_monsoon", "depth_m": 10.0 + y} for y in range(1, years + 1)]
    rows = pd.DataFrame(well("a", "W1", 3) + well("b", "W1", 4) + well("c", "W2", 4) + well("d", "W3", 2) + well("e", "W3", 4))
    out = s.ward_groundwater(rows, lambda frame: frame.ward.to_numpy())
    assert set(out) == {"W1"} and np.isclose(out["W1"], 2.5)  # wells change by 2 m and 3 m


def test_final_test_stops_after_a_change_and_runs_once():
    old = s.OUT, s.frozen_files
    with tempfile.TemporaryDirectory() as folder:
        try:
            s.OUT = Path(folder)
            s.frozen_files = lambda: {"map": "new"}
            s.save_json(s.OUT / "freeze.json", {"sha256": {"map": "old"}})
            stops(s.final_test, "Something changed after the freeze")
            assert not (s.OUT / "final_test.json").exists()
            stops(s.train, "frozen")
            stops(s.generate, "frozen")
            s.save_json(s.OUT / "final_test.json", {})
            stops(s.final_test, "already been run")
        finally:
            s.OUT, s.frozen_files = old


def test_real_pipeline_never_reads_this_data():
    own = {"synthetic_dry_run.py", "test_synthetic_dry_run.py", "hybrid_run.py", "test_hybrid_run.py"}  # separate development runs
    for path in [*(s.ROOT / "scripts").glob("*.py"), *(s.ROOT / "app").glob("*.py"), s.ROOT / "configs/protocol_v2.json"]:
        if path.name not in own:
            text = path.read_text(encoding="utf-8")
            assert "data/synthetic" not in text and "synthetic_dry_run" not in text, path.name
    code = (s.ROOT / "scripts/synthetic_dry_run.py").read_text(encoding="utf-8")
    assert not re.search(r"\bPRIVATE\b|verified_sites|flood_inventory|points\.csv|hb\.Scene\(", code)


def test_files_are_marked_and_have_no_real_dates():
    manifest = json.loads((s.DATA / "SYNTHETIC_manifest.json").read_text(encoding="utf-8"))
    assert manifest["data_status"] == "SYNTHETIC" and len(manifest["sha256"]) == 11
    for name in manifest["sha256"]:
        assert Path(name).name.startswith("SYNTHETIC_")
        text = (s.DATA / name).read_text(encoding="utf-8")
        assert "SYNTHETIC" in text and not re.search(r"\b20[12]\d-\d{2}-\d{2}\b", text), name


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for test in tests:
        test()
        print("passed", test.__name__)
    print(f"All {len(tests)} practice-run checks passed.")
