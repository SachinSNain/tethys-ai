"""Fetch Landsat scenes and reference products for the historical change pipeline.

python -m scripts.fetch_historical_change

Landsat Collection 2 Level-2 clips come from Microsoft Planetary Computer with short-lived
anonymous tokens that are never written to disk. The scene list is pinned in scenes.json on
the first run and reused afterwards. Reference products are saved as downloaded, then
resampled to the study grid as class fractions in references.npz.
"""

import argparse
import json
import threading
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import Window, from_bounds

from scripts.hc_common import ASSETS, CONFIG, GRID, RAW, sha256

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
TOKEN = "https://planetarycomputer.microsoft.com/api/sas/v1/token/{}"
HEADERS = {"User-Agent": "gis-research-client/1.0"}
LANDSAT_ASSETS = ASSETS + ("qa_pixel", "qa_radsat")
GDAL = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_TIMEOUT": "120",
        "GDAL_HTTP_MAX_RETRY": "3", "GDAL_HTTP_RETRY_DELAY": "2"}
DOWNLOADS = {
    "wsf_evolution": "https://download.geoservice.dlr.de/WSF_EVO/files/WSFevolution_v1_76_12/WSFevolution_v1_76_12.tif",
    "wsf_2019": "https://download.geoservice.dlr.de/WSF2019/files/WSF2019_v1_76_12.tif",
    "jrc_transitions": "https://storage.googleapis.com/global-surface-water/downloads2021/transitions/transitions_70E_20Nv1_4_2021.tif",
    "jrc_occurrence": "https://storage.googleapis.com/global-surface-water/downloads2021/occurrence/occurrence_70E_20Nv1_4_2021.tif",
    "ghsl_built_s_1990": "https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_BUILT_S_GLOBE_R2023A/GHS_BUILT_S_E1990_GLOBE_R2023A_54009_100/V1-0/tiles/GHS_BUILT_S_E1990_GLOBE_R2023A_54009_100_V1_0_R8_C26.zip",
}
WORLDCOVER = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N12E075_Map.tif"
_tokens, _lock = {}, threading.Lock()


def get_json(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, {**HEADERS, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def token(collection):
    with _lock:
        value, issued = _tokens.get(collection, (None, 0.0))
        if time.time() - issued > 1200:
            value = get_json(TOKEN.format(collection))["token"]
            _tokens[collection] = (value, time.time())
        return value


def search_scenes():
    config = CONFIG["scenes"]
    path, row = (int(v) for v in config["wrs_path_row"].split("/"))
    west, south, east, north = transform_bounds("EPSG:32643", "EPSG:4326", *GRID.bounds)
    scenes = []
    for epoch, rule in config["epochs"].items():
        for year in rule["years"]:
            body = {"collections": ["landsat-c2-l2"], "bbox": [west, south, east, north],
                    "datetime": f"{year}-01-01T00:00:00Z/{year}-03-31T23:59:59Z", "limit": 250}
            for item in get_json(STAC, body)["features"]:
                p = item["properties"]
                keep = (p["platform"] in rule["platforms"]
                        and int(p["landsat:wrs_path"]) == path and int(p["landsat:wrs_row"]) == row
                        and p["landsat:collection_category"] == config["tier"]
                        and p["eo:cloud_cover"] <= config["max_scene_cloud_cover"])
                if keep:
                    scenes.append({
                        "id": item["id"], "epoch": epoch, "year": year, "datetime": p["datetime"],
                        "platform": p["platform"], "scene_cloud_cover": p["eo:cloud_cover"],
                        "sun_elevation": p.get("view:sun_elevation"),
                        "assets": {a: item["assets"][a]["href"] for a in LANDSAT_ASSETS},
                    })
    return sorted(scenes, key=lambda s: s["datetime"])


def read_window(url, bounds, shape):
    with rasterio.Env(**GDAL), rasterio.open(url) as source:
        window = from_bounds(*bounds, source.transform)
        offsets = (window.col_off, window.row_off)
        if source.crs.to_epsg() != 32643 or not np.allclose(offsets, np.round(offsets), atol=1e-6):
            raise RuntimeError("clip is not on the Landsat lattice")
        window = Window(round(window.col_off), round(window.row_off), shape[1], shape[0])
        return source.read(1, window=window, boundless=True, fill_value=0)


def fetch_landsat(scenes, directory, workers):
    parts = directory / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    shape = (GRID.height, GRID.width)

    def one(scene, asset):
        path = parts / f"{scene['id']}__{asset}.npy"
        if not path.exists():
            array = read_window(f"{scene['assets'][asset]}?{token('landsat-c2-l2')}", GRID.bounds, shape)
            temporary = path.with_name("partial_" + path.name)
            np.save(temporary, array)
            temporary.replace(path)

    for attempt in range(1, 6):
        jobs = [(s, a) for s in scenes if not (directory / f"{s['id']}.npz").exists()
                for a in LANDSAT_ASSETS if not (parts / f"{s['id']}__{a}.npy").exists()]
        if jobs:
            print(f"attempt {attempt}: {len(jobs)} band reads", flush=True)
        with ThreadPoolExecutor(workers) as pool:
            futures = {pool.submit(one, s, a): (s["id"], a) for s, a in jobs}
            for count, future in enumerate(as_completed(futures), 1):
                try:
                    future.result()
                except Exception as error:  # retried on the next attempt; never echo a signed URL
                    print("failed", *futures[future], str(error).split("?")[0][:160], flush=True)
                if count % 40 == 0:
                    print(f"{count}/{len(jobs)} reads finished", flush=True)
        for scene in scenes:
            files = [parts / f"{scene['id']}__{a}.npy" for a in LANDSAT_ASSETS]
            if not (directory / f"{scene['id']}.npz").exists() and all(f.exists() for f in files):
                temporary = directory / f"partial_{scene['id']}.npz"
                np.savez_compressed(temporary, **{a: np.load(f) for a, f in zip(LANDSAT_ASSETS, files)})
                temporary.replace(directory / f"{scene['id']}.npz")
                for f in files:
                    f.unlink()
    missing = [s["id"] for s in scenes if not (directory / f"{s['id']}.npz").exists()]
    if missing:
        raise SystemExit(f"{len(missing)} scenes still missing; rerun to retry")


def download(url, directory):
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / url.rsplit("/", 1)[-1]
    if not target.exists():
        print("downloading", target.name, flush=True)
        temporary = target.with_name("partial_" + target.name)
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=600) as r, \
                open(temporary, "wb") as handle:
            while block := r.read(1 << 20):
                handle.write(block)
        temporary.replace(target)
    return target


def to_grid(source_path, values_fn, resampling, band=1, window_margin=0.02):
    """Resample a derived float layer from a geographic or projected source onto the study grid."""
    destination = np.zeros((GRID.height, GRID.width), dtype=np.float32)
    with rasterio.open(source_path) as source:
        bounds = transform_bounds("EPSG:32643", source.crs, *GRID.bounds)
        pad = window_margin if source.crs.is_geographic else 2000
        window = from_bounds(bounds[0] - pad, bounds[1] - pad, bounds[2] + pad, bounds[3] + pad,
                             source.transform).round_offsets().round_lengths()
        data = source.read(band, window=window, boundless=True, fill_value=source.nodata or 0)
        reproject(values_fn(data).astype(np.float32), destination,
                  src_transform=source.window_transform(window), src_crs=source.crs,
                  dst_transform=GRID.transform, dst_crs="EPSG:32643", resampling=resampling)
    return destination


def fractions(source_path, classes):
    return {c: to_grid(source_path, lambda d, c=c: d == c, Resampling.average) for c in classes}


def fetch_references(directory):
    paths = {name: download(url, directory / name) for name, url in DOWNLOADS.items()}
    ghsl = directory / "ghsl_built_s_1990"
    with zipfile.ZipFile(paths["ghsl_built_s_1990"]) as archive:
        name = next(n for n in archive.namelist() if n.lower().endswith(".tif"))
        if not (ghsl / Path(name).name).exists():
            archive.extract(name, ghsl / "extracted")
            (ghsl / "extracted" / name).replace(ghsl / Path(name).name)
        ghsl_tif = ghsl / Path(name).name
    worldcover = directory / "worldcover_2021" / "worldcover_2021_clip.tif"
    io_lulc = directory / "io_lulc_2023" / "io_lulc_2023_clip.tif"
    clip_remote(WORLDCOVER, worldcover)
    if not io_lulc.exists():
        item = get_json(STAC, {"collections": ["io-lulc-annual-v02"], "datetime": "2023-01-01/2023-12-31",
                               "intersects": {"type": "Point", "coordinates": [77.6, 13.0]}})["features"]
        (item,) = [i for i in item if i["id"].endswith("2023")]
        clip_remote(item["assets"]["data"]["href"] + "?" + token("io-lulc-annual-v02"), io_lulc,
                    label=item["id"])
    print("resampling references to the study grid", flush=True)
    wsf = paths["wsf_evolution"]
    layers = {
        "wsf_settled_by_1990": to_grid(wsf, lambda d: (d >= 1985) & (d <= 1990), Resampling.average),
        "wsf_settled_by_2015": to_grid(wsf, lambda d: (d >= 1985) & (d <= 2015), Resampling.average),
        "wsf2019_settlement": to_grid(paths["wsf_2019"], lambda d: d == 255, Resampling.average),
        "jrc_transitions": to_grid(paths["jrc_transitions"], lambda d: d, Resampling.nearest),
        "jrc_occurrence": to_grid(paths["jrc_occurrence"], lambda d: np.where(d > 100, 255, d),
                                  Resampling.nearest),
        "ghsl_built_fraction_1990": to_grid(ghsl_tif, lambda d: np.where(d > 10000, 0, d) / 10000.0,
                                            Resampling.bilinear),
    }
    for c, value in fractions(worldcover, (10, 20, 30, 40, 50, 60, 80, 90)).items():
        layers[f"worldcover_2021_class_{c}"] = value
    for c, value in fractions(io_lulc, (1, 2, 4, 5, 7, 8, 11)).items():
        layers[f"io_lulc_2023_class_{c}"] = value
    np.savez_compressed(directory / "references.npz", **layers)
    files = {name: path for name, path in paths.items()} | {
        "ghsl_built_s_1990_tif": ghsl_tif, "worldcover_2021_clip": worldcover, "io_lulc_2023_clip": io_lulc}
    return {name: {"path": str(path.relative_to(RAW.parents[1])).replace("\\", "/"),
                   "url": DOWNLOADS.get(name, WORLDCOVER if "worldcover" in name else None),
                   "sha256": sha256(path)} for name, path in files.items()}


def clip_remote(url, target, label=None):
    """Save a clip of a remote COG covering the grid plus 2 km, in its own CRS and pixels."""
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.Env(**GDAL), rasterio.open(url) as source:
        bounds = transform_bounds("EPSG:32643", source.crs, *GRID.bounds)
        pad = 0.02 if source.crs.is_geographic else 2000
        window = from_bounds(bounds[0] - pad, bounds[1] - pad, bounds[2] + pad, bounds[3] + pad,
                             source.transform).round_offsets().round_lengths()
        data = source.read(1, window=window, boundless=True, fill_value=0)
        profile = {"driver": "GTiff", "height": data.shape[0], "width": data.shape[1], "count": 1,
                   "dtype": data.dtype, "crs": source.crs, "transform": source.window_transform(window),
                   "compress": "deflate", "nodata": source.nodata}
    temporary = target.with_name("partial_" + target.name)
    with rasterio.open(temporary, "w", **profile) as out:
        out.write(data, 1)
        if label:
            out.update_tags(source_item=label)
    temporary.replace(target)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=24)
    args = parser.parse_args()
    root = RAW / GRID.key
    root.mkdir(parents=True, exist_ok=True)
    pinned = root / "scenes.json"
    if pinned.exists():
        scenes = json.loads(pinned.read_text(encoding="utf-8"))["scenes"]
    else:
        scenes = search_scenes()
        pinned.write_text(json.dumps({"searched": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                      "rules": CONFIG["scenes"], "scenes": scenes}, indent=1), encoding="utf-8")
    print(f"{len(scenes)} pinned scenes", flush=True)
    fetch_landsat(scenes, root / "landsat", args.workers)
    references = fetch_references(root / "references")
    (root / "references.json").write_text(json.dumps(references, indent=1), encoding="utf-8")
    print("done", flush=True)


if __name__ == "__main__":
    main()
