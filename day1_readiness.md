# TETHYS-AI Day 1 data readiness

**26 November 2026 · Bengaluru · Provisional**

The local point-to-raster check passed. The [source register](configs/sources.csv) records downloads, checksums, catalog-only sources and access blockers. The initial [inventory seed](data/interim/day1_evidence.json) had four dated observations at two candidate sites. Both Ecospace events share one site ID, and both Panathur events share another. The follow-up below documents the first batch from the research handoff. There are zero approved benchmark sites or verified dry comparisons in the seed. May 2025 outcomes were kept out of this work.

## Pilot result

The [September 2022 photo record](https://timescontent.timesofindia.com/photo/news/Flood/704252) locates the flooding along Outer Ring Road at the Ecospace frontage. The [22 October 2024 report](https://indianexpress.com/article/cities/bangalore/cloud-burst-north-bengaluru-flood-9632736/) describes a Bellandur Traffic Police alert at Ecospace Junction. The points below are the event-period versions of the same OpenStreetMap bus-stop feature. Its mapped location shifted by about 116 m between those versions. The reports establish corridor-level flooding and leave the exact flooded cell uncertain. [OpenStreetMap feature history](https://api.openstreetmap.org/api/0.6/node/3170452368/history.json)

| Ecospace observation | Latitude, longitude | Zero-based row, column | Surface elevation | Derived local surface slope |
| --- | --- | --- | ---: | ---: |
| 5 September 2022 | 12.9275579, 77.6801693 | 15, 16 | 874.82 m | 1.11° |
| 22 October 2024 | 12.9280142, 77.6811320 | 14, 20 | 876.28 m | 1.03° |

The 32 × 32 GeoTIFF at `runs/day1/ecospace_30m.tif` uses a 30 m snap grid in EPSG:32643 and two bands. Elevation was reprojected from the public Copernicus GLO-30 2021 release using bilinear resampling. Slope was computed from central differences with a one-cell halo. The source is a digital surface model, so these are the terrain workflow's two pilot bands. Rasterio reopened the GeoTIFF and verified that independent point sampling and row/column indexing returned the same values. Generate the GeoTIFF with the command below and load it with the [pilot points](runs/day1/pilot_points.geojson) in QGIS for the visual check. [Copernicus DEM on AWS Open Data](https://registry.opendata.aws/copernicus-dem/)

The Panathur Railway Underpass is a second candidate, supported by reports on 15 and 21 October 2024. The inventory seed uses the midpoint of two mapped carriageway spans as the geocode, with a provisional 30 m location uncertainty. Review the location and flooding mechanism before inclusion. [October 15 traffic police post via Scroll](https://scroll.in/video/1074505/watch-massive-traffic-congestion-cripples-major-roads-in-bengaluru-after-torrential-rain) [October 21 advisory coverage](https://www.moneycontrol.com/news/india/bengaluru-suffers-waterlogging-traffic-snarl-after-heavy-rain-declares-holiday-for-schools-12846173.html) [First OSM span](https://api.openstreetmap.org/api/0.6/way/137321743/history.json) [Second OSM span](https://api.openstreetmap.org/api/0.6/way/1221269788/history.json)

## Follow-up review of five priority flood records

| Draft row | Evidence review | Geocode decision |
| --- | --- | --- |
| LA-050 · Panathur | October 15 police advisory names the railway underpass. | Linked to the existing site-event record. Kept its provisional 30 m location uncertainty. |
| LA-055 · Balagere–Vibgyor junction | October 15 report quotes the DCP about a junction barricade around 15:00 IST. | Kept the date and evidence. Recorded two map candidates, with the flood point unresolved. |
| LA-071 · Sahakar Nagar | Police reported a closure the night of October 21–22. Other coverage describes the flooded underpass near Mall of Asia. | Kept both mapped spans under one site lead. Withheld the coordinate because the reports do not distinguish the spans. |
| LA-072 · Thindlu | Police reported a closure the same night. Earlier reporting names the Thindlu–Kodigehalli railway underbridge. | Added the event-period tunnel midpoint, latitude 13.0618194, longitude 77.5741815, with a provisional 40 m location uncertainty. |
| LA-073 · Bhoopasandra | Police reported a closure the same night. | Kept one mapped structure as a search reference. The exact underpass remains unresolved. |

Two reviewed leads now have site coordinates for a second evidence check. Three retain provisional map alternatives outside the training cohort. The coordinates locate structures, and the reports establish the dated flooding. Source IDs and alternatives are in the inventory seed. Map geometry is from OpenStreetMap contributors under ODbL. [October 15 report](https://www.deccanherald.com/india/karnataka/bengaluru/rains-trigger-flooding-in-low-lying-areas-of-bengaluru-east-north-3233893) [October 22 report](https://www.thenewsminute.com/karnataka/bengaluru-building-collapse-one-dead-five-missing-as-record-rain-lashes-city) [Thindlu tunnel history](https://api.openstreetmap.org/api/0.6/way/674699434/history.json)

## Readiness by workstream

| Workstream | Verified | Open item |
| --- | --- | --- |
| GIS | Public DEM downloaded and sampled. Pilot grid and bands are recorded in `runs/day1/pilot.json`. | Earth Engine redirects to Google sign-in from this session. The [Code Editor export](gee/day1_export.js) passes JavaScript syntax checks. Run it in the team's authenticated project and keep the production feature stack freeze separate. Visual QGIS check is pending. |
| Inventory | Four site-event observations linked to evidence and event-period map geometry. | Second-review both geocodes and assess the mechanisms. The OpenCity municipal hotspot catalog was visible, but the data API returned HTTP 403. No downloaded official site count or verified comparisons yet. |
| Modelling | Forward pass, finite gradients, optimizer step and checkpoint reload passed on CPU for small Transformer and U-Net fixtures. Changing ignored-pixel logits left the masked loss unchanged. | This execution machine reports an RTX A500 Laptop GPU with 4,096 MiB. The CUDA smoke test and timing on the team's RTX 4000 Ada remain pending. |
| Ward and dashboard | Downloaded and read 369 ward polygons and intersected both Ecospace points with Bengaluru East Ward 49. Downloaded the CGWB Bengaluru aquifer report and verified WorldPop 2025 India 100 m raster metadata. The local Streamlit app passed both event-selection tests. | The ward mirror and December 2025 government corrigendum use different names for East Ward 49. The preview uses corporation and ID pending the name crosswalk. Ward-scale groundwater series and WorldPop aggregates are pending. |

Ward and population references for the crosswalk and reporting. [Ward vector source](https://bharatlas.com/view/wards_bengaluru_gba) [Official delimitation portal](https://bbmp.gov.in/gba-corporations-delimitation-2025/index.html) [East ward corrigendum](https://data.opencity.in/dataset/863209cb-4ced-4f51-b5c5-156939c50922/resource/4c81c5bc-9fca-4df6-9c82-ae60be3562f7/download/9479.pdf) [CGWB report page](https://cgwb.gov.in/cgwbpnm/publication-detail/1957) [WorldPop India API metadata](https://api.worldpop.org/v3/countries/IND/files?year=2025)

## Reproduce the local checks

Use Python 3.12 and install the packages in `requirements.txt`. To regenerate the raster, download the two public inputs from the source register and put them at the paths shown below. The checked-in pilot results are enough to open the Streamlit preview. Use a compatible PyTorch installation for the model fixture and `--device cuda` for the CUDA check.

```console
python -m pip install -r requirements.txt
python scripts/day1_raster.py --dem data/raw/day1/Copernicus_DSM_COG_10_N12_00_E077_00_DEM.tif --wards data/raw/day1/gba_wards_2025_bharatlas.geojson
python scripts/day1_model_smoke.py --device cpu
python -m streamlit run app/day1_preview.py
```

## Prompt for parallel dataset research

> Research datasets for TETHYS-AI, a six-day Bengaluru urban flood-susceptibility project. Read `implementation.md` and reuse the source IDs in `configs/sources.csv` where applicable. The primary grid is 30 m in EPSG:32643. Use predictors observed through 31 December 2021 and only 2022–2024 evidence for development. The May 2025 outcomes belong to the inventory steward.
>
> Take one lane. **A — Flood inventory:** Find location-specific, dated September 2022 and October 2024 flood evidence, official hotspot resources and genuinely observed comparisons. Deduplicate site-events and record geocode uncertainty and mechanism. **B — Predictors:** Verify GLO-30, MERIT Hydro, Sentinel-2, Dynamic World, dated lakes/drains and optional IMERG. Check exact assets and Bengaluru completeness, and test one small tile. **C — Historical change:** Verify dry-season Landsat coverage for 1988–1992 and 2023–2025, find independent reference material, and check a 2019–2021 predictor only if feasible. **D — Ward and intervention inputs:** Verify GBA geometry and amended ward names, WorldPop, CGWB/India-WRIS station or regional coverage, and dated drain geometry.
>
> Deliver a ranked source table with publisher, exact public URL or asset ID, acquisition dates, coverage, native resolution/CRS, licence, actual access test and result, usable count or coverage, caveats and fallback. Prefer authoritative sources. Distinguish downloads from catalog entries and blocked requests. Include a reproducible sample check and identify P0-ready sources. Use a lane-specific output filename and keep May outcomes out of shared development files.
