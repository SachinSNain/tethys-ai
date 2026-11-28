"""Fetch the v0.2 Sentinel-2 clips from Microsoft Planetary Computer.

Each band is saved as it arrives, then assembled into one file per scene. Access tokens
are short-lived, anonymous, and never written to disk. Cached values are digital numbers
with reflectance = DN * 1e-4: for processing baseline 04.00 and later the +1000 offset
is removed here. Zero stays NoData.
"""

import json
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import rasterio
from rasterio.windows import from_bounds

SEARCH = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
TOKEN = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a"
COLLECTION = "sentinel-2-l2a"
TILE = "43PGQ"
ASSETS = {"green": "B03", "red": "B04", "nir": "B08", "swir16": "B11", "scl": "SCL"}
OPTIONS = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_TIMEOUT": "120",
    "GDAL_HTTP_MAX_RETRY": "3", "GDAL_HTTP_RETRY_DELAY": "2",
}
_token = {"value": None, "time": 0.0}
_token_lock = threading.Lock()


def get_json(url, body=None):
    data = json.dumps(body).encode() if body else None
    request = urllib.request.Request(url, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def token():
    with _token_lock:
        if time.time() - _token["time"] > 1200:
            _token.update(value=get_json(TOKEN)["token"], time=time.time())
        return _token["value"]


def match_scenes(pinned):
    """Map each pinned acquisition (platform and day) to one Planetary Computer item."""
    matched = []
    for item in pinned:
        day = item["properties"]["datetime"][:10]
        platform = {"S2A": "Sentinel-2A", "S2B": "Sentinel-2B"}[item["id"][:3]]
        found = get_json(SEARCH, {
            "collections": [COLLECTION], "datetime": f"{day}T00:00:00Z/{day}T23:59:59Z",
            "query": {"s2:mgrs_tile": {"eq": TILE}}, "limit": 20,
        })["features"]
        found = [f for f in found if f["properties"]["platform"] == platform
                 and all(asset in f["assets"] for asset in ASSETS.values())]
        if not found:
            raise RuntimeError(f"No Planetary Computer item matches {item['id']}")
        best = max(found, key=lambda f: (f["properties"]["s2:processing_baseline"], f["id"]))
        properties = best["properties"]
        baseline = properties["s2:processing_baseline"]
        matched.append({
            "id": best["id"], "matched_pinned_id": item["id"],
            "properties": {
                "datetime": properties["datetime"], "s2:processing_baseline": baseline,
                "dn_offset_removed_at_fetch": 1000 if float(baseline) >= 4 else 0,
            },
            # Unsigned links only; tokens are added at read time.
            "assets": {band: {"href": best["assets"][a]["href"]} for band, a in ASSETS.items()},
        })
    return matched


def fetch_band(item, band, grid, parts):
    path = parts / f"{item['id']}__{band}.npy"
    if path.exists():
        return
    url = f"{item['assets'][band]['href']}?{token()}"
    with rasterio.Env(**OPTIONS), rasterio.open(url) as source:
        window = from_bounds(*grid.bounds, source.transform)
        values = (window.col_off, window.row_off, window.width, window.height)
        # The stack lies on whole source pixels, so a direct read is exact.
        if source.crs.to_epsg() != 32643 or not np.allclose(values, np.round(values), atol=1e-6):
            raise RuntimeError(f"{item['id']} {band} is not aligned with the stack")
        window = window.round_offsets().round_lengths()
        if (window.col_off < 0 or window.row_off < 0
                or window.col_off + window.width > source.width
                or window.row_off + window.height > source.height):
            raise RuntimeError(f"{item['id']} {band} does not cover the stack")
        array = source.read(1, window=window)
        factor = int(round(source.res[0])) // 10
    array = np.repeat(np.repeat(array, factor, axis=0), factor, axis=1)
    if array.shape != (grid.height * 3, grid.width * 3):
        raise RuntimeError(f"{item['id']} {band} has shape {array.shape}")
    offset = item["properties"]["dn_offset_removed_at_fetch"]
    if band != "scl" and offset:
        array = np.where(array == 0, 0, np.maximum(array.astype("int32") - offset, 1))
        array = array.astype("uint16")
    temporary = path.with_name(f"partial_{path.name}")
    np.save(temporary, array)
    temporary.replace(path)


def assemble(item, parts, directory):
    arrays = {band: np.load(parts / f"{item['id']}__{band}.npy") for band in ASSETS}
    temporary = directory / f"partial_{item['id']}.npz"
    np.savez_compressed(temporary, **arrays)
    temporary.replace(directory / f"{item['id']}.npz")
    for band in ASSETS:
        (parts / f"{item['id']}__{band}.npy").unlink()


def fetch(scenes, grid, directory, workers=32, attempts=8):
    parts = directory / "parts"
    parts.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, attempts + 1):
        pending = [s for s in scenes if not (directory / f"{s['id']}.npz").exists()]
        jobs = [(s, b) for s in pending for b in ASSETS
                if not (parts / f"{s['id']}__{b}.npy").exists()]
        if not pending:
            return
        print(f"attempt {attempt}: {len(jobs)} bands in {len(pending)} scenes", flush=True)
        with ThreadPoolExecutor(workers) as pool:
            futures = {pool.submit(fetch_band, s, b, grid, parts): (s["id"], b) for s, b in jobs}
            for count, future in enumerate(as_completed(futures), 1):
                try:
                    future.result()
                except Exception as error:  # retried on the next attempt
                    message = str(error).split("?")[0][:160]  # never echo a signed URL
                    print("failed", *futures[future], message, flush=True)
                if count % 20 == 0:
                    print(f"{count}/{len(jobs)} band reads finished", flush=True)
        for scene in pending:
            if all((parts / f"{scene['id']}__{b}.npy").exists() for b in ASSETS):
                assemble(scene, parts, directory)
    missing = [s["id"] for s in scenes if not (directory / f"{s['id']}.npz").exists()]
    if missing:
        raise SystemExit(f"{len(missing)} scenes still missing; rerun to retry")
