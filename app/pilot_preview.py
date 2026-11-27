"""Local development view of the pilot point-to-raster check."""

import json
from pathlib import Path

import streamlit as st


ROOT = Path(__file__).resolve().parents[1]

st.set_page_config(page_title="TETHYS-AI data check", layout="wide")
st.title("TETHYS-AI data check")
st.info("Provisional GIS sample. The points are map references for reported road flooding.")

pilot_path = ROOT / "runs/pilot/pilot.json"
if not pilot_path.exists():
    st.warning("Run scripts/build_pilot_raster.py to create the pilot data.")
    st.stop()

pilot = json.loads(pilot_path.read_text(encoding="utf-8"))
samples = {sample["evidence_id"]: sample for sample in pilot["samples"]}
selected = st.selectbox("Flood report", samples.keys())
sample = samples[selected]
ward = sample["ward"]

elevation, slope, ward_column = st.columns(3)
elevation.metric("Surface elevation", f"{sample['surface_elevation_m']:.2f} m")
slope.metric("Surface slope", f"{sample['surface_slope_deg']:.2f}°")
ward_label = f"{ward['Corporation']} Ward {ward['ward_id']}" if ward else "Unknown"
ward_column.metric("2025 ward", ward_label)

st.map([{"lat": sample["latitude"], "lon": sample["longitude"]}], zoom=15)
st.caption(
    f"30 m grid · EPSG:32643 · row {sample['row']} · column {sample['column']} "
    "· Copernicus GLO-30 Public · OpenStreetMap contributors (ODbL)"
)
st.caption("Ward polygons come from the bharatlas mirror of OpenCity data.")
