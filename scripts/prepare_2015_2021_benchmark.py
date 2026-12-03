"""Prepare 2015–2021 observed and scenario predictors on the Bengaluru v0.3 grid."""

import hashlib
import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from scipy.ndimage import distance_transform_edt

from scripts.build_2015_2021_scenario import GRID, OUT as SCENARIO
from scripts.fetch_phase2_inputs import GDAL_OPTIONS, STAC, WORLDCOVER, download
from scripts.protocol_v2 import ROOT, sha256


OUT = ROOT / "data/raw/benchmark_2015_2021/v0.1"
START, END = "2015-01-01", "2021-12-31"
SPECTRAL = ("red", "green", "nir", "swir16", "scl")
SCENE_IDS = {
    2019: ("S2A_43PGQ_20190325_1_L2A", "S2B_43PGQ_20190330_1_L2A"),
    2020: ("S2A_43PGQ_20200329_1_L2A",),
    2021: ("S2A_43PGQ_20210304_1_L2A", "S2A_43PGQ_20210314_2_L2A"),
}
OBSERVED = ("ndvi", "ndbi", "mndwi", "built_up", "worldcover_water_distance")
NODATA = -9999.0


def select_scenes():
    for year in range(2019, 2022):
        query = urllib.parse.urlencode({
            "collections": "sentinel-2-l2a", "bbox": "77.55,12.90,77.65,13.00",
            "datetime": f"{year}-01-01T00:00:00Z/{year}-03-31T23:59:59Z", "limit": 100,
        })
        with urllib.request.urlopen(f"{STAC}?{query}", timeout=45) as response:
            catalog = json.load(response)
        by_id = {item["id"]: item for item in catalog["features"]}
        for scene_id in SCENE_IDS[year]:
            if scene_id not in by_id:
                raise ValueError(f"The pinned Sentinel-2 item is unavailable: {scene_id}")
            yield by_id[scene_id]


def read_asset(href, profile, resampling=Resampling.nearest):
    cache = OUT / "source_cache"
    cache.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(href.encode()).hexdigest()[:20]
    clipped = cache / f"{key}.npy"
    if clipped.exists():
        return np.load(clipped)

    def read(path):
        with rasterio.open(path) as raster, WarpedVRT(raster, **profile, resampling=resampling) as view:
            return view.read(1)

    try:
        options = {**GDAL_OPTIONS, "GDAL_HTTP_TIMEOUT": "25", "GDAL_HTTP_MULTIRANGE": "SERIAL"}
        with rasterio.Env(**options):
            data = read(href)
    except (OSError, rasterio.errors.RasterioError):
        print(f"Retrying {href.rsplit('/', 1)[-1]} as a local download", flush=True)
        local = cache / f"{key}.tif"
        download(href, local)
        data = read(local)

    temporary = clipped.with_suffix(".partial.npy")
    np.save(temporary, data)
    temporary.replace(clipped)
    return data


def scene_values(item, profile):
    values, scene_assets = {}, {}
    for name in SPECTRAL:
        info = item["assets"][name]
        asset = info["raster:bands"][0]
        data = read_asset(info["href"], profile, Resampling.nearest if name == "scl" else Resampling.average)
        scene_assets[name] = {"href": info["href"], "scale": asset.get("scale", 1), "offset": asset.get("offset", 0)}
        values[name] = (data if name == "scl" else np.where(
            data == asset.get("nodata", 0), np.nan,
            np.maximum(data.astype("float32") * asset["scale"] + asset.get("offset", 0), 0)))
    clear = np.isin(values["scl"], [4, 5, 6, 7]) & np.isfinite([values[name] for name in SPECTRAL[:-1]]).all(axis=0)
    print(f"{item['id']}: {clear.mean():.1%} clear", flush=True)
    return np.where(clear, np.stack([values[name] for name in SPECTRAL[:-1]]), np.nan), scene_assets


def index(a, b):
    return np.divide(a - b, a + b, out=np.full_like(a, np.nan), where=(a + b) > 1e-6)


def output(path, cube, profile, names=(), **tags):
    with rasterio.open(path, "w", driver="GTiff", **profile, dtype=cube.dtype, count=len(cube),
                       nodata=0 if cube.dtype == np.uint8 else NODATA, compress="deflate", tiled=True) as dest:
        dest.write(cube)
        if names:
            dest.descriptions = names
        dest.update_tags(**tags)


def main():
    grid = json.loads(GRID.read_text(encoding="utf-8"))
    scenario = json.loads((SCENARIO / "feature_manifest.json").read_text(encoding="utf-8"))
    if scenario["years"] != list(range(2015, 2022)) or scenario["grid"] != grid:
        raise ValueError("The scenario inputs do not match the period and grid.")
    for name, digest in scenario["output_sha256"].items():
        if sha256(SCENARIO / name) != digest:
            raise ValueError(f"The scenario file has changed: {name}")
    OUT.mkdir(parents=True, exist_ok=True)
    height, width = grid["shape"]
    affine = rasterio.Affine(*grid["crs_transform"])
    profile = dict(crs=grid["crs"], transform=affine, height=height, width=width)
    print("Reading the five pinned January–March Sentinel-2 scenes and WorldCover", flush=True)
    scenes = list(select_scenes())
    fine = {**profile, "transform": affine * rasterio.Affine.scale(1 / 3), "height": 3 * height, "width": 3 * width}
    with ThreadPoolExecutor(max_workers=7) as executor:
        land_future = executor.submit(read_asset, WORLDCOVER, fine)
        spectral = list(executor.map(lambda item: scene_values(item, profile), scenes))
        cover = land_future.result()
    # Keep cells with clear support from at least one date in each of two distinct years.
    reflectance = np.stack([pixels for pixels, _ in spectral])
    scene_years = np.array([int(item["properties"]["datetime"][:4]) for item in scenes])
    clear_years = np.stack([np.isfinite(reflectance[scene_years == year, 0]).any(axis=0)
                            for year in SCENE_IDS]).sum(axis=0)
    red, green, nir, swir = np.nanmedian(reflectance, axis=0)
    cover = cover.reshape(height, 3, width, 3)
    seen = (cover != 0).sum(axis=(1, 3))
    built = (cover == 50).sum(axis=(1, 3)) / np.maximum(seen, 1)
    water = (cover == 80).sum(axis=(1, 3)) >= 5
    if not water.any():
        raise ValueError("The WorldCover clip has no mapped permanent water cells.")
    distance = distance_transform_edt(~water, sampling=grid["cell_size_m"])
    observed = np.stack((index(nir, red), index(swir, nir), index(green, swir), built, distance)).astype("float32")
    with rasterio.open(SCENARIO / "predictors_30m.tif") as dataset:
        if list(dataset.descriptions) != scenario["feature_names"] or dataset.transform != affine:
            raise ValueError("The scenario predictor bands or grid do not match the manifest.")
        estimated = dataset.read()
    with rasterio.open(SCENARIO / "valid_mask_30m.tif") as dataset:
        in_wards = dataset.read(1) == 1
    valid = in_wards & (seen >= 5) & (clear_years >= 2) & np.isfinite(observed).all(axis=0)
    if valid.sum() < 0.9 * in_wards.sum() or not np.isfinite(estimated[:, valid]).all():
        raise ValueError("Predictor coverage is insufficient or a scenario value is invalid.")
    names = OBSERVED + tuple(scenario["feature_names"])
    cube = np.concatenate([observed, estimated])
    cube[:, ~valid] = NODATA
    files = OUT / "predictors_30m.tif", OUT / "valid_mask_30m.tif"
    output(files[0], cube, profile, names, data_status="observed_and_synthetic_scenario",
           observation_period=f"{START}/{END}")
    output(files[1], valid[None].astype(np.uint8), profile)
    manifest = {
        "data_status": "observed_and_synthetic_scenario",
        "period": [START, END],
        "grid": grid, "feature_names": names, "observed_feature_names": OBSERVED,
        "scenario_feature_names": scenario["feature_names"],
        "sources": {
            "Sentinel-2": {"catalog": STAC, "rule": "Five pinned clear scenes from 2019–2021. A second 2020 acquisition was dropped before training after repeated source tile failures.",
                           "scenes": [dict(id=item["id"], acquisition=item["properties"]["datetime"], assets=assets)
                                      for item, (_, assets) in zip(scenes, spectral, strict=True)]},
            "WorldCover": {"url": WORLDCOVER, "period": "2021", "water_class": 80},
            "scenario": {"period": [START, END], "sha256": sha256(SCENARIO / "feature_manifest.json"),
                         "drain_geometry_template": "2022 map used to generate conditional estimates for 2015–2021"},
        },
        "omitted": {"elevation/slope/TPI": "Underlying DEM acquisition began in 2010.",
                    "original OSM water distance": "Archived feature provenance begins in 2008. Replaced by WorldCover 2021 distance."},
        "valid_cells": int(valid.sum()), "ward_cells": int(in_wards.sum()),
        "files": {path.name: sha256(path) for path in files},
    }
    (OUT / "feature_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"{len(names)} bands; {valid.sum():,}/{in_wards.sum():,} ward cells valid.", flush=True)


if __name__ == "__main__":
    main()
