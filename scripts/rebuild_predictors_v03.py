"""Rebuild the nine retained v0.3 predictor bands without QGIS or GRASS, and check them.

    python -m scripts.rebuild_predictors_v03 [--workers 16]

The full v0.3 build needs Windows, QGIS and GRASS only to test the flow bands. Those bands failed
their gates and are not in the stack. This script reuses the unchanged v0.2 functions for the nine
bands that are, on the recorded v0.3 grid. It downloads about 5 GB of public inputs on the first run.

Checks, all against runs/phase2/v0.3/feature_manifest.json:
- SHA-256 of both DEM tiles and the dated OSM extract
- every mask check in scripts.rebuild_mask_v03 (scene list, clear fractions, valid cells)
- each band's NoData count, minimum, median and maximum

predictors_30m.tif is written only if every check passes. File bytes may differ between GDAL
versions, so its hash is reported but is not a pass condition. The manifest is never changed.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys

import numpy as np

import scripts.build_stack_v02 as build
import scripts.fetch_phase2_v02 as fetch
from scripts.fetch_s2_planetary import fetch as fetch_planetary, match_scenes
from scripts.phase2_v02_grid import ROOT
from scripts.rebuild_mask_v03 import recorded_grid

STACK = ROOT / "runs/phase2/v0.3"
REPORT = STACK / "predictor_rebuild_check.json"
# Relative to each band's recorded range. Covers platform arithmetic, not a change of method.
TOLERANCE = 1e-4
SCENES_PER_BATCH = 6  # uncompressed parts use about 0.14 GB per scene
MIN_FREE_GB = 2.5


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def fetch_checked(url, path, expected):
    path.parent.mkdir(parents=True, exist_ok=True)
    fetch.download(url, path)
    if sha256(path) != expected:
        raise SystemExit(f"{path.name} does not match its recorded SHA-256")


def check_space():
    free = shutil.disk_usage(ROOT).free / 1e9
    if free < MIN_FREE_GB:
        raise SystemExit(f"Only {free:.1f} GB free; stopping before the disk fills. Rerun to continue")


def fetch_scenes(manifest, grid, cache, workers):
    """Fetch in small batches, so few uncompressed parts exist at once. rebuild_mask_v03 checks the result."""
    scene_list = cache / "s2_scenes.json"
    if not scene_list.exists():
        pinned = [{"id": s["matched_pinned_acquisition"], "properties": {"datetime": f"{s['date']}T00:00:00Z"}}
                  for s in manifest["sentinel2"]["scenes"]]
        scene_list.write_text(json.dumps(match_scenes(pinned)), encoding="utf-8")
    scenes = json.loads(scene_list.read_text(encoding="utf-8"))
    for start in range(0, len(scenes), SCENES_PER_BATCH):
        check_space()
        print(f"scenes {start + 1}-{min(start + SCENES_PER_BATCH, len(scenes))} of {len(scenes)}", flush=True)
        fetch_planetary(scenes[start:start + SCENES_PER_BATCH], grid, cache / "s2", workers)


def water_distance(domain, grid, criteria, osm_path):
    cutoff = build.parse_time(criteria["osm_snapshot"]["latest_allowed_timestamp"])
    osm = build.extract(osm_path, grid.lonlat_bounds(build.HALO * build.CELL), cutoff)
    rules = criteria["water_selection"]
    areas = build.select_water(osm["areas"], rules, rules["minimum_area_m2"])
    distance = domain.crop(build.distance_to(domain.burn([build.area_geometry(a) for a in areas])))
    if distance.max() >= build.HALO * build.CELL:
        raise SystemExit("A water distance exceeds the search margin")
    return distance


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()
    manifest = json.loads((STACK / "feature_manifest.json").read_text(encoding="utf-8"))
    criteria = json.loads(build.CRITERIA.read_text(encoding="utf-8"))
    inputs = manifest["inputs"]
    grid = recorded_grid(STACK)
    cache = fetch.CACHE / "v02" / f"grid_{grid.west}_{grid.north}_{grid.width}x{grid.height}"
    cache.mkdir(parents=True, exist_ok=True)

    n13 = next(name for name in fetch.DOWNLOADS if name.startswith("glo30_n13"))
    dem_n13 = fetch.CACHE / n13
    osm_path = fetch.CACHE / "v02/osm" / inputs["osm_snapshot"]["file"]
    print("DEM tiles", flush=True)
    fetch_checked(fetch.DEM_N12_URL, fetch.DEM_N12, inputs["glo30_n12_e077"]["sha256"])
    fetch_checked(fetch.DOWNLOADS[n13], dem_n13, inputs["glo30_n13_e077"]["sha256"])
    worldcover = cache / "worldcover_2021_10m.npy"
    if not worldcover.exists():
        print("WorldCover", flush=True)
        values = fetch.read_on_grid(fetch.WORLDCOVER, grid, 10)
        fetch.save_atomic(worldcover, lambda target: np.save(target, values))
    check_space()
    print("OSM extract", flush=True)
    fetch_checked(criteria["osm_snapshot"]["url"], osm_path, inputs["osm_snapshot"]["sha256"])
    print("Sentinel-2 and validity mask", flush=True)
    fetch_scenes(manifest, grid, cache, args.workers)
    subprocess.run([sys.executable, "-m", "scripts.rebuild_mask_v03", "--workers", str(args.workers)],
                   cwd=ROOT, check=True)

    print("Building bands", flush=True)
    domain = build.Domain(grid)
    elevation = build.load_elevation(domain, [fetch.DEM_N12, dem_n13])
    values = {
        "elevation": domain.crop(elevation),
        "slope": domain.crop(build.slope_degrees(elevation, build.CELL)),
        "tpi_90m": domain.crop(build.topographic_position(elevation, build.CELL, 90)),
        "tpi_300m": domain.crop(build.topographic_position(elevation, build.CELL, 300)),
    }
    composite, _, _ = build.spectral_composite(cache, grid)
    values["ndvi"] = build.normalized_difference(composite["nir"], composite["red"])
    values["ndbi"] = build.normalized_difference(composite["swir16"], composite["nir"])
    values["mndwi"] = build.normalized_difference(composite["green"], composite["swir16"])
    del composite
    landcover = np.load(worldcover)
    values["built_up"] = build.block_mean(
        np.where(landcover == 0, np.nan, (landcover == 50).astype("float64")),
        grid.shape, build.MIN_VALID_SUBPIXELS)
    del landcover
    values["water_distance"] = water_distance(domain, grid, criteria, osm_path)

    names = manifest["feature_names"]
    if set(names) != set(values):
        raise SystemExit("The recorded feature list is not the nine bands this script builds")
    stack = np.stack([values[name] for name in names]).astype("float32")
    finite = np.isfinite(stack)
    bands, passed = {}, True
    for i, spec in enumerate(manifest["features"]):
        band = stack[i][finite[i]]
        got = {"nodata_pixels": int((~finite[i]).sum()), "observed_min": float(band.min()),
               "observed_median": float(np.median(band)), "observed_max": float(band.max())}
        allowed = TOLERANCE * (spec["observed_max"] - spec["observed_min"])
        ok = spec["name"] == names[i] and got["nodata_pixels"] == spec["nodata_pixels"] and all(
            abs(got[key] - spec[key]) <= allowed for key in ("observed_min", "observed_median", "observed_max"))
        passed &= ok
        bands[names[i]] = {"matches": ok, "rebuilt": got, "recorded": {key: spec[key] for key in got}}
    valid_pixels = int(finite.all(axis=0).sum())
    passed &= valid_pixels == manifest["mask"]["valid_pixels"]
    report = {
        "purpose": "Cross-platform rebuild of the nine retained v0.3 predictor bands",
        "method": "Unchanged v0.2 band functions on the recorded v0.3 grid. No flow bands, QGIS or GRASS.",
        "limits": "Summary statistics can match while individual cells differ. This is not a cell-by-cell comparison.",
        "relative_tolerance": TOLERANCE, "passed": bool(passed), "valid_pixels": valid_pixels,
        "input_sha256_checked": ["glo30_n12_e077", "glo30_n13_e077", "osm_snapshot"],
        "worldcover_clip_sha256_matches": sha256(worldcover) == inputs["worldcover_2021_clip"]["sha256"],
        "bands": bands,
    }
    if passed:
        path = STACK / "predictors_30m.tif"
        build.write_cog(path, grid, np.where(finite, stack, build.NODATA).astype("float32"), "float32", names,
                        tags={"data_status": "real", "release_status": "provisional",
                              "predictor_cutoff": build.CUTOFF, "stack_version": manifest["stack_version"]},
                        nodata=build.NODATA)
        report["file_sha256"] = sha256(path)
        report["file_identical_to_record"] = report["file_sha256"] == manifest["files"]["predictors_30m.tif"]
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if not passed:
        raise SystemExit("A band does not match its record; predictors_30m.tif was not written")


if __name__ == "__main__":
    main()
