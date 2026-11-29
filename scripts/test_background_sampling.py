"""Exercise background sampling, held-out isolation and Parquet round trips."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pyarrow.parquet as pq

from scripts.sample_backgrounds import sampling_plan, write_manifest


def fixture():
    sites = []
    for zone, x in (("west", 780000), ("east", 782000), ("far", 788000)):
        for kind, delta in (("local", 450), ("edge", 600)):
            stratum = {"catchment_id": "fixture-catchment", "built_up_class": "high", "road_class": kind}
            key = f"{zone}-{kind}"
            x_positive = x + (25 if key == "east-edge" else delta)
            observations = [{
                "evidence_id": f"{key}-2024", "event_date_ist": "2024-10-15",
                "x": x_positive, "y": 1431100, "uncertainty_m": 30,
            }]
            if key == "west-edge":
                observations.append(dict(observations[0], evidence_id=f"{key}-2023",
                                         event_date_ist="2023-11-06", x=x_positive + 1))
            sites.append(dict(stratum, site_id=f"{key}-flood", label_type="positive", observations=observations))
            x_background = x + (1995 if key == "west-edge" else delta)
            y_background = 1431100 if key == "west-edge" else 1431550
            sites.append(dict(stratum, site_id=f"{key}-bg", label_type="background",
                              x=x_background, y=y_background))
    outer = {"west": ["390:715"], "east": ["391:715"], "far": ["394:715"]}
    return {
        "data_status": "fixture", "crs": "EPSG:32643", "split_version": "fixture-v1",
        "candidate_domain_id": "synthetic-roads-v1", "sites": sites, "outer_folds": outer,
        "inner_folds": {name: {k: v for k, v in outer.items() if k != name} for name in outer},
    }


def check_sampling(data):
    rows, report = sampling_plan(data)
    lookup = {(r["outer_fold"], r["inner_fold"], r["partition"], r["site_id"]): r for r in rows}
    assert report["benchmark_status"] == "unavailable"
    assert len(report["partition_checks"]) == 9
    assert lookup["east", None, "train", "west-edge-bg"]["eligible"]
    assert lookup["east", "west", "evaluation", "west-edge-bg"]["eligible"]
    assert lookup["west", None, "evaluation", "west-edge-bg"]["exclusion_reason"] == "near_eligible_flood_support"
    assert lookup[None, None, "refit", "west-edge-bg"]["exclusion_reason"] == "near_eligible_flood_support"
    assert len(lookup[None, None, "refit", "west-edge-flood"]["evidence_ids"]) == 2
    east_check = next(check for check in report["partition_checks"]
                      if check["outer_fold"] == "east" and check["inner_fold"] is None)
    assert east_check["point_split_violations"]["embargo_pairs"] == [("west-edge-bg", "east-edge-flood")]
    for size in ("32", "64"):
        assert ("west-edge-bg", "east-edge-flood") in east_check["window_overlap_pairs"][size]
    west_check = next(check for check in report["partition_checks"]
                      if check["outer_fold"] == "west" and check["inner_fold"] is None)
    assert west_check["shortfalls"]["evaluation"][0]["stratum"]["road_class"] == "edge"

    reversed_data = dict(data, sites=list(reversed(data["sites"])))
    assert sampling_plan(reversed_data) == (rows, report)

    modified = deepcopy(data)
    site = next(r for r in modified["sites"] if r["site_id"] == "east-edge-flood")
    site["observations"][0]["x"] += 300
    changed, _ = sampling_plan(modified)
    assert [r for r in rows if r["outer_fold"] == "east" and
            (r["partition"] == "train" or r["inner_fold"] is not None)] == [
                r for r in changed if r["outer_fold"] == "east" and
                (r["partition"] == "train" or r["inner_fold"] is not None)]

    site["observations"][0]["event_date_ist"] = "2025-05-19"
    try:
        sampling_plan(modified)
    except ValueError as error:
        assert "development period" in str(error)
    else:
        raise AssertionError("The May holdout reached development sampling")


def check_evaluation_background_separation(data):
    data = deepcopy(data)
    candidate = next(r for r in data["sites"] if r["site_id"] == "east-edge-bg")
    candidate.update(x=782150, y=1431250)
    rows, report = sampling_plan(data, separate_evaluation_backgrounds=True)
    baseline, _ = sampling_plan(data)
    assert report["settings"]["policy_version"] == "matched-background-v2"
    assert [r for r in rows if r["partition"] != "evaluation"] == [
        r for r in baseline if r["partition"] != "evaluation"
    ]
    background = next(r for r in rows if r["outer_fold"] == "east" and r["inner_fold"] is None
                      and r["partition"] == "evaluation" and r["site_id"] == "east-edge-bg")
    assert not background["eligible"]
    assert background["exclusion_reason"] == "cross_partition_support_conflict"
    check = next(r for r in report["partition_checks"] if r["outer_fold"] == "east" and r["inner_fold"] is None)
    assert check["shortfalls"]["evaluation"][0]["stratum"]["road_class"] == "edge"
    assert all("east-edge-bg" not in pair for pairs in check["window_overlap_pairs"].values() for pair in pairs)
    assert check["point_split_violations"]["embargo_pairs"] == [("west-edge-bg", "east-edge-flood")]
    modified = deepcopy(data)
    site = next(r for r in modified["sites"] if r["site_id"] == "east-edge-flood")
    site["observations"][0]["x"] += 300
    changed, _ = sampling_plan(modified, separate_evaluation_backgrounds=True)
    assert [r for r in rows if r["outer_fold"] == "east" and
            (r["partition"] == "train" or r["inner_fold"] is not None)] == [
                r for r in changed if r["outer_fold"] == "east" and
                (r["partition"] == "train" or r["inner_fold"] is not None)]


def check_positive_fold_groups(data):
    conflict = deepcopy(data)
    try:
        sampling_plan(conflict, enforce_positive_fold_groups=True)
    except ValueError as error:
        assert "Outer design" in str(error) and "window_pairs" in str(error)
    else:
        raise AssertionError("Outer fold split two positive sites with overlapping windows")

    conflict["outer_folds"] = {"near": ["390:715", "391:715"], "far": ["394:715"]}
    conflict["inner_folds"] = {"far": {"west": ["390:715"], "east": ["391:715"]}}
    try:
        sampling_plan(conflict, enforce_positive_fold_groups=True)
    except ValueError as error:
        assert "Inner design for far" in str(error) and "window_pairs" in str(error)
    else:
        raise AssertionError("Inner fold split two positive sites with overlapping windows")
    conflict["inner_folds"] = {}
    sampling_plan(conflict, enforce_positive_fold_groups=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("runs/benchmark_fixture/background_sampling"))
    args = parser.parse_args()
    data = fixture()
    check_sampling(data)
    check_evaluation_background_separation(data)
    check_positive_fold_groups(data)

    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    inputs = output / "input.json"
    inputs.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    manifest = write_manifest(inputs, output)
    digest = sha256(manifest.read_bytes()).hexdigest()
    report = json.loads((output / "sampling_report.json").read_bytes())
    assert sha256(write_manifest(inputs, output).read_bytes()).hexdigest() == digest
    assert report["sampling_manifest_sha256"] == digest
    table = pq.read_table(manifest)
    assert table.schema.metadata[b"data_status"] == b"fixture"
    assert table.schema.metadata[b"release_status"] == b"provisional"
    assert table.to_pylist() == sampling_plan(data)[0]
    print(f"Background sampling checks passed. Fixture manifest: {manifest}")


if __name__ == "__main__":
    main()
