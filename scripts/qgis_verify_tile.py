"""Verify the Phase 2 tile inside QGIS: grid, predictor dates, band order and NoData.

Headless (QGIS 3.44 standalone installer):
    "C:\\Program Files\\QGIS 3.44.<x>\\bin\\python-qgis-ltr.bat" scripts\\qgis_verify_tile.py

In QGIS: Plugins > Python Console > Show Editor, open this file, Run. The layers are
added to the open project for the visual check.
"""

import hashlib
import json
import math
import os
import shutil
import sys
from pathlib import Path

from osgeo import gdal
from qgis.core import (
    Qgis, QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsPointXY,
    QgsProject, QgsRasterBandStats, QgsRasterLayer, QgsVectorLayer,
)

try:
    ROOT = Path(__file__).resolve().parents[1]
except NameError:  # pasted into the console
    ROOT = Path(QgsProject.instance().homePath() or ".").resolve()

gdal.UseExceptions()


def main():
    standalone = QgsApplication.instance() is None
    if standalone:
        application = QgsApplication([], False)
        application.initQgis()

    tile_dir = ROOT / "runs/phase2/tile"
    manifest = json.loads((tile_dir / "feature_manifest.json").read_text(encoding="utf-8"))
    grid, names = manifest["grid"], manifest["feature_names"]
    height, width = grid["shape"]
    checks = []

    def check(name, passed, detail=""):
        checks.append({"check": name, "passed": bool(passed), "detail": str(detail)})
        print("PASS" if passed else "FAIL", name, detail)

    layers = {}
    for filename in ("predictors_30m.tif", manifest["mask"]["file"], "qa_30m.tif"):
        path = tile_dir / filename
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        check(f"{filename}: checksum", digest == manifest["files"][filename])
        layer = QgsRasterLayer(str(path), path.stem)
        check(f"{filename}: loads", layer.isValid())
        extent = layer.extent()
        bounds = [extent.xMinimum(), extent.yMinimum(), extent.xMaximum(), extent.yMaximum()]
        check(f"{filename}: CRS", layer.crs().authid() == grid["crs"], layer.crs().authid())
        check(f"{filename}: dimensions", [layer.height(), layer.width()] == grid["shape"],
              [layer.height(), layer.width()])
        check(f"{filename}: extent",
              all(abs(a - b) < 1e-6 for a, b in zip(bounds, grid["bounds"])), bounds)
        pixel = [layer.rasterUnitsPerPixelX(), layer.rasterUnitsPerPixelY()]
        check(f"{filename}: 30 m pixels", all(abs(p - 30) < 1e-9 for p in pixel), pixel)
        transform = list(gdal.Open(str(path)).GetGeoTransform())
        a, b, c, d, e, f = grid["crs_transform"]
        check(f"{filename}: transform", transform == [c, a, b, f, d, e], transform)
        layers[filename] = layer

    predictors = layers["predictors_30m.tif"]
    provider = predictors.dataProvider()
    dataset = gdal.Open(str(tile_dir / "predictors_30m.tif"))
    check("band count", predictors.bandCount() == len(names), predictors.bandCount())
    mask = gdal.Open(str(tile_dir / manifest["mask"]["file"])).ReadAsArray()
    all_present = mask * 0 + 1
    for number, feature in enumerate(manifest["features"], 1):
        band = dataset.GetRasterBand(number)
        label = f"band {number} {feature['name']}"
        check(f"{label}: order", band.GetDescription() == feature["name"]
              and feature["name"] in predictors.bandName(number), predictors.bandName(number))
        tags = band.GetMetadata()
        dates = (tags.get("observation_start"), tags.get("observation_end"))
        check(f"{label}: dates",
              dates == (feature["observation_start"], feature["observation_end"])
              and dates[1] <= manifest["predictor_cutoff"], dates)
        check(f"{label}: Float32", provider.dataType(number) == Qgis.DataType.Float32)
        check(f"{label}: declared NoData", provider.sourceHasNoDataValue(number)
              and provider.sourceNoDataValue(number) == manifest["nodata"],
              provider.sourceNoDataValue(number))
        values = band.ReadAsArray()
        present = values != manifest["nodata"]
        all_present = all_present * present
        check(f"{label}: NoData count", int((~present).sum()) == feature["nodata_pixels"],
              int((~present).sum()))
        # QGIS statistics skip NoData, so a leaked -9999 would show up in the minimum.
        stats = provider.bandStatistics(number, QgsRasterBandStats.All, predictors.extent(), 0)
        tolerance = 1e-4 * max(1, abs(feature["observed_max"]))
        check(f"{label}: QGIS min/max excludes NoData",
              abs(stats.minimumValue - feature["observed_min"]) <= tolerance
              and abs(stats.maximumValue - feature["observed_max"]) <= tolerance,
              (round(stats.minimumValue, 4), round(stats.maximumValue, 4)))
    check("mask matches NoData", ((mask == 1) == (all_present == 1)).all()
          and set(mask.ravel().tolist()) <= {0, 1})
    check("mask valid count", int(mask.sum()) == manifest["mask"]["valid_pixels"], int(mask.sum()))

    # Point round trip: QGIS identify must return the GDAL value in the indexed cell.
    points_path = ROOT / "runs/pilot/pilot_points.geojson"
    project_crs = QgsCoordinateReferenceSystem(grid["crs"])
    to_grid = QgsCoordinateTransform(
        QgsCoordinateReferenceSystem("EPSG:4326"), project_crs, QgsProject.instance()
    )
    arrays = dataset.ReadAsArray()
    for item in json.loads(points_path.read_text(encoding="utf-8"))["features"]:
        point = to_grid.transform(QgsPointXY(*item["geometry"]["coordinates"]))
        column = math.floor((point.x() - grid["crs_transform"][2]) / 30)
        row = math.floor((grid["crs_transform"][5] - point.y()) / 30)
        inside = 0 <= row < height and 0 <= column < width
        matches = inside and all(
            abs(provider.sample(point, number)[0] - float(arrays[number - 1, row, column])) < 1e-5
            for number in range(1, len(names) + 1)
        )
        check(f"point {item['properties']['evidence_id']}: identify", matches, (row, column))

    # Keep a copy beside the tile so the saved project stays portable when shared.
    local_points = tile_dir / "pilot_points.geojson"
    shutil.copyfile(points_path, local_points)
    points = QgsVectorLayer(str(local_points), "pilot_points", "ogr")
    check("pilot points layer loads", points.isValid() and points.featureCount() == 2)
    project = QgsProject.instance()
    project.setCrs(project_crs)
    # Later additions sit on top in the layer tree.
    project.addMapLayers([layers["qa_30m.tif"], layers[manifest["mask"]["file"]],
                          predictors, points])
    if standalone:
        project.setFilePathStorage(Qgis.FilePathType.Relative)
        check("QGIS project saved", project.write(str(tile_dir / "phase2_tile_check.qgz")))

    failed = [item for item in checks if not item["passed"]]
    report = {"qgis_version": Qgis.QGIS_VERSION, "gdal_version": gdal.__version__,
              "mode": "headless" if standalone else "desktop",
              "manifest_sha256": hashlib.sha256(
                  (tile_dir / "feature_manifest.json").read_bytes()).hexdigest(),
              "checks": len(checks), "failed": len(failed), "results": checks,
              "visual_check": "not covered by this script"}
    output = ROOT / "runs/phase2/reports/qgis_check.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{len(checks) - len(failed)}/{len(checks)} checks passed. Report: {output}")
    if standalone:
        # QGIS 3.44 can fault while Python tears down layer objects, which would hide
        # the check result, so exit with it directly once the report is on disk.
        sys.stdout.flush()
        os._exit(1 if failed else 0)


main()
