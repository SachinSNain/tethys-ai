"""Run Protocol v2.1 one stage at a time.

    python -m scripts.run_protocol_v2 status
    python -m scripts.run_protocol_v2 prepare    read the BBMP list, make places and audit sheets, run the tests
    python -m scripts.run_protocol_v2 map-data   make the map layers if they are missing (about 5 GB of downloads)
    python -m scripts.run_protocol_v2 models     run the input checks, five models and overlap tests
    python -m scripts.run_protocol_v2 audit      score the completed 40-point location check
    python -m scripts.run_protocol_v2 all        run prepare, map-data and models

Location reviewers must not run `models`, `all` or open model results before they finish. No stage
uses May 2025 data. This script does not use Git. Running `models` again replaces the saved results.
"""

import argparse
import subprocess
import sys

from scripts.protocol_v2 import OUTPUT, PRIVATE, ROOT, load_config

STAGES = {
    "prepare": ["bbmp_points", "hotspot_inventory", "test_protocol_v2"],
    "map-data": ["rebuild_predictors_v03"],
    "models": ["hotspot_diagnostics", "hotspot_benchmark", "hotspot_overlap"],
    "audit": ["hotspot_audit"],
}
STACK = [ROOT / "runs/phase2/v0.3" / name for name in ("predictors_30m.tif", "valid_mask_30m.tif")]
ROADS = ROOT / "data/raw/phase2/v02/roads_2021_v03_grid.npz"
OSM = ROOT / "data/raw/phase2/v02/osm/india-210101.osm.pbf"


def has_map_data():
    return all(path.exists() for path in STACK) and (ROADS.exists() or OSM.exists())


def status():
    files = [
        ("BBMP PDF", ROOT / load_config()["inputs"]["bbmp_pdf"]["file"]), ("cleaned BBMP points", PRIVATE / "points.csv"),
        ("location audit sheets", PRIVATE / "audit/reviewer_a.csv"), ("map layers", STACK[0]), ("valid-cell mask", STACK[1]),
        ("road distances, or the map extract used to make them", ROADS if ROADS.exists() else OSM),
        ("model dataset", PRIVATE / "dataset.csv"), ("model results", OUTPUT / "results.json"),
        ("location audit result", OUTPUT / "audit_result.json"),
    ]
    for label, path in files:
        print(f"{'found  ' if path.exists() else 'missing'}  {label}: {path.relative_to(ROOT)}")
    print("This checks whether files exist, not whether they are correct or up to date.")


def run(stage):
    if stage == "map-data" and has_map_data():
        print("Map files found, so nothing was rebuilt. Check their SHA-256 values in docs/START_HERE_v3.md.")
        return
    if stage == "models":
        if not (PRIVATE / "points.csv").exists():
            raise SystemExit("Run the prepare stage first")
        if not has_map_data():
            raise SystemExit("Run the map-data stage first, or get the shared map files")
    for module in STAGES[stage]:
        print(f"\n> python -m scripts.{module}", flush=True)
        if subprocess.run([sys.executable, "-m", f"scripts.{module}"], cwd=ROOT).returncode:
            raise SystemExit(f"scripts.{module} failed. Fix the problem before continuing")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=["status", *STAGES, "all"])
    stage = parser.parse_args().stage
    if stage == "status":
        status()
        return
    for name in ("prepare", "map-data", "models") if stage == "all" else (stage,):
        run(name)
    print(f"\nFinished: {stage}")


if __name__ == "__main__":
    main()
