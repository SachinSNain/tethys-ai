"""Build estimated 2015–2021 rainfall and drainage inputs for a separate scenario."""

import csv
import json
import math
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import rasterize
from scipy.ndimage import convolve, distance_transform_edt, gaussian_filter
from shapely import make_valid, transform as transform_geometry
from shapely.geometry import LineString, shape

from scripts.protocol_v2 import PRIVATE, ROOT, sha256


START_YEAR = 2015
END_YEAR = 2021
SEED = 20261203
SOURCE = "https://imdpune.gov.in/cmpg/Product/homo.html"
# IMD South Peninsula actual annual and June–September rainfall (mm).
# The annual column is the published total. Seasonal totals sum the four published months.
REGIONAL_MM = {
    2015: (1116.2, 186.8 + 114.0 + 147.3 + 157.5),
    2016: (885.4, 198.3 + 191.2 + 110.0 + 161.8),
    2017: (1081.6, 170.8 + 140.1 + 208.7 + 197.1),
    2018: (1046.0, 182.5 + 200.2 + 221.2 + 96.9),
    2019: (1236.6, 112.2 + 192.8 + 293.9 + 239.3),
    2020: (1383.9, 171.9 + 251.3 + 256.2 + 259.4),
    2021: (1474.2, 166.4 + 275.5 + 168.4 + 195.1),
}
REGIONAL_NORMAL_MM = np.array([1127.2, 161.0 + 204.5 + 190.6 + 160.0])
ANNUAL_FEATURES = ("estimated_annual_rain_mm", "estimated_swm_rain_mm", "estimated_drain_distance_m")
FEATURES = tuple(f"mean_{name}" for name in ANNUAL_FEATURES)
NODATA = -9999.0
OUT = ROOT / "data/raw/scenario_2015_2021/v0.1"
GRID = ROOT / "runs/phase2/v0.3/grid.json"
WARDS = ROOT / "runs/ward_analysis/v0.3/ward_inputs.geojson"
RAIN_NORMAL = ROOT / "Rainfall/895d6f1b-d1d9-4c69-9c6e-d57de3062d32.csv"
DRAIN_MAP = ROOT / "StormWater_Drainage/e42be0cb-1bf4-4a7b-9c78-0c0dbdae3237.kml"


def local_normal():
    with RAIN_NORMAL.open(encoding="utf-8-sig", newline="") as handle:
        district = next(row for row in csv.DictReader(handle)
                        if row["District/Taluk/Hobli"].strip() == "BENGALURU URBAN")
    return np.array([float(district["Annual Normal (mm)"]), float(district["SWM Normal (mm)"])])


def drain_lines(project):
    root = ElementTree.parse(DRAIN_MAP).getroot()
    lines = []
    for element in root.findall(".//{http://www.opengis.net/kml/2.2}LineString"):
        coordinates = element.findtext("{http://www.opengis.net/kml/2.2}coordinates", "").split()
        pairs = [tuple(map(float, position.split(",")[:2])) for position in coordinates]
        if len(set(pairs)) >= 2:
            lines.append(project(LineString(pairs)))
    if not lines:
        raise ValueError("The drainage template contains no usable line geometry.")
    return lines


def write_geotiff(path, bands, names, profile, year=None):
    with rasterio.open(path, "w", count=len(names), **profile) as output:
        output.write(bands)
        output.descriptions = names
        output.update_tags(
            data_status="synthetic_scenario",
            source_years=str(year) if year else f"{START_YEAR}–{END_YEAR}",
            rainfall_source=SOURCE,
            drainage_source="2022 network template, assumed present in 2015–2021",
        )
    with rasterio.open(path) as stored:
        if (stored.descriptions != names or stored.shape != bands.shape[1:]
                or stored.transform != profile["transform"] or stored.crs != profile["crs"]
                or not np.array_equal(stored.read(), bands)):
            raise ValueError(f"Raster verification failed for {path.name}")


def sample_training_points(features, valid, affine, cell_size):
    points = PRIVATE / "points.csv"
    if not points.exists():
        return None

    extent = math.floor(100 / cell_size)
    y, x = np.ogrid[-extent:extent + 1, -extent:extent + 1]
    kernel = np.hypot(y, x) * cell_size <= 100
    count = convolve(valid.astype("float32"), kernel, mode="constant")
    means = [convolve(np.where(valid, feature, 0), kernel, mode="constant") / np.maximum(count, 1)
             for feature in features]
    samples = []
    with points.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["role"] != "development":
                continue
            col, index = (int(math.floor(k)) for k in (~affine * (float(row["x"]), float(row["y"]))))
            if 0 <= index < valid.shape[0] and 0 <= col < valid.shape[1] and valid[index, col]:
                samples.append([row["point_id"], row["place_id"], row["fold"],
                                *[round(float(values[index, col]), 5) for values in means]])
    path = OUT / "scenario_listed_point_features.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["point_id", "place_id", "fold", *FEATURES])
        writer.writerows(samples)
    return {"file": path.name, "rows": len(samples), "sha256": sha256(path), "source_sha256": sha256(points)}


def main():
    grid = json.loads(GRID.read_text(encoding="utf-8"))
    shape_hw = tuple(grid["shape"])
    affine = rasterio.Affine(*grid["crs_transform"])
    transformer = Transformer.from_crs("EPSG:4326", grid["crs"], always_xy=True)

    def project(geometry):
        return transform_geometry(geometry, transformer.transform, interleaved=False)

    wards = json.loads(WARDS.read_text(encoding="utf-8"))["features"]
    mask = rasterize([project(make_valid(shape(ward["geometry"]))) for ward in wards],
                     out_shape=shape_hw, transform=affine, dtype="uint8").astype(bool)
    lines = drain_lines(project)
    normal = local_normal()
    rng = np.random.default_rng(SEED)
    # Deliberately smooth, bounded spatial texture. No flood labels inform it.
    texture = gaussian_filter(rng.standard_normal(shape_hw, dtype="float32"), sigma=90)
    texture -= texture[mask].mean()
    texture *= 0.04 / np.max(np.abs(texture[mask]))
    profile = dict(driver="GTiff", height=shape_hw[0], width=shape_hw[1], crs=grid["crs"], transform=affine,
                   dtype="float32", nodata=NODATA, compress="deflate", predictor=3, tiled=True)
    OUT.mkdir(parents=True, exist_ok=True)
    aggregate = np.zeros((len(FEATURES), *shape_hw), dtype="float64")
    annual = {}
    for year in range(START_YEAR, END_YEAR + 1):
        regional = np.array(REGIONAL_MM[year])
        ratios = regional / REGIONAL_NORMAL_MM
        rain = normal * ratios * rng.uniform(0.985, 1.015)
        # Keep the same geometry each year and vary assumed service availability.
        unavailable_probability = np.clip(0.03 + 0.05 * (ratios[1] - 1), 0.02, 0.06)
        active = rng.random(len(lines)) >= unavailable_probability
        burned = rasterize([line for line, keep in zip(lines, active, strict=True) if keep],
                           out_shape=shape_hw, transform=affine, dtype="uint8", all_touched=True)
        if not burned.any():
            raise ValueError(f"No mapped drains on the grid for {year}.")
        distance = distance_transform_edt(burned == 0, sampling=grid["cell_size_m"])
        layers = np.stack((rain[0] * (1 + texture), rain[1] * (1 + texture), distance)).astype("float32")
        if (not np.isfinite(layers[:, mask]).all() or (layers[:, mask] < 0).any()
                or (layers[1, mask] > layers[0, mask]).any()):
            raise ValueError(f"Invalid annual values for {year}.")
        aggregate += layers
        layers[:, ~mask] = NODATA
        path = OUT / f"scenario_{year}.tif"
        write_geotiff(path, layers, ANNUAL_FEATURES, profile, year)
        annual[year] = dict(file=path.name, sha256=sha256(path), imd_rain_mm=regional.tolist(),
                            estimated_city_mean_mm=rain.tolist(), available_lines=int(active.sum()))

    aggregate = (aggregate / len(annual)).astype("float32")
    aggregate[:, ~mask] = NODATA
    predictor_path = OUT / "predictors_30m.tif"
    write_geotiff(predictor_path, aggregate, FEATURES, profile)
    mask_path = OUT / "valid_mask_30m.tif"
    with rasterio.open(mask_path, "w", **{**profile, "count": 1, "dtype": "uint8", "nodata": 0, "predictor": 1}) as dest:
        dest.write(mask.astype("uint8"), 1)
        dest.update_tags(data_status="synthetic_scenario", mask_basis="ward polygons")
    with rasterio.open(mask_path) as source:
        if not np.array_equal(source.read(1).astype(bool), mask):
            raise ValueError("The saved scenario mask differs from the ward mask.")
    point_table = sample_training_points(aggregate, mask, affine, grid["cell_size_m"])

    manifest = {
        "version": "scenario-2015-2021-v0.1", "data_status": "synthetic_scenario",
        "years": list(annual), "seed": SEED, "grid": grid, "nodata": NODATA,
        "feature_names": FEATURES, "units": ["mm/year", "mm/June–September", "m"],
        "assumptions": {
            "rainfall": "IMD annual and monsoon ratios scale the Bengaluru Urban long-term normal; local variation uses a bounded seeded smooth field.",
            "drainage": "The 2022 geometry is assumed present in each year. Seeded availability and regional monsoon variation are scenario assumptions.",
            "mask": "GBA ward boundary on the v0.3 grid. The baseline predictor quality mask is separate.",
        },
        "sources": {
            "imd": SOURCE, "local_normal_mm": normal.tolist(),
            "local_normal_file": RAIN_NORMAL.name, "local_normal_sha256": sha256(RAIN_NORMAL),
            "drain_file": DRAIN_MAP.name, "drain_sha256": sha256(DRAIN_MAP), "template_line_count": len(lines),
            "ward_sha256": sha256(WARDS), "grid_sha256": sha256(GRID),
        },
        "annual": annual, "valid_cells": int(mask.sum()), "listed_point_table": point_table,
        "output_sha256": {p.name: sha256(p) for p in (predictor_path, mask_path)},
    }
    (OUT / "feature_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"{len(annual)} years, {len(FEATURES)} model bands, {mask.sum():,} valid cells. {OUT.relative_to(ROOT)}")
    if point_table:
        print(f"{point_table['rows']} development point rows sampled with 100 m support.")


if __name__ == "__main__":
    main()
