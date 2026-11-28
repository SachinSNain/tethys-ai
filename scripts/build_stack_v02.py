"""Build the v0.2 candidate stack, gate the water and flow bands, and report coverage.

Run scripts.fetch_phase2_v02 first. Bands that fail the gates in
configs/phase2_v02_validation.json are left out of the stack.
"""

import ctypes
import glob
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import rasterio
import scipy
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.io import MemoryFile
from rasterio.merge import merge
from rasterio.shutil import copy as copy_raster
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject
from scipy.ndimage import binary_dilation, distance_transform_edt, label

from scripts.build_predictor_tile import (
    CHANNEL_AREA_M2, CLEAR_SCL, MIN_CLEAR, MIN_VALID_SUBPIXELS, feature_specs, sha256,
)
from scripts.fetch_phase2_v02 import CACHE, CRITERIA, DEM_N12
from scripts.fetch_phase2_inputs import DOWNLOADS
from scripts.osm_snapshot import (
    area_geometry, extract, parse_time, select_water, surface_drains,
)
from scripts.phase2_grid import CRS, NODATA
from scripts.phase2_v02_grid import (
    CELL, INVENTORY, PATCH, ROOT, required_windows, reviewed_observations, stack_grid,
)
from scripts.profile_neural_models import FEATURES, PRIORS
from scripts.terrain import (
    accumulate, height_above_drainage, route_d8, slope_degrees, topographic_position,
    wetness_index,
)

OUTPUT = ROOT / "runs/phase2/v0.2"
VERSION = "phase2-stack-v0.2.0"
CUTOFF = "2021-12-31"
HALO = 500  # 15 km routing and distance domain around the stack
SLOPE_FLOOR = 0.001
FLOW_BANDS = ("twi", "log_flow", "hand")
VECTOR_MARGIN_M = 6000


class Domain:
    def __init__(self, grid):
        self.grid = grid
        self.shape = (grid.height + 2 * HALO, grid.width + 2 * HALO)
        self.transform = from_origin(
            grid.west - HALO * CELL, grid.north + HALO * CELL, CELL, CELL
        )

    def crop(self, array):
        return array[HALO:HALO + self.grid.height, HALO:HALO + self.grid.width]

    def burn(self, geometries, all_touched=False):
        if not geometries:
            return np.zeros(self.shape, dtype=bool)
        return rasterize(
            [(geometry, 1) for geometry in geometries], out_shape=self.shape,
            transform=self.transform, dtype="uint8", all_touched=all_touched,
        ).astype(bool)


def distance_to(mask):
    if not mask.any():
        return np.full(mask.shape, np.inf)
    return distance_transform_edt(~mask) * CELL


def block_mean(array, shape, minimum=1):
    """Average 3x3 blocks of 10 m values, ignoring NaN."""
    height, width = shape
    blocks = array.reshape(height, 3, width, 3).transpose(0, 2, 1, 3).reshape(height, width, 9)
    finite = np.isfinite(blocks)
    count = finite.sum(axis=-1)
    total = np.where(finite, blocks, 0).sum(axis=-1)
    return np.where(count >= minimum, total / np.maximum(count, 1), np.nan)


def load_elevation(domain, dem_paths):
    sources = [rasterio.open(path) for path in dem_paths]
    try:
        mosaic, source_transform = merge(sources, nodata=np.nan, dtype="float32")
        source_crs = sources[0].crs
    finally:
        for source in sources:
            source.close()
    elevation = np.full(domain.shape, np.nan, dtype="float32")
    reproject(
        mosaic[0], elevation, src_transform=source_transform, src_crs=source_crs,
        src_nodata=np.nan, dst_transform=domain.transform, dst_crs=CRS,
        dst_nodata=np.nan, resampling=Resampling.bilinear,
    )
    if not np.isfinite(elevation).all():
        raise RuntimeError("The two GLO-30 tiles do not cover the routing domain")
    return elevation.astype("float64")


def spectral_composite(cache, grid):
    """Per-pixel clear median at 10 m, processed one band and one row block at a time."""
    scenes = json.loads((cache / "s2_scenes.json").read_text(encoding="utf-8"))
    shape10 = (grid.height * 3, grid.width * 3)
    clear = np.zeros((len(scenes), *shape10), dtype=bool)
    used = []
    bands = ("green", "red", "nir", "swir16")
    for index, item in enumerate(scenes):
        date = item["properties"]["datetime"][:10]
        if date > CUTOFF:
            raise RuntimeError(f"{item['id']} was observed after the predictor cutoff")
        path = cache / "s2" / f"{item['id']}.npz"
        with np.load(path) as data:
            mask = np.isin(data["scl"], CLEAR_SCL)
            for band in bands:
                mask &= data[band] > 0
        clear[index] = mask
        used.append({
            "id": item["id"], "date": date,
            "processing_baseline": item["properties"]["s2:processing_baseline"],
            "dn_offset_removed_at_fetch": item["properties"]["dn_offset_removed_at_fetch"],
            "matched_pinned_acquisition": item["matched_pinned_id"],
            "clear_fraction_on_stack": round(float(mask.mean()), 4),
            "cached_clip_sha256": sha256(path),
        })
    count = clear.sum(axis=0)
    composite = {}
    for band in bands:
        stack = np.empty((len(scenes), *shape10), dtype="uint16")
        for index, item in enumerate(scenes):
            with np.load(cache / "s2" / f"{item['id']}.npz") as data:
                stack[index] = data[band]
        median = np.full(shape10, np.nan, dtype="float32")
        for start in range(0, shape10[0], 128):
            rows = slice(start, start + 128)
            enough = count[rows] >= MIN_CLEAR
            # Any baseline >= 04.00 offset was removed at fetch; only the scale applies.
            values = np.where(clear[:, rows], stack[:, rows] * np.float32(1e-4), np.nan)
            median[rows][enough] = np.nanmedian(values[:, enough], axis=0)
        composite[band] = block_mean(median, grid.shape, MIN_VALID_SUBPIXELS)
    clear_count = np.floor(block_mean(count.astype("float64"), grid.shape))
    return composite, clear_count.astype("float32"), used


def normalized_difference(a, b):
    total = a + b
    return np.where(total > 0, (a - b) / np.where(total > 0, total, 1), np.nan)


def short_path(path):
    buffer = ctypes.create_unicode_buffer(1024)
    if not ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, 1024):
        raise OSError(f"No short Windows path for {path}")
    return buffer.value


def grass_accumulation(domain, elevation):
    root = os.environ.get("QGIS_ROOT") or next(
        iter(sorted(glob.glob(r"C:\Program Files\QGIS 3.44*"), reverse=True)), None
    )
    if not root:
        raise RuntimeError("Set QGIS_ROOT to a QGIS installation that includes GRASS")
    launcher = next(Path(root, "bin").glob("grass8*.bat"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        dem, result = Path(directory, "dem.tif"), Path(directory, "accumulation.tif")
        with rasterio.open(dem, "w", driver="GTiff", height=domain.shape[0],
                           width=domain.shape[1], count=1, dtype="float64", crs=CRS,
                           transform=domain.transform) as target:
            target.write(elevation, 1)
        short = short_path(directory)
        completed = subprocess.run(
            [short_path(launcher), "--tmp-project", CRS, "--exec", "python",
             short_path(ROOT / "scripts/grass_watershed.py"),
             f"{short}\\dem.tif", f"{short}\\accumulation.tif"],
            env={**os.environ, "HOME": short}, capture_output=True, text=True, timeout=900,
        )
        if completed.returncode or not result.exists():
            raise RuntimeError(f"GRASS routing failed:\n{completed.stderr[-2000:]}")
        version = next((line for line in completed.stdout.splitlines()
                        if line.startswith("GRASS")), "GRASS")
        with rasterio.open(result) as source:
            # Negative values mark cells that receive flow from outside the region.
            counts = np.abs(source.read(1))
    return counts, version


def fraction(hits, total):
    count = int(total.sum())
    return None if count == 0 else float((hits & total).sum() / count)


def area_slices(grid, bounds):
    west, south, east, north = bounds
    clip = lambda value, limit: int(min(max(value, 0), limit))
    return (
        slice(clip((grid.north - north) // CELL, grid.height),
              clip((grid.north - south) // CELL, grid.height)),
        slice(clip((west - grid.west) // CELL, grid.width),
              clip((east - grid.west) // CELL, grid.width)),
    )


def large_patches(mask, minimum):
    labels, _ = label(mask, structure=np.ones((3, 3)))
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    return sizes[labels] >= minimum


def water_gates(criteria, areas_of_interest, candidates, references):
    rules = criteria["water_distance_gates"]
    results, passed = {}, True
    for area, window in areas_of_interest.items():
        results[area] = {}
        for reference_name, reference in references.items():
            cells = large_patches(reference, rules["reference_patch_minimum_cells"])[window]
            entry = {"reference_cells": int(cells.sum())}
            for candidate, distance in candidates.items():
                entry[f"recall_{candidate}"] = fraction(
                    distance[window] <= rules["match_distance_m"], cells
                )
            required = rules[f"{reference_name}_water_recall_min"]
            recall = entry["recall_selected"]
            entry.update(required=required, passed=recall is not None and recall >= required)
            passed &= entry["passed"]
            results[area][reference_name] = entry
    return passed, results


def water_support_diagnostic(areas_of_interest, water, signal):
    """Added after the first v0.2 results and not a gate: how much mapped water is seen."""
    near = binary_dilation(signal, structure=np.ones((3, 3)))
    results = {}
    for area, window in areas_of_interest.items():
        results[area] = {
            "mapped_water_cells": int(water[window].sum()),
            "share_with_water_or_wetland_signal_within_one_cell": fraction(near[window],
                                                                           water[window])}
    labels, count = label(water, structure=np.ones((3, 3)))
    sizes = np.bincount(labels.ravel(), minlength=count + 1)[1:]
    hits = np.bincount(labels.ravel(), weights=near.ravel(), minlength=count + 1)[1:]
    weak = hits / sizes < 0.1
    results["stack_patches"] = {"total": count, "under_10_percent_supported": int(weak.sum()),
                                "cells_in_those_patches": int(sizes[weak].sum())}
    return results


def flow_gates(criteria, areas_of_interest, water, drains, counts, grass_counts):
    rules = criteria["flow_gates"]
    reach, agree = rules["match_distance_m"], rules["grass_agreement_distance_m"]
    cell_area = CELL * CELL
    channels = counts * cell_area >= rules["channel_area_m2"]
    grass_channels = grass_counts * cell_area >= rules["channel_area_m2"]
    major = counts * cell_area >= rules["major_channel_area_m2"]
    to_channel, to_grass = distance_to(channels), distance_to(grass_channels)
    to_reference = distance_to(drains | water)
    results, passed = {}, True
    for area, window in areas_of_interest.items():
        def crop(array):
            return array[window]

        land = ~crop(water)
        recall = fraction(crop(to_channel) <= reach, crop(drains) & land)
        chance = fraction(crop(to_channel) <= reach, land)
        grass_recall = fraction(crop(to_grass) <= reach, crop(drains) & land)
        values = {
            "mapped_drain_recall": (recall, rules["mapped_drain_recall_min"]),
            "recall_over_chance": (
                None if not chance or recall is None else recall / chance,
                rules["recall_over_chance_min"]),
            "major_channel_precision": (
                fraction(crop(to_reference) <= reach, crop(major) & land),
                rules["major_channel_precision_min"]),
            "d8_channels_near_grass": (
                fraction(crop(to_grass) <= agree, crop(channels)), rules["grass_agreement_min"]),
            "grass_channels_near_d8": (
                fraction(crop(to_channel) <= agree, crop(grass_channels)),
                rules["grass_agreement_min"]),
        }
        entry = {
            name: {"value": value, "required": required,
                   "passed": value is not None and value >= required}
            for name, (value, required) in values.items()
        }
        passed &= all(item["passed"] for item in entry.values())
        results[area] = {
            "gates": entry,
            "context": {
                "mapped_drain_land_cells": int((crop(drains) & land).sum()),
                "land_fraction_near_d8_channel": chance,
                "mapped_drain_recall_using_grass_channels": grass_recall,
                "d8_channel_cells_inside_mapped_water": int((crop(channels) & ~land).sum()),
            },
        }
    return passed, results, grass_channels


def write_cog(path, grid, arrays, dtype, descriptions, band_tags=None, tags=None, nodata=None):
    profile = {"driver": "GTiff", "width": grid.width, "height": grid.height,
               "count": len(arrays), "dtype": dtype, "crs": CRS,
               "transform": from_origin(grid.west, grid.north, CELL, CELL)}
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


def write_geojson(path, features):
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}) + "\n",
                    encoding="utf-8")


def vector_features(grid, water, drains):
    """Longitude/latitude copies of the dated reference vectors near the stack."""
    back = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
    west, south, east, north = grid.bounds
    margin = VECTOR_MARGIN_M

    def near(points):
        return not (points[:, 0].max() < west - margin or points[:, 0].min() > east + margin
                    or points[:, 1].max() < south - margin or points[:, 1].min() > north + margin)

    def lonlat(points):
        return np.column_stack(back.transform(points[:, 0], points[:, 1])).round(8).tolist()

    def properties(item):
        tags = item["tags"]
        return {"osm_type": item["osm_type"], "osm_id": item["osm_id"],
                "version": item["version"], "last_edit": item["timestamp"],
                "name": tags.get("name:en") or tags.get("name"),
                "water": tags.get("water"), "waterway": tags.get("waterway"),
                "tunnel": tags.get("tunnel")}

    water_features = [
        {"type": "Feature", "properties": properties(area),
         "geometry": {"type": "MultiPolygon", "coordinates": [
             [lonlat(ring) for ring in rings] for rings in area["polygons"]]}}
        for area in water if any(near(rings[0]) for rings in area["polygons"])
    ]
    drain_features = [
        {"type": "Feature", "properties": properties(line),
         "geometry": {"type": "LineString", "coordinates": lonlat(line["points"])}}
        for line in drains if near(line["points"])
    ]
    return water_features, drain_features


def window_coverage(grid, stack, names, valid, water, observation):
    cells, owners = required_windows(grid, observation)
    x, y = observation["xy"]
    row, column = int((grid.north - y) // CELL), int((x - grid.west) // CELL)
    inside_cells = [(r, c) for r, c in cells if 0 <= r < grid.height and 0 <= c < grid.width]
    windows = []
    for window, owned in sorted(owners.items()):
        rows = slice(max(window.row, 0), min(window.row + PATCH, grid.height))
        columns = slice(max(window.column, 0), min(window.column + PATCH, grid.width))
        present = valid[rows, columns]
        core_rows = slice(window.row + window.halo, window.row + window.halo + window.core)
        core_columns = slice(window.column + window.halo, window.column + window.halo + window.core)
        full = present.size == PATCH * PATCH
        windows.append({
            "stack_row": window.row, "stack_column": window.column, "size": PATCH,
            "bounds_epsg32643": [int(v) for v in window.bounds(grid)],
            "uncertainty_cells_owned": len(owned),
            "input_cells": PATCH * PATCH, "input_cells_inside_stack": int(present.size),
            "input_cells_valid": int(present.sum()),
            "core_cells_valid": int(valid[core_rows, core_columns].sum()),
            "core_cells": window.core ** 2,
            "nodata_by_band": {
                name: int((stack[i, rows, columns] == NODATA).sum())
                for i, name in enumerate(names)
                if (stack[i, rows, columns] == NODATA).any()
            },
            "mapped_water_cells": int(water[rows, columns].sum()),
            "full_footprint_inside_stack": full,
            "fully_valid": full and bool(present.all()),
        })
    point_inside = 0 <= row < grid.height and 0 <= column < grid.width
    return {
        "evidence_id": observation["evidence_id"], "site_id": observation["site_id"],
        "positional_uncertainty_m": observation["positional_uncertainty_m"],
        "point_row": row, "point_column": column,
        "point_valid": point_inside and bool(valid[row, column]),
        "uncertainty_cells": len(cells),
        "uncertainty_cells_valid": int(sum(valid[r, c] for r, c in inside_cells)),
        "windows": windows,
    }


def coverage_markdown(report):
    lines = [
        "# v0.2 coverage of reviewed sites", "",
        f"Stack `{report['stack_version']}`, bands: {', '.join(report['feature_names'])}.",
        "Windows are the 64-cell owning windows of every cell touched by each point's "
        "uncertainty circle. Valid means every retained predictor is present. It does not "
        "mean that a band is accurate there.", "",
        "| Evidence ID | Point row, col | Uncertainty cells valid | Window origin row, col "
        "| Inside stack | Valid input cells | Valid core cells |",
        "| --- | --- | ---: | --- | ---: | ---: | ---: |",
    ]
    for item in report["reviewed_observations"]:
        for window in item["windows"]:
            lines.append(
                f"| {item['evidence_id']} | {item['point_row']}, {item['point_column']} "
                f"| {item['uncertainty_cells_valid']}/{item['uncertainty_cells']} "
                f"| {window['stack_row']}, {window['stack_column']} "
                f"| {window['input_cells_inside_stack']}/{window['input_cells']} "
                f"| {window['input_cells_valid']}/{window['input_cells']} "
                f"| {window['core_cells_valid']}/{window['core_cells']} |"
            )
    summary = report["summary"]
    lines += ["", f"Sites with every required window inside the stack: "
              f"{summary['sites_with_full_footprints']}/{summary['reviewed_sites']}. "
              f"Sites with every required window fully valid: "
              f"{summary['sites_fully_valid']}/{summary['reviewed_sites']}. "
              f"Distinct required windows: {summary['distinct_required_windows']}."]
    return "\n".join(lines) + "\n"


def main():
    criteria = json.loads(CRITERIA.read_text(encoding="utf-8"))
    inventory_hash = sha256(INVENTORY)
    grid = stack_grid()
    domain = Domain(grid)
    cache = CACHE / "v02" / f"grid_{grid.west}_{grid.north}_{grid.width}x{grid.height}"
    dem_n13_name = next(name for name in DOWNLOADS if name.startswith("glo30_n13"))
    inputs = {
        "glo30_n12_e077": DEM_N12,
        "glo30_n13_e077": CACHE / dem_n13_name,
        "osm_snapshot": CACHE / "v02/osm" / Path(criteria["osm_snapshot"]["url"]).name,
        "worldcover_2021_clip": cache / "worldcover_2021_10m.npy",
        "s2_scene_list": cache / "s2_scenes.json",
        "jrc_occurrence_comparison_only": CACHE / next(
            name for name in DOWNLOADS if name.startswith("gsw")),
    }
    print(f"grid {grid.width} x {grid.height}; routing domain {domain.shape}", flush=True)

    # Terrain and both routings
    elevation = load_elevation(domain, [inputs["glo30_n12_e077"], inputs["glo30_n13_e077"]])
    slope = slope_degrees(elevation, CELL)
    receivers, order = route_d8(elevation)
    counts, truncated = accumulate(receivers, order, domain.shape)
    channels = counts * CELL * CELL >= CHANNEL_AREA_M2
    values = {
        "elevation": domain.crop(elevation), "slope": domain.crop(slope),
        "tpi_90m": domain.crop(topographic_position(elevation, CELL, 90)),
        "tpi_300m": domain.crop(topographic_position(elevation, CELL, 300)),
    }
    flow = {
        "twi": domain.crop(wetness_index(counts, slope, CELL, SLOPE_FLOOR)),
        "log_flow": domain.crop(np.log1p(counts)),
        "hand": domain.crop(height_above_drainage(elevation, receivers, order, channels)),
    }
    print("routing with GRASS", flush=True)
    grass_counts, grass_version = grass_accumulation(domain, elevation)

    # Optical and land cover
    print("Sentinel-2 composite", flush=True)
    composite, clear_count, scenes = spectral_composite(cache, grid)
    values["ndvi"] = normalized_difference(composite["nir"], composite["red"])
    values["ndbi"] = normalized_difference(composite["swir16"], composite["nir"])
    values["mndwi"] = normalized_difference(composite["green"], composite["swir16"])
    landcover = np.load(inputs["worldcover_2021_clip"])
    values["built_up"] = block_mean(
        np.where(landcover == 0, np.nan, (landcover == 50).astype("float64")),
        grid.shape, MIN_VALID_SUBPIXELS)

    # Dated water geometry
    print("reading the dated OSM snapshot", flush=True)
    cutoff = parse_time(criteria["osm_snapshot"]["latest_allowed_timestamp"])
    osm = extract(inputs["osm_snapshot"],
                  grid.lonlat_bounds(HALO * CELL), cutoff)
    rules = criteria["water_selection"]
    water_areas = select_water(osm["areas"], rules, rules["minimum_area_m2"])
    small_areas = select_water(osm["areas"], rules, rules["sensitivity_minimum_area_m2"])
    water = domain.burn([area_geometry(a) for a in water_areas])
    drain_lines = surface_drains([
        line for line in osm["lines"]
        if line["tags"]["waterway"] in criteria["drain_reference"]["waterway_values"]])
    drains = domain.burn(
        [{"type": "LineString", "coordinates": line["points"].tolist()} for line in drain_lines],
        all_touched=True)
    to_water = distance_to(water)
    values["water_distance"] = domain.crop(to_water)
    if values["water_distance"].max() >= HALO * CELL:
        raise RuntimeError("A water distance exceeds the search margin")

    occurrence = np.full(domain.shape, 255, dtype="uint8")
    with rasterio.open(inputs["jrc_occurrence_comparison_only"]) as source:
        reproject(rasterio.band(source, 1), occurrence, dst_transform=domain.transform,
                  dst_crs=CRS, dst_nodata=255, resampling=Resampling.nearest)

    # Gates
    bellandur = area_slices(grid, criteria["bellandur_area_bounds"])
    areas_of_interest = {"stack": (slice(None), slice(None)), "bellandur": bellandur}
    worldcover_water = np.nan_to_num(block_mean(
        np.where(landcover == 0, np.nan, (landcover == 80).astype("float64")),
        grid.shape, MIN_VALID_SUBPIXELS)) >= 0.5
    water_passed, water_results = water_gates(
        criteria, areas_of_interest,
        {"selected": values["water_distance"],
         "sensitivity_smaller_areas": domain.crop(
             distance_to(domain.burn([area_geometry(a) for a in small_areas]))),
         "rejected_v01_jrc50": domain.crop(
             distance_to((occurrence >= 50) & (occurrence <= 100)))},
        {"worldcover_2021": worldcover_water,
         "sentinel2_mndwi": np.nan_to_num(values["mndwi"], nan=-1) > 0})
    flow_passed, flow_results, grass_channels = flow_gates(
        criteria, areas_of_interest, domain.crop(water), domain.crop(drains),
        domain.crop(counts), domain.crop(grass_counts))

    mndwi_water = np.nan_to_num(values["mndwi"], nan=-1) > 0
    water_or_wetland = np.nan_to_num(block_mean(
        np.where(landcover == 0, np.nan, np.isin(landcover, (80, 90)).astype("float64")),
        grid.shape, MIN_VALID_SUBPIXELS)) >= 0.5
    water_support = water_support_diagnostic(
        areas_of_interest, domain.crop(water), mndwi_water | water_or_wetland)

    omitted = {}
    if not flow_passed:
        failed = sorted({
            f"{area}:{name}" for area, result in flow_results.items()
            for name, gate in result["gates"].items() if not gate["passed"]})
        for name in FLOW_BANDS:
            omitted[name] = f"Shared D8 routing failed these gates: {', '.join(failed)}"
    if not water_passed:
        omitted["water_distance"] = (
            "OSM water failed the completeness gates; see validation_report.json")
    names = [name for name in FEATURES if name not in omitted]
    values.update({name: flow[name] for name in FLOW_BANDS if name not in omitted})

    specs = feature_specs(sorted(scene["date"] for scene in scenes))
    for name in ("ndvi", "ndbi", "mndwi"):
        specs[name]["source_id"] = "s2_l2a_planetary_computer"
    earliest_edit = min(area["timestamp"] for area in water_areas)[:10]
    specs["water_distance"] = {
        "source_id": "osm_geofabrik_india_210101", "unit": "m",
        "native_resolution_m": "vector", "valid_range": [0, HALO * CELL],
        "resampling": "water areas burned at cell centres on the 30 m lattice, then Euclidean "
                      "distance between cell centres",
        "definition": f"Distance to OSM natural=water or landuse=reservoir areas of at least "
                      f"{rules['minimum_area_m2']} m2 (0 inside). Areas tagged as wastewater, "
                      "flowing water, intermittent or seasonal are excluded; no drain lines",
        "limitations": "A mapped lake footprint, not verified permanent water. It includes "
                       "vegetated or dry lake beds, and some channel-shaped areas that carry no "
                       "water-type tag",
        "observation_start": earliest_edit,
        "observation_end": osm["header_timestamp"][:10],
        "date_basis": "OpenStreetMap database state at the snapshot timestamp. Start is the "
                      "oldest last-edit date among selected areas. Edit dates are not survey dates",
        "snapshot_timestamp": osm["header_timestamp"],
    }

    stack = np.stack([values[name] for name in names]).astype("float32")
    finite = np.isfinite(stack)
    for index, name in enumerate(names):
        low, high = specs[name]["valid_range"]
        band = stack[index][finite[index]]
        if specs[name]["observation_end"] > CUTOFF:
            raise RuntimeError(f"{name} extends past the predictor cutoff")
        if band.size == 0 or band.min() < low - 1e-6 or band.max() > high + 1e-6:
            raise RuntimeError(f"{name} is empty or outside its declared valid range")
    valid = finite.all(axis=0)
    stored = np.where(finite, stack, NODATA).astype("float32")

    OUTPUT.mkdir(parents=True, exist_ok=True)
    tags = {"data_status": "real", "release_status": "provisional",
            "predictor_cutoff": CUTOFF, "stack_version": VERSION}
    paths = {name: OUTPUT / name for name in
             ("predictors_30m.tif", "valid_mask_30m.tif", "qa_30m.tif",
              "water_osm_snapshot.geojson", "drains_osm_snapshot.geojson",
              "reviewed_points.geojson", "required_windows.geojson")}
    write_cog(paths["predictors_30m.tif"], grid, stored, "float32", names,
              [{key: specs[n][key] for key in
                ("unit", "observation_start", "observation_end", "source_id")} for n in names],
              tags, NODATA)
    write_cog(paths["valid_mask_30m.tif"], grid, [valid], "uint8",
              ["valid_pixel (1 = all retained predictors present)"], tags=tags)
    write_cog(paths["qa_30m.tif"], grid,
              [clear_count, domain.crop(water), domain.crop(drains)], "float32",
              ["s2_mean_clear_observations", "selected_osm_water", "mapped_osm_drain"],
              tags=tags)
    # Kept for review of the gate decision. Not part of the candidate stack.
    diagnostics = OUTPUT / "diagnostics"
    diagnostics.mkdir(exist_ok=True)
    write_cog(
        diagnostics / "flow_routing_not_predictors.tif", grid,
        [*(np.where(np.isfinite(flow[n]), flow[n], NODATA) for n in FLOW_BANDS),
         domain.crop(channels), grass_channels, domain.crop(truncated)],
        "float32",
        [*FLOW_BANDS, "d8_channel", "grass_channel", "catchment_reaches_domain_edge"],
        tags={**tags, "warning": "diagnostic only"}, nodata=NODATA)
    np.save(diagnostics / "false_colour_swir_nir_red.npy",
            np.stack([composite[b] for b in ("swir16", "nir", "red")]).astype("float32"))

    water_vectors, drain_vectors = vector_features(grid, water_areas, drain_lines)
    write_geojson(paths["water_osm_snapshot.geojson"], water_vectors)
    write_geojson(paths["drains_osm_snapshot.geojson"], drain_vectors)
    observations = reviewed_observations()
    water_crop = domain.crop(water)
    coverage = [window_coverage(grid, stored, names, valid, water_crop, o) for o in observations]
    write_geojson(paths["reviewed_points.geojson"], [
        {"type": "Feature",
         "geometry": {"type": "Point", "coordinates": [o["longitude"], o["latitude"]]},
         "properties": {"evidence_id": o["evidence_id"], "site_id": o["site_id"],
                        "row": c["point_row"], "column": c["point_column"]}}
        for o, c in zip(observations, coverage)])
    back = Transformer.from_crs(CRS, "EPSG:4326", always_xy=True)
    footprints = []
    for item in coverage:
        for window in item["windows"]:
            west, south, east, north = window["bounds_epsg32643"]
            ring = [(west, south), (east, south), (east, north), (west, north), (west, south)]
            footprints.append({
                "type": "Feature",
                "geometry": {"type": "Polygon",
                             "coordinates": [[list(back.transform(*p)) for p in ring]]},
                "properties": {"evidence_id": item["evidence_id"], "site_id": item["site_id"],
                               "stack_row": window["stack_row"],
                               "stack_column": window["stack_column"]}})
    write_geojson(paths["required_windows.geojson"], footprints)

    sites = sorted({item["site_id"] for item in coverage})

    def site_all(site, key):
        return all(w[key] for item in coverage if item["site_id"] == site for w in item["windows"])

    coverage_report = {
        "stack_version": VERSION, "feature_names": names,
        "inventory_sha256": inventory_hash,
        "window_lattice_sha256": sha256(ROOT / "scripts/window_lattice.py"),
        "selection": "benchmark_status == pending_benchmark_freeze",
        "valid_means": "Every retained predictor is present; not an accuracy statement",
        "summary": {
            "reviewed_observations": len(coverage), "reviewed_sites": len(sites),
            "distinct_required_windows": len({
                (w["stack_row"], w["stack_column"]) for item in coverage for w in item["windows"]}),
            "sites_with_full_footprints": sum(
                site_all(s, "full_footprint_inside_stack") for s in sites),
            "sites_fully_valid": sum(site_all(s, "fully_valid") for s in sites),
        },
        "reviewed_observations": coverage,
    }
    (OUTPUT / "coverage_report.json").write_text(
        json.dumps(coverage_report, indent=2) + "\n", encoding="utf-8")
    (OUTPUT / "coverage_report.md").write_text(
        coverage_markdown(coverage_report), encoding="utf-8")

    selected_ids = {(a["osm_type"], a["osm_id"]) for a in water_areas}
    names_on_stack = sorted({
        f["properties"]["name"] for f in water_vectors if f["properties"]["name"]})
    validation = {
        "stack_version": VERSION, "criteria_file": CRITERIA.name,
        "criteria_sha256": sha256(CRITERIA), "criteria": criteria,
        "water_distance": {
            "passed": water_passed, "results": water_results,
            "gates_test": "Completeness only. They do not limit mapped water that is dry, "
                          "vegetated or mistagged",
            "post_hoc_support_diagnostic_not_a_gate": water_support,
            "snapshot_timestamp": osm["header_timestamp"],
            "latest_element_edit": osm["latest_element_timestamp"],
            "selected_areas_in_domain": len(selected_ids),
            "named_selected_areas_near_stack": names_on_stack,
        },
        "flow": {"passed": flow_passed, "bands": list(FLOW_BANDS), "results": flow_results,
                 "mapped_drain_ways_in_domain": len(drain_lines),
                 "grass_version": grass_version,
                 "tile_cells_with_edge_truncated_catchment": int(domain.crop(truncated).sum())},
    }
    (OUTPUT / "validation_report.json").write_text(
        json.dumps(validation, indent=2) + "\n", encoding="utf-8")

    features = []
    for index, name in enumerate(names):
        band = stack[index][finite[index]]
        features.append({
            "band": index + 1, "name": name, **specs[name],
            "nodata_pixels": int((~finite[index]).sum()),
            "observed_min": float(band.min()), "observed_median": float(np.median(band)),
            "observed_max": float(band.max()),
        })
    grid_json = {
        "crs": CRS, "shape": list(grid.shape), "cell_size_m": CELL,
        "crs_transform": grid.transform, "bounds": grid.bounds, "lattice_origin_m": [0, 0],
        "pixel_convention": "area; zero-based row from north, column from west",
    }
    available_priors = [FEATURES[i] for i in PRIORS if FEATURES[i] in names]
    manifest = {
        "version": VERSION, **tags, "benchmark_status": "incomplete",
        "dtype": "float32", "nodata": NODATA, "grid": grid_json,
        "feature_names": names,
        "feature_order_sha256": hashlib.sha256("\n".join(names).encode()).hexdigest(),
        "features": features,
        "omitted_features": omitted,
        "former_water": {
            "included": False,
            "decision": "Omitted from this candidate stack",
            "reason": "No 1988-1992 water layer has been produced or quality checked, and the "
                      "source review found no independent reference for that epoch. Under "
                      "implementation.md section 4.2, RQ1 is then reported without a "
                      "former-water attribution; the RQ3 overlap analysis is unaffected.",
        },
        "other_omissions": {
            "drain_distance_or_density": "OSM drain completeness is unverified; used only as "
                                         "a routing reference",
            "rainfall_climatology": "Not built",
        },
        "model_contract_impact": {
            "profile_feature_count": len(FEATURES), "stack_feature_count": len(names),
            "hydro_unet_priors_available": available_priors,
        },
        "mask": {"file": "valid_mask_30m.tif", "dtype": "uint8", "valid": 1, "invalid": 0,
                 "valid_pixels": int(valid.sum()), "total_pixels": int(valid.size),
                 "meaning": "Predictor validity only. Not flood observation coverage, model "
                            "applicability or a study-area mask"},
        "files": {name: sha256(path) for name, path in paths.items()},
        "reports": {name: sha256(OUTPUT / name) for name in
                    ("validation_report.json", "coverage_report.json")},
        "inputs": {key: {"file": path.name, "sha256": sha256(path)}
                   for key, path in inputs.items()},
        "code": {name: sha256(ROOT / "scripts" / name) for name in (
            "build_stack_v02.py", "phase2_v02_grid.py", "fetch_phase2_v02.py", "fetch_s2_planetary.py",
            "osm_snapshot.py", "grass_watershed.py", "terrain.py",
            "build_predictor_tile.py", "window_lattice.py")},
        "sentinel2": {
            "collection": "planetary-computer sentinel-2-l2a", "clear_scl_classes": list(CLEAR_SCL),
            "minimum_clear_observations": MIN_CLEAR, "reducer": "per-pixel median at 10 m",
            "cloud_edge_dilation": "none", "scene_count": len(scenes), "scenes": scenes,
        },
        "software": {"numpy": np.__version__, "scipy": scipy.__version__,
                     "gdal": rasterio.__gdal_version__, "grass": grass_version},
        "attribution": "OpenStreetMap contributors (ODbL; the vector files and water_distance "
                       "derive from OSM). Copernicus DEM GLO-30. Modified Copernicus Sentinel "
                       "data 2019-2021. ESA WorldCover 2021 (CC BY 4.0).",
    }
    if sha256(INVENTORY) != inventory_hash:
        raise RuntimeError("The inventory changed during the build; rerun")
    (OUTPUT / "feature_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (OUTPUT / "grid.json").write_text(json.dumps(grid_json, indent=2) + "\n", encoding="utf-8")

    print("water gates passed:", water_passed, json.dumps(water_results, indent=1))
    print("flow gates passed:", flow_passed, json.dumps(flow_results, indent=1))
    print("retained:", names)
    print(f"valid {int(valid.sum())}/{valid.size}")
    print(json.dumps(coverage_report["summary"]))


if __name__ == "__main__":
    main()
