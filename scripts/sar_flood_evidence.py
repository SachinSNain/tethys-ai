"""Sentinel-1 event water evidence (implementation.md s3.2): weak labels and observation coverage.

    python -m scripts.sar_flood_evidence

Compares each event scene with the median of three earlier same-orbit reference scenes
(Sentinel-1 RTC gamma0 from Microsoft Planetary Computer, 10 m, EPSG:32643) and writes
runs/sar_evidence/v0.1/. Thresholds are fixed here before any result is inspected:

- transient open water: event VV <= -15 dB and VV drop >= 3 dB versus the reference median,
  outside permanent water, in 10 m pixels after a 3 x 3 median filter;
- permanent water: reference median VV <= -15 dB, or mapped OSM water in the v0.3 stack;
- unknown visibility: built-up fraction >= 0.5 in the v0.3 stack, where radar cannot see
  street-level water (double bounce and shadowing);
- urban brightening (VV rise >= 3 dB in built-up cells) is kept as a separate, ambiguous class.

Output classes are weak labels for a declared experiment and corroboration for news records.
They are never reviewed benchmark sites, and post-event radar never becomes a predictor.
"""

import hashlib
import json
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import rasterio
from rasterio.io import MemoryFile
from rasterio.shutil import copy as copy_raster
from rasterio.windows import from_bounds
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
STACK = ROOT / "runs/phase2/v0.3"
OUTPUT = ROOT / "runs/sar_evidence/v0.1"
CACHE = ROOT / "data/raw/sar"
SEARCH = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
TOKEN = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-1-rtc"
HEADERS = {"User-Agent": "gis-research-client/1.0", "Content-Type": "application/json"}
EVENTS = {
    "2022-09-05": {"event_window_ist": ["2022-09-04", "2022-09-07"], "orbit": 165,
                   "note": "Night of 4-5 Sep 2022 storm; pass at 06:10 IST on 5 Sep"},
    "2024-10-24": {"event_window_ist": ["2024-10-15", "2024-10-23"], "orbit": 165,
                   "note": "Pass two to nine days after the 15 and 21-22 Oct 2024 storms; standing water only"},
}
WATER_DB, DROP_DB, RISE_DB, BUILT = -15.0, 3.0, 3.0, 0.5
MIN_PATCH_CELLS = 3
CLASSES = {0: "observable, no water change", 1: "transient open water candidate", 2: "permanent water",
           3: "urban brightening (ambiguous)", 4: "unknown visibility (dense built-up)", 255: "no data"}


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def get_json(url, body=None):
    request = urllib.request.Request(url, json.dumps(body).encode() if body else None, HEADERS)
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def scenes_for(event, rule, bbox):
    day = datetime.fromisoformat(event)
    body = {"collections": ["sentinel-1-rtc"], "bbox": bbox, "limit": 200,
            "datetime": f"{(day - timedelta(days=120)).date()}T00:00:00Z/{event}T23:59:59Z"}
    items = [f for f in get_json(SEARCH, body)["features"]
             if f["properties"]["sat:relative_orbit"] == rule["orbit"]]
    items.sort(key=lambda f: f["properties"]["datetime"])
    event_item = [f for f in items if f["properties"]["datetime"][:10] == event]
    if not event_item:
        raise SystemExit(f"No event scene on {event}")
    window_start = datetime.fromisoformat(rule["event_window_ist"][0]) - timedelta(days=10)
    references = [f for f in items if datetime.fromisoformat(f["properties"]["datetime"][:10]) <= window_start][-3:]
    if len(references) < 3:
        raise SystemExit(f"Fewer than three reference scenes before {event}")
    return event_item[0], references


def read_scene(item, bounds, token):
    out = {}
    path = CACHE / f"{item['id']}.npz"
    if path.exists():
        with np.load(path) as data:
            return {k: data[k] for k in ("vv", "vh")}
    for pol in ("vv", "vh"):
        for attempt in range(4):
            try:
                with rasterio.open(item["assets"][pol]["href"] + "?" + token) as source:
                    window = from_bounds(*bounds, source.transform).round_offsets().round_lengths()
                    out[pol] = source.read(1, window=window).astype("float32")
                    nodata = source.nodata
                break
            except Exception as error:  # retry transient network errors; never print the signed URL
                print("retry", item["id"], pol, str(error).split("?")[0][:120], flush=True)
                time.sleep(5)
        else:
            raise SystemExit(f"Could not read {item['id']} {pol}")
        out[pol][(out[pol] == nodata) | (out[pol] <= 0)] = np.nan
    CACHE.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name("partial_" + path.name)
    np.savez_compressed(temporary, **out)
    temporary.replace(path)
    return out


def to_db(values):
    with np.errstate(divide="ignore", invalid="ignore"):
        db = 10 * np.log10(values)
    filled = np.where(np.isfinite(db), db, np.nanmedian(db))
    smooth = ndimage.median_filter(filled, size=3)
    smooth[~np.isfinite(db)] = np.nan
    return smooth


def block(array, factor=3, how="mean"):
    h, w = array.shape[0] // factor * factor, array.shape[1] // factor * factor
    view = array[:h, :w].reshape(h // factor, factor, w // factor, factor)
    return view.mean(axis=(1, 3)) if how == "mean" else view.max(axis=(1, 3))


def write_cog(path, arrays, transform, crs, dtype, nodata, descriptions, tags):
    profile = {"driver": "GTiff", "height": arrays[0].shape[0], "width": arrays[0].shape[1], "count": len(arrays),
               "dtype": dtype, "crs": crs, "transform": transform, "nodata": nodata}
    with MemoryFile() as memory:
        with memory.open(**profile) as out:
            for i, (array, description) in enumerate(zip(arrays, descriptions), 1):
                out.write(array.astype(dtype), i)
                out.set_band_description(i, description)
            out.update_tags(**tags)
        with memory.open() as dataset:
            copy_raster(dataset, path, driver="COG", compress="deflate")


def main():
    manifest = json.loads((STACK / "feature_manifest.json").read_text(encoding="utf-8"))
    names = manifest["feature_names"]
    with rasterio.open(STACK / "predictors_30m.tif") as source:
        built = source.read(names.index("built_up") + 1)
        transform, crs, bounds = source.transform, source.crs, source.bounds
    with rasterio.open(STACK / "qa_30m.tif") as source:
        osm_water = source.read(2) == 1
    from pyproj import Transformer
    to_lonlat = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)
    lon0, lat0 = to_lonlat.transform(bounds.left, bounds.bottom)
    lon1, lat1 = to_lonlat.transform(bounds.right, bounds.top)
    token = get_json(TOKEN)["token"]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    report = {"version": "sar-evidence-v0.1", "status": "weak labels and corroboration only; not reviewed sites; never predictors",
              "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "thresholds": {"water_vv_db": WATER_DB, "vv_drop_db": DROP_DB, "urban_rise_db": RISE_DB,
                             "dense_built_fraction": BUILT, "min_patch_cells_30m": MIN_PATCH_CELLS,
                             "speckle": "3 x 3 median filter on dB at 10 m"},
              "grid": {"crs": "EPSG:32643", "transform": list(transform)[:6], "shape": list(built.shape),
                       "source": "runs/phase2/v0.3 lattice"}, "events": {}}
    for event, rule in EVENTS.items():
        event_item, references = scenes_for(event, rule, [lon0, lat0, lon1, lat1])
        print(event, event_item["id"], [r["properties"]["datetime"][:10] for r in references], flush=True)
        ev = read_scene(event_item, tuple(bounds), token)
        refs = [read_scene(r, tuple(bounds), token) for r in references]
        vv_event = to_db(ev["vv"])
        vv_ref = np.nanmedian(np.stack([to_db(r["vv"]) for r in refs]), axis=0)
        delta = vv_event - vv_ref
        valid10 = np.isfinite(vv_event) & np.isfinite(vv_ref)
        water10 = valid10 & (vv_event <= WATER_DB) & (delta <= -DROP_DB)
        permanent10 = valid10 & (vv_ref <= WATER_DB)
        bright10 = valid10 & (delta >= RISE_DB)
        frac_water = block(water10.astype("float32"))
        frac_perm = block(permanent10.astype("float32"))
        frac_bright = block(bright10.astype("float32"))
        valid30 = block(valid10.astype("float32")) > 0.5
        h, w = frac_water.shape
        if (h, w) != built.shape:
            raise SystemExit(f"10 m clip does not align with the 30 m lattice: {(h, w)} vs {built.shape}")
        dense = np.nan_to_num(built, nan=0) >= BUILT
        permanent = (frac_perm >= 0.5) | osm_water
        candidate = (frac_water >= 0.5) & ~permanent & ~dense
        labels, count = ndimage.label(candidate, structure=np.ones((3, 3)))
        sizes = np.bincount(labels.ravel())
        keep = sizes >= MIN_PATCH_CELLS
        keep[0] = False
        candidate = keep[labels]
        classes = np.zeros(built.shape, "uint8")
        classes[dense] = 4
        classes[dense & (frac_bright >= 0.5)] = 3
        classes[permanent] = 2
        classes[candidate] = 1
        classes[~valid30] = 255
        tag = event.replace("-", "")
        tags = {"event": event, "status": report["status"], "classes": json.dumps(CLASSES),
                "event_scene": event_item["id"], "reference_scenes": json.dumps([r["id"] for r in references])}
        write_cog(OUTPUT / f"sar_evidence_{tag}.tif", [classes, np.round(frac_water * 100)], transform, crs, "uint8", 255,
                  ["evidence_class", "transient_water_fraction_pct_10m"], tags)
        stamp = datetime.fromisoformat(event_item["properties"]["datetime"].replace("Z", "+00:00"))
        counts = {CLASSES[k]: int((classes == k).sum()) for k in CLASSES}
        report["events"][event] = {
            "note": rule["note"], "event_window_ist": rule["event_window_ist"],
            "event_scene": {"id": event_item["id"], "utc": stamp.isoformat(),
                            "ist": (stamp + timedelta(hours=5, minutes=30)).isoformat(timespec="minutes")},
            "reference_scenes": [{"id": r["id"], "date": r["properties"]["datetime"][:10]} for r in references],
            "cells_by_class": counts, "transient_water_km2": round(counts[CLASSES[1]] * 0.0009, 3),
            "patches_kept": int(keep.sum()), "patches_before_min_size": int(count),
            "observable_share": round(float(np.isin(classes, (0, 1, 2)).sum() / classes.size), 4),
        }
        print(json.dumps(report["events"][event]["cells_by_class"]), flush=True)
    report["outputs"] = {p.name: sha256(p) for p in sorted(OUTPUT.glob("*.tif"))}
    report["code"] = {"scripts/sar_flood_evidence.py": sha256(ROOT / "scripts/sar_flood_evidence.py")}
    (OUTPUT / "manifest.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print("done", flush=True)


if __name__ == "__main__":
    main()
