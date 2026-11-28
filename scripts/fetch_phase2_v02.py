"""Cache the public inputs for the v0.2 stack. Finished files are reused on rerun.

Sentinel-2 comes from Microsoft Planetary Computer. The acquisitions are first pinned
from the Earth Search catalogue, then matched by platform and day.
"""

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

from scripts.fetch_phase2_inputs import (
    BANDS, DOWNLOADS, GDAL_OPTIONS, STAC, WORLDCOVER, YEARS, download, select_scenes,
)
from scripts.fetch_s2_planetary import fetch as fetch_planetary, match_scenes
from scripts.phase2_grid import CRS
from scripts.phase2_v02_grid import ROOT, stack_grid

CRITERIA = ROOT / "configs/phase2_v02_validation.json"
CACHE = ROOT / "data/raw/phase2"
# These windows are about 12 times larger than v0.1, so a slow link needs longer requests.
SLOW_LINK_OPTIONS = {**GDAL_OPTIONS, "GDAL_HTTP_TIMEOUT": "400"}
DEM_N12 = ROOT / "data/raw/pilot/Copernicus_DSM_COG_10_N12_00_E077_00_DEM.tif"
DEM_N12_URL = (
    "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N12_00_E077_00_DEM/"
    "Copernicus_DSM_COG_10_N12_00_E077_00_DEM.tif"
)


def read_on_grid(url, grid, cell):
    factor = grid.cell // cell
    with rasterio.Env(**SLOW_LINK_OPTIONS), rasterio.open(url) as source:
        with WarpedVRT(
            source, crs=CRS, transform=from_origin(grid.west, grid.north, cell, cell),
            width=grid.width * factor, height=grid.height * factor,
            resampling=Resampling.nearest,
        ) as view:
            return view.read(1)


def save_atomic(path, save):
    temporary = path.with_name(f"partial_{path.name}")
    save(temporary)
    temporary.replace(path)


def search_scenes(grid):
    items = {}
    for year in YEARS:
        body = {"collections": ["sentinel-2-l2a"], "bbox": grid.lonlat_bounds(),
                "datetime": f"{year}-01-01T00:00:00Z/{year}-03-31T23:59:59Z", "limit": 200}
        request = urllib.request.Request(
            STAC, json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.load(response)
        if len(result["features"]) >= body["limit"]:
            raise RuntimeError("Scene search reached its page limit")
        items.update({item["id"]: item for item in result["features"]})
    return list(items.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=32)
    parser.add_argument("--attempts", type=int, default=5)
    parser.add_argument("--skip-osm", action="store_true", help="Fetch only the raster inputs")
    args = parser.parse_args()
    grid = stack_grid()
    cache = CACHE / "v02" / f"grid_{grid.west}_{grid.north}_{grid.width}x{grid.height}"
    cache.mkdir(parents=True, exist_ok=True)

    criteria = json.loads(CRITERIA.read_text(encoding="utf-8"))
    if not args.skip_osm:
        osm = CACHE / "v02/osm" / Path(criteria["osm_snapshot"]["url"]).name
        download(criteria["osm_snapshot"]["url"], osm)
        # Geofabrik publishes no checksum for dated extracts, so the build's own pin is used.
        with osm.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != criteria["osm_snapshot"]["sha256"]:
                raise SystemExit("OSM extract differs from the pinned SHA-256; delete it and rerun")
    download(DEM_N12_URL, DEM_N12)
    for name, url in DOWNLOADS.items():
        download(url, CACHE / name)

    worldcover = cache / "worldcover_2021_10m.npy"
    if not worldcover.exists():
        values = read_on_grid(WORLDCOVER, grid, 10)
        save_atomic(worldcover, lambda target: np.save(target, values))

    pinned_list = cache / "s2_pinned_acquisitions.json"
    if not pinned_list.exists():
        pinned_list.write_text(json.dumps(select_scenes(search_scenes(grid))), encoding="utf-8")
    scene_list = cache / "s2_scenes.json"
    if not scene_list.exists():
        pinned = json.loads(pinned_list.read_text(encoding="utf-8"))
        scene_list.write_text(json.dumps(match_scenes(pinned)), encoding="utf-8")
    scenes = json.loads(scene_list.read_text(encoding="utf-8"))
    fetch_planetary(scenes, grid, cache / "s2", args.workers, args.attempts)
    print(f"All inputs cached in {cache}")


if __name__ == "__main__":
    main()
