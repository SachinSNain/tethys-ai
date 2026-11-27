"""Render tile overlays on an OpenStreetMap basemap in QGIS for the visual check.

Headless: "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" scripts\\qgis_visual_check.py
The basemap is current OpenStreetMap, so use it for alignment, not as a 2021 reference.
"""

import os
import sys
import tempfile
from pathlib import Path

from osgeo import gdal
from qgis.PyQt.QtCore import QRectF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QFont, QPainter
from qgis.core import (
    QgsApplication, QgsCoordinateReferenceSystem, QgsMapRendererSequentialJob, QgsMapSettings,
    QgsMarkerSymbol, QgsPalettedRasterRenderer, QgsProject, QgsRasterLayer, QgsRectangle,
    QgsSingleSymbolRenderer, QgsVectorLayer,
)

ROOT = Path(__file__).resolve().parents[1]
TILE = ROOT / "runs/phase2/tile"
OUTPUT = ROOT / "runs/phase2/reports"
PIXELS = 1400
OSM = ("type=xyz&url=https://tile.openstreetmap.org/%7Bz%7D/%7Bx%7D/%7By%7D.png"
       "&zmin=0&zmax=19")


def overlay(directory, name, values, template, colour):
    """A one-class raster: value 1 in the given colour, everything else transparent."""
    path = str(Path(directory) / f"{name}.tif")
    target = gdal.GetDriverByName("GTiff").Create(
        path, template.RasterXSize, template.RasterYSize, 1, gdal.GDT_Byte
    )
    target.SetGeoTransform(template.GetGeoTransform())
    target.SetProjection(template.GetProjection())
    target.GetRasterBand(1).WriteArray(values.astype("uint8"))
    target.GetRasterBand(1).SetNoDataValue(0)
    target = None
    layer = QgsRasterLayer(path, name)
    layer.setRenderer(QgsPalettedRasterRenderer(
        layer.dataProvider(), 1, [QgsPalettedRasterRenderer.Class(1, QColor(*colour), name)]
    ))
    return layer


def main():
    application = QgsApplication([], False)
    application.initQgis()
    dataset = gdal.Open(str(TILE / "predictors_30m.tif"))
    names = [dataset.GetRasterBand(i).GetDescription() for i in range(1, dataset.RasterCount + 1)]

    def band(name):
        return dataset.GetRasterBand(names.index(name) + 1).ReadAsArray()

    qa = gdal.Open(str(TILE / "qa_30m.tif"))  # the dataset must outlive its bands
    channels = qa.GetRasterBand(3).ReadAsArray()
    basemap = QgsRasterLayer(OSM, "OpenStreetMap", "wms")
    if not basemap.isValid():
        raise RuntimeError("The OpenStreetMap basemap did not load")
    points = QgsVectorLayer(str(TILE / "pilot_points.geojson"), "pilot_points", "ogr")
    points.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "255,230,0", "outline_color": "0,0,0", "size": "4"}
    )))
    west, north = dataset.GetGeoTransform()[0], dataset.GetGeoTransform()[3]
    extent = QgsRectangle(west, north - 167 * 30, west + 167 * 30, north)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        panels = {
            "water": ("Blue: water_distance = 0 (JRC occurrence >= 50%)",
                      [overlay(directory, "water", band("water_distance") == 0, dataset,
                               (0, 40, 255, 150))]),
            "mndwi": ("Magenta: MNDWI > 0 (Sentinel-2, Jan-Mar 2019-2021)",
                      [overlay(directory, "mndwi", band("mndwi") > 0, dataset,
                               (230, 0, 180, 160))]),
            "channels": ("Red: local D8 channels (>= 0.25 km2)",
                         [overlay(directory, "channels", channels == 1, dataset,
                                  (230, 0, 0, 200))]),
            "built_up": ("Orange: built_up >= 0.5 (WorldCover 2021)",
                         [overlay(directory, "built", band("built_up") >= 0.5, dataset,
                                  (255, 120, 0, 110))]),
        }
        for key, (title, layers) in panels.items():
            settings = QgsMapSettings()
            settings.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:32643"))
            settings.setTransformContext(QgsProject.instance().transformContext())
            settings.setExtent(extent)
            settings.setOutputSize(QSize(PIXELS, PIXELS))
            settings.setLayers([points, *layers, basemap])  # first layer is drawn on top
            job = QgsMapRendererSequentialJob(settings)
            job.start()
            job.waitForFinished()
            if job.errors():
                raise RuntimeError([error.message for error in job.errors()])
            image = job.renderedImage()
            painter = QPainter(image)
            painter.fillRect(0, 0, PIXELS, 44, QColor(255, 255, 255, 230))
            painter.fillRect(0, PIXELS - 36, PIXELS, 36, QColor(255, 255, 255, 230))
            painter.setPen(QColor(0, 0, 0))
            painter.setFont(QFont("Arial", 16))
            painter.drawText(QRectF(10, 0, PIXELS, 44), Qt.AlignVCenter,
                             f"{title}. Yellow: pilot points. North up, 5.01 km across")
            painter.setFont(QFont("Arial", 12))
            painter.drawText(QRectF(10, PIXELS - 36, PIXELS, 36), Qt.AlignVCenter,
                             "Basemap (c) OpenStreetMap contributors (current, ODbL)")
            painter.end()
            path = OUTPUT / f"qgis_visual_{key}.png"
            if not image.save(str(path)):
                raise RuntimeError(f"Could not save {path}")
            print("saved", path)
    # Same teardown workaround as qgis_verify_tile.py.
    sys.stdout.flush()
    os._exit(0)


main()
