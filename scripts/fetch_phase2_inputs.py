"""Cache the public, pre-2022 inputs for the Phase 2 predictor tile.

Sentinel-2 scenes and WorldCover are clipped to the tile. JRC surface water and the
northern GLO-30 tile are downloaded whole because the terrain halo needs them.
"""

import argparse
import json
import shutil
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

from scripts.phase2_grid import CRS, GRID

ROOT = Path(__file__).resolve().parents[1]
STAC = "https://earth-search.aws.element84.com/v1/search"
YEARS = (2019, 2020, 2021)
BANDS = ("green", "red", "nir", "swir16", "scl")
WORLDCOVER = (
    "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
    "ESA_WorldCover_10m_2021_v200_N12E075_Map.tif"
)
DOWNLOADS = {
    "glo30_n13/Copernicus_DSM_COG_10_N13_00_E077_00_DEM.tif": (
        "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N13_00_E077_00_DEM/"
        "Copernicus_DSM_COG_10_N13_00_E077_00_DEM.tif"
    ),
    "gsw/occurrence_70E_20Nv1_4_2021.tif": (
        "https://storage.googleapis.com/global-surface-water/downloads2021/occurrence/"
        "occurrence_70E_20Nv1_4_2021.tif"
    ),
}
GDAL_OPTIONS = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    "GDAL_HTTP_TIMEOUT": "60",
    "GDAL_HTTP_MAX_RETRY": "4",
    "GDAL_HTTP_RETRY_DELAY": "2",
}


def search_scenes():
    """One search per dry season keeps every query inside the January–March window."""
    items = {}
    for year in YEARS:
        body = {
            "collections": ["sentinel-2-l2a"],
            "bbox": GRID.lonlat_bounds(),
            "datetime": f"{year}-01-01T00:00:00Z/{year}-03-31T23:59:59Z",
            "limit": 200,
        }
        request = urllib.request.Request(
            STAC, json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.load(response)
        if len(result["features"]) >= body["limit"]:
            raise RuntimeError("Scene search reached its page limit")
        items.update({item["id"]: item for item in result["features"]})
    return list(items.values())


def select_scenes(items):
    """Keep one product per platform and day: newest processing baseline and sequence."""
    chosen = {}
    for item in items:
        if not all(band in item["assets"] for band in BANDS):
            continue
        key = (item["id"][:3], item["properties"]["datetime"][:10])
        rank = (item["properties"]["s2:processing_baseline"], item["id"])
        if key not in chosen or rank > chosen[key][0]:
            chosen[key] = (rank, item)
    return [chosen[key][1] for key in sorted(chosen, key=lambda k: (k[1], k[0]))]


def read_on_grid(url, cell, resampling=Resampling.nearest):
    """Read a source window onto the tile lattice at the requested cell size."""
    size = GRID.size * GRID.cell // cell
    with rasterio.Env(**GDAL_OPTIONS), rasterio.open(url) as source:
        with WarpedVRT(
            source, crs=CRS, transform=from_origin(GRID.west, GRID.north, cell, cell),
            width=size, height=size, resampling=resampling,
        ) as view:
            return view.read(1)


def fetch_scene(item, directory):
    path = directory / f"{item['id']}.npz"
    if not path.exists():
        # All bands share the 10 m lattice; nearest keeps each 20 m value in its 2x2 cells.
        arrays = {band: read_on_grid(item["assets"][band]["href"], 10) for band in BANDS}
        temporary = path.with_suffix(".partial.npz")
        np.savez_compressed(temporary, **arrays)
        temporary.replace(path)
    return item["id"]


def download(url, path):
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".partial")
    with urllib.request.urlopen(url, timeout=120) as response, temporary.open("wb") as target:
        shutil.copyfileobj(response, target)
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "data/raw/phase2")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    for name, url in DOWNLOADS.items():
        download(url, args.cache / name)
        print("cached", name, flush=True)

    worldcover = args.cache / "worldcover/worldcover_2021_tile_10m.npy"
    if not worldcover.exists():
        worldcover.parent.mkdir(parents=True, exist_ok=True)
        np.save(worldcover, read_on_grid(WORLDCOVER, 10))
    print("cached WorldCover clip", flush=True)

    # The saved scene list pins the composite; delete it to repeat the catalogue search.
    manifest = args.cache / "s2_scenes.json"
    if manifest.exists():
        scenes = json.loads(manifest.read_text(encoding="utf-8"))
    else:
        scenes = select_scenes(search_scenes())
        manifest.write_text(json.dumps(scenes), encoding="utf-8")
    directory = args.cache / "s2"
    directory.mkdir(parents=True, exist_ok=True)
    failures = []
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = {pool.submit(fetch_scene, item, directory): item["id"] for item in scenes}
        for count, job in enumerate(as_completed(jobs), 1):
            try:
                job.result()
            except Exception as error:  # report every failed scene, then stop
                failures.append((jobs[job], str(error)))
            print(f"{count}/{len(scenes)} {jobs[job]}", flush=True)
    if failures:
        raise SystemExit(f"{len(failures)} scenes failed; rerun to retry: {failures[:3]}")


if __name__ == "__main__":
    main()
