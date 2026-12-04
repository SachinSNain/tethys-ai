"""Data loading and map pictures for the TETHYS-AI presentation app (app/tethys_app.py)."""

from io import BytesIO
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch
import numpy as np
import pandas as pd
from PIL import Image
from pyproj import Transformer
import rasterio
from rasterio.features import geometry_mask, geometry_window
from rasterio.warp import transform_geom
import shapely
from shapely.geometry import shape
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
V04 = ROOT / "runs/benchmark_2015_2021/v0.4"
V03_RESULTS = ROOT / "runs/benchmark_2015_2021/v0.3/results.json"
WARDS = ROOT / "runs/ward_analysis/v0.3"
SCREENING = ROOT / "runs/ward_screening/v0.1/ward_screening.csv"
HISTORY = ROOT / "runs/historical_change/v0.1"
GEE = ROOT / "data/raw/gee_2015_2021/v0.1"
STACK = ROOT / "runs/phase2/v0.3"
INVENTORY = ROOT / "data/interim/flood_inventory.json"

NAVY = "#0B2C5F"
BENCHMARK_BEFORE = "Before (9 features)"
BENCHMARK_AFTER = "After (36 features)"
RISK = {1: ("Low", "#DCEBD5"), 2: ("Medium", "#F4A65A"), 3: ("High", "#C62828")}
MODEL_NAMES = {"random_forest": "Random Forest", "logistic_regression": "Logistic regression",
               "xgboost": "XGBoost", "hydro_unet": "U-Net (deep learning)", "ft_transformer": "FT-Transformer (deep learning)"}
GROUP_NAMES = {"terrain": "Terrain (height above stream, landform)", "soil": "Soil", "urban": "Buildings and built-up area",
               "water": "Lakes and water history", "chirps": "Rainfall (CHIRPS)", "imerg": "Rainfall (IMERG)"}

# Plain-language map layers: (file, title, unit, colour map, source note)
LAYERS = {
    "Terrain": [
        ("stack:elevation", "Elevation (context only)", "metres above sea level", "terrain", "Copernicus GLO-30 elevation, 30 m. Shown for context; not one of the 36 model features"),
        ("gee:merit_hand_m", "Height above the nearest stream", "metres", "YlGnBu_r", "MERIT Hydro, about 90 m"),
        ("gee:alos_mtpi", "Hollows (low) and ridges (high)", "relative index", "RdBu", "ALOS landform index, 270 m"),
    ],
    "Rainfall 2015–2021": [
        ("gee:chirps_annual_rain_mm", "Average yearly rainfall", "mm per year", "Blues", "CHIRPS v3 satellite rainfall, about 5.5 km"),
        ("gee:chirps_max_day_rain_mm", "Average wettest day each year", "mm in one day", "PuBu", "CHIRPS v3 satellite rainfall, about 5.5 km"),
    ],
    "Lakes and water history": [
        ("gee:jrc_occurrence_pct", "How often water was seen, 1984–2021", "% of observations", "Blues", "JRC Global Surface Water, 30 m"),
        ("gee:jrc_distance_to_lost_water_m", "Distance to water that has disappeared", "metres", "magma", "JRC Global Surface Water, 30 m"),
    ],
    "Buildings and built-up area": [
        ("gee:dw_built_prob", "How built-up the land is", "probability, 2016–2021", "Greys", "Google Dynamic World, 10 m"),
        ("gee:openbuildings_height_m_2021", "Average building height", "metres, 2021", "inferno_r", "Google Open Buildings, about 4 m"),
    ],
    "Soil": [
        ("gee:soil_clay_pct_0cm", "Clay in the topsoil", "% by weight", "YlOrBr", "OpenLandMap, 250 m (modelled)"),
        ("gee:soil_sand_pct_0cm", "Sand in the topsoil", "% by weight", "YlOrBr", "OpenLandMap, 250 m (modelled)"),
    ],
}
HISTORY_LAYERS = {
    "Open-water change": ("water_change.tif", {
        1: ("Water in both periods", "#184C91"), 2: ("New water", "#4EAAD0"),
        3: ("Water lost, now built-up", "#CF532F"), 4: ("Water lost, other cover now", "#A07A46"),
        5: ("Uncertain", "#B9A9D0"), 6: ("Never water", "#F1EFE6")}),
    "Built-up change": ("built_change.tif", {
        1: ("Built-up in both periods", "#81534D"), 2: ("Newly built-up", "#D65B38"),
        3: ("Built-up to open (needs review)", "#9365A2"), 4: ("Never built-up", "#E3EADB"),
        5: ("Uncertain", "#E6CC85"), 6: ("Water in either period", "#2A72A9")}),
}


def stamp(path):
    info = Path(path).stat()
    return info.st_size, info.st_mtime_ns


@st.cache_data(show_spinner=False)
def ward_table(_stamps):
    wards = pd.read_parquet(WARDS / "ward_inputs.parquet")
    risk = pd.read_csv(V04 / "ward_susceptibility.csv")[["ward_key", "mean_relative_score", "high_class_share", "scored_cells"]]
    gw = pd.read_csv(SCREENING)[["ward_key", "unit_category", "groundwater_status"]]
    table = wards.merge(risk, on="ward_key", how="left", validate="1:1").merge(gw, on="ward_key", how="left", validate="1:1")
    table["label"] = table.ward_name_source + " · " + table.corporation + " ward " + table.ward_id.astype(str)
    return table


@st.cache_data(show_spinner=False)
def ward_shapes(_stamp):
    features = json.loads((WARDS / "ward_inputs.geojson").read_text(encoding="utf-8"))["features"]
    return {f["properties"]["ward_key"]: f["geometry"] for f in features}


@st.cache_data(show_spinner=False)
def ward_geojson_simplified(_stamp):
    from shapely import orient_polygons  # Vega needs clockwise outer rings, or each ward fills the whole world
    out = {}
    for key, geom in ward_shapes(_stamp).items():
        out[key] = orient_polygons(shape(geom).simplify(0.0002, preserve_topology=True), exterior_cw=True).__geo_interface__
    return out


@st.cache_data(show_spinner=False)
def flood_sites(_stamp):
    rows = {}
    for o in json.loads(INVENTORY.read_text(encoding="utf-8"))["observations"]:
        if o["benchmark_status"] != "pending_benchmark_freeze":
            continue
        r = rows.setdefault(o["site_id"], {"site": o["place"], "lon": o["longitude"], "lat": o["latitude"], "dates": []})
        r["dates"].append(o["event_date_ist"])
    sites = pd.DataFrame(rows.values())
    sites["dates"] = sites.dates.map(lambda d: ", ".join(sorted(set(d))))
    sites["reports"] = sites.dates.str.count(",") + 1
    sites["note"] = np.where(sites.site.str.contains("Marathahalli", case=False), "Exact location uncertain", "")
    return sites


@st.cache_data(show_spinner=False)
def results(stamps):
    v04 = json.loads((V04 / "results.json").read_text(encoding="utf-8"))
    unet = json.loads((V04 / "results_unet.json").read_text(encoding="utf-8"))
    v03 = json.loads(V03_RESULTS.read_text(encoding="utf-8"))
    rows = []
    for model in ("random_forest", "logistic_regression", "xgboost", "hydro_unet", "ft_transformer"):
        before = v03["scores"][model]["auc"]
        after = (unet["scores"]["plus_all_gee__hydro_unet"]["auc"] if model == "hydro_unet"
                 else v04["scores"][f"plus_all_gee__{model}"]["auc"])
        rows.append({"model": MODEL_NAMES[model], BENCHMARK_BEFORE: round(before * 100, 1),
                     BENCHMARK_AFTER: round(after * 100, 1)})
    groups = []
    for g, label in GROUP_NAMES.items():
        d = v04["paired_differences_from_v0.3_features"][f"plus_{g}__random_forest"]
        groups.append({"group": label, "change": round(d["auc"] * 100, 1),
                       "low": round(d["auc_95ci"][0] * 100, 1), "high": round(d["auc_95ci"][1] * 100, 1)})
    return pd.DataFrame(rows), pd.DataFrame(groups).sort_values("change", ascending=False), v04["counts"]


def _layer_array(spec):
    kind, name = spec.split(":", 1)
    if kind == "gee":
        path = GEE / f"{name}.tif"
        with rasterio.open(path) as s:
            a = s.read(1).astype("float32")
            a[a == s.nodata] = np.nan
            return a, s.transform, s.bounds
    with rasterio.open(STACK / "predictors_30m.tif") as s:
        names = json.loads((STACK / "feature_manifest.json").read_text(encoding="utf-8"))["feature_names"]
        a = s.read(names.index(name) + 1).astype("float32")
        if s.nodata is not None:
            a[a == s.nodata] = np.nan
        transform, bounds = s.transform, s.bounds
    with rasterio.open(STACK / "valid_mask_30m.tif") as m:
        a[m.read(1) != 1] = np.nan
    return a, transform, bounds


def _ward_lines(ax, crs="EPSG:32643"):
    to = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    for geom in ward_shapes(stamp(WARDS / "ward_inputs.geojson")).values():
        polys = shape(geom).geoms if geom["type"] == "MultiPolygon" else [shape(geom)]
        for p in polys:
            x, y = to.transform(*p.exterior.xy)
            ax.plot(x, y, color="#33415C", linewidth=0.25, alpha=0.6)


def _png(fig):
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


@st.cache_data(show_spinner=False)
def risk_city_png(_stamp, show_sites):
    with rasterio.open(V04 / "susceptibility_class.tif") as s:
        c, b = s.read(1), s.bounds
    cmap = ListedColormap(["#FFFFFF"] + [RISK[k][1] for k in (1, 2, 3)])
    fig, ax = plt.subplots(figsize=(8, 8))
    ax.imshow(c, cmap=cmap, norm=BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], 4), interpolation="nearest",
              extent=(b.left, b.right, b.bottom, b.top))
    _ward_lines(ax)
    handles = [Patch(color=RISK[k][1], label=f"{RISK[k][0]}") for k in (3, 2, 1)]
    if show_sites:
        sites = flood_sites(stamp(INVENTORY))
        x, y = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True).transform(sites.lon.values, sites.lat.values)
        ax.scatter(x, y, s=46, marker="o", facecolor=NAVY, edgecolor="white", linewidth=1.2, zorder=5)
        handles.append(plt.Line2D([], [], marker="o", color="w", markerfacecolor=NAVY, markersize=8, label="Documented flood report"))
    ax.legend(handles=handles, loc="lower left", frameon=True, fontsize=9)
    ax.set_axis_off()
    _scale_bar(ax, b)
    return _png(fig)


def _scale_bar(ax, b, km=5):
    x0, y0 = b.right - km * 1000 - 1500, b.bottom + 1500
    ax.plot([x0, x0 + km * 1000], [y0, y0], color="#1B2A41", linewidth=3)
    ax.text(x0 + km * 500, y0 + 500, f"{km} km", ha="center", fontsize=8, color="#1B2A41")
    ax.annotate("N", xy=(b.right - 1500, b.top - 2500), xytext=(b.right - 1500, b.top - 5500), ha="center",
                arrowprops=dict(arrowstyle="-|>", color="#1B2A41"), fontsize=10, color="#1B2A41")


@st.cache_data(show_spinner=False)
def layer_png(spec, title, unit, cmap, _stamp):
    a, _t, b = _layer_array(spec)
    lo, hi = np.nanpercentile(a, [2, 98])
    fig, ax = plt.subplots(figsize=(8, 8))
    im = ax.imshow(a, cmap=cmap, vmin=lo, vmax=hi, interpolation="nearest", extent=(b.left, b.right, b.bottom, b.top))
    _ward_lines(ax)
    ax.set_axis_off()
    _scale_bar(ax, b)
    bar = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    bar.set_label(unit)
    return _png(fig)


@st.cache_data(show_spinner=False)
def history_png(layer, _stamp):
    name, palette = HISTORY_LAYERS[layer]
    with rasterio.open(HISTORY / name) as s:
        c, b, nodata = s.read(1), s.bounds, s.nodata
    lookup = np.full((256, 3), 255, dtype=np.uint8)
    for code, (_, color) in palette.items():
        lookup[code] = list(bytes.fromhex(color[1:]))
    fig, ax = plt.subplots(figsize=(8, 8))
    ax.imshow(lookup[c], interpolation="nearest", extent=(b.left, b.right, b.bottom, b.top))
    _ward_lines(ax)
    ax.legend(handles=[Patch(color=col, label=lab) for lab, col in palette.values()], loc="lower left", fontsize=8)
    ax.set_axis_off()
    _scale_bar(ax, b)
    return _png(fig)


@st.cache_data(show_spinner=False, max_entries=32)
def ward_risk_png(key, _stamp):
    geometry = ward_shapes(stamp(WARDS / "ward_inputs.geojson"))[key]
    with rasterio.open(V04 / "susceptibility_class.tif") as s:
        projected = transform_geom("EPSG:4326", s.crs, geometry)
        window = geometry_window(s, [projected], pad_x=2, pad_y=2)
        values = s.read(1, window=window, boundless=True, fill_value=0)
        inside = geometry_mask([projected], values.shape, s.window_transform(window), invert=True)
    lookup = np.zeros((256, 3), dtype=np.uint8)
    lookup[0] = (200, 206, 214)
    for code, (_, color) in RISK.items():
        lookup[code] = list(bytes.fromhex(color[1:]))
    pixels = lookup[values]
    pixels[~inside] = (255, 255, 255)
    image = Image.fromarray(pixels)
    factor = max(1, min(12, 420 // max(image.size)))
    image = image.resize((image.width * factor, image.height * factor), Image.Resampling.NEAREST)
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


@st.cache_data(show_spinner=False)
def city_logo_png(_stamp):
    """Round map of Bengaluru (the five corporations, from ward boundaries) for the top-right corner."""
    to = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    features = json.loads((WARDS / "ward_inputs.geojson").read_text(encoding="utf-8"))["features"]
    groups = {}
    for f in features:
        g = shapely.transform(shape(f["geometry"]), lambda c: np.column_stack(to.transform(c[:, 0], c[:, 1])))
        groups.setdefault(f["properties"]["corporation"], []).append(shapely.make_valid(g))
    areas = [shapely.union_all(v).buffer(40).buffer(-40).simplify(120) for _, v in sorted(groups.items())]
    city = shapely.union_all(areas)
    minx, miny, maxx, maxy = city.bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    radius = max(maxx - minx, maxy - miny) / 2
    fig = plt.figure(figsize=(2, 2), dpi=150)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.add_patch(plt.Circle((cx, cy), radius * 1.23, facecolor="#FFFFFF", edgecolor="#6FA8EC", linewidth=8))
    for area, colour in zip(areas, ("#0B2C5F", "#2A6BB8", "#174A8C", "#4A8AD4", "#1F5AA0")):
        for part in getattr(area, "geoms", [area]):
            if part.geom_type == "Polygon":
                ax.fill(*part.exterior.xy, facecolor=colour, edgecolor="#FFFFFF", linewidth=1.4)
    ax.set_xlim(cx - radius * 1.30, cx + radius * 1.30)
    ax.set_ylim(cy - radius * 1.30, cy + radius * 1.30)
    ax.set_aspect("equal")
    ax.set_axis_off()
    buf = BytesIO()
    fig.savefig(buf, format="png", transparent=True)
    plt.close(fig)
    return buf.getvalue()
