"""Render saved categorical rasters clipped to one ward."""

from io import BytesIO
import json

import numpy as np
from PIL import Image
import rasterio
from rasterio.errors import WindowError
from rasterio.features import geometry_mask, geometry_window
from rasterio.warp import transform_geom
import streamlit as st

from scripts.hc_common import sha256


LAYER_FILES = {
    "Relative susceptibility": "susceptibility_class.tif",
    "Open-water change": "water_change.tif",
    "Built-up change": "built_change.tif",
}
PALETTES = {
    "Relative susceptibility": {
        1: ("Low", "#f6d787"), 2: ("Medium", "#e58946"), 3: ("High", "#b52741"),
    },
    "Open-water change": {
        1: ("Stable open water", "#184c91"), 2: ("Open-water gain", "#4eaad0"),
        3: ("Open-water loss, mapped built-up later", "#cf532f"),
        4: ("Open-water loss, other later cover", "#a07a46"),
        5: ("Intermittent or uncertain", "#836ba5"), 6: ("Stable non-water", "#e7e4d5"),
    },
    "Built-up change": {
        1: ("Stable built-up", "#81534d"), 2: ("New mapped built-up", "#d65b38"),
        3: ("Built-up to non-built, review needed", "#9365a2"), 4: ("Stable non-built", "#d9e2d0"),
        5: ("Intermittent or uncertain", "#debb59"), 6: ("Persistent water in either period", "#2a72a9"),
    },
}
NO_DATA = ("Ward area without valid cells", "#b8c0ca")


def raster_spec(directory, layer):
    name = LAYER_FILES[layer]
    if layer == "Relative susceptibility":
        manifest = json.loads((directory / "results.json").read_bytes())
        if (manifest["protocol"] != "protocol-v2.1" or manifest["map"]["model"] != "xgboost"
                or manifest["benchmark"] != "BBMP 2020-21 vulnerable-point benchmark"
                or not manifest["result_status"].startswith("provisional:")):
            raise ValueError("Expected the provisional BBMP Protocol v2.1 map.")
        return directory / name, manifest["map"]["files"][name], 0

    manifest = json.loads((directory / "manifest.json").read_bytes())
    if (manifest["version"], manifest["status"]) != ("historical_change_v0.1", "provisional"):
        raise ValueError("Expected the saved provisional historical change maps.")
    return directory / name, manifest["outputs"][name], 255


@st.cache_data(show_spinner=False)
def check_raster(path, digest, stamp):
    if sha256(path) != digest:
        raise ValueError("The raster checksum differs from the saved run.")


@st.cache_data(show_spinner=False, max_entries=64)
def ward_image(directory, layer, geometry, stamp, digest, nodata):
    path = directory / LAYER_FILES[layer]
    check_raster(path, digest, stamp)
    palette = PALETTES[layer]
    with rasterio.open(path) as source:
        if (source.count != 1 or source.dtypes[0] != "uint8" or source.nodata != nodata
                or source.crs is None or tuple(source.transform)[:2] != (30.0, 0.0)
                or (source.transform.d, source.transform.e) != (0.0, -30.0)
                or not source.crs.is_projected or source.crs.linear_units != "metre"):
            raise ValueError("Expected a north-up, 30 m categorical raster.")
        projected = transform_geom("EPSG:4326", source.crs, geometry)
        try:
            window = geometry_window(source, [projected], boundless=True)
        except WindowError:
            return None
        if max(window.width, window.height) > 800:
            raise ValueError("The ward window exceeds the supported map size.")
        values = source.read(1, window=window, boundless=True, fill_value=nodata)
        inside = geometry_mask([projected], values.shape, source.window_transform(window), invert=True)
    codes = set(np.unique(values[inside]))
    if not codes - {nodata}:
        return None
    if codes - set(palette) - {nodata}:
        raise ValueError("The map contains an unknown class code.")

    lookup = np.zeros((256, 3), dtype=np.uint8)
    for code, (_, color) in {**palette, nodata: NO_DATA}.items():
        lookup[code] = list(bytes.fromhex(color[1:]))
    pixels = lookup[values]
    pixels[~inside] = (246, 248, 251)
    image = Image.fromarray(pixels)
    factor = max(1, min(12, 600 // max(image.size)))
    image = image.resize((image.width * factor, image.height * factor), Image.Resampling.NEAREST)
    content = BytesIO()
    image.save(content, format="PNG")
    return content.getvalue()


def show_ward_image(directory, layer, geometry):
    try:
        path, digest, nodata = raster_spec(directory, layer)
        info = path.stat()
        image = ward_image(directory, layer, geometry, (info.st_size, info.st_mtime_ns), digest, nodata)
    except FileNotFoundError:
        st.info("The original raster is unavailable in this checkout. Saved ward summaries remain available.")
        return
    except (OSError, KeyError, ValueError, rasterio.errors.RasterioError):
        st.warning("The raster failed the saved-run integrity checks. See the ward summaries for available results.")
        return
    if image is None:
        st.info("No valid map cells overlap this ward.")
        return
    map_col, legend = st.columns([3, 2])
    map_col.image(image, caption="North up · Original 30 m cells · Clipped to the display ward boundary",
                  width="content")
    for label, color in (*PALETTES[layer].values(), NO_DATA):
        legend.markdown(f'<span style="display:inline-block;width:1em;height:1em;background:{color};'
                        f'border:1px solid #768393"></span> {label}', unsafe_allow_html=True)
