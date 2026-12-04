"""TETHYS-AI presentation app: Bengaluru flood hotspot mapping (student GIS project).

    streamlit run app/tethys_app.py
"""

import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import altair as alt
import pandas as pd
import streamlit as st

from app import tethys_data as data

st.set_page_config(page_title="TETHYS-AI · Bengaluru Flood Hotspot Mapping", page_icon="🌧️", layout="wide")

CSS = f"""
<style>
#MainMenu, footer {{visibility: hidden;}}
header[data-testid="stHeader"] {{background: {data.NAVY};}}
header[data-testid="stHeader"] a, header[data-testid="stHeader"] span, header[data-testid="stHeader"] p {{color: #FFFFFF !important;}}
.block-container {{padding-top: 3.6rem; max-width: 1280px;}}
.tethys-banner {{background: linear-gradient(90deg, {data.NAVY} 0%, #1A4A8F 100%); color: #fff; padding: 22px 28px;
  border-radius: 6px; margin-bottom: 18px;}}
.tethys-banner h1 {{color: #fff; font-size: 1.75rem; margin: 0; font-weight: 700;}}
.tethys-banner p {{color: #DCE6F5; margin: 4px 0 0 0; font-size: 0.98rem;}}
.city-logo {{position: fixed; top: 3px; right: 20px; width: 55px; height: 55px; z-index: 1000002; pointer-events: none;}}
.stat-card {{background: #fff; border: 1px solid #D7DFEA; border-top: 4px solid {data.NAVY}; border-radius: 6px;
  padding: 16px 18px; text-align: center; height: 100%;}}
.stat-card .num {{font-size: 1.9rem; font-weight: 700; color: {data.NAVY};}}
.stat-card .lbl {{font-size: 0.86rem; color: #4A5A73;}}
.step {{background: #F1F4F9; border-radius: 6px; padding: 14px 16px; height: 100%; border: 1px solid #D7DFEA;}}
.step b {{color: {data.NAVY};}}
.note {{background: #FFF8E6; border-left: 4px solid #E0A100; padding: 10px 14px; border-radius: 4px; font-size: 0.9rem;}}
.section-title {{color: {data.NAVY}; font-weight: 700; font-size: 1.25rem; margin: 18px 0 6px 0;
  border-bottom: 2px solid #D7DFEA; padding-bottom: 4px;}}
.tethys-footer {{margin-top: 36px; padding: 14px 0; border-top: 1px solid #D7DFEA; color: #6B7A90; font-size: 0.8rem;}}
div.stButton > button, div.stDownloadButton > button {{background: {data.NAVY}; color: #fff; border-radius: 4px; border: none;}}
div.stButton > button:hover, div.stDownloadButton > button:hover {{background: #1A4A8F; color: #fff;}}
</style>
"""
def banner(subtitle):
    st.markdown(CSS, unsafe_allow_html=True)
    logo = base64.b64encode(data.city_logo_png(data.stamp(data.WARDS / "ward_inputs.geojson"))).decode()
    st.markdown(f'<img class="city-logo" alt="Map of Bengaluru" src="data:image/png;base64,{logo}">', unsafe_allow_html=True)
    st.markdown(f'<div class="tethys-banner"><h1>TETHYS-AI · Bengaluru Flood Hotspot Mapping</h1>'
                f'<p>{subtitle}</p></div>', unsafe_allow_html=True)


def section(title):
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)


def footer():
    st.markdown('<div class="tethys-footer">TETHYS-AI · GIS course project, Bengaluru · Data: Copernicus, Google Earth Engine '
                '(CHIRPS, JRC, Dynamic World, Open Buildings, MERIT, OpenLandMap), ESA WorldCover, OpenStreetMap, '
                'WorldPop, GBA ward boundaries, BBMP/KSNDMC lists · See “About & Data” for sources.</div>',
                unsafe_allow_html=True)


def cards(items):
    for col, (num, lbl) in zip(st.columns(len(items)), items):
        col.markdown(f'<div class="stat-card"><div class="num">{num}</div><div class="lbl">{lbl}</div></div>',
                     unsafe_allow_html=True)


def load():
    wards = data.ward_table((data.stamp(data.WARDS / "ward_inputs.parquet"), data.stamp(data.V04 / "ward_susceptibility.csv")))
    sites = data.flood_sites(data.stamp(data.INVENTORY))
    result_files = (data.V03_RESULTS, data.V04 / "results.json", data.V04 / "results_unet.json")
    scores, groups, counts = data.results(tuple(data.stamp(path) for path in result_files))
    return wards, sites, scores, groups, counts


# ---------------------------------------------------------------- pages
def home():
    banner("Mapping places in Bengaluru that resemble officially listed flood-vulnerable locations, using open GIS data")
    wards, sites, scores, _, counts = load()
    best = scores.set_index("model").loc["Random Forest"]
    cards([(f"{len(wards)}", "City wards analysed"), ("30 m", "Map grid across Bengaluru"),
           ("36", "Features for each place"), (f"{counts['rows']}", "Labelled places used to train"),
           (f"{best[data.BENCHMARK_AFTER]:.0f}/100", "Random Forest test score (AUC)")])
    section("What this project does")
    st.markdown(
        "Bengaluru floods often, but there are few public records of **exactly where** floods happen. "
        "Government bodies (BBMP and KSNDMC) publish lists of **flood-vulnerable places**. "
        "We collected open map data for the whole city, taught computer models to recognise what these listed "
        "places have in common, and produced a **city map and ward summaries** of places with similar conditions.")
    section("How it works")
    steps = [("1 · Collect", "Satellite, terrain, rainfall, soil, lake-history and building data from open sources and Google Earth Engine."),
             ("2 · Align", "Put every layer on the same 30 m grid over Bengaluru, so each place has 36 features."),
             ("3 · Learn & test", "Train five models on listed places versus ordinary places, then test them on parts of the city they never saw."),
             ("4 · Map & report", "Score every 30 m square, summarise by ward, and show it here.")]
    for col, (t, d) in zip(st.columns(4), steps):
        col.markdown(f'<div class="step"><b>{t}</b><br>{d}</div>', unsafe_allow_html=True)
    section("Key findings")
    a, b = st.columns([3, 2], gap="large")
    with a:
        st.markdown(
            f"- Adding Google Earth Engine data raised Random Forest's test score (AUC × 100) from "
            f"**{best[data.BENCHMARK_BEFORE]:.0f} to {best[data.BENCHMARK_AFTER]:.0f}** out of 100.\n"
            "- **Terrain gave the largest gain:** listed places tend to be in low ground and valleys, where water collects.\n"
            "- Soil and water history also gave clear gains.")
    with b:
        st.image(data.risk_city_png(data.stamp(data.V04 / "susceptibility_class.tif"), False), width="stretch")
        st.caption("City map preview · see the Risk Map page")
    footer()


def risk_map():
    banner("Which parts of the city most resemble listed flood-vulnerable places?")
    wards, sites, _, _, counts = load()
    view = st.radio("View", ("Detailed 30 m map", "Ward summary map"), horizontal=True)
    left, right = st.columns([3, 2], gap="large")
    with left:
        if view == "Detailed 30 m map":
            show = st.toggle("Show documented flood reports (2022–2024)", value=True)
            st.image(data.risk_city_png(data.stamp(data.V04 / "susceptibility_class.tif"), show), width="stretch")
            st.caption("High = top 10% of city squares, Medium = next 20%, Low = the rest. Grey lines are ward boundaries.")
        else:
            shapes = data.ward_geojson_simplified(data.stamp(data.WARDS / "ward_inputs.geojson"))
            values = [{"type": "Feature", "geometry": shapes[r.ward_key],
                       "properties": {"ward": r.label, "high": r.high_class_share, "pop": r.population_estimate_2025_on_valid_support}}
                      for r in wards.itertuples()]
            base = alt.Chart(alt.Data(values=values)).mark_geoshape(stroke="white", strokeWidth=0.4).encode(
                color=alt.Color("properties.high:Q", title="Share of ward in High",
                                scale=alt.Scale(scheme="orangered"), legend=alt.Legend(format=".0%")),
                tooltip=[alt.Tooltip("properties.ward:N", title="Ward"),
                         alt.Tooltip("properties.high:Q", title="Share in High", format=".1%"),
                         alt.Tooltip("properties.pop:Q", title="Population (2025 est.)", format=",.0f")])
            pts = alt.Chart(sites).mark_circle(size=70, color=data.NAVY, stroke="white", strokeWidth=1).encode(
                longitude="lon:Q", latitude="lat:Q",
                tooltip=[alt.Tooltip("site:N", title="Flood report"), alt.Tooltip("dates:N", title="Dates"),
                         alt.Tooltip("note:N", title="Note")])
            st.altair_chart((base + pts).project(type="mercator").properties(height=620), width="stretch")
            st.caption("Hover over a ward for details. Dots are documented flood reports (2022–2024).")
    with right:
        section("Wards with the largest High share")
        top = wards.sort_values("high_class_share", ascending=False).head(10)
        st.dataframe(pd.DataFrame({"Ward": top.label, "Share in High": (top.high_class_share * 100).round(1).astype(str) + "%"}),
                     hide_index=True, width="stretch")
        section("How to read this map")
        st.markdown(
            "- **Red (High):** places that share the most conditions with listed flood-vulnerable spots. "
            "A good place to look first. This is the top 10% of the city.\n"
            "- **Orange (Medium):** places that share many of these conditions. This is the next 20%.\n"
            "- **Green (Low):** places that share fewer of these conditions.\n"
            "- **Blue dots:** documented flood reports from 2022–2024.")
        st.markdown("The comparison uses 36 features, such as terrain, water history, soil and buildings, "
                    "learned from places on BBMP's and KSNDMC's vulnerable lists.")
        st.markdown(f"**Model:** Random Forest, trained on {counts['rows']} places "
                    "(184 listed, 552 ordinary places nearby). **Period:** 2015–2021 data.")
    footer()


def ward_explorer():
    banner("Look up and compare wards")
    wards, sites, *_ = load()
    corp = st.selectbox("Corporation", ["All", *sorted(wards.corporation.unique())])
    pool = wards if corp == "All" else wards[wards.corporation == corp]
    ranked = pool.sort_values("high_class_share", ascending=False)
    picks = st.multiselect("Choose up to 4 wards", ranked.ward_key.tolist(), default=ranked.ward_key.tolist()[:2],
                           max_selections=4, format_func=lambda k: wards.set_index("ward_key").label[k])
    if not picks:
        st.info("Choose at least one ward.")
        footer()
        return
    sel = wards.set_index("ward_key").loc[picks]
    section("Comparison")
    table = pd.DataFrame({
        "Ward": sel.label,
        "Area (km²)": sel.ward_area_km2.round(2),
        "Population, 2025 est.": sel.population_estimate_2025_on_valid_support.round(-2).map("{:,.0f}".format),
        "Share of ward in High": (sel.high_class_share * 100).round(1).astype(str) + "%",
        "City rank (by High share)": [f"{int((wards.high_class_share > v).sum()) + 1} of {len(wards)}" for v in sel.high_class_share],
        "Documented flood-report sites": sel.known_reviewed_flood_sites.astype(int),
        "Groundwater": sel.unit_category.fillna("Unknown") + " (city-wide)",
    })
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("Download comparison (CSV)", table.to_csv(index=False).encode("utf-8"),
                       "tethys_ward_comparison.csv", "text/csv")
    section("Ward maps (30 m squares)")
    for col, key in zip(st.columns(len(picks)), picks):
        col.image(data.ward_risk_png(key, data.stamp(data.V04 / "susceptibility_class.tif")), width=280)
        col.caption(wards.set_index("ward_key").label[key])
    st.markdown(" ".join(f'<span style="display:inline-block;width:12px;height:12px;background:{c};border:1px solid #889"></span> {n} &nbsp;'
                         for n, c in (v for k, v in sorted(data.RISK.items(), reverse=True))), unsafe_allow_html=True)
    footer()


def map_layers():
    banner("The map data behind the model")
    tab_now, tab_hist = st.tabs(["Map layers", "Lakes and urban growth, 1990s → 2020s"])
    with tab_now:
        group = st.selectbox("Topic", list(data.LAYERS))
        options = data.LAYERS[group]
        choice = st.radio("Layer", [o[1] for o in options], horizontal=True)
        spec, title, unit, cmap, source = next(o for o in options if o[1] == choice)
        left, right = st.columns([3, 2], gap="large")
        file = data.GEE / f"{spec.split(':')[1]}.tif" if spec.startswith("gee:") else data.STACK / "predictors_30m.tif"
        left.image(data.layer_png(spec, title, unit, cmap, data.stamp(file)), width="stretch")
        with right:
            section(title)
            st.markdown(f"**Source:** {source}")
            st.markdown('<div class="note">Coarse layers (rainfall, soil) change only every few kilometres, so neighbouring '
                        "squares share one value. They are shown on the 30 m grid.</div>",
                        unsafe_allow_html=True)
    with tab_hist:
        layer = st.radio("Change map", list(data.HISTORY_LAYERS), horizontal=True)
        left, right = st.columns([3, 2], gap="large")
        left.image(data.history_png(layer, data.stamp(data.HISTORY / data.HISTORY_LAYERS[layer][0])), width="stretch")
        with right:
            section("Landsat, Jan–Mar 1988–1992 vs 2023–2025")
            st.markdown("- Mapped open water: **25.5 km² → 19.1 km²** (persistent water)\n"
                        "- Mapped built-up land: **258 km² → 678 km²** (persistent built-up)")
            st.markdown('<div class="note">Agreement with other satellite maps: water 95% (2023–25, vs ESA WorldCover); built-up 92% (1988–92) '
                        'and 97% (2023–25). “Water lost” can include lakes '
                        "now covered by weeds, so it does not prove a lake was destroyed or encroached.</div>",
                        unsafe_allow_html=True)
    footer()


def results_page():
    banner("How well do the models work?")
    _, _, scores, groups, counts = load()
    section("Test scores before and after adding Google Earth Engine data")
    long = scores.melt("model", var_name="Version", value_name="Score")
    order = [data.BENCHMARK_BEFORE, data.BENCHMARK_AFTER]
    y = alt.Y("model:N", title=None, sort=list(scores.model), axis=alt.Axis(labelLimit=260, labelFontSize=13))
    x = alt.X("Score:Q", title="Test score out of 100", scale=alt.Scale(domain=[45, 80]))
    line = alt.Chart(scores).mark_rule(color="#9FB3D1", strokeWidth=3).encode(
        y=y, x=alt.X(f"{data.BENCHMARK_BEFORE}:Q", scale=alt.Scale(domain=[45, 80])),
        x2=f"{data.BENCHMARK_AFTER}:Q")
    dots = alt.Chart(long).mark_circle(size=220, opacity=1).encode(
        y=y, x=x, color=alt.Color("Version:N", sort=order, scale=alt.Scale(domain=order, range=["#A9BCD8", data.NAVY]),
                                  legend=alt.Legend(orient="top", title=None, labelFontSize=13)),
        tooltip=["model", "Version", "Score"])
    after = alt.Chart(long[long.Version == order[1]]).mark_text(dy=-16, fontSize=12, fontWeight="bold", color=data.NAVY).encode(
        y=y, x=x, text=alt.Text("Score:Q", format=".0f"))
    rule = alt.Chart(pd.DataFrame({"x": [50]})).mark_rule(strokeDash=[4, 4], color="#888").encode(
        x=alt.X("x:Q", scale=alt.Scale(domain=[45, 80])))
    st.altair_chart((rule + line + dots + after).resolve_scale(x="shared").properties(height=340), width="stretch")
    st.caption("Score = ROC-AUC × 100, averaged over six areas of the city that the model did not see while learning.")
    left, right = st.columns(2, gap="large")
    with left:
        section("Which data helped most? (Random Forest)")
        g = alt.Chart(groups).encode(y=alt.Y("group:N", sort=list(groups.group), title=None,
                                             axis=alt.Axis(labelLimit=260, labelFontSize=12)))
        bars = g.mark_bar(color=data.NAVY).encode(x=alt.X("change:Q", title="Change in score when this group is added"))
        err = g.mark_rule(color="#C62828").encode(x="low:Q", x2="high:Q")
        st.altair_chart((bars + err).properties(height=260), width="stretch")
        st.caption("Red lines show the uncertainty range. Where a line crosses 0, the gain may be chance.")
    with right:
        section("What the results mean")
        st.markdown(
            "Adding Google Earth Engine data helped the classic models recognise listed flood-vulnerable places better."
            "\n\n"
            "- **Random Forest, Logistic regression and XGBoost performed similarly** (73, 71 and 70 out of 100); "
            "the differences between them are within the uncertainty. We use Random Forest to draw the city map.\n"
            "- All three clearly beat the two deep-learning models (U-Net and FT-Transformer).\n"
            "- **Terrain gave the largest gain,** about 5.5 points for Random Forest. "
            "Low-lying land is where water naturally collects.\n"
            "- **Soil** (about 4) and **water history** (about 2.5) also gave clear gains. Gains are not additive.\n"
            "- **On the map,** high areas mostly follow valleys and low ground.")
    footer()


def about():
    banner("Data sources and method")
    section("Data sources")
    st.dataframe(pd.DataFrame([
        ("Vulnerable places (labels)", "BBMP Storm Water Drain dept. 2020–21 list; KSNDMC 2018 list", "Points"),
        ("Elevation (context map only, not a model input)", "Copernicus GLO-30", "30 m"),
        ("Drain distances", "2022 stormwater-drain map", "Vector"),
        ("Greenness, built-up and water signals", "Sentinel-2 (2019–2021), ESA WorldCover 2021", "10–30 m"),
        ("Height above stream, landforms", "MERIT Hydro, ALOS (Google Earth Engine)", "90–270 m"),
        ("Rainfall 2015–2021", "CHIRPS v3, NASA IMERG (Google Earth Engine); KSNDMC taluk rainfall", "5–11 km"),
        ("Water history", "JRC Global Surface Water 1984–2021", "30 m"),
        ("Buildings and built-up", "Dynamic World, Open Buildings, GHSL, GAIA", "4–100 m"),
        ("Soil", "OpenLandMap (modelled)", "250 m"),
        ("Lake and built-up change", "Landsat 5/8/9, 1988–1992 and 2023–2025", "30 m"),
        ("Wards and population", "GBA 2025 wards (369); WorldPop 2025", "Polygons; 100 m"),
        ("Documented flood reports", "Dated news and police reports, 2022–2024 (14 sites)", "Points"),
    ], columns=["What", "Source", "Detail"]), hide_index=True, width="stretch", height="content")
    section("Method in brief")
    st.markdown("All layers were placed on one 30 m grid (UTM zone 43N). Each place gets the average of each layer within 100 m. "
                "Models were trained on 184 listed places and 552 nearby ordinary places, and tested on six separate areas "
                "of the city with a 1.2 km gap, so a model is never tested on an area it learned from.")
    section("Team and disclaimer")
    st.markdown("TETHYS-AI · Geographical Information System course project. This is **not an official government service**, "
                "and no government logo or endorsement is implied. Official list locations are not displayed.")
    footer()


pages = [st.Page(home, title="Home", icon=":material/home:", default=True),
         st.Page(risk_map, title="Risk Map", icon=":material/map:", url_path="risk-map"),
         st.Page(ward_explorer, title="Wards", icon=":material/location_city:", url_path="wards"),
         st.Page(map_layers, title="Map Layers", icon=":material/layers:", url_path="layers"),
         st.Page(results_page, title="Results", icon=":material/bar_chart:", url_path="results"),
         st.Page(about, title="About & Data", icon=":material/info:", url_path="about")]
st.navigation(pages, position="top").run()
