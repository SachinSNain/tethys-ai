"""Merge Kabir’s in-window rainfall and drain scenario features without resampling the cohort."""

import csv
import json
from collections import Counter
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from rasterio.features import rasterize
from scipy.ndimage import convolve, distance_transform_edt
from shapely import make_valid, transform as project_geometry
from shapely.geometry import shape

from scripts.build_2015_2021_scenario import REGIONAL_MM, REGIONAL_NORMAL_MM, SEED, SOURCE
from scripts.prepare_2015_2021_benchmark import NODATA, OUT as BASE, output
from scripts.protocol_v2 import PRIVATE, ROOT, sha256


ARCHIVE = ROOT / "data-kabir" / "raw"
RAIN = ARCHIVE / "rainfall_archive" / "ksndmc_area_period_rainfall.csv"
TALUKS = ARCHIVE / "rainfall_archive" / "taluks.geojson"
DRAINS = ARCHIVE / "bbmp_drain_archive" / "drains.geojson"
DRAIN_AUDIT = DRAINS.with_name("audit.json")
OUT = BASE.with_name("v0.2")
YEARS = tuple(range(2015, 2022))
PERIODS = ("annual", "southwest_monsoon")
DISTRICT = "bengaluruurban"
AREA_CODES = {"2001": "bengaluru north", "2002": "bengaluru south", "2003": "anekal",
              "2004": "bengaluru east", "2005": "yelahanka"}
FEATURES = ("mean_taluk_annual_rain_mm", "mean_taluk_swm_rain_mm", "mean_estimated_major_drain_distance_m")
OLD_RAIN = ("mean_estimated_annual_rain_mm", "mean_estimated_swm_rain_mm")
ANNUAL_NAMES = ("taluk_annual_rain_mm", "taluk_swm_rain_mm", "estimated_major_drain_distance_m")


def area_key(name):
    value = name.strip().lower().replace("bangalore", "bengaluru").replace("-", " ")
    return DISTRICT if value == "bengaluru urban" else value


def read_rain():
    with RAIN.open(encoding="utf-8-sig", newline="") as handle:
        observed = {}
        for row in csv.DictReader(handle):
            year, period = int(row["year"]), row["period"]
            if year not in YEARS or period not in PERIODS or row["level"] not in ("District", "Taluk"):
                continue
            area = area_key(row["area"])
            if area not in (DISTRICT, *AREA_CODES.values()):
                raise ValueError(f"Unexpected rainfall area: {row['area']}")
            key = (area, year, period)
            if key in observed:
                raise ValueError(f"Duplicate rainfall key: {key}")
            if row["start_date"][:4] != str(year) or row["end_date"][:4] != str(year):
                raise ValueError(f"Inconsistent rainfall period: {key}")
            actual, normal = float(row["actual_mm"]), float(row["normal_mm"])
            if not (np.isfinite(actual) and np.isfinite(normal) and actual >= 0 and normal > 0):
                raise ValueError(f"Invalid rainfall totals: {key}")
            observed[key] = (actual, normal, row["source_member"], row["source_csv_row"])
    return observed


def complete_rain(observed):
    # A regional index drives missing years, adjusted by typical local vs regional departures.
    index = {(year, period): REGIONAL_MM[year][i] / REGIONAL_NORMAL_MM[i]
             for year in YEARS for i, period in enumerate(PERIODS)}
    complete = {}
    for area in (DISTRICT, *AREA_CODES.values()):
        for period in PERIODS:
            anchors = {year: observed[area, year, period] for year in YEARS if (area, year, period) in observed}
            if len(anchors) < 2:
                raise ValueError(f"Insufficient local rainfall anchors for {area}, {period}")
            normal = float(np.median([value[1] for value in anchors.values()]))
            correction = float(np.median([value[0] / value[1] / index[year, period] for year, value in anchors.items()]))
            for year in YEARS:
                if year in anchors:
                    actual, source_normal, member, source_row = anchors[year]
                    record = (actual, source_normal, "observed_aggregate", member, source_row)
                else:
                    record = (normal * index[year, period] * correction, normal, "estimated_regional_index", "", "")
                complete[area, year, period] = record
    for area in (DISTRICT, *AREA_CODES.values()):
        for year in YEARS:
            if complete[area, year, PERIODS[1]][0] > complete[area, year, PERIODS[0]][0]:
                raise ValueError(f"Monsoon total exceeds annual rainfall for {area}, {year}.")
    return complete


def read_geometries(profile):
    to_utm = Transformer.from_crs("EPSG:4326", profile["crs"], always_xy=True)

    def project(feature):
        return project_geometry(make_valid(shape(feature["geometry"])), to_utm.transform, interleaved=False)

    taluks = json.loads(TALUKS.read_text(encoding="utf-8"))["features"]
    geometries = [(project(feature), feature["properties"]["KGISTalukCode"])
                  for feature in taluks if feature["properties"]["KGISTalukCode"] in AREA_CODES]
    if {code for _, code in geometries} != set(AREA_CODES):
        raise ValueError("Rainfall polygons do not cover all expected taluk codes.")
    amap = rasterize([(geometry, int(code)) for geometry, code in geometries],
                     out_shape=(profile["height"], profile["width"]), transform=profile["transform"], dtype="uint16")

    drain_audit = json.loads(DRAIN_AUDIT.read_text(encoding="utf-8"))
    drain_features = json.loads(DRAINS.read_text(encoding="utf-8"))["features"]
    counts = Counter(feature["properties"]["drain_class"] for feature in drain_features)
    if dict(counts) != drain_audit["usable_features"]:
        raise ValueError("Drain layer counts differ from Kabir's source audit.")
    # Classify the additional major-drain feature from the original archive only once per placemark.
    keys, major = set(), []
    for feature in drain_features:
        prop = feature["properties"]
        key = (prop["drain_class"], prop["archive_placemark"])
        if key in keys:
            raise ValueError(f"Duplicate drain placemark within a class: {key}")
        keys.add(key)
        if prop["drain_class"] in ("primary", "secondary"):
            major.append(project(feature))
    return amap, major, dict(counts)


def annual_layers(year, complete, area_map, major, profile):
    lookup = np.zeros((2, 2006), dtype="float32")
    for i, period in enumerate(PERIODS):
        lookup[i, 0] = complete[DISTRICT, year, period][0]
        for code, area in AREA_CODES.items():
            lookup[i, int(code)] = complete[area, year, period][0]
    rng = np.random.default_rng([SEED, year])
    monsoon_ratio = REGIONAL_MM[year][1] / REGIONAL_NORMAL_MM[1]
    unavailable = float(np.clip(0.03 + 0.05 * (monsoon_ratio - 1), 0.02, 0.06))
    active = rng.random(len(major)) >= unavailable
    burned = rasterize([line for line, keep in zip(major, active, strict=True) if keep],
                       out_shape=area_map.shape, transform=profile["transform"], all_touched=True, dtype="uint8")
    if not burned.any():
        raise ValueError(f"No available major drains on the scenario grid for {year}.")
    distance = distance_transform_edt(burned == 0, sampling=30)
    return np.concatenate([lookup[:, area_map], distance[None]]).astype("float32"), int(active.sum()), unavailable


def sample_fixed_rows(table, array, valid, affine):
    points = pd.read_csv(PRIVATE / "points.csv")
    grouped = points.loc[points.status.eq("used")].groupby("place_id")
    span = np.arange(-3, 4)
    kernel = np.hypot(span[:, None], span) * 30 <= 100
    count = convolve(valid.astype("float32"), kernel, mode="constant")
    means = np.stack([convolve(np.where(valid, band, 0), kernel, mode="constant") / np.maximum(count, 1)
                      for band in array])

    def cell(x, y):
        column, row = ~affine * (x, y)
        return int(np.floor(row)), int(np.floor(column))

    sampled = []
    for record in table.itertuples(index=False):
        if record.role == "listed":
            source = grouped.get_group(record.row_id)
            cells = [cell(x, y) for x, y in zip(source.x, source.y, strict=True)]
        elif record.role == "background":
            _, row, column = record.row_id.split("-")
            cells = [(int(row), int(column))]
            if cells[0] != cell(record.x, record.y_m):
                raise ValueError("A background ID does not match its original coordinates.")
        else:
            raise ValueError(f"Unexpected benchmark role: {record.role}")
        supported = [means[:, row, col] for row, col in cells
                     if 0 <= row < valid.shape[0] and 0 <= col < valid.shape[1] and valid[row, col]]
        if not supported:
            raise ValueError(f"No valid supports for {record.row_id}")
        sampled.append(np.mean(supported, axis=0))
    return np.stack(sampled)


def main():
    if OUT.exists():
        raise FileExistsError(f"{OUT} already exists. Preserve the existing release and build in a new version.")
    previous_path = BASE / "feature_manifest.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8"))
    if previous["period"] != ["2015-01-01", "2021-12-31"]:
        raise ValueError("Unexpected benchmark period.")
    for name, digest in previous["files"].items():
        if sha256(BASE / name) != digest:
            raise ValueError(f"Inconsistent base raster: {name}")

    base_table = pd.read_csv(BASE / "dataset.csv")
    base_report = ROOT / "runs/benchmark_2015_2021/v0.1/results.json"
    report = json.loads(base_report.read_text(encoding="utf-8"))
    if (len(base_table) != 700 or base_table.row_id.duplicated().any()
            or sha256(BASE / "dataset.csv") != report["reproduction"]["dataset_sha256"]
            or sha256(PRIVATE / "points.csv") != report["reproduction"]["private_point_sha256"]):
        raise ValueError("The original dataset or its point supports do not match the benchmark.")
    with rasterio.open(BASE / "predictors_30m.tif") as source:
        if list(source.descriptions) != previous["feature_names"]:
            raise ValueError("Unexpected input feature order.")
        old_cube = source.read()
        profile = dict(crs=source.crs, height=source.height, width=source.width, transform=source.transform)
    with rasterio.open(BASE / "valid_mask_30m.tif") as source:
        if source.transform != profile["transform"] or source.crs != profile["crs"]:
            raise ValueError("Original validity mask is not aligned.")
        valid = source.read(1) == 1
    area_map, majors, drain_counts = read_geometries(profile)
    rain = complete_rain(read_rain())
    baseline_column = "mean_estimated_drain_distance_m"
    baseline_band = old_cube[previous["feature_names"].index(baseline_column)]

    with TemporaryDirectory(prefix="merge_build_", dir=OUT.parent, ignore_cleanup_errors=True) as staging:
        target = Path(staging) / OUT.name
        target.mkdir()
        total = np.zeros((len(FEATURES), *valid.shape), dtype="float64")
        annual = {}
        for year in YEARS:
            array, active, unavailable = annual_layers(year, rain, area_map, majors, profile)
            if not np.isfinite(array[:, valid]).all() or (array[:, valid] < 0).any():
                raise ValueError(f"Nonfinite or negative feature values for {year}")
            total += array
            array[:, ~valid] = NODATA
            path = target / f"kabir_year_{year}.tif"
            output(path, array, profile, ANNUAL_NAMES, year=year, data_status="observed_and_estimated")
            annual[year] = {"file": path.name, "sha256": sha256(path), "active_major_drain_features": active,
                            "assumed_unavailability_probability": unavailable}
        new = (total / len(YEARS)).astype("float32")
        new[:, ~valid] = NODATA
        sites = sample_fixed_rows(base_table, np.concatenate([baseline_band[None], new]), valid, profile["transform"])
        np.testing.assert_allclose(sites[:, 0], base_table[baseline_column], atol=0.002, rtol=1e-6)
        kept = [name for name in previous["feature_names"] if name not in OLD_RAIN]
        names = kept + list(FEATURES)
        combined = np.concatenate([old_cube[[previous["feature_names"].index(name) for name in kept]], new])
        output(target / "predictors_30m.tif", combined, profile, names, data_status="observed_and_estimated")
        copyfile(BASE / "valid_mask_30m.tif", target / "valid_mask_30m.tif")
        table = base_table.drop(columns=list(OLD_RAIN)).assign(**dict(zip(FEATURES, sites[:, 1:].T, strict=True)))
        table.to_csv(target / "dataset.csv", index=False, lineterminator="\n")
        status_counts = Counter(record[2] for record in rain.values())
        with (target / "rainfall_area_year.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["area_key", "year", "period", "rainfall_mm", "normal_mm", "status", "source_member", "source_csv_row"])
            for (area, year, period), record in sorted(rain.items()):
                amount, normal, status, member, source_row = record
                writer.writerow([area, year, period, f"{amount:.4f}", normal, status, member, source_row])
        manifest = {
            "version": "benchmark-2015-2021-kabir-v0.2", "data_status": "observed_and_estimated",
            "period": previous["period"], "grid": previous["grid"], "feature_names": names,
            "observed_feature_names": previous["observed_feature_names"],
            "mixed_observed_estimated_feature_names": list(FEATURES[:2]),
            "scenario_feature_names": [baseline_column, FEATURES[-1]], "valid_cells": int(valid.sum()),
            "rows": {role: int(count) for role, count in table.role.value_counts().items()},
            "same_cohort_and_folds_as": str((BASE / "dataset.csv").relative_to(ROOT)),
            "rainfall_status_counts": dict(status_counts),
            "rainfall_spatial_support": "Published taluk totals aligned to KGIS polygons. Older boundaries may differ. District fallback for cells outside those polygons.",
            "rainfall_extrapolation": "Known totals kept exactly. Missing values use the median local normal times that year's IMD South Peninsula actual-to-normal ratio, adjusted by the median historical local-to-regional anomaly ratio.",
            "district_fallback_cells": int((valid & (area_map == 0)).sum()),
            "drain_assumptions": "2022 archive geometry projected to every year; simulated service availability follows regional monsoon anomalies. The previous all-drain feature is retained and the additional feature uses major drains only.",
            "source_scope": {"used": ["KSNDMC district and taluk totals", "KGIS taluk polygons", "BBMP major drain classes"],
                             "excluded": ["2022–2024 event records, daily station totals and storm pixels outside the window",
                                          "historical survey depths with no event year",
                                          "Copernicus terrain acquired partly before 2015",
                                          "duplicate WorldCover and BBMP list material",
                                          "practice fixtures and held-out event material"]},
            "source_urls": {"regional_rain": SOURCE, "rainfall_catalog": "https://data.opencity.in/dataset/bengaluru-urban-annual-rainfall-taluks-and-hoblis",
                            "drain_catalog": "https://data.opencity.in/dataset/bengaluru-stormwater-drains-maps"},
            "source_sha256": {str(path.relative_to(ROOT)): sha256(path) for path in
                              (RAIN, TALUKS, DRAINS, DRAIN_AUDIT, previous_path, BASE / "dataset.csv", PRIVATE / "points.csv")},
            "archive_drain_counts": drain_counts, "annual": annual,
            "files": {name: sha256(target / name) for name in ("predictors_30m.tif", "valid_mask_30m.tif", "dataset.csv", "rainfall_area_year.csv")},
        }
        (target / "feature_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        with rasterio.open(target / "predictors_30m.tif") as saved:
            if list(saved.descriptions) != names or not np.array_equal(saved.read(), combined):
                raise ValueError("The merged raster does not match the prepared features.")
        target.rename(OUT)
    print(f"Prepared {len(table)} rows, {len(names)} bands, {int(valid.sum()):,} valid cells.")
    print(f"Rainfall records: {dict(status_counts)}. District fallback cells: {manifest['district_fallback_cells']}.")
    print(OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
