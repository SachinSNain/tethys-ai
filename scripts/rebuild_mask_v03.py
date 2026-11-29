"""Rebuild a predictor validity mask without QGIS or GRASS, and check it against the record.

    python -m scripts.rebuild_mask_v03 [--stack runs/phase2/v0.3] [--workers 16]

Works for the v0.3 stack (default) and the v0.2 stack, which share the method and manifest layout.

The full v0.3 build (`scripts.reproduce_v03`) needs Windows, QGIS and GRASS for the flow
gates. The validity mask does not: it is the AND of finite values over the nine retained
bands (v0.3 records 1,675,971 valid cells, v0.2 records 398,963). This script rebuilds the three
Sentinel-2 bands with the unchanged v0.2 compositing code, from the 54 pinned scenes in the
manifest, then checks:

1. the rebuilt scene list against the recorded `s2_scenes.json` SHA-256;
2. each scene's clear fraction on the stack against the manifest (4 decimal places);
3. the Sentinel-2 valid-cell count against the recorded mask count.

The full mask is a subset of the Sentinel-2 valid cells, so equal counts mean the two cell
sets are identical, and the mask is written. Its file hash is compared with the record and
reported; GDAL versions may change the bytes without changing the values.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

import scripts.build_stack_v02 as build
from scripts.fetch_phase2_v02 import CACHE
from scripts.fetch_s2_planetary import fetch as fetch_planetary, match_scenes
from scripts.phase2_v02_grid import ROOT, StackGrid

DEFAULT_STACK = ROOT / "runs/phase2/v0.3"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def recorded_grid(stack):
    grid = json.loads((stack / "grid.json").read_text(encoding="utf-8"))
    scale, _, west, _, _, north = grid["crs_transform"]
    height, width = grid["shape"]
    if scale != build.CELL:
        raise SystemExit("Unexpected cell size in grid.json")
    return StackGrid(int(west), int(north), int(width), int(height))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--attempts", type=int, default=8)
    parser.add_argument("--stack", type=Path, default=DEFAULT_STACK)
    parser.add_argument("--output", type=Path, help="Defaults to <stack>/valid_mask_30m.tif")
    args = parser.parse_args()
    STACK = args.stack if args.stack.is_absolute() else ROOT / args.stack
    args.output = args.output or STACK / "valid_mask_30m.tif"

    manifest = json.loads((STACK / "feature_manifest.json").read_text(encoding="utf-8"))
    grid = recorded_grid(STACK)
    cache = CACHE / "v02" / f"grid_{grid.west}_{grid.north}_{grid.width}x{grid.height}"
    cache.mkdir(parents=True, exist_ok=True)
    recorded = manifest["sentinel2"]["scenes"]

    scene_list = cache / "s2_scenes.json"
    if not scene_list.exists():
        pinned = [{"id": s["matched_pinned_acquisition"], "properties": {"datetime": f"{s['date']}T00:00:00Z"}}
                  for s in recorded]
        scene_list.write_text(json.dumps(match_scenes(pinned)), encoding="utf-8")
    scenes = json.loads(scene_list.read_text(encoding="utf-8"))
    list_hash = sha256_bytes(scene_list.read_bytes())
    checks = {"scene_list_sha256_matches": list_hash == manifest["inputs"]["s2_scene_list"]["sha256"]}
    if [s["id"] for s in scenes] != [s["id"] for s in recorded] or [
            s["properties"]["s2:processing_baseline"] for s in scenes] != [s["processing_baseline"] for s in recorded]:
        raise SystemExit("Planetary Computer no longer returns the recorded scenes and baselines")

    fetch_planetary(scenes, grid, cache / "s2", args.workers, args.attempts)

    print("Sentinel-2 composite (unchanged v0.2 code)", flush=True)
    composite, _, used = build.spectral_composite(cache, grid)
    fractions = {s["id"]: s["clear_fraction_on_stack"] for s in recorded}
    mismatched = [s["id"] for s in used if s["clear_fraction_on_stack"] != fractions[s["id"]]]
    checks["scene_clear_fractions_match"] = not mismatched
    if mismatched:
        raise SystemExit(f"Clear fractions differ from the record for {len(mismatched)} scenes: {mismatched[:3]}")

    bands = {
        "ndvi": build.normalized_difference(composite["nir"], composite["red"]),
        "ndbi": build.normalized_difference(composite["swir16"], composite["nir"]),
        "mndwi": build.normalized_difference(composite["green"], composite["swir16"]),
    }
    valid = np.all([np.isfinite(v.astype("float32")) for v in bands.values()], axis=0)
    expected = manifest["mask"]["valid_pixels"]
    checks.update(spectral_valid_cells=int(valid.sum()), recorded_valid_cells=expected,
                  total_cells=int(valid.size))
    if valid.size != manifest["mask"]["total_pixels"] or int(valid.sum()) != expected:
        raise SystemExit(f"Sentinel-2 validity gives {int(valid.sum())} cells, the record {expected}; mask not written")

    tags = {"data_status": "real", "release_status": "provisional",
            "predictor_cutoff": build.CUTOFF, "stack_version": manifest["stack_version"]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    build.write_cog(args.output, grid, [valid], "uint8",
                    ["valid_pixel (1 = all retained predictors present)"], tags=tags)
    digest = sha256_file(args.output)
    checks.update(mask_sha256=digest, recorded_mask_sha256=manifest["files"]["valid_mask_30m.tif"],
                  mask_file_identical=digest == manifest["files"]["valid_mask_30m.tif"])
    report = STACK / "mask_rebuild_check.json"
    report.write_text(json.dumps({
        "purpose": "Cross-platform rebuild of the v0.3 validity mask from the pinned Sentinel-2 scenes",
        "method": "Unchanged v0.2 spectral_composite and normalized_difference; mask = finite ndvi, ndbi and mndwi. "
                  "The recorded mask is the AND over nine bands, so equal valid counts imply identical cell sets.",
        "scenes": len(scenes), "checks": checks,
    }, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(checks, indent=2))


if __name__ == "__main__":
    main()
