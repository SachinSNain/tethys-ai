"""Explore the provisional ward reporting products locally."""

import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from urllib.parse import urlsplit

import altair as alt
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from shapely import orient_polygons
from shapely.geometry import mapping, shape
import streamlit as st

from app.ward_assistant import ask
from app.ward_maps import show_ward_image
from app.ward_report import BOUNDARY_SOURCE, LANDSAT_SOURCE, build_ward_pdf, historical_metrics


ROOT = Path(__file__).resolve().parents[1]
WARD_RUN = ROOT / "runs/ward_analysis/v0.3"
SCREENING_RUN = ROOT / "runs/ward_screening/v0.1"
PROTOCOL_RUN = ROOT / "runs/protocol_v2/v0.2"
HISTORY_RUN = ROOT / "runs/historical_change/v0.1"
CHANGE_RUN = ROOT / "runs/ward_change/v0.1"
POPULATION = "population_estimate_2025_on_valid_support"
COVERED_POPULATION = "population_estimate_2025_inside_valid_predictor_area"
VALID_SHARE = "predictor_valid_fraction_of_ward"
EXTENT_SHARE = "predictor_extent_fraction_of_ward"
COVERAGE = ("Fully inside grid", "Partly inside grid", "Outside grid")
LAYERS = ("Relative susceptibility", "Predictor coverage")
COLORS = ("#14766F", "#DD9B42", "#B9C4CC")


def matches_hash(name, payload, recorded):
    """Check a file hash. Text files may use LF or CRLF, because Git changes line endings between systems."""
    versions = [payload]
    if Path(name).suffix in {".json", ".geojson", ".csv"}:
        lf = payload.replace(b"\r\n", b"\n")
        versions += [lf, lf.replace(b"\n", b"\r\n")]
    return recorded in {sha256(version).hexdigest() for version in versions}


@st.cache_data(show_spinner=False)
def load_ward_run(directory, expected_files):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    if (manifest.get("data_status"), manifest.get("release_status")) != ("real", "provisional"):
        raise ValueError("Expected a real, provisional ward run.")
    payloads = {}
    for name in ("ward_inputs.parquet", "ward_inputs.geojson"):
        payload = (directory / name).read_bytes()
        if not matches_hash(name, payload, manifest["output_sha256"][name]):
            raise ValueError(f"Checksum mismatch for {name}. Rebuild the ward outputs.")
        payloads[name] = payload

    table = pq.read_table(pa.BufferReader(payloads["ward_inputs.parquet"]))
    metadata = table.schema.metadata or {}
    for key in ("version", "data_status", "release_status", "benchmark_status"):
        if metadata.get(key.encode()) != manifest[key].encode():
            raise ValueError(f"Manifest and Parquet disagree on {key}.")
    wards = {row["ward_key"]: row for row in table.to_pylist()}
    features = json.loads(payloads["ward_inputs.geojson"])["features"]
    if (len(wards) != table.num_rows or len(wards) != len(features) or len(wards) != manifest["wards"]
            or set(wards) != {f["properties"]["ward_key"] for f in features}):
        raise ValueError("The ward table and geometry do not match.")

    simplified = {}
    for feature in features:
        key = feature["properties"]["ward_key"]
        polygon = orient_polygons(
            shape(feature["geometry"]).simplify(0.00005, preserve_topology=True), exterior_cw=True,
        )
        simplified[key] = {"type": "Feature", "geometry": mapping(polygon), "properties": {
            "ward": ward_label(wards[key]), "coverage": extent_label(wards[key][EXTENT_SHARE]),
            "valid_share": wards[key][VALID_SHARE],
        }}
    return manifest, wards, simplified


@st.cache_data(show_spinner=False)
def load_screening(directory, expected_keys, expected_files):
    """Load the ward screening table. Stop if it is missing, changed, or covers different wards."""
    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    payload = (directory / "ward_screening.csv").read_bytes()
    if not matches_hash("ward_screening.csv", payload, summary["output_sha256"]["ward_screening.csv"]):
        raise ValueError("Checksum mismatch for ward_screening.csv. Rebuild the ward screening.")
    table = pd.read_csv(directory / "ward_screening.csv", dtype={"ward_id": str})
    if len(table) != len(expected_keys) or set(table.ward_key) != set(expected_keys):
        raise ValueError("The screening table and ward table have different wards.")
    return summary, table.astype(object).where(table.notna(), None).set_index("ward_key").to_dict("index")


@st.cache_data(show_spinner=False)
def load_change(directory, expected_keys, expected_files):
    manifest = json.loads((directory / "manifest.json").read_bytes())
    if (manifest["version"], manifest["data_status"], manifest["release_status"]) != (
            "ward-change-v0.1", "real", "provisional"):
        raise ValueError("Expected the saved provisional ward change table.")
    payload = (directory / "ward_change.csv").read_bytes()
    if not matches_hash("ward_change.csv", payload, manifest["outputs"]["ward_change.csv"]):
        raise ValueError("The ward change table differs from the saved run.")
    table = pd.read_csv(StringIO(payload.decode("utf-8")), index_col="ward_key")
    if len(table) != len(expected_keys) or set(table.index) != set(expected_keys):
        raise ValueError("The change table and explorer have different wards.")
    return table.to_dict("index")


def screening_fields(row, eligible):
    """Text for the dashboard, Q&A and PDF, so they always show the same values."""
    ranked = row["screening_rank"] is not None
    return {
        "High-class share of scored area": percent(row["high_class_share"]),
        "Est. residents in high-class areas": people(row["exposed_population"]),
        "Screening rank": f"{int(row['screening_rank'])} of {eligible}" if ranked else "Not ranked",
        "Rank range across weights": f"{int(row['best_rank'])}–{int(row['worst_rank'])}" if ranked else "Not ranked",
        "Drain-cleaning ranking": "Needs drain evidence",
        "Recharge ranking": "Needs site evidence",
        "Groundwater evidence": (f"{row['unit_category']} (city-wide result, not ward-level)"
                                 if row["groundwater_status"] == "regional_evidence" else
                                 str(row["groundwater_status"]).replace("_", " ").capitalize()),
    }


def ward_label(row):
    return f"{row['ward_name_source']} · {row['corporation']} ward {row['ward_id']}"


def extent_label(fraction):
    if not fraction:
        return COVERAGE[2]
    return COVERAGE[0] if fraction >= 1 - 1e-8 else COVERAGE[1]


def percent(value):
    return f"{value:.1%}" if value is not None else "Unknown"


def people(value):
    return f"{value:,.0f}" if value is not None else "Unknown"


def ward_map(shapes, selected, visible, screening, layer):
    selected = set(selected)
    values = [{**shapes[key], "selected": key in selected, "high_share": screening[key]["high_class_share"],
               "residents": screening[key]["exposed_population"]} for key in visible]
    color = (alt.Color("high_share:Q", title="High-class share", scale=alt.Scale(scheme="yelloworangered"),
                       legend=alt.Legend(format=".0%")) if layer == LAYERS[0] else
             alt.Color("properties.coverage:N", title="Predictor extent", scale=alt.Scale(domain=COVERAGE, range=COLORS)))
    marked = "datum.selected === true"
    chart = alt.Chart(alt.Data(values=values)).mark_geoshape().encode(
        color=color,
        stroke=alt.condition(marked, alt.value("#212B39"), alt.value("#FFFFFF")),
        strokeWidth=alt.condition(marked, alt.value(2), alt.value(0.45)),
        tooltip=[
            alt.Tooltip("properties.ward:N", title="Ward"),
            alt.Tooltip("high_share:Q", title="High-class share", format=".1%"),
            alt.Tooltip("residents:Q", title="Est. residents in high-class areas", format=",.0f"),
            alt.Tooltip("properties.coverage:N", title="Grid extent"),
            alt.Tooltip("properties.valid_share:Q", title="Ward with valid predictors", format=".1%"),
        ],
    )
    st.altair_chart(chart.project(type="mercator").properties(height=460), width="stretch")


def comparison_rows(wards, selected, screening, eligible):
    return [{
        "Ward": ward_label(wards[key]),
        "Ward key": key,
        "Area (km²)": round(wards[key]["ward_area_km2"], 2),
        "Within predictor extent": percent(wards[key][EXTENT_SHARE]),
        "Ward with valid predictors": percent(wards[key][VALID_SHARE]),
        "Est. population in ward": people(wards[key][POPULATION]),
        "Est. population where predictors are valid": people(wards[key][COVERED_POPULATION]),
        "Ward with population data": percent(wards[key]["population_valid_fraction_of_ward"]),
        "Assigned reviewed sites": wards[key]["known_reviewed_flood_sites"],
        "Assigned reviewed site-events": wards[key]["known_reviewed_site_events"],
        **screening_fields(screening[key], eligible),
    } for key in selected]


def evidence_rows(manifest, wards, selected):
    assignments = manifest["reviewed_site_assignments"]
    evidence = []
    for row in assignments:
        candidates = set(row["candidate_ward_keys"]) & set(selected)
        if not candidates:
            continue
        evidence.append({
            "Site ID": row["site_id"],
            "Ward assignment": "Assigned" if row["ward_key"] else "Crosses a ward boundary",
            "Wards intersecting the reported location": ", ".join(ward_label(wards[k]) for k in row["candidate_ward_keys"]),
            "Event dates": ", ".join(row.get("observation_dates_ist", ())) or "Unknown",
            "Evidence IDs": ", ".join(row["evidence_ids"]),
        })
    return evidence


def show_evidence(evidence):
    st.subheader("Reviewed flood evidence")
    if evidence:
        st.dataframe(evidence, hide_index=True, width="stretch")
    else:
        st.info("No reviewed sites in the working inventory intersect the selected wards.")
    st.caption("Counts include sites assigned to one ward. A zero means there is no assigned record in this inventory.")


SCREENING_EXPORT = ("mean_relative_score", "high_class_share", "exposed_population", "exposed_population_share",
                    "eligible", "screening_score", "screening_rank", "best_rank", "worst_rank", "always_top_quarter",
                    "dual_stress_regional", "unit_category", "drain_cleaning_status", "recharge_status")


def export_csv(wards, selected, screening, version):
    merged = [{**wards[key], "groundwater_status": screening[key]["groundwater_status"],
               **{name: screening[key][name] for name in SCREENING_EXPORT}, "screening_version": version}
              for key in selected]
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=merged[0].keys())
    writer.writeheader()
    writer.writerows(merged)
    return stream.getvalue()


def evidence_source_links(manifest, inventory_path, sources_path):
    raw = inventory_path.read_bytes()
    if not matches_hash(inventory_path, raw, manifest["input_sha256"]["inventory"]):
        raise ValueError("The inventory has changed. Rebuild the ward outputs before exporting a report.")
    with sources_path.open(encoding="utf-8-sig", newline="") as handle:
        sources = {row["source_id"]: row["url_or_asset"] for row in csv.DictReader(handle)}
    ids = {evidence_id for assignment in manifest["reviewed_site_assignments"]
           for evidence_id in assignment["evidence_ids"]}
    links = {}
    for row in json.loads(raw)["observations"]:
        if row["evidence_id"] not in ids:
            continue
        for key in row["source_ids"]:
            url = sources.get(key, "")
            parsed = urlsplit(url)
            if parsed.scheme in ("https", "http") and parsed.netloc:
                links[row["evidence_id"]] = url
                break
    if ids - links.keys():
        raise ValueError("The source register is missing links for one or more reviewed observations.")
    return links


def show_template(answer):
    if answer.status in {"unsupported", "needs_ward"}:
        st.info(answer.message)
    else:
        st.markdown(f"**{answer.message}**")
        st.dataframe(answer.rows, hide_index=True, width="stretch")
    if answer.evidence:
        st.dataframe(answer.evidence, hide_index=True, width="stretch")
    for note in answer.notes:
        st.caption(note)
    if answer.sources:
        citations = [f"[{source.label}](<{source.url}>)" if source.url else source.label
                     for source in answer.sources]
        st.markdown("**Sources**  \n" + " · ".join(citations))


def show_ward_answers(rows, evidence_by_ward, evidence, links, manifest, names):
    st.subheader("Ask about the selected wards")
    with st.container():
        with st.form("ward_question"):
            question = st.text_input("Question", max_chars=240, placeholder="Compare susceptibility")
            use_llm = st.checkbox("Use AI to write the answer (optional)", value=False)
            st.caption("If this is on, your question, the selected wards' summary data and approved project text are sent to "
                       "Anthropic's Claude API, which may charge the account used. Do not enter personal information. "
                       "If it is off, nothing is sent to Anthropic.")
            submitted = st.form_submit_button("Answer question")
        st.caption("Try “Compare susceptibility”, “Screening rank”, “Compare population”, “Show reviewed flood evidence” or “Groundwater status”.")
        if not submitted:
            return
        with st.spinner("Checking the project data"):
            answer = ask(question, rows, evidence_by_ward, evidence, links, manifest, names, use_llm=use_llm)
        if answer.mode in {"refused", "needs_ward"}:
            st.info(answer.note)
            return
        if answer.mode == "llm":
            st.caption("AI mode · Claims passed the code checks")
            for text, ids in answer.claims:
                st.text(f"{text} [{', '.join(str(list(answer.sources).index(i) + 1) for i in ids)}]")
            st.caption(answer.note)
            st.markdown("**Sources for the AI answer**")
            for number, (source_id, text) in enumerate(answer.sources.items(), 1):
                st.text(f"[{number}] {source_id}\n{text}")
            if answer.template.status not in {"unsupported", "needs_ward"}:
                st.markdown("**Project data**")
                show_template(answer.template)
            return
        st.caption("Template mode · Fixed rules, no AI")
        if answer.note:
            st.warning(answer.note)
        show_template(answer.template)
        if answer.sources:
            st.markdown("**Related project text**")
            for source_id, text in answer.sources.items():
                st.caption(source_id)
                st.markdown(text)


def show_change(wards, shapes, visible, preferred, historical):
    st.subheader("Historical land-cover change")
    st.caption("Provisional · January–March, 1988–1992 and 2023–2025 · Landsat Collection 2 Level-2")
    st.warning("Independent accuracy review is pending. Visible open-water loss can include vegetation cover. "
               "The maps do not establish lake loss, wetland loss or encroachment.")
    key = st.selectbox("Historical map ward", visible, index=visible.index(preferred),
                       format_func=lambda item: ward_label(wards[item]))
    layer = st.radio("Historical layer", ("Open-water change", "Built-up change"), horizontal=True)
    if historical is None:
        st.warning("The saved ward change table is unavailable or failed its integrity checks.")
    else:
        fields = historical_metrics(historical[key])
        for column, (label, value) in zip(st.columns(len(fields)), fields, strict=True):
            column.metric(label, value)
    show_ward_image(HISTORY_RUN, layer, shapes[key]["geometry"])
    st.caption("Ward area statistics use the saved fractional-area calculation. "
               "The layer colours describe mapped land cover on the common valid footprint.")
    st.markdown(f"[USGS Landsat Collection 2 Level-2 source]({LANDSAT_SOURCE})")


def main():
    st.set_page_config(page_title="TETHYS-AI · Bengaluru wards", layout="wide")
    st.title("Bengaluru ward explorer")
    st.caption("TETHYS-AI · Provisional development view")
    try:
        paths = [WARD_RUN / name for name in ("manifest.json", "ward_inputs.parquet", "ward_inputs.geojson")]
        fingerprints = tuple((info.st_size, info.st_mtime_ns) for info in (path.stat() for path in paths))
        manifest, wards, shapes = load_ward_run(WARD_RUN, fingerprints)
        stamps = tuple((i.st_size, i.st_mtime_ns) for i in ((SCREENING_RUN / n).stat() for n in ("summary.json", "ward_screening.csv")))
        summary, screening = load_screening(SCREENING_RUN, tuple(wards), stamps)
        manifest = {**manifest, "screening_version": summary["version"]}
    except (FileNotFoundError, KeyError, ValueError, pa.ArrowException) as error:
        st.error(f"Ward results could not be loaded. {error}")
        st.markdown("Build the ward outputs using the command in the project README.")
        st.stop()

    with st.sidebar:
        st.header("Find wards")
        corporation = st.selectbox("Corporation", ["All", *sorted({r["corporation"] for r in wards.values()})])
        coverage = st.selectbox("Predictor extent", ["All", *COVERAGE])
    visible = [
        key for key, row in wards.items()
        if (corporation == "All" or row["corporation"] == corporation)
        and (coverage == "All" or extent_label(row[EXTENT_SHARE]) == coverage)
    ]
    if not visible:
        st.info("No wards match these filters.")
        st.stop()
    defaults = [key for key in ("3:48", "1:4") if key in visible] or visible[:1]
    selected = st.multiselect(
        "Compare wards", visible, default=defaults, max_selections=4, format_func=lambda key: ward_label(wards[key]),
    )
    susceptibility_tab, wards_tab, history_tab, assistant_tab = st.tabs(
        ("Susceptibility", "Ward analysis", "Historical change", "Assistant")
    )
    preferred = selected[0] if selected else visible[0]
    try:
        stamps = tuple((i.st_size, i.st_mtime_ns) for i in (
            (CHANGE_RUN / name).stat() for name in ("manifest.json", "ward_change.csv")
        ))
        historical = load_change(CHANGE_RUN, tuple(wards), stamps)
    except (OSError, KeyError, ValueError):
        historical = None
    with susceptibility_tab:
        show_susceptibility(wards, shapes, visible, selected, preferred, screening)
    with wards_tab:
        rows, evidence_by_ward, evidence, links = show_ward_comparison(
            wards, shapes, visible, selected, manifest, summary, screening, historical,
        )
    with history_tab:
        show_change(wards, shapes, visible, preferred, historical)
    with assistant_tab:
        show_ward_answers(rows, evidence_by_ward, evidence, links, manifest,
                          {key: row["ward_name_source"] for key, row in wards.items()})


def show_susceptibility(wards, shapes, visible, selected, preferred, screening):
    map_col, detail = st.columns([3, 2], gap="large")
    with map_col:
        layer = st.radio("Map layer", LAYERS, horizontal=True)
        ward_map(shapes, selected, visible, screening, layer)
        st.caption("Share of scored cells in the city's top 10%. This is relative: it is not a flood probability or forecast."
                   if layer == LAYERS[0] else
                   "Colours show how much of the ward lies inside the predictor grid. The table reports valid pixels separately.")
    with detail:
        st.subheader("30 m susceptibility by ward")
        st.caption("Provisional Protocol v2.1 · XGBoost · BBMP 2020–2021 listed vulnerable places")
        st.warning("The location audit and final test are incomplete. Classes show relative susceptibility.")
        key = st.selectbox("Susceptibility map ward", visible, index=visible.index(preferred),
                           format_func=lambda item: ward_label(wards[item]))
        show_ward_image(PROTOCOL_RUN, "Relative susceptibility", shapes[key]["geometry"])
        st.metric("High-class share of scored area", percent(screening[key]["high_class_share"]))
        st.caption(f"Ward with valid predictors: {percent(wards[key][VALID_SHARE])}")


def show_ward_comparison(wards, shapes, visible, selected, manifest, summary, screening, historical):
    with st.container():
        st.subheader("Wards shown")
        fully = sum(extent_label(wards[key][EXTENT_SHARE]) == COVERAGE[0] for key in visible)
        partly = sum(extent_label(wards[key][EXTENT_SHARE]) == COVERAGE[1] for key in visible)
        for column, label, count in zip(st.columns(3), COVERAGE,
                                        (fully, partly, len(visible) - fully - partly), strict=True):
            column.metric(label, count)
        dual = summary["rq4"]
        st.metric("High susceptibility + regional groundwater stress", f"{dual['dual_stress_wards_using_regional_groundwater']} wards")
        st.caption(f"Citywide. Wards with direct groundwater evidence: "
                   f"{dual['eligible_wards_with_direct_groundwater_observations']}. {dual['note']}")

    rows, evidence, links, evidence_by_ward = [], [], {}, {}
    if selected:
        st.subheader("Ward comparison")
        rows = comparison_rows(wards, selected, screening, summary["eligible_wards"])
        evidence = evidence_rows(manifest, wards, selected)
        evidence_by_ward = {key: evidence_rows(manifest, wards, [key]) for key in selected}
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption("The screening rank combines high-class share and residents in high-class areas equally. The range shows "
                   "how it changes with other weights. It suggests where to look first, and is not a risk score. "
                   "Residents are people living in high-class areas, not people expected to be flooded.")
        csv_col, pdf_col = st.columns(2)
        csv_col.download_button("Download selected ward data", export_csv(wards, selected, screening, summary["version"]),
                                "tethys_provisional_wards.csv", "text/csv")
        try:
            links = evidence_source_links(
                manifest, ROOT / "data/interim/flood_inventory.json", ROOT / "configs/sources.csv",
            )
        except (OSError, KeyError, ValueError) as error:
            pdf_col.caption(f"PDF unavailable. {error}")
        else:
            pdf = build_ward_pdf(rows, evidence_by_ward, shapes, manifest, links, historical)
            pdf_col.download_button("Download cited ward brief", pdf, "tethys_provisional_wards.pdf",
                                    "application/pdf", on_click="ignore")
        show_evidence(evidence)

    with st.expander("Sources and coverage"):
        st.markdown(
            "- Ward boundaries and names use the 2025 GBA mirror. Use corporation and ward IDs for joins. "
            f"[Boundary source]({BOUNDARY_SOURCE})\n"
            "- Population is a 2025 modelled residential estimate on available raster cells. "
            "Values within valid predictor coverage describe residents in that area. "
            f"[WorldPop dataset](https://doi.org/{manifest['population_source']['doi']})\n"
            "- Predictor data use the citywide v0.3 30 m validity mask. Reviewed flood evidence covers 2022–2024."
        )
        st.caption(f"Ward data version {manifest['version']} · Screening version {summary['version']} · "
                   "Model training places: BBMP's 2020-21 vulnerable list, not confirmed floods")
    return rows, evidence_by_ward, evidence, links


if __name__ == "__main__":
    main()
