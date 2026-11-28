"""Review sheets for a stratified sample of the OSM water outlines behind water_distance (v0.3).

    python -m scripts.water_outline_review

Each outline's support is the share of its 30 m cells with MNDWI > 0 in the 2019-2021 Sentinel-2
composite. A seeded sample of 20 outlines with support under 10%, 15 with 10-50% and 10 with 50%
or more gets a sheet: the outline (cyan) over the 2019-2021 composite (false colour) and over
Sentinel-2 on 7 Feb 2024 (true and false colour, 10 m). Sheets show only an ID, not the support
value, so a reviewer is not anchored. Writes runs/reference_review_ai/v0.1/water_outlines/.
"""

import json
from pathlib import Path

import numpy as np
import rasterio
import shapely
from PIL import Image, ImageDraw
from pyproj import Transformer
from rasterio.features import rasterize
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
STACK = ROOT / "runs/phase2/v0.3"
S2 = ROOT / "data/raw/reference_review/S2A_MSIL2A_20240207T051001_R019_T43PGQ_20240207T101743.npz"
OUT = ROOT / "runs/reference_review_ai/v0.1/water_outlines"
QUOTA = {"low_under_10pct": 20, "mid_10_to_50pct": 15, "high_50pct_plus": 10}
PANEL = 300


def stretch(rgb, low, high):
    return (np.clip((np.nan_to_num(rgb) - low) / (high - low), 0, 1) * 255).astype(np.uint8)


def window(array, transform, bounds):
    a, _, c, _, e, f = transform
    c0, c1 = int((bounds[0] - c) / a), int(np.ceil((bounds[2] - c) / a))
    r0, r1 = int((f - bounds[3]) / -e), int(np.ceil((f - bounds[1]) / -e))
    out = np.zeros((r1 - r0, c1 - c0, array.shape[2]), np.float32)
    rr0, cc0, rr1, cc1 = max(r0, 0), max(c0, 0), min(r1, array.shape[0]), min(c1, array.shape[1])
    if rr1 > rr0 and cc1 > cc0:
        out[rr0 - r0:rr1 - r0, cc0 - c0:cc1 - c0] = array[rr0:rr1, cc0:cc1]
    return out


def outline(tile, geometry, bounds):
    draw = ImageDraw.Draw(tile)
    sx, sy = PANEL / (bounds[2] - bounds[0]), PANEL / (bounds[3] - bounds[1])
    for poly in getattr(geometry, "geoms", [geometry]):
        for ring in [poly.exterior, *poly.interiors]:
            pts = [((x - bounds[0]) * sx, (bounds[3] - y) * sy) for x, y in ring.coords]
            draw.line(pts, fill=(0, 255, 255), width=2)
    return tile


def main():
    manifest = json.loads((STACK / "feature_manifest.json").read_text(encoding="utf-8"))
    with rasterio.open(STACK / "predictors_30m.tif") as source:
        mndwi = source.read(manifest["feature_names"].index("mndwi") + 1)
        transform = tuple(source.transform)[:6]
    composite = np.load(STACK / "diagnostics/false_colour_swir_nir_red.npy")
    fc_hist = np.dstack([composite[0], composite[1], composite[2]])
    with np.load(S2) as data:
        s2_transform = tuple(data["transform"])
        s2_tc = np.dstack([data["red"], data["green"], data["blue"]])
        s2_fc = np.dstack([data["swir"], data["nir"], data["red"]])
    to_utm = Transformer.from_crs(4326, 32643, always_xy=True)
    features = json.loads((STACK / "water_osm_snapshot.geojson").read_text(encoding="utf-8"))["features"]
    rows = []
    for f in features:
        g = shapely.transform(shape(f["geometry"]), lambda c: np.column_stack(to_utm.transform(c[:, 0], c[:, 1])))
        mask = rasterize([g], out_shape=mndwi.shape, transform=rasterio.Affine(*transform)) == 1
        values = mndwi[mask]
        values = values[values != -9999]
        if values.size:
            support = float((values > 0).mean())
            band = "low_under_10pct" if support < 0.1 else "mid_10_to_50pct" if support < 0.5 else "high_50pct_plus"
            rows.append({"osm_type": f["properties"]["osm_type"], "osm_id": f["properties"]["osm_id"],
                         "name": f["properties"].get("name"), "area_ha": round(g.area / 1e4, 2),
                         "support_mndwi_2019_2021": round(support, 3), "band": band, "geometry": g})
    rng = np.random.default_rng(20261129)
    sample = []
    for band, quota in QUOTA.items():
        pool = [r for r in rows if r["band"] == band]
        sample += [pool[i] for i in sorted(rng.choice(len(pool), min(quota, len(pool)), replace=False))]
    order = rng.permutation(len(sample))
    sheets = OUT / "sheets"
    sheets.mkdir(parents=True, exist_ok=True)
    key = []
    for n, i in enumerate(order, 1):
        r = sample[i]
        wid = f"W{n:03d}"
        minx, miny, maxx, maxy = r["geometry"].bounds
        cx, cy, half = (minx + maxx) / 2, (miny + maxy) / 2, max(maxx - minx, maxy - miny) / 2 + 250
        half = max(half, 400)
        bounds = (cx - half, cy - half, cx + half, cy + half)
        tiles = []
        for array, tr, low, high, label in ((fc_hist, transform, 0.03, 0.40, "Sentinel-2 2019-2021 Jan-Mar composite, false colour"),
                                            (s2_tc, s2_transform, 0.01, 0.22, "Sentinel-2 7 Feb 2024 true colour"),
                                            (s2_fc, s2_transform, 0.02, 0.40, "Sentinel-2 7 Feb 2024 false colour")):
            tile = Image.fromarray(stretch(window(array, tr, bounds), low, high)).resize((PANEL, PANEL), Image.BILINEAR)
            tile = outline(tile, r["geometry"], bounds)
            ImageDraw.Draw(tile).rectangle([0, 0, PANEL, 14], fill=(255, 255, 255))
            ImageDraw.Draw(tile).text((3, 1), label[:52], fill=(0, 0, 0))
            tiles.append(tile)
        sheet = Image.new("RGB", (PANEL * 3 + 10, PANEL + 26), "white")
        for k, tile in enumerate(tiles):
            sheet.paste(tile, (k * (PANEL + 5), 24))
        ImageDraw.Draw(sheet).text((4, 5), f"{wid}  cyan = mapped OSM water outline (2021-01-01 snapshot)  "
                                           f"window {round(2 * half)} m", fill=(0, 0, 0))
        sheet.save(sheets / f"{wid}.png")
        key.append({k: v for k, v in r.items() if k != "geometry"} | {"sheet_id": wid})
    (OUT / "sample_key_do_not_share_with_reviewers.json").write_text(json.dumps({
        "polygons_with_cells": len(rows), "by_band": {b: sum(r["band"] == b for r in rows) for b in QUOTA},
        "quota": QUOTA, "seed": 20261129, "sample": key}, indent=1), encoding="utf-8")
    print(len(key), "sheets;", {b: sum(r["band"] == b for r in rows) for b in QUOTA})


if __name__ == "__main__":
    main()
