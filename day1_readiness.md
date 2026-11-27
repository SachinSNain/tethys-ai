# TETHYS-AI Day 1 data readiness

**27 November 2026 · Bengaluru · Provisional**

The local point-to-raster check passed. The [source register](configs/sources.csv) records downloads, checksums, catalog-only sources and access blockers. The [inventory seed](data/interim/day1_evidence.json) has 21 dated observations across 17 provisional site IDs. Three October 2024 observations at Panathur and Thindlu passed the second geocode review and await cohort freeze. Nine observations await second review. The seed has zero verified dry comparisons. May 2025 remains the final holdout.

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

Aryan's merged draft has 150 rows, with seven existing records revised and one new record. The new row, LA-150, links the existing October 21 Panathur observation to the draft. The two October dates still count as one distinct Panathur site. Across the eight reviewed observations, two distinct sites meet the provisional 50 m point criterion. They account for three dated observations. The two Ecospace observations retain 150 m corridor uncertainty and serve as context and pilot samples. Balagere–Vibgyor, Sahakar Nagar and Bhoopasandra have dated flood evidence and unresolved point geometry.

Source IDs and alternatives are in the inventory seed. Map geometry is from OpenStreetMap contributors under ODbL. [October 15 report](https://www.deccanherald.com/india/karnataka/bengaluru/rains-trigger-flooding-in-low-lying-areas-of-bengaluru-east-north-3233893) [October 21 Panathur report](https://www.moneycontrol.com/news/india/bengaluru-suffers-waterlogging-traffic-snarl-after-heavy-rain-declares-holiday-for-schools-12846173.html) [October 22 report](https://www.thenewsminute.com/karnataka/bengaluru-building-collapse-one-dead-five-missing-as-record-rain-lashes-city) [Thindlu tunnel history](https://api.openstreetmap.org/api/0.6/way/674699434/history.json)

## September 2022 inventory review

Screened the 45 draft rows tagged `SEP2022` and checked seven priority rows against dated reports. The [review log](data/interim/sachin_sep2022_review.json) records the review decisions and the historical map inputs for five new point candidates.

| New observation | Latitude, longitude | Provisional uncertainty | Review decision |
| --- | --- | ---: | --- |
| Panathur railway underpass, 7 September | 12.9359102, 77.7074819 | 30 m | Whitefield Traffic Police reported continued waterlogging. The 2022 map has one tunnel at the same site as the two October 2024 observations. Verify the historical geometry before freeze. |
| Geddalahalli railway underbridge, 5 September | 13.0447891, 77.6435357 | 50 m | Banaswadi Traffic Police reported waterlogging near the bridge. Review whether the reported extent supports the crossing as a point label. |
| Kalyan Nagar underbridge, 5 September | 13.02429633, 77.64337497 | 40 m | The event-period map names both flyover spans. Their intersections with 7th Main Road locate the lower road crossing. |
| Jayanthigram Circle, 5 September | 13.0287091, 77.6637657 | 50 m | BBMP places Jayanthi Nagar Circle near the Gandhi statue in Horamavu. Two event-period signal nodes locate the junction. |
| Vaddara Palya junction, 5 September | 13.03951138, 77.64148282 | 50 m | Government road records identify the Hennur Bagalur Road signal. Event-period nodes locate the junction at the Horamavu Agara Road approach. |

The five points use event-period OpenStreetMap geometry and await second review. Uncertainty estimates refer to the reported locations. The actual wet footprints remain unknown. Keep all Panathur observations together when assigning spatial folds. Check the proximity of Vaddara Palya and Geddalahalli when setting fold and patch boundaries. [Panathur advisory](https://indianexpress.com/article/cities/bangalore/bengaluru-karnataka-news-live-updates-rains-waterlogging-traffic-jams-floods-covid-19-weather-cm-bommai-8131512/) [Banaswadi advisory](https://www.hindustantimes.com/cities/bengaluru-news/bengaluru-rains-huge-traffic-congestion-in-bengaluru-list-of-roads-to-avoid-101662355879194.html) [BBMP junction landmark](https://site.bbmp.gov.in/departmentwebsites/Revenue/cont_details.html) [Legislative road description](https://kla.kar.nic.in/council/Replies/unstarred/21082025/usq1204%2821082025%29.pdf)

## October 2024 junction and underpass review

The [October review](aryan_oct2024_review.json) covers 13 draft rows in 12 site groups and defers 31 rows. The counts come from the row IDs in the file. The October review adds five site-event leads to the inventory after grouping LA-056 and LA-057 at the Hebbal flyover complex. Site IDs are provisional where reports describe overlapping corridors or ambiguous points.

| Draft rows | Source and inventory decision |
| --- | --- |
| LA-056 and LA-057 | The 15 October report cites BBMP on water below the Hebbal flyover and a same-day community post on the airport-bound ramp. Both are retained under the flyover complex. The flooding footprint and any distinct second site remain unresolved. |
| LA-058 | The 15 October police advisory explicitly names Lowry Railway Underpass. The midpoint of the 2024 mapped tunnel at latitude 13.0006745, longitude 77.68130335 has provisional 30 m uncertainty and awaits second review. |
| LA-059 and LA-060 | The same 15 October advisory confirms waterlogging towards Tin Factory and near the Bellandur up-ramp. Both await geometry. The Bellandur report has a separate date from the 21–22 October Ecospace record (LA-079). The site relationship remains unresolved. |
| LA-070 | Police confirmed that waterlogging closed the service road from Kogilu Cross towards IAF on 22 October. The named junction signal provides a search reference. The wet stretch and the role of the reported lake breach remain unresolved. |
| LA-050, LA-150, LA-072 and LA-079 | Panathur and Thindlu retain their reviewed points awaiting cohort freeze. The 150 m Ecospace reference remains context only under the 50 m point cutoff. |
| LA-055, LA-071 and LA-073 | Balagere–Vibgyor, Sahakar Nagar and Bhoopasandra retain unresolved geocodes. The Sahakar Nagar report does mention Mall of Asia. The landmark leaves both mapped spans plausible. |

[15 October advisories](https://www.thenewsminute.com/karnataka/heavy-rain-brings-parts-of-bengaluru-to-a-halt-holiday-for-schools-tomorrow) [Lowry road context](https://www.news9live.com/city/bengaluru/alert-bengaluru-drivers-lowry-underpass-road-to-remain-closed-for-45-days-details-2826511) [OSM tunnel history](https://api.openstreetmap.org/api/0.6/way/395512006/history.json) [Kogilu police advisory](https://kannada.oneindia.com/news/bengaluru/bengaluru-rain-live-updates-heavy-rain-and-flood-situation-in-silicon-valley-of-india-381607.html) [Sahakar Nagar landmark report](https://www.hindustantimes.com/cities/bengaluru-news/heavy-rains-paralyse-bengaluru-commuters-face-two-hour-traffic-gridlock-on-airport-road-101729558587754.html)

## 2023 development evidence and patch overlap

Two additional sites have provisional 30 m point estimates. The 21 May 2023 BBMP report establishes flooding at KR Circle underpass. A 21 October 2024 report documents another observation at the same structure and still needs corroboration. Both observations share one site ID. The 6–7 November 2023 reports name Lingarajapuram underpass. Local reporting identifies it as Dr Rajkumar Underpass near Hutchins Road. The geometry is the midpoint of the mapped segment present in November 2023. Both sites await independent geocode review. Srirampura remains a lead pending a source that distinguishes nearby crossings. [May 2023 report](https://indianexpress.com/article/cities/bangalore/bangalore-kr-underpass-flooding-bbmp-report-govt-8624029/) [October 2024 report](https://indianexpress.com/article/cities/bangalore/bengaluru-schools-holiday-rainfall-waterlogging-9630742/) [November 2023 report](https://www.newindianexpress.com/cities/bengaluru/2023/Nov/07/heavy-rain-lashes-bengaluru-many-areas-roads-flooded-2630742.html) [Lingarajapuram site identity](https://bangaloremirror.indiatimes.com/bangalore/others/gridlock-at-underpass-triggers-citizens-outcry/articleshow/123724675.cms)

An exploratory check snapped the candidate centres to the 30 m EPSG:32643 pilot grid and compared centred windows. Vaddara Palya and Geddalahalli overlap at 32 and 64 cells. Vaddara Palya and Kalyan Nagar also overlap at 64 cells. Check the final inference lattice, padding, uncertainty support and embargo before assigning folds.

## Readiness by workstream

| Workstream | Verified | Open item |
| --- | --- | --- |
| GIS | Public DEM downloaded and sampled. Pilot grid and bands are recorded in `runs/day1/pilot.json`. | Earth Engine redirects to Google sign-in from this session. The [Code Editor export](gee/day1_export.js) passes JavaScript syntax checks. Run it in the team's authenticated project and keep the production feature stack freeze separate. Visual QGIS check is pending. |
| Inventory | 21 dated observations across 17 provisional site IDs. Three October observations at two sites have passed second geocode review. | Second-review the nine pending observations and resolve the named road leads before testing for a viable spatial split. The OpenCity municipal hotspot catalog was visible, and the data API returned HTTP 403. The official site count and observed dry comparisons are pending. |
| Modelling | The compact FT-Transformer-inspired model and hydrology-aware U-Net passed a synthetic training epoch, validation, tile inference and checkpoint reload on CPU and the RTX A500 Laptop GPU. The U-Net loss ignored unknown and zero-weight pixels. | Time representative workloads on the team's RTX 4000 Ada once the aligned features and reviewed splits are available. Complete model comparison and explanations on supported development folds. |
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
