"""Review sheets for the 165 Landsat reference points with an independent 10 m Sentinel-2 view.

    python -m scripts.reference_review_chips

Writes runs/reference_review_ai/v0.1/sheets/<point_id>.png. Each sheet holds six panels over the
same 1.53 km window centred on the 30 m reference cell (yellow square):
Landsat 1988-1992 false and true colour, Landsat 2023-2025 false and true colour (the classifier's
own composites, from runs/historical_change/v0.1), and Sentinel-2 L2A on 7 Feb 2024 at 10 m in
true and false colour (a different sensor, from Microsoft Planetary Computer). Sheets show only
the point ID and coordinates: no map class or stratum. The answer key is never read here.
"""

import csv
import json
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image, ImageDraw
from rasterio.windows import from_bounds

ROOT = Path(__file__).resolve().parents[1]
LANDSAT = ROOT / "runs/historical_change/v0.1"
SHEET = LANDSAT / "reference_review/review_sheet_blind.csv"
OUTPUT = ROOT / "runs/reference_review_ai/v0.1"
CACHE = ROOT / "data/raw/reference_review"
SCENE = "S2A_MSIL2A_20240207T051001_R019_T43PGQ_20240207T101743"
HEADERS = {"User-Agent": "gis-research-client/1.0", "Content-Type": "application/json"}
HALF_M = 765  # half window: 25.5 Landsat cells
PANEL = 306


def get_json(url, body=None):
    request = urllib.request.Request(url, json.dumps(body).encode() if body else None, HEADERS)
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def sentinel2(bounds):
    path = CACHE / f"{SCENE}.npz"
    if path.exists():
        with np.load(path) as data:
            return {k: data[k] for k in data.files if k != "transform"}, tuple(np.load(path)["transform"])
    item = get_json(f"https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-2-l2a/items/{SCENE}")
    token = get_json("https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-2-l2a")["token"]
    bands, transform = {}, None
    with rasterio.open(item["assets"]["B04"]["href"] + "?" + token) as source:
        window = from_bounds(*bounds, source.transform).round_offsets(op="floor").round_lengths(op="ceil")
        transform = source.window_transform(window)
        shape = (int(window.height), int(window.width))
    for name, asset in (("blue", "B02"), ("green", "B03"), ("red", "B04"), ("nir", "B08"), ("swir", "B11")):
        with rasterio.open(item["assets"][asset]["href"] + "?" + token) as source:
            window = from_bounds(*rasterio.transform.array_bounds(shape[0], shape[1], transform), source.transform)
            data = source.read(1, window=window.round_offsets().round_lengths(), out_shape=shape,
                               resampling=rasterio.enums.Resampling.nearest)
        baseline = float(item["properties"].get("s2:processing_baseline", "0"))
        values = data.astype("float32")
        if baseline >= 4:
            values = np.where(values > 0, values - 1000, 0)
        bands[name] = values * 1e-4
    CACHE.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, transform=np.array(transform)[:6], **bands)
    return bands, tuple(transform)[:6]


def stretch(rgb, low, high):
    return (np.clip((np.nan_to_num(rgb) - low) / (high - low), 0, 1) * 255).astype(np.uint8)


def crop(array_rgb, transform, x, y, half):
    a, _, c, _, e, f = transform
    col, row = int((x - c) / a), int((y - f) / e)
    size = int(round(half / a))
    out = np.zeros((2 * size + 1, 2 * size + 1, 3), np.float32)
    r0, r1, c0, c1 = row - size, row + size + 1, col - size, col + size + 1
    rr0, cc0 = max(r0, 0), max(c0, 0)
    rr1, cc1 = min(r1, array_rgb.shape[0]), min(c1, array_rgb.shape[1])
    out[rr0 - r0:rr1 - r0, cc0 - c0:cc1 - c0] = array_rgb[rr0:rr1, cc0:cc1]
    return out


def panel(image, label, cell_fraction):
    tile = Image.fromarray(image).resize((PANEL, PANEL), Image.NEAREST)
    draw = ImageDraw.Draw(tile)
    half = PANEL * cell_fraction / 2
    m = PANEL / 2
    draw.rectangle([m - half, m - half, m + half, m + half], outline=(255, 255, 0), width=2)
    draw.rectangle([0, 0, PANEL, 15], fill=(255, 255, 255))
    draw.text((3, 2), label, fill=(0, 0, 0))
    return tile


def main():
    with rasterio.open(LANDSAT / "composite_1988_1992.tif") as source:
        hist = source.read().astype("float32")
        transform = tuple(source.transform)[:6]
        bounds = source.bounds
    with rasterio.open(LANDSAT / "composite_2023_2025.tif") as source:
        recent = source.read().astype("float32")
    for array in (hist, recent):
        array[array == -9999] = np.nan
    s2, s2_transform = sentinel2(bounds)
    landsat = {name: (np.dstack([arr[4], arr[3], arr[2]]), np.dstack([arr[2], arr[1], arr[0]]))
               for name, arr in (("1988-1992", hist), ("2023-2025", recent))}
    s2_tc = np.dstack([s2["red"], s2["green"], s2["blue"]])
    s2_fc = np.dstack([s2["swir"], s2["nir"], s2["red"]])
    sheets = OUTPUT / "sheets"
    sheets.mkdir(parents=True, exist_ok=True)
    with open(SHEET, encoding="utf-8") as handle:
        points = list(csv.DictReader(handle))
    for p in points:
        x, y = float(p["x"]), float(p["y"])
        tiles = []
        for epoch, (fc, tc) in landsat.items():
            tiles.append(panel(stretch(crop(fc, transform, x, y, HALF_M), 0.02, 0.35), f"Landsat {epoch} false colour", 30 / 1530))
            tiles.append(panel(stretch(crop(tc, transform, x, y, HALF_M), 0.02, 0.20), f"Landsat {epoch} true colour", 30 / 1530))
        tiles.append(panel(stretch(crop(s2_tc, s2_transform, x, y, HALF_M), 0.01, 0.22), "Sentinel-2 7 Feb 2024 true colour", 30 / 1530))
        tiles.append(panel(stretch(crop(s2_fc, s2_transform, x, y, HALF_M), 0.02, 0.40), "Sentinel-2 7 Feb 2024 false colour", 30 / 1530))
        sheet = Image.new("RGB", (PANEL * 3 + 10, PANEL * 2 + 30), "white")
        for i, tile in enumerate(tiles):
            sheet.paste(tile, ((i % 3) * (PANEL + 5), 25 + (i // 3) * (PANEL + 5)))
        ImageDraw.Draw(sheet).text((4, 6), f"{p['point_id']}  {float(p['lat']):.5f}, {float(p['lon']):.5f}  "
                                           "(1.53 km windows; yellow square = 30 m reference cell)", fill=(0, 0, 0))
        sheet.save(sheets / f"{p['point_id']}.png")
    (OUTPUT / "sheets_manifest.json").write_text(json.dumps({
        "points": len(points), "sentinel2_scene": SCENE, "landsat_composites": "runs/historical_change/v0.1/composite_*.tif",
        "layout": "row 1: Landsat 1988-1992 FC, TC, Landsat 2023-2025 FC; row 2: Landsat 2023-2025 TC, Sentinel-2 TC, FC",
        "blind": "no map class, stratum or answer key used"}, indent=1), encoding="utf-8")
    print(len(points), "sheets written")


if __name__ == "__main__":
    main()
