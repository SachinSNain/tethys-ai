"""QGIS checks for the v0.2 stack. Run with python-qgis-ltr.bat (QGIS 3.44).

Checks grid, band order, source dates, checksums, NoData and mask, the dated water
vectors, an independent GDAL recomputation of water_distance, reviewed-point lookups
and 64-cell window footprints. Saves a portable QGIS project.
"""

import hashlib
import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import (
    Qgis, QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry,
    QgsPointXY, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer,
)

ROOT = Path(__file__).resolve().parents[1]
STACK = ROOT / "runs/phase2/v0.2"
gdal.UseExceptions()
ogr.UseExceptions()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def distance_from_vectors(path, grid, margin):
    """Rasterize the exported water polygons with GDAL and run GDAL's proximity filter."""
    west, south, east, north = grid["bounds"]
    cell = grid["cell_size_m"]
    width = int((east - west + 2 * margin) // cell)
    height = int((north - south + 2 * margin) // cell)
    target = gdal.GetDriverByName("MEM").Create("", width, height, 1, gdal.GDT_Byte)
    target.SetGeoTransform([west - margin, cell, 0, north + margin, 0, -cell])
    reference = osr.SpatialReference()
    reference.ImportFromEPSG(32643)
    target.SetProjection(reference.ExportToWkt())
    projected = gdal.VectorTranslate(
        "", str(path), format="MEM", dstSRS="EPSG:32643", reproject=True
    )
    gdal.RasterizeLayer(target, [1], projected.GetLayer(0), burn_values=[1])
    result = gdal.GetDriverByName("MEM").Create("", width, height, 1, gdal.GDT_Float32)
    gdal.ComputeProximity(
        target.GetRasterBand(1), result.GetRasterBand(1), ["VALUES=1", "DISTUNITS=PIXEL"]
    )
    offset = int(margin // cell)
    rows, columns = grid["shape"]
    window = (slice(offset, offset + rows), slice(offset, offset + columns))
    return result.ReadAsArray()[window] * cell, target.ReadAsArray()[window].astype(bool)


def main():
    application = QgsApplication([], False)
    application.initQgis()
    manifest = json.loads((STACK / "feature_manifest.json").read_text(encoding="utf-8"))
    coverage = json.loads((STACK / "coverage_report.json").read_text(encoding="utf-8"))
    validation = json.loads((STACK / "validation_report.json").read_text(encoding="utf-8"))
    grid, names = manifest["grid"], manifest["feature_names"]
    rows, columns = grid["shape"]
    cutoff = manifest["predictor_cutoff"]
    checks = []

    def check(name, passed, detail=""):
        checks.append({"check": name, "passed": bool(passed), "detail": str(detail)})
        print("PASS" if passed else "FAIL", name, detail)

    for filename, expected in {**manifest["files"], **manifest["reports"]}.items():
        check(f"{filename}: checksum", digest(STACK / filename) == expected)

    layers = {}
    for filename in ("predictors_30m.tif", "valid_mask_30m.tif", "qa_30m.tif"):
        layer = QgsRasterLayer(str(STACK / filename), Path(filename).stem)
        check(f"{filename}: loads", layer.isValid())
        extent = layer.extent()
        bounds = [extent.xMinimum(), extent.yMinimum(), extent.xMaximum(), extent.yMaximum()]
        check(f"{filename}: CRS", layer.crs().authid() == "EPSG:32643", layer.crs().authid())
        check(f"{filename}: dimensions", [layer.height(), layer.width()] == grid["shape"],
              [layer.height(), layer.width()])
        check(f"{filename}: extent", np.allclose(bounds, grid["bounds"], rtol=0, atol=1e-6),
              bounds)
        a, b, c, d, e, f = grid["crs_transform"]
        transform = list(gdal.Open(str(STACK / filename)).GetGeoTransform())
        check(f"{filename}: transform", transform == [c, a, b, f, d, e], transform)
        check(f"{filename}: on the zero-anchored 30 m lattice", c % 30 == 0 and f % 30 == 0)
        layers[filename] = layer

    predictors = layers["predictors_30m.tif"]
    provider = predictors.dataProvider()
    dataset = gdal.Open(str(STACK / "predictors_30m.tif"))
    arrays = dataset.ReadAsArray().reshape(len(names), rows, columns)
    mask = gdal.Open(str(STACK / "valid_mask_30m.tif")).ReadAsArray()
    check("band count", predictors.bandCount() == len(names), predictors.bandCount())
    check("omitted bands absent",
          not set(manifest["omitted_features"]) & {
              dataset.GetRasterBand(i + 1).GetDescription() for i in range(dataset.RasterCount)},
          sorted(manifest["omitted_features"]))
    check("former-water decision recorded", manifest["former_water"]["included"] is False
          and "former_water" not in names, manifest["former_water"]["decision"])
    check("feature order hash",
          hashlib.sha256("\n".join(names).encode()).hexdigest()
          == manifest["feature_order_sha256"])
    present_all = np.ones((rows, columns), dtype=bool)
    for number, feature in enumerate(manifest["features"], 1):
        band = dataset.GetRasterBand(number)
        label = f"band {number} {feature['name']}"
        check(f"{label}: order", feature["name"] == names[number - 1] == band.GetDescription()
              and feature["name"] in predictors.bandName(number), predictors.bandName(number))
        tags = band.GetMetadata()
        dates = (tags.get("observation_start"), tags.get("observation_end"))
        check(f"{label}: dates", dates == (feature["observation_start"], feature["observation_end"])
              and dates[0] <= dates[1] <= cutoff, dates)
        check(f"{label}: Float32 and NoData",
              provider.dataType(number) == Qgis.DataType.Float32
              and provider.sourceHasNoDataValue(number)
              and provider.sourceNoDataValue(number) == manifest["nodata"])
        values = arrays[number - 1]
        present = np.isfinite(values) & (values != manifest["nodata"])
        present_all &= present
        check(f"{label}: NoData count", int((~present).sum()) == feature["nodata_pixels"],
              int((~present).sum()))
        low, high = float(values[present].min()), float(values[present].max())
        check(f"{label}: range", np.allclose(
            [low, high], [feature["observed_min"], feature["observed_max"]], rtol=1e-6, atol=1e-5),
              (round(low, 4), round(high, 4)))
    check("mask matches NoData", np.array_equal(mask == 1, present_all)
          and np.isin(mask, (0, 1)).all())
    check("mask valid count", int(mask.sum()) == manifest["mask"]["valid_pixels"], int(mask.sum()))

    dates = [scene["date"] for scene in manifest["sentinel2"]["scenes"]]
    check("Sentinel-2 scene dates within cutoff", dates and max(dates) <= cutoff,
          (min(dates), max(dates), len(dates)))
    snapshot = validation["water_distance"]["snapshot_timestamp"]
    check("OSM snapshot timestamp within cutoff", snapshot[:10] <= cutoff, snapshot)
    limit = datetime.fromisoformat("2021-12-31T23:59:59+00:00")
    vectors = {}
    for filename in ("water_osm_snapshot.geojson", "drains_osm_snapshot.geojson",
                     "required_windows.geojson", "reviewed_points.geojson"):
        layer = QgsVectorLayer(str(STACK / filename), Path(filename).stem, "ogr")
        check(f"{filename}: loads", layer.isValid() and layer.featureCount() > 0,
              layer.featureCount())
        vectors[filename] = layer
    for filename in ("water_osm_snapshot.geojson", "drains_osm_snapshot.geojson"):
        collection = json.loads((STACK / filename).read_text(encoding="utf-8"))
        edits = [datetime.fromisoformat(f["properties"]["last_edit"])
                 for f in collection["features"]]
        check(f"{filename}: every last edit within cutoff", max(edits) <= limit, max(edits))

    if "water_distance" in names:
        stored = arrays[names.index("water_distance")]
        recomputed, burned = distance_from_vectors(
            STACK / "water_osm_snapshot.geojson", grid, 6000)
        check("water_distance maximum is inside the exported vector margin", stored.max() < 6000,
              float(stored.max()))
        qa = gdal.Open(str(STACK / "qa_30m.tif"))  # the dataset must outlive its bands
        qa_water = qa.GetRasterBand(2).ReadAsArray() == 1
        mismatch = float((burned != qa_water).mean())
        check("GDAL water rasterization agrees with the build", mismatch <= 0.001,
              f"{mismatch:.6f} of cells differ")
        close = float((np.abs(recomputed - stored) <= 30).mean())
        # GDAL proximity is an approximate scan, so one-cell differences are tolerated.
        check("water_distance reproduced from vectors within one cell", close >= 0.999,
              f"{close:.6f} of cells; largest difference "
              f"{float(np.abs(recomputed - stored).max()):.1f} m")

    project_crs = QgsCoordinateReferenceSystem("EPSG:32643")
    to_grid = QgsCoordinateTransform(
        QgsCoordinateReferenceSystem("EPSG:4326"), project_crs, QgsProject.instance())
    expected = {item["evidence_id"]: item for item in coverage["reviewed_observations"]}
    points = json.loads((STACK / "reviewed_points.geojson").read_text(encoding="utf-8"))
    check("all reviewed observations present",
          {f["properties"]["evidence_id"] for f in points["features"]} == set(expected),
          len(expected))
    for feature in points["features"]:
        evidence = feature["properties"]["evidence_id"]
        point = to_grid.transform(QgsPointXY(*feature["geometry"]["coordinates"]))
        column = math.floor((point.x() - grid["crs_transform"][2]) / 30)
        row = math.floor((grid["crs_transform"][5] - point.y()) / 30)
        record = expected[evidence]
        same = (row, column) == (record["point_row"], record["point_column"])
        identify = all(
            abs(provider.sample(point, n)[0] - float(arrays[n - 1, row, column])) < 1e-4
            for n in range(1, len(names) + 1)) if record["point_valid"] else True
        check(f"{evidence}: QGIS row/column and identify", same and identify, (row, column))
        radius = record["positional_uncertainty_m"]
        circle = QgsGeometry.fromPointXY(point).buffer(radius, 90)
        for window in record["windows"]:
            west, south, east, north = window["bounds_epsg32643"]
            footprint = QgsGeometry.fromRect(QgsRectangle(west, south, east, north))
            inside = QgsRectangle(*grid["bounds"]).contains(QgsRectangle(west, south, east, north))
            r, c = window["stack_row"], window["stack_column"]
            valid_count = int(mask[r:r + 64, c:c + 64].sum()) if inside else -1
            check(f"{evidence}: window ({r}, {c}) footprint and valid cells",
                  inside and (east - west, north - south) == (1920, 1920)
                  and west == grid["crs_transform"][2] + 30 * c
                  and north == grid["crs_transform"][5] - 30 * r
                  and valid_count == window["input_cells_valid"], valid_count)
        # With one owning window, its central core must contain the whole circle (to 1 m).
        if len(record["windows"]) == 1:
            west, south, east, north = record["windows"][0]["bounds_epsg32643"]
            core = QgsGeometry.fromRect(
                QgsRectangle(west + 480, south + 480, east - 480, north - 480))
            check(f"{evidence}: uncertainty circle inside the window core",
                  core.buffer(1, 4).contains(circle))

    project = QgsProject.instance()
    project.setCrs(project_crs)
    project.addMapLayers([
        layers["qa_30m.tif"], layers["valid_mask_30m.tif"], predictors,
        vectors["drains_osm_snapshot.geojson"], vectors["water_osm_snapshot.geojson"],
        vectors["required_windows.geojson"], vectors["reviewed_points.geojson"]])
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    check("QGIS project saved", project.write(str(STACK / "stack_v02_check.qgz")))

    failed = [item for item in checks if not item["passed"]]
    report = {"qgis_version": Qgis.QGIS_VERSION, "gdal_version": gdal.__version__,
              "mode": "headless", "stack_version": manifest["version"],
              "manifest_sha256": digest(STACK / "feature_manifest.json"),
              "checks": len(checks), "failed": len(failed),
              "visual_check": "not covered by this script", "results": checks}
    (STACK / "qgis_check.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{len(checks) - len(failed)}/{len(checks)} checks passed")
    # QGIS 3.44 can fault during Python teardown; exit with the check result directly.
    sys.stdout.flush()
    os._exit(1 if failed else 0)


main()
