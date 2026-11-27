"""Build the aligned 30 m predictor tile, valid-pixel mask and ordered feature manifest.

Run scripts.fetch_phase2_inputs first. Every predictor is observed through 2021.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import rasterio
import scipy
from rasterio.io import MemoryFile
from rasterio.merge import merge
from rasterio.shutil import copy as copy_raster
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject
from scipy.ndimage import distance_transform_edt

from scripts.phase2_grid import CRS, GRID, NODATA
from scripts.profile_neural_models import FEATURES
from scripts.terrain import (
    accumulate, height_above_drainage, route_d8, slope_degrees, topographic_position,
    wetness_index,
)

ROOT = Path(__file__).resolve().parents[1]
CUTOFF = "2021-12-31"
HALO_CELLS = 500  # 15 km routing and distance domain around the tile
CHANNEL_AREA_M2 = 250_000
SLOPE_FLOOR = 0.001  # tangent of slope
WATER_OCCURRENCE = 50
CLEAR_SCL = (4, 5, 6)  # vegetation, bare / built, water
MIN_CLEAR = 5
MIN_VALID_SUBPIXELS = 5  # of the nine 10 m pixels in one 30 m cell


def sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def domain_transform():
    margin = HALO_CELLS * GRID.cell
    return from_origin(GRID.west - margin, GRID.north + margin, GRID.cell, GRID.cell)


def crop(array):
    return array[HALO_CELLS:HALO_CELLS + GRID.size, HALO_CELLS:HALO_CELLS + GRID.size]


def block_mean(array, minimum=1):
    """Average 3x3 blocks of 10 m values, ignoring NaN."""
    blocks = array.reshape(GRID.size, 3, GRID.size, 3).transpose(0, 2, 1, 3)
    blocks = blocks.reshape(GRID.size, GRID.size, 9)
    finite = np.isfinite(blocks)
    count = finite.sum(axis=-1)
    total = np.where(finite, blocks, 0).sum(axis=-1)
    return np.where(count >= minimum, total / np.maximum(count, 1), np.nan)


def load_elevation(dem_paths):
    size = GRID.size + 2 * HALO_CELLS
    sources = [rasterio.open(path) for path in dem_paths]
    try:
        mosaic, source_transform = merge(sources, nodata=np.nan, dtype="float32")
        source_crs = sources[0].crs
    finally:
        for source in sources:
            source.close()
    elevation = np.full((size, size), np.nan, dtype="float32")
    reproject(
        mosaic[0], elevation, src_transform=source_transform, src_crs=source_crs,
        src_nodata=np.nan, dst_transform=domain_transform(), dst_crs=CRS,
        dst_nodata=np.nan, resampling=Resampling.bilinear,
    )
    return elevation.astype("float64")


def terrain_features(elevation):
    cell = GRID.cell
    slope = slope_degrees(elevation, cell)
    receivers, order = route_d8(elevation)
    counts, truncated = accumulate(receivers, order, elevation.shape)
    channels = counts * cell * cell >= CHANNEL_AREA_M2
    values = {
        "elevation": elevation,
        "slope": slope,
        "tpi_90m": topographic_position(elevation, cell, 90),
        "tpi_300m": topographic_position(elevation, cell, 300),
        "twi": wetness_index(counts, slope, cell, SLOPE_FLOOR),
        "log_flow": np.log1p(counts),
        "hand": height_above_drainage(elevation, receivers, order, channels),
    }
    return {name: crop(value) for name, value in values.items()}, crop(truncated), crop(channels)


def water_distance(occurrence_path):
    size = GRID.size + 2 * HALO_CELLS
    occurrence = np.full((size, size), 255, dtype="uint8")
    with rasterio.open(occurrence_path) as source:
        reproject(
            rasterio.band(source, 1), occurrence, dst_transform=domain_transform(),
            dst_crs=CRS, dst_nodata=255, resampling=Resampling.nearest,
        )

    def distance(threshold):
        water = (occurrence >= threshold) & (occurrence <= 100)
        if not water.any():
            raise RuntimeError(f"No water cells at occurrence >= {threshold}")
        return crop(distance_transform_edt(~water) * GRID.cell), int(crop(water).sum())

    primary, cells = distance(WATER_OCCURRENCE)
    sensitivity = {}
    for threshold in (25, WATER_OCCURRENCE):
        values, count = distance(threshold)
        sensitivity[str(threshold)] = {
            "water_cells_on_tile": count,
            "median_distance_m": float(np.median(values)),
        }
    if (occurrence == 255).any():
        raise RuntimeError("Surface-water coverage is incomplete on the distance domain")
    return primary, cells, sensitivity


def spectral_features(cache):
    scenes = json.loads((cache / "s2_scenes.json").read_text(encoding="utf-8"))
    stacks = {band: [] for band in ("green", "red", "nir", "swir16")}
    used = []
    for item in scenes:
        date = item["properties"]["datetime"][:10]
        if date > CUTOFF:
            raise RuntimeError(f"{item['id']} was observed after the predictor cutoff")
        with np.load(cache / "s2" / f"{item['id']}.npz") as data:
            clear = np.isin(data["scl"], CLEAR_SCL)
            for band in stacks:
                clear &= data[band] > 0
            for band, stack in stacks.items():
                # Earth Search has already removed the baseline >= 04.00 offset from these
                # COGs (earthsearch:boa_offset_applied), so only the 1e-4 scale applies.
                stack.append(np.where(clear, data[band] * 1e-4, np.nan).astype("float32"))
        used.append({
            "id": item["id"], "date": date,
            "processing_baseline": item["properties"]["s2:processing_baseline"],
            "boa_offset_applied": item["properties"].get("earthsearch:boa_offset_applied"),
            "clear_fraction_on_tile": round(float(clear.mean()), 4),
        })
    count = np.isfinite(np.stack(stacks["red"])).sum(axis=0)
    composite = {}
    for band in list(stacks):
        values = np.stack(stacks.pop(band))
        with np.errstate(all="ignore"):
            median = np.full(values.shape[1:], np.nan, dtype="float32")
            enough = count >= MIN_CLEAR
            median[enough] = np.nanmedian(values[:, enough], axis=0)
        composite[band] = block_mean(median, MIN_VALID_SUBPIXELS)

    def normalized_difference(a, b):
        total = a + b
        return np.where(total > 0, (a - b) / np.where(total > 0, total, 1), np.nan)

    values = {
        "ndvi": normalized_difference(composite["nir"], composite["red"]),
        "ndbi": normalized_difference(composite["swir16"], composite["nir"]),
        "mndwi": normalized_difference(composite["green"], composite["swir16"]),
    }
    clear_count = np.floor(block_mean(count.astype("float64"))).astype("float32")
    return values, clear_count, used


def feature_specs(scene_dates):
    dem = {"source_id": "copdem_glo30_public", "native_resolution_m": 30,
           "observation_start": "2010-12-01", "observation_end": "2015-01-31",
           "date_basis": "TanDEM-X mission acquisition window; 2021 public release"}
    s2 = {"source_id": "s2_l2a_earth_search", "observation_start": scene_dates[0],
          "observation_end": scene_dates[-1],
          "date_basis": "First and last selected January-March scene, 2019-2021"}
    routing = "Priority-flood fill of every depression, D8 steepest descent, 15 km halo"
    index = "from per-band 10 m median reflectance, averaged to 30 m before the ratio"
    return {
        "elevation": {**dem, "unit": "m (EGM2008 surface height)", "resampling": "bilinear",
                      "definition": "GLO-30 surface model, includes buildings and canopy",
                      "valid_range": [500, 1500]},
        "slope": {**dem, "unit": "degrees", "resampling": "derived on 30 m grid",
                  "definition": "Central differences of elevation", "valid_range": [0, 90]},
        "tpi_90m": {**dem, "unit": "m", "resampling": "derived on 30 m grid",
                    "definition": "Elevation minus circular 90 m radius mean (centre included)",
                    "valid_range": [-100, 100]},
        "tpi_300m": {**dem, "unit": "m", "resampling": "derived on 30 m grid",
                     "definition": "Elevation minus circular 300 m radius mean (centre included)",
                     "valid_range": [-150, 150]},
        "twi": {**dem, "unit": "ln(m)", "resampling": "derived on 30 m grid",
                "definition": f"ln(a / max(tan(slope), {SLOPE_FLOOR})), a = cells x 30 m. {routing}",
                "valid_range": [-5, 35]},
        "log_flow": {**dem, "unit": "ln(1 + upstream cells)", "resampling": "derived on 30 m grid",
                     "definition": f"log1p of D8 cell count including the cell. {routing}",
                     "valid_range": [0, 16]},
        "hand": {**dem, "unit": "m", "resampling": "derived on 30 m grid",
                 "definition": (
                     f"Local GLO-30 HAND (not MERIT). Channel at >= {CHANNEL_AREA_M2} m2 "
                     f"contributing area; unfilled heights, negatives set to 0. {routing}"),
                 "valid_range": [0, 200]},
        "ndvi": {**s2, "unit": "1", "native_resolution_m": 10, "resampling": "3x3 mean",
                 "definition": f"(B8-B4)/(B8+B4) {index}", "valid_range": [-1, 1]},
        "ndbi": {**s2, "unit": "1", "native_resolution_m": 20,
                 "resampling": "B11 nearest to 10 m, then 3x3 mean",
                 "definition": f"(B11-B8)/(B11+B8) {index}", "valid_range": [-1, 1]},
        "mndwi": {**s2, "unit": "1", "native_resolution_m": 20,
                  "resampling": "B11 nearest to 10 m, then 3x3 mean",
                  "definition": f"(B3-B11)/(B3+B11) {index}", "valid_range": [-1, 1]},
        "built_up": {"source_id": "esa_worldcover_2021_v200", "unit": "fraction",
                     "native_resolution_m": 10, "resampling": "3x3 mean of class-50 indicator",
                     "definition": "Built-up fraction (WorldCover 2021 class 50). "
                                   "Substitutes for a Dynamic World proxy",
                     "observation_start": "2021-01-01", "observation_end": "2021-12-31",
                     "date_basis": "Product reference year", "valid_range": [0, 1]},
        "water_distance": {
            "source_id": "jrc_gsw_1_4_occurrence", "unit": "m", "native_resolution_m": 30,
            "resampling": "occurrence nearest, then Euclidean distance between cell centres",
            "definition": f"Distance to cells with water occurrence >= {WATER_OCCURRENCE}% "
                          "(0 inside water). Includes no drain network",
            "observation_start": "1984-03-16", "observation_end": "2021-12-31",
            "date_basis": "Multi-year occurrence record", "valid_range": [0, 15000]},
    }


def write_cog(path, arrays, dtype, descriptions, band_tags=None, tags=None, nodata=None):
    profile = {
        "driver": "GTiff", "width": GRID.size, "height": GRID.size, "count": len(arrays),
        "dtype": dtype, "crs": CRS,
        "transform": from_origin(GRID.west, GRID.north, GRID.cell, GRID.cell),
    }
    if nodata is not None:
        profile["nodata"] = nodata
    with MemoryFile() as memory:
        with memory.open(**profile) as dataset:
            dataset.write(np.stack(arrays).astype(dtype))
            dataset.descriptions = tuple(descriptions)
            dataset.update_tags(**(tags or {}))
            for number, values in enumerate(band_tags or [], 1):
                dataset.update_tags(number, **values)
        with memory.open() as dataset:
            copy_raster(dataset, path, driver="COG", compress="deflate")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / "data/raw/phase2")
    parser.add_argument("--dem", type=Path,
                        default=ROOT / "data/raw/pilot/Copernicus_DSM_COG_10_N12_00_E077_00_DEM.tif")
    parser.add_argument("--output", type=Path, default=ROOT / "runs/phase2/tile")
    args = parser.parse_args()

    inputs = {
        "glo30_n12_e077": args.dem,
        "glo30_n13_e077": args.cache / "glo30_n13/Copernicus_DSM_COG_10_N13_00_E077_00_DEM.tif",
        "jrc_occurrence": args.cache / "gsw/occurrence_70E_20Nv1_4_2021.tif",
        "worldcover_2021_clip": args.cache / "worldcover/worldcover_2021_tile_10m.npy",
        "s2_scene_list": args.cache / "s2_scenes.json",
    }
    elevation = load_elevation([inputs["glo30_n12_e077"], inputs["glo30_n13_e077"]])
    values, truncated, channels = terrain_features(elevation)
    spectral, clear_count, scenes = spectral_features(args.cache)
    values.update(spectral)
    landcover = np.load(inputs["worldcover_2021_clip"])
    values["built_up"] = block_mean(
        np.where(landcover == 0, np.nan, (landcover == 50).astype("float64")), MIN_VALID_SUBPIXELS
    )
    values["water_distance"], _, water_sensitivity = water_distance(inputs["jrc_occurrence"])
    if set(values) != set(FEATURES):
        raise RuntimeError("Built features differ from the model feature contract")

    specs = feature_specs(sorted(scene["date"] for scene in scenes))
    stack = np.stack([values[name] for name in FEATURES]).astype("float32")
    finite = np.isfinite(stack)
    for index, name in enumerate(FEATURES):
        low, high = specs[name]["valid_range"]
        band = stack[index][finite[index]]
        if specs[name]["observation_end"] > CUTOFF:
            raise RuntimeError(f"{name} extends past the predictor cutoff")
        if band.size == 0 or band.min() < low - 1e-6 or band.max() > high + 1e-6:
            raise RuntimeError(f"{name} is empty or outside its declared valid range")
    valid = finite.all(axis=0)
    stored = np.where(finite, stack, NODATA).astype("float32")

    args.output.mkdir(parents=True, exist_ok=True)
    tile_path = args.output / "predictors_30m.tif"
    mask_path = args.output / "valid_mask_30m.tif"
    qa_path = args.output / "qa_30m.tif"
    band_tags = [
        {"unit": specs[name]["unit"], "observation_start": specs[name]["observation_start"],
         "observation_end": specs[name]["observation_end"],
         "source_id": specs[name]["source_id"]}
        for name in FEATURES
    ]
    tags = {"data_status": "real", "release_status": "provisional", "predictor_cutoff": CUTOFF}
    write_cog(tile_path, stored, "float32", FEATURES, band_tags, tags, NODATA)
    write_cog(mask_path, [valid], "uint8", ["valid_pixel (1 = all predictors present)"], tags=tags)
    write_cog(qa_path, [clear_count, truncated, channels], "float32",
              ["s2_mean_clear_observations", "catchment_reaches_domain_edge", "local_channel"],
              tags=tags)

    features = []
    for index, name in enumerate(FEATURES):
        band = stack[index][finite[index]]
        features.append({
            "band": index + 1, "name": name, **specs[name],
            "nodata_pixels": int((~finite[index]).sum()),
            "observed_min": float(band.min()), "observed_median": float(np.median(band)),
            "observed_max": float(band.max()),
        })
    grid = {
        "crs": CRS, "shape": [GRID.size, GRID.size], "cell_size_m": GRID.cell,
        "crs_transform": GRID.transform, "bounds": GRID.bounds,
        "pixel_convention": "area; zero-based row from north, column from west; "
                            "centre = corner + 15 m",
        "lattice_origin_m": [0, 0],
    }
    manifest = {
        "version": "phase2-tile-v0.1", **tags, "benchmark_status": "incomplete",
        "dtype": "float32", "nodata": NODATA, "grid": grid,
        "feature_names": list(FEATURES),
        "feature_order_sha256": hashlib.sha256("\n".join(FEATURES).encode()).hexdigest(),
        "features": features,
        "mask": {"file": mask_path.name, "dtype": "uint8", "valid": 1, "invalid": 0,
                 "valid_pixels": int(valid.sum()), "total_pixels": int(valid.size),
                 "meaning": "Predictor validity only. Not flood observation coverage, "
                            "model applicability or a study-area mask"},
        "files": {path.name: sha256(path) for path in (tile_path, mask_path, qa_path)},
        "inputs": {key: {"file": path.name, "sha256": sha256(path)}
                   for key, path in inputs.items()},
        "sentinel2": {
            "collection": "earth-search sentinel-2-l2a", "clear_scl_classes": list(CLEAR_SCL),
            "minimum_clear_observations": MIN_CLEAR, "reducer": "per-pixel median at 10 m",
            "cloud_edge_dilation": "none", "scene_count": len(scenes), "scenes": scenes,
        },
        "qa": {
            "min_mean_clear_observations": float(clear_count.min()),
            "catchment_edge_truncated_pixels": int(truncated.sum()),
            "water_threshold_sensitivity": water_sensitivity,
        },
        "terrain_tool": {"implementation": "scripts/terrain.py", "numpy": np.__version__,
                         "scipy": scipy.__version__, "gdal": rasterio.__gdal_version__},
        "decisions_and_gaps": [
            "Former-water (1988-1992 vs 2019-2021) predictor: omitted from this tile; "
            "the Phase 2 feature-freeze decision is still open.",
            "Drain distance/density and rainfall climatology: omitted.",
            "Earth Engine was not used. built_up, water_distance and hand use the "
            "substitutes described in each feature definition.",
            "Local hydrology has not been compared with QGIS/GRASS routing, contours or "
            "mapped drains; no culverts are conditioned.",
        ],
    }
    (args.output / "feature_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (args.output / "grid.json").write_text(json.dumps(grid, indent=2) + "\n", encoding="utf-8")
    print(f"valid {valid.sum()}/{valid.size}; edge-truncated {truncated.sum()}; "
          f"min clear obs {clear_count.min()}; scenes {len(scenes)}")
    print(json.dumps(water_sensitivity))
    for row in features:
        print(f"{row['band']:2d} {row['name']:15s} min {row['observed_min']:9.3f} "
              f"med {row['observed_median']:9.3f} max {row['observed_max']:9.3f} "
              f"nodata {row['nodata_pixels']}")


if __name__ == "__main__":
    main()
