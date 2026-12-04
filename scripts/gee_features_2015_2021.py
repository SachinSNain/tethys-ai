"""Extra Earth Engine features for the 2015-2021 benchmark, on the project's 30 m grid.

    python -m scripts.gee_features_2015_2021 [--project ID] [--only NAME ...]

Writes one GeoTIFF per feature to data/raw/gee_2015_2021/v0.1/, plus manifest.json. Each layer
is read straight onto the v0.3 grid (EPSG:32643, 30 m, 1312 x 1280) with Earth Engine's
computePixels, so no Google Drive step is needed.

Resolution is kept honest:
  - Coarse layers (rainfall, soil, MERIT, mTPI, GHSL) are computed at their own resolution and
    copied onto the 30 m grid without smoothing. Neighbouring 30 m cells share one value.
  - Finer layers (Dynamic World, Open Buildings, GAIA) are averaged into each 30 m cell.
The manifest records every layer's source, period, original resolution and method.

These are predictor inputs only. They are not flood labels, and no May 2025 data is read.
"""

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import ee
import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]
GRID = json.loads((ROOT / "runs/phase2/v0.3/grid.json").read_text(encoding="utf-8"))
MASK = ROOT / "runs/phase2/v0.3/valid_mask_30m.tif"
OUT = ROOT / "data/raw/gee_2015_2021/v0.1"
PROJECT = "gis-project-516612"
CRS = GRID["crs"]
HEIGHT, WIDTH = GRID["shape"]
T = GRID["crs_transform"]
NODATA = -9999.0
START, END = "2015-01-01", "2022-01-01"  # end is exclusive: data from 2015 through 2021
YEARS = list(range(2015, 2022))


def grid_spec():
    return {"dimensions": {"width": WIDTH, "height": HEIGHT},
            "affineTransform": {"scaleX": T[0], "shearX": T[1], "translateX": T[2],
                                "shearY": T[3], "scaleY": T[4], "translateY": T[5]},
            "crsCode": CRS}


def to_grid_mean(img, native_scale=None):
    """Average a finer image into the 30 m cells. Composites have no projection, so pass their
    native scale; single images keep their own projection (pass None)."""
    if native_scale is not None:
        img = img.setDefaultProjection(CRS, None, native_scale)
    return (img.reduceResolution(reducer=ee.Reducer.mean(), maxPixels=4096)
            .reproject(crs=CRS, crsTransform=T))


def native(img, proj):
    """Compute at the source resolution; the grid request then copies values without smoothing."""
    return img.reproject(proj)


# ---------------------------------------------------------------- feature definitions
def chirps():
    col = ee.ImageCollection("UCSB-CHC/CHIRPS/V3/DAILY_SAT").select("precipitation")
    proj = col.first().projection()

    def per_year(y):
        c = col.filterDate(f"{y}-01-01", f"{y + 1}-01-01")
        return ee.Image.cat([
            c.sum().rename("annual"),
            c.filter(ee.Filter.calendarRange(6, 9, "month")).sum().rename("swm"),
            c.max().rename("max_day"),
            c.map(lambda i: i.gte(50)).sum().rename("days_ge50")])

    mean = ee.ImageCollection([per_year(y) for y in YEARS]).mean()
    return {
        "chirps_annual_rain_mm": native(mean.select("annual"), proj),
        "chirps_swm_rain_mm": native(mean.select("swm"), proj),
        "chirps_max_day_rain_mm": native(mean.select("max_day"), proj),
        "chirps_days_ge50mm": native(mean.select("days_ge50"), proj),
    }


def imerg():
    col = ee.ImageCollection("NASA/GPM_L3/IMERG_V07").select("precipitation")
    proj = col.first().projection()

    def per_year(y):
        c = col.filterDate(f"{y}-01-01", f"{y + 1}-01-01")
        return ee.Image.cat([c.max().rename("peak"),
                             c.map(lambda i: i.gte(20)).sum().multiply(0.5).rename("hours_ge20")])

    mean = ee.ImageCollection([per_year(y) for y in YEARS]).mean()
    return {"imerg_peak_rate_mm_per_hr": native(mean.select("peak"), proj),
            "imerg_hours_ge20mm_per_hr": native(mean.select("hours_ge20"), proj)}


def terrain():
    merit = ee.Image("MERIT/Hydro/v1_0_1")
    mproj = merit.select("hnd").projection()
    mtpi = ee.Image("CSP/ERGo/1_0/Global/ALOS_mTPI").select("AVE")
    land = ee.Image("CSP/ERGo/1_0/Global/ALOS_landforms").select("constant")
    return {
        "merit_hand_m": native(merit.select("hnd"), mproj),
        "merit_log10_upstream_km2": native(merit.select("upa").max(0.0001).log10(), mproj),
        "alos_mtpi": native(mtpi, mtpi.projection()),
        "alos_landform_class": native(land, land.projection()),
    }


def water():
    gsw = ee.Image("JRC/GSW1_4/GlobalSurfaceWater")
    tr = gsw.select("transition")
    lost = tr.eq(3).Or(tr.eq(6)).unmask(0)            # lost permanent or lost seasonal water
    ever = gsw.select("max_extent").unmask(0)

    def distance(binary):
        d = binary.reproject(crs=CRS, crsTransform=T).fastDistanceTransform(256, "pixels", "squared_euclidean")
        return d.sqrt().multiply(30).min(256 * 30)

    return {
        "jrc_occurrence_pct": to_grid_mean(gsw.select("occurrence").unmask(0)),
        "jrc_seasonality_months": to_grid_mean(gsw.select("seasonality").unmask(0)),
        "jrc_lost_water_fraction": to_grid_mean(lost),
        "jrc_distance_to_lost_water_m": distance(lost),
        "jrc_distance_to_any_water_m": distance(ever),
    }


def urban():
    dw = (ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1")
          .filterBounds(ee.Geometry.Rectangle(GRID["bounds"], CRS, False))
          .filterDate("2016-01-01", END).filter(ee.Filter.calendarRange(1, 3, "month")))
    gaia = ee.Image("Tsinghua/FROM-GLC/GAIA/v10").select("change_year_index").unmask(0)
    out = {f"dw_{b}_prob": to_grid_mean(dw.select(b).mean(), 10)
           for b in ("built", "trees", "water", "flooded_vegetation")}
    out["gaia_impervious_fraction_2018"] = to_grid_mean(gaia.gt(0))
    # GAIA index 1 = became impervious in 2018 ... 34 = 1985, so the index is about the years impervious by 2018
    out["gaia_mean_years_impervious_2018"] = to_grid_mean(gaia)
    height = ee.ImageCollection("JRC/GHSL/P2023A/GHS_BUILT_H").first().select("built_height")
    volume = (ee.ImageCollection("JRC/GHSL/P2023A/GHS_BUILT_V").filterDate("2020-01-01", "2021-01-01")
              .first().select("built_volume_total"))
    out["ghsl_built_height_m_2018"] = native(height, height.projection())
    out["ghsl_built_volume_m3_2020"] = native(volume, volume.projection())
    ob = (ee.ImageCollection("GOOGLE/Research/open-buildings-temporal/v1")
          .filterBounds(ee.Geometry.Rectangle(GRID["bounds"], CRS, False))
          .filterDate("2021-01-01", "2022-01-01").mosaic())
    out["openbuildings_presence_2021"] = to_grid_mean(ob.select("building_presence"), 4)
    out["openbuildings_height_m_2021"] = to_grid_mean(ob.select("building_height"), 4)
    return out


def soil():
    ids = {"soil_sand_pct_0cm": "OpenLandMap/SOL/SOL_SAND-WFRACTION_USDA-3A1A1A_M/v02",
           "soil_clay_pct_0cm": "OpenLandMap/SOL/SOL_CLAY-WFRACTION_USDA-3A1A1A_M/v02",
           "soil_bulk_density_10kg_m3_0cm": "OpenLandMap/SOL/SOL_BULKDENS-FINEEARTH_USDA-4A1H_M/v02"}
    return {name: native(ee.Image(i).select("b0"), ee.Image(i).select("b0").projection()) for name, i in ids.items()}


META = {
    "chirps": ("UCSB-CHC/CHIRPS/V3/DAILY_SAT", "2015-2021 daily", "about 5.5 km", "Yearly totals, Jun-Sep totals, wettest day and days with 50 mm or more, averaged over 7 years; copied onto the grid without smoothing"),
    "imerg": ("NASA/GPM_L3/IMERG_V07", "2015-2021 half-hourly", "about 11 km", "Yearly peak half-hour rate and hours at 20 mm/h or more, averaged over 7 years; copied onto the grid without smoothing"),
    "terrain": ("MERIT/Hydro/v1_0_1; CSP/ERGo/1_0/Global/ALOS_mTPI; CSP/ERGo/1_0/Global/ALOS_landforms", "MERIT 1987-2017; ALOS 2006-2011", "about 90 m; mTPI 270 m; landforms 90 m", "Copied onto the grid without smoothing. Landform is a class code, not a number to average"),
    "water": ("JRC/GSW1_4/GlobalSurfaceWater", "1984-2021", "30 m", "Averaged into each cell; distances measured on the 30 m grid and capped at 7,680 m"),
    "urban": ("GOOGLE/DYNAMICWORLD/V1; Tsinghua/FROM-GLC/GAIA/v10; JRC/GHSL/P2023A; GOOGLE/Research/open-buildings-temporal/v1", "DW Jan-Mar 2016-2021; GAIA to 2018; GHSL 2018/2020; Open Buildings 2021", "DW 10 m; GAIA 30 m; GHSL 100 m; Open Buildings about 4 m", "Finer layers averaged into each cell; GHSL copied without smoothing. GHSL 2020 includes modelled values"),
    "soil": ("OpenLandMap/SOL v02", "Modelled, to 2018", "250 m", "Surface layer (0 cm), copied without smoothing. Modelled soil maps, not measurements"),
}
GROUPS = {"chirps": chirps, "imerg": imerg, "terrain": terrain, "water": water, "urban": urban, "soil": soil}


def fetch_tile(image, row0, col0, h, w, retries=2):
    spec = grid_spec()
    spec["dimensions"] = {"width": int(w), "height": int(h)}
    spec["affineTransform"]["translateX"] = float(T[2] + int(col0) * T[0])
    spec["affineTransform"]["translateY"] = float(T[5] + int(row0) * T[4])
    request = {"expression": image.toFloat().unmask(NODATA), "fileFormat": "NUMPY_NDARRAY", "grid": spec}
    for attempt in range(retries):
        try:
            arr = ee.data.computePixels(request)
            return np.asarray(arr[arr.dtype.names[0]] if arr.dtype.names else arr, dtype="float32")
        except Exception as err:  # Earth Engine raises several error types for quota and timeouts
            if attempt == retries - 1 or "memory" in str(err).lower():
                raise
            print(f"   retry after error: {str(err)[:160]}")
            time.sleep(10 * (attempt + 1))


def fetch(image):
    """Fetch the whole grid; if Earth Engine runs out of memory, split it into 2x2, then 4x4 tiles."""
    for n in (1, 2, 4):
        try:
            out = np.empty((HEIGHT, WIDTH), dtype="float32")
            rows = np.array_split(np.arange(HEIGHT), n)
            cols = np.array_split(np.arange(WIDTH), n)
            for r in rows:
                for c in cols:
                    out[r[0]:r[-1] + 1, c[0]:c[-1] + 1] = fetch_tile(image, r[0], c[0], len(r), len(c))
            return out, n
        except Exception as err:
            if "memory" not in str(err).lower() or n == 4:
                raise
            print(f"   out of memory with {n}x{n} tiles; trying {n * 2}x{n * 2}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default=PROJECT)
    ap.add_argument("--only", nargs="*", choices=list(GROUPS))
    args = ap.parse_args()
    ee.Initialize(project=args.project)
    OUT.mkdir(parents=True, exist_ok=True)
    with rasterio.open(MASK) as src:
        valid = src.read(1) == 1
        profile = src.profile
    assert valid.shape == (HEIGHT, WIDTH) and tuple(profile["transform"])[:6] == tuple(T), "grid mismatch"
    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {"layers": {}}
    manifest.update({"purpose": "Extra predictor inputs for the 2015-2021 benchmark. Not flood labels.",
                     "grid": GRID, "earth_engine_project": args.project, "earthengine_api": ee.__version__,
                     "nodata": NODATA, "valid_mask": str(MASK.relative_to(ROOT))})
    failed = []
    for group in args.only or GROUPS:
        source, period, resolution, method = META[group]
        print(f"== {group}")
        for name, image in GROUPS[group]().items():
            path = OUT / f"{name}.tif"
            t0 = time.time()
            try:
                data, tiles = fetch(image)
            except Exception as err:
                print(f"   FAILED {name}: {str(err)[:300]}")
                failed.append({"layer": name, "error": str(err)[:500]})
                continue
            data[~valid] = NODATA
            good = valid & (data != NODATA) & np.isfinite(data)
            out_profile = {**profile, "dtype": "float32", "count": 1, "nodata": NODATA, "compress": "deflate", "predictor": 3}
            with rasterio.open(path, "w", **out_profile) as dst:
                dst.write(data, 1)
                dst.update_tags(SOURCE=source, PERIOD=period, NATIVE_RESOLUTION=resolution, METHOD=method,
                                USE="Predictor input only; not a flood label")
            values = data[good]
            manifest["layers"][name] = {
                "group": group, "source": source, "period": period, "native_resolution": resolution, "method": method,
                "file": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "valid_cells_with_value": int(good.sum()), "valid_cells_total": int(valid.sum()),
                "min": float(values.min()) if values.size else None, "max": float(values.max()) if values.size else None,
                "mean": float(values.mean()) if values.size else None,
                "distinct_values": int(np.unique(values).size) if values.size else 0,
                "request_tiles": f"{tiles}x{tiles}",
                "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            print(f"   {name}: {good.sum():,}/{valid.sum():,} cells, range {values.min():.3g} to {values.max():.3g}, "
                  f"{np.unique(values).size:,} distinct values, {time.time() - t0:.0f}s")
    manifest["failed"] = failed
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    print(f"done: {len(manifest['layers'])} layers saved, {len(failed)} failed")


if __name__ == "__main__":
    main()
