"""Render v0.2 review maps in QGIS over the 2019-2021 Sentinel-2 false-colour composite."""

import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
from osgeo import gdal, osr
from qgis.PyQt.QtCore import QRectF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QPainter
from qgis.core import (
    QgsApplication, QgsContrastEnhancement, QgsCoordinateReferenceSystem, QgsFillSymbol,
    QgsLineSymbol, QgsMapRendererSequentialJob, QgsMapSettings, QgsMarkerSymbol,
    QgsMultiBandColorRenderer, QgsPalettedRasterRenderer, QgsProject, QgsRasterLayer,
    QgsRectangle, QgsSingleSymbolRenderer, QgsVectorLayer,
)

ROOT = Path(__file__).resolve().parents[1]
STACK = ROOT / "runs/phase2/v0.2"
OUTPUT = STACK / "review_maps"
gdal.UseExceptions()


def raster(path, arrays, transform):
    kind = gdal.GDT_Byte if arrays[0].dtype == np.uint8 else gdal.GDT_Float32
    target = gdal.GetDriverByName("GTiff").Create(
        path, arrays[0].shape[1], arrays[0].shape[0], len(arrays), kind)
    a, b, c, d, e, f = transform
    target.SetGeoTransform([c, a, b, f, d, e])
    reference = osr.SpatialReference()
    reference.ImportFromEPSG(32643)
    target.SetProjection(reference.ExportToWkt())
    for number, values in enumerate(arrays, 1):
        target.GetRasterBand(number).WriteArray(values)
        if kind == gdal.GDT_Byte:
            target.GetRasterBand(number).SetNoDataValue(0)
    target = None
    return path


def styled_vector(filename, symbol):
    layer = QgsVectorLayer(str(STACK / filename), Path(filename).stem, "ogr")
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    return layer


def mask_layer(path, mask, transform, colour):
    layer = QgsRasterLayer(raster(path, [mask.astype(np.uint8)], transform), Path(path).stem)
    layer.setRenderer(QgsPalettedRasterRenderer(
        layer.dataProvider(), 1, [QgsPalettedRasterRenderer.Class(1, QColor(*colour), "")]))
    return layer


def main():
    application = QgsApplication([], False)
    application.initQgis()
    manifest = json.loads((STACK / "feature_manifest.json").read_text(encoding="utf-8"))
    transform, bounds = manifest["grid"]["crs_transform"], manifest["grid"]["bounds"]
    bellandur = json.loads((ROOT / "configs/phase2_v02_validation.json").read_text(
        encoding="utf-8"))["bellandur_area_bounds"]
    composite = np.load(STACK / "diagnostics/false_colour_swir_nir_red.npy")
    flow = gdal.Open(str(STACK / "diagnostics/flow_routing_not_predictors.tif"))
    d8 = flow.GetRasterBand(4).ReadAsArray() == 1
    grass = flow.GetRasterBand(5).ReadAsArray() == 1
    water = styled_vector("water_osm_snapshot.geojson", QgsFillSymbol.createSimple(
        {"style": "no", "outline_color": "0,255,255", "outline_width": "0.7"}))
    drains = styled_vector("drains_osm_snapshot.geojson", QgsLineSymbol.createSimple(
        {"line_color": "0,60,255", "line_width": "0.8"}))
    windows = styled_vector("required_windows.geojson", QgsFillSymbol.createSimple(
        {"style": "no", "outline_color": "255,255,255", "outline_width": "0.8"}))
    points = styled_vector("reviewed_points.geojson", QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "255,230,0", "outline_color": "0,0,0", "size": "4"}))
    OUTPUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        background = QgsRasterLayer(raster(
            str(Path(directory, "false_colour.tif")),
            [np.nan_to_num(band).astype(np.float32) for band in composite], transform), "s2")
        renderer = QgsMultiBandColorRenderer(background.dataProvider(), 1, 2, 3)
        for setter, number in ((renderer.setRedContrastEnhancement, 1),
                               (renderer.setGreenContrastEnhancement, 2),
                               (renderer.setBlueContrastEnhancement, 3)):
            stretch = QgsContrastEnhancement(background.dataProvider().dataType(number))
            stretch.setContrastEnhancementAlgorithm(
                QgsContrastEnhancement.StretchToMinimumMaximum)
            stretch.setMinimumValue(0.03)
            stretch.setMaximumValue(0.40)
            setter(stretch)
        background.setRenderer(renderer)
        d8_layer = mask_layer(str(Path(directory, "d8.tif")), d8, transform, (255, 0, 0, 210))
        grass_layer = mask_layer(str(Path(directory, "grass.tif")), grass, transform,
                                 (255, 150, 0, 210))
        maps = {
            "stack_water_and_windows": (
                bounds, [points, windows, water, background],
                "Cyan: selected OSM water (early 2021). White: required 64-cell windows"),
            "bellandur_water": (
                bellandur, [points, water, background],
                "Bellandur area. Cyan: selected OSM water (early 2021)"),
            "bellandur_routing": (
                bellandur, [points, drains, d8_layer, grass_layer, background],
                "Blue: mapped drains. Red: D8. Orange: GRASS (channels >= 0.25 km2)"),
        }
        for key, (area, layers, title) in maps.items():
            west, south, east, north = area
            width = 1500
            height = int(width * (north - south) / (east - west))
            settings = QgsMapSettings()
            settings.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:32643"))
            settings.setTransformContext(QgsProject.instance().transformContext())
            settings.setExtent(QgsRectangle(west, south, east, north))
            settings.setOutputSize(QSize(width, height))
            settings.setLayers(layers)  # first layer is drawn on top
            job = QgsMapRendererSequentialJob(settings)
            job.start()
            job.waitForFinished()
            image = job.renderedImage()
            painter = QPainter(image)
            painter.fillRect(0, 0, width, 44, QColor(255, 255, 255, 235))
            painter.fillRect(0, height - 34, width, 34, QColor(255, 255, 255, 235))
            painter.setPen(QColor(0, 0, 0))
            painter.setFont(QFont("Arial", 15))
            painter.drawText(QRectF(10, 0, width, 44), Qt.AlignVCenter, title)
            painter.setFont(QFont("Arial", 11))
            painter.drawText(
                QRectF(10, height - 34, width, 34), Qt.AlignVCenter,
                f"{(east - west) / 1000:.1f} km across, north up. Background: Sentinel-2 "
                "SWIR/NIR/red, Jan-Mar 2019-2021. Vectors (c) OpenStreetMap contributors")
            painter.end()
            path = OUTPUT / f"{key}.png"
            if not image.save(str(path)):
                raise RuntimeError(f"Could not save {path}")
            print("saved", path)
    sys.stdout.flush()
    os._exit(0)


main()
