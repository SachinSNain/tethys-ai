"""Package, verify and render the historical change products in QGIS (headless).

Run with QGIS 3.44's python-qgis-ltr.bat and QT_QPA_PLATFORM=offscreen; see
scripts/reproduce_historical_change.py. Writes historical_change.gpkg, historical_change.qgz,
qgis_check.json and review_maps/ inside runs/historical_change/v0.1/.
"""

import csv
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from osgeo import gdal
from qgis.PyQt.QtCore import QRectF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QPainter
from qgis.core import (
    Qgis, QgsApplication, QgsContrastEnhancement, QgsCoordinateReferenceSystem, QgsCoordinateTransformContext,
    QgsFillSymbol, QgsMapRendererSequentialJob, QgsMapSettings, QgsMarkerSymbol, QgsMultiBandColorRenderer,
    QgsPalettedRasterRenderer, QgsPointXY, QgsProject, QgsRaster, QgsRasterLayer, QgsRectangle,
    QgsSingleSymbolRenderer, QgsVectorFileWriter, QgsVectorLayer,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "configs/historical_change_v0.1.json").read_text(encoding="utf-8"))
OUT = ROOT / "runs/historical_change" / CONFIG["version"].removeprefix("historical_change_")
gdal.UseExceptions()

STATE_STYLE = {
    "water": {0: ((0, 0, 0, 0), "absent"), 1: ((140, 200, 255, 255), "intermittent"),
              2: ((20, 90, 200, 255), "persistent"), 255: ((110, 110, 110, 160), "unknown")},
    "built": {0: ((0, 0, 0, 0), "absent"), 1: ((215, 180, 230, 255), "intermittent"),
              2: ((130, 50, 150, 255), "persistent"), 255: ((110, 110, 110, 160), "unknown")},
}
CHANGE_STYLE = {
    "water_change": {1: (20, 90, 200), 2: (0, 200, 220), 3: (220, 20, 30), 4: (255, 140, 0),
                     5: (190, 160, 230), 6: (0, 0, 0, 0), 255: (110, 110, 110, 160)},
    "built_change": {1: (130, 50, 150), 2: (230, 30, 30), 3: (255, 230, 0), 4: (0, 0, 0, 0),
                     5: (253, 191, 111), 6: (20, 90, 200), 255: (110, 110, 110, 160)},
}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def paletted(layer, classes):
    entries = [QgsPalettedRasterRenderer.Class(code, QColor(*colour), label) for code, (colour, label) in classes.items()]
    layer.setRenderer(QgsPalettedRasterRenderer(layer.dataProvider(), 1, entries))
    return layer


def rgb(layer, bands=(5, 4, 3), high=0.35):
    renderer = QgsMultiBandColorRenderer(layer.dataProvider(), *bands)
    for setter, number in zip((renderer.setRedContrastEnhancement, renderer.setGreenContrastEnhancement,
                               renderer.setBlueContrastEnhancement), bands):
        stretch = QgsContrastEnhancement(layer.dataProvider().dataType(number))
        stretch.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
        stretch.setMinimumValue(0.02)
        stretch.setMaximumValue(high)
        setter(stretch)
    layer.setRenderer(renderer)
    return layer


def main():
    # The offscreen Qt platform finds no fonts unless pointed at them, which blanks map titles.
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
    application = QgsApplication([], False)
    application.initQgis()
    checks = []

    def check(name, passed, detail=""):
        checks.append({"check": name, "passed": bool(passed), "detail": detail})

    manifest = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    grid = json.loads((OUT / "grid.json").read_text(encoding="utf-8"))
    for rel, digest in manifest["outputs"].items():
        check(f"checksum {rel}", sha256(OUT / rel) == digest)

    # Raster structure and class values, read independently with GDAL.
    rasters = sorted(p.name for p in OUT.glob("*.tif"))
    transform = tuple(grid["transform"][i] for i in (2, 0, 1, 5, 3, 4))
    allowed = {"water_change.tif": set(CHANGE_STYLE["water_change"]), "built_change.tif": set(CHANGE_STYLE["built_change"]),
               "common_valid_footprint.tif": {0, 1}}
    arrays = {}
    for name in rasters:
        ds = gdal.Open(str(OUT / name))
        check(f"{name} grid", ds.RasterXSize == grid["width"] and ds.RasterYSize == grid["height"]
              and np.allclose(ds.GetGeoTransform(), transform)
              and QgsCoordinateReferenceSystem.fromWkt(ds.GetProjection()).authid() == "EPSG:32643",
              f"{ds.RasterXSize}x{ds.RasterYSize} {ds.GetGeoTransform()}")
        check(f"{name} is tiled with overviews",
              ds.GetRasterBand(1).GetBlockSize()[0] < ds.RasterXSize and ds.GetRasterBand(1).GetOverviewCount() > 0)
        arrays[name] = ds.GetRasterBand(1).ReadAsArray()
        if name.startswith(("water_", "built_")) and name[:-4].split("_", 1)[1][:4].isdigit():
            allowed[name] = {0, 1, 2, 255}
        if name in allowed:
            values = set(np.unique(arrays[name]).tolist())
            check(f"{name} class values", values <= allowed[name], sorted(values))
        if name.startswith("composite_"):
            band = ds.GetRasterBand(1)
            check(f"{name} NoData -9999", band.GetNoDataValue() == -9999)
            values = band.ReadAsArray()
            ok = values[values != -9999]
            check(f"{name} reflectance range", ok.min() > -0.3 and ok.max() <= 1.2, f"{ok.min():.3f}..{ok.max():.3f}")
        ds = None
    footprint = arrays["common_valid_footprint.tif"] == 1
    for name in ("water_change.tif", "built_change.tif"):
        check(f"{name} unknown exactly outside common footprint",
              np.array_equal(arrays[name] == 255, ~footprint))
    check("built_change marks persistent water where water_change says stable or lost water",
          np.all(arrays["built_change.tif"][np.isin(arrays["water_change.tif"], (1, 3, 4))] == 6))

    # Areas recomputed here match the area table.
    with open(OUT / "area_summary.csv", encoding="utf-8") as handle:
        table = list(csv.DictReader(handle))
    for layer in ("water_change", "built_change"):
        counts = Counter(arrays[f"{layer}.tif"][footprint].ravel().tolist())
        rows = {int(r["class_code"]): int(r["cells"]) for r in table if r["layer"] == layer and r["class_code"] != "255"}
        check(f"{layer} area table matches raster", all(counts.get(k, 0) == v for k, v in rows.items()))

    # Vectors to one GeoPackage.
    gpkg = OUT / "historical_change.gpkg"
    if gpkg.exists():
        gpkg.unlink()
    context = QgsProject.instance().transformContext()
    vectors = {}
    for path in sorted((OUT / "vectors").glob("*.geojson")):
        layer = QgsVectorLayer(str(path), path.stem, "ogr")
        check(f"{path.stem} vector CRS", layer.crs().authid() == "EPSG:32643", layer.crs().authid())
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = "GPKG"
        options.layerName = path.stem
        options.actionOnExistingFile = (QgsVectorFileWriter.CreateOrOverwriteLayer if gpkg.exists()
                                        else QgsVectorFileWriter.CreateOrOverwriteFile)
        error = QgsVectorFileWriter.writeAsVectorFormatV3(layer, str(gpkg), context, options)
        check(f"{path.stem} written to GeoPackage", error[0] == QgsVectorFileWriter.NoError, str(error[1]))
        packaged = QgsVectorLayer(f"{gpkg}|layername={path.stem}", path.stem, "ogr")
        check(f"{path.stem} feature count", packaged.featureCount() == layer.featureCount(), packaged.featureCount())
        vectors[path.stem] = packaged

    # Reference points: map classes at each point read through the QGIS raster provider.
    with open(OUT / "reference_review/reference_key_do_not_share_with_reviewers.csv", encoding="utf-8") as handle:
        key = list(csv.DictReader(handle))
    layers = {name: QgsRasterLayer(str(OUT / name), Path(name).stem) for name in rasters}
    mismatch = 0
    for point in key:
        xy = QgsPointXY(float(point["x"]), float(point["y"]))
        for name, column in (("water_change.tif", "water_change"), ("built_change.tif", "built_change")):
            value = layers[name].dataProvider().identify(xy, QgsRaster.IdentifyFormatValue).results()[1]
            mismatch += int(value) != int(point[column])
    check("reference points match change rasters (QGIS identify)", mismatch == 0, f"{len(key)} points, {mismatch} mismatches")
    blind = (OUT / "reference_review/review_sheet_blind.csv").read_text(encoding="utf-8").splitlines()[0]
    check("review sheet hides map classes", "stratum" not in blind and "change" not in blind, blind)
    check("one chip per reference point",
          len(list((OUT / "reference_review/chips").glob("*.png"))) == len(key), len(key))

    # Project with styles and relative paths.
    project = QgsProject.instance()
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:32643"))
    root = project.layerTreeRoot()
    groups = {g: root.addGroup(g) for g in ("Reference points and vectors", "Change", "Epoch maps", "Composites")}
    for name, layer in vectors.items():
        if name.startswith("reference"):
            layer.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
                {"name": "circle", "color": "255,230,0", "outline_color": "0,0,0", "size": "2.6"})))
        else:
            colour = {"former_water": "220,20,30", "water_1988_1992": "20,90,200", "water_2023_2025": "0,200,220"}[name]
            layer.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
                {"style": "no", "outline_color": colour, "outline_width": "0.5"})))
        project.addMapLayer(layer, False)
        groups["Reference points and vectors"].addLayer(layer)
    for name in ("water_change.tif", "built_change.tif"):
        stem = Path(name).stem
        labels = {int(k): v for k, v in CONFIG["change_classes"][stem].items()}
        paletted(layers[name], {c: (colour, labels[c]) for c, colour in CHANGE_STYLE[stem].items()})
        project.addMapLayer(layers[name], False)
        groups["Change"].addLayer(layers[name])
    for name in rasters:
        stem = Path(name).stem
        if stem.startswith(("water_1", "water_2", "built_1", "built_2")):
            paletted(layers[name], STATE_STYLE[stem.split("_")[0]])
            group = "Epoch maps"
        elif stem.startswith("composite_"):
            rgb(layers[name])
            group = "Composites"
        elif stem.startswith(("observations_", "common_")):
            group = "Epoch maps"
        else:
            continue
        project.addMapLayer(layers[name], False)
        groups[group].addLayer(layers[name])
    qgz = OUT / "historical_change.qgz"
    check("project saved", project.write(str(qgz)))
    reopened = QgsProject()
    check("project reopens with all layers valid", reopened.read(str(qgz))
          and all(l.isValid() for l in reopened.mapLayers().values()), len(reopened.mapLayers()))
    with open(qgz, "rb") as handle:
        import zipfile
        with zipfile.ZipFile(handle) as archive:
            text = archive.read(next(n for n in archive.namelist() if n.endswith(".qgs"))).decode("utf-8")
    check("project uses relative paths", str(OUT).replace("\\", "/") not in text and "./" in text)

    # Review maps.
    maps_dir = OUT / "review_maps"
    maps_dir.mkdir(exist_ok=True)
    bounds = grid["bounds"]
    bellandur = (788280, 1428420, 793290, 1433430)
    renders = {
        "water_change_overview": (bounds, [layers["water_change.tif"], layers["composite_2023_2025.tif"]],
                                  "Open water change, Jan-Mar 1988-1992 to 2023-2025. Blue stable, cyan gain, red loss (built-up now), orange loss (other now), lilac intermittent, grey unknown"),
        "built_change_overview": (bounds, [layers["built_change.tif"], layers["composite_2023_2025.tif"]],
                                  "Built-up change. Purple stable, red new, yellow built to non-built (review), orange intermittent, blue water, grey unknown"),
        "composite_1988_1992": (bounds, [vectors["water_1988_1992"], layers["composite_1988_1992.tif"]],
                                "Landsat 5 Jan-Mar 1988-1992 median (SWIR1/NIR/red, harmonized). Blue outline: persistent open water"),
        "composite_2023_2025": (bounds, [vectors["water_2023_2025"], layers["composite_2023_2025.tif"]],
                                "Landsat 8/9 Jan-Mar 2023-2025 median (SWIR1/NIR/red). Cyan outline: persistent open water"),
        "bellandur_1988_1992": (bellandur, [vectors["water_1988_1992"], layers["composite_1988_1992.tif"]],
                                "Bellandur, 1988-1992 composite. Blue outline: persistent open water"),
        "bellandur_2023_2025": (bellandur, [vectors["water_2023_2025"], vectors["former_water"], layers["composite_2023_2025.tif"]],
                                "Bellandur, 2023-2025 composite. Cyan: open water now. Red: mapped former water"),
    }
    for key_name, (area, draw, title) in renders.items():
        west, south, east, north = area
        width = 1500
        height = int(width * (north - south) / (east - west))
        settings = QgsMapSettings()
        settings.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:32643"))
        settings.setTransformContext(context)
        settings.setExtent(QgsRectangle(west, south, east, north))
        settings.setOutputSize(QSize(width, height))
        settings.setLayers(draw)
        job = QgsMapRendererSequentialJob(settings)
        job.start()
        job.waitForFinished()
        image = job.renderedImage()
        painter = QPainter(image)
        painter.fillRect(0, 0, width, 44, QColor(255, 255, 255, 235))
        painter.fillRect(0, height - 30, width, 30, QColor(255, 255, 255, 235))
        painter.setPen(QColor(0, 0, 0))
        painter.setFont(QFont("Arial", 11))
        painter.drawText(QRectF(10, 0, width - 20, 44), Qt.AlignVCenter | Qt.TextWordWrap, title)
        painter.setFont(QFont("Arial", 10))
        painter.drawText(QRectF(10, height - 30, width, 30), Qt.AlignVCenter,
                         f"{(east - west) / 1000:.1f} km across, north up, EPSG:32643. Landsat courtesy of the U.S. Geological Survey. Provisional, not accuracy assessed.")
        painter.end()
        check(f"review map {key_name} saved", image.save(str(maps_dir / f"{key_name}.png")))

    passed = sum(c["passed"] for c in checks)
    (OUT / "qgis_check.json").write_text(json.dumps({
        "qgis": Qgis.version(),
        "passed": passed, "total": len(checks), "checks": checks}, indent=1), encoding="utf-8")
    print(f"QGIS checks: {passed}/{len(checks)} passed")
    for c in checks:
        if not c["passed"]:
            print("FAILED", c["check"], c["detail"])
    sys.stdout.flush()
    os._exit(0 if passed == len(checks) else 1)


main()
