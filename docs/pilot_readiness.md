# TETHYS-AI pilot readiness

**28 November 2026 · Bengaluru · Provisional**

The local point-to-raster check passed. The [source register](../configs/sources.csv) records downloads, checksums, catalog-only sources and access blockers. The [working inventory](../data/interim/flood_inventory.json) has 30 dated observations across 23 provisional site IDs. Eight observations at six distinct sites passed review and await cohort freeze. The inventory has zero verified dry comparisons and zero sampled backgrounds. May 2025 remains the final holdout.

## Pilot result

The [September 2022 photo record](https://timescontent.timesofindia.com/photo/news/Flood/704252) locates the flooding along Outer Ring Road at the Ecospace frontage. The [22 October 2024 report](https://indianexpress.com/article/cities/bangalore/cloud-burst-north-bengaluru-flood-9632736/) describes a Bellandur Traffic Police alert at Ecospace Junction. The points below are the event-period versions of the same OpenStreetMap bus-stop feature. Its mapped location shifted by about 116 m between those versions. The reports establish corridor-level flooding and leave the exact flooded cell uncertain. [OpenStreetMap feature history](https://api.openstreetmap.org/api/0.6/node/3170452368/history.json)

| Ecospace observation | Latitude, longitude | Zero-based row, column | Surface elevation | Derived local surface slope |
| --- | --- | --- | ---: | ---: |
| 5 September 2022 | 12.9275579, 77.6801693 | 15, 16 | 874.82 m | 1.11° |
| 22 October 2024 | 12.9280142, 77.6811320 | 14, 20 | 876.28 m | 1.03° |

The 32 × 32 GeoTIFF at `runs/pilot/ecospace_30m.tif` uses a 30 m snap grid in EPSG:32643 and two bands. Elevation was reprojected from the public Copernicus GLO-30 2021 release using bilinear resampling. Slope was computed from central differences with a one-cell halo. The source is a digital surface model, so these are the terrain workflow's two pilot bands. Rasterio reopened the GeoTIFF and verified that independent point sampling and row/column indexing returned the same values. Generate the GeoTIFF with the command below and load it with the [pilot points](../runs/pilot/pilot_points.geojson) in QGIS for the visual check. [Copernicus DEM on AWS Open Data](https://registry.opendata.aws/copernicus-dem/)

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

Screened the 45 draft rows tagged `SEP2022` and checked seven priority rows against dated reports. The [review log](../data/evidence/reviews/sachin_sep2022_review.json) records the review decisions and the historical map inputs for five new point candidates.

| New observation | Latitude, longitude | Provisional uncertainty | Review decision |
| --- | --- | ---: | --- |
| Panathur railway underpass, 7 September | 12.9359102, 77.7074819 | 30 m | Whitefield Traffic Police reported continued waterlogging. The event-period tunnel midpoint passed second review. Group with the two October 2024 observations. |
| Geddalahalli railway underbridge, 5 September | 13.0447891, 77.6435357 | 50 m | Banaswadi Traffic Police reported waterlogging near the bridge. Review whether the reported extent supports the crossing as a point label. |
| Kalyan Nagar underbridge, 5 September | 13.02429633, 77.64337497 | 40 m | The event-period map names both flyover spans. Their intersections with 7th Main Road locate the lower road crossing. |
| Jayanthigram Circle, 5 September | 13.0287091, 77.6637657 | 50 m | BBMP places Jayanthi Nagar Circle near the Gandhi statue in Horamavu. Two event-period signal nodes locate the junction. |
| Vaddara Palya junction, 5 September | 13.03951138, 77.64148282 | 50 m | Government road records identify the Hennur Bagalur Road signal. Event-period nodes locate the junction at the Horamavu Agara Road approach. |

The five points use event-period OpenStreetMap geometry. Panathur and Kalyan Nagar passed second review. The other three remain borderline. Uncertainty estimates refer to the reported locations. The actual wet footprints remain unknown. Keep all Panathur observations together when assigning spatial folds. Check the proximity of Vaddara Palya and Geddalahalli when setting fold and patch boundaries. [Panathur advisory](https://indianexpress.com/article/cities/bangalore/bengaluru-karnataka-news-live-updates-rains-waterlogging-traffic-jams-floods-covid-19-weather-cm-bommai-8131512/) [Banaswadi advisory](https://www.hindustantimes.com/cities/bengaluru-news/bengaluru-rains-huge-traffic-congestion-in-bengaluru-list-of-roads-to-avoid-101662355879194.html) [BBMP junction landmark](https://site.bbmp.gov.in/departmentwebsites/Revenue/cont_details.html) [Legislative road description](https://kla.kar.nic.in/council/Replies/unstarred/21082025/usq1204%2821082025%29.pdf)

## October 2024 junction and underpass review

The [October review](../data/evidence/reviews/aryan_oct2024_review.json) covers 13 draft rows in 12 site groups and defers 31 rows. The counts come from the row IDs in the file. The October review adds five site-event leads to the inventory after grouping LA-056 and LA-057 at the Hebbal flyover complex. Site IDs are provisional where reports describe overlapping corridors or ambiguous points.

| Draft rows | Source and inventory decision |
| --- | --- |
| LA-056 and LA-057 | The 15 October report cites BBMP on water below the Hebbal flyover and a same-day community post on the airport-bound ramp. Both are retained under the flyover complex. The flooding footprint and any distinct second site remain unresolved. |
| LA-058 | The 15 October police advisory explicitly names Lowry Railway Underpass. The midpoint of the 2024 mapped tunnel at latitude 13.0006745, longitude 77.68130335 passed second review with 30 m estimated uncertainty. |
| LA-059 and LA-060 | The same 15 October advisory confirms waterlogging towards Tin Factory and near the Bellandur up-ramp. Both await geometry. The Bellandur report has a separate date from the 21–22 October Ecospace record (LA-079). The site relationship remains unresolved. |
| LA-070 | Police confirmed that waterlogging closed the service road from Kogilu Cross towards IAF on 22 October. The named junction signal provides a search reference. The wet stretch and the role of the reported lake breach remain unresolved. |
| LA-050, LA-150, LA-072 and LA-079 | Panathur and Thindlu retain their reviewed points awaiting cohort freeze. The 150 m Ecospace reference remains context only under the 50 m point cutoff. |
| LA-055, LA-071 and LA-073 | Balagere–Vibgyor, Sahakar Nagar and Bhoopasandra retain unresolved geocodes. The Sahakar Nagar report does mention Mall of Asia. The landmark leaves both mapped spans plausible. |

[15 October advisories](https://www.thenewsminute.com/karnataka/heavy-rain-brings-parts-of-bengaluru-to-a-halt-holiday-for-schools-tomorrow) [Lowry road context](https://www.news9live.com/city/bengaluru/alert-bengaluru-drivers-lowry-underpass-road-to-remain-closed-for-45-days-details-2826511) [OSM tunnel history](https://api.openstreetmap.org/api/0.6/way/395512006/history.json) [Kogilu police advisory](https://kannada.oneindia.com/news/bengaluru/bengaluru-rain-live-updates-heavy-rain-and-flood-situation-in-silicon-valley-of-india-381607.html) [Sahakar Nagar landmark report](https://www.hindustantimes.com/cities/bengaluru-news/heavy-rains-paralyse-bengaluru-commuters-face-two-hour-traffic-gridlock-on-airport-road-101729558587754.html)

## 2023 development evidence and patch overlap

Two additional sites have 30 m point estimates that passed second review. The 21 May 2023 BBMP report establishes flooding at KR Circle underpass. A 21 October 2024 report documents another observation at the same structure and still needs corroboration. Both observations share one site ID. The 6–7 November 2023 reports name Lingarajapuram underpass. Local reporting identifies it as Dr Rajkumar Underpass near Hutchins Road. The point is the midpoint of the segment mapped in November 2023. Srirampura remains a lead pending a source that distinguishes nearby crossings. [May 2023 report](https://indianexpress.com/article/cities/bangalore/bangalore-kr-underpass-flooding-bbmp-report-govt-8624029/) [October 2024 report](https://indianexpress.com/article/cities/bangalore/bengaluru-schools-holiday-rainfall-waterlogging-9630742/) [November 2023 report](https://www.newindianexpress.com/cities/bengaluru/2023/Nov/07/heavy-rain-lashes-bengaluru-many-areas-roads-flooded-2630742.html) [Lingarajapuram site identity](https://bangaloremirror.indiatimes.com/bangalore/others/gridlock-at-underpass-triggers-citizens-outcry/articleshow/123724675.cms)

The first exploratory check used windows centred on the observation cells. The development eligibility audit below supersedes those footprints with windows anchored to the inference lattice.

## Nine-observation peer review

[Aryan's review](../data/evidence/reviews/aryan_inventory_review.json) records five accepts, three borderline accepts and one hold. Aryan checked the reports and existing coordinates from the inventory and review log. The follow-up fetched historical OSM ways and nodes and recomputed the five accepted locations before changing their status to `pending_benchmark_freeze`. September Panathur shares a site ID with previously reviewed observations. Kalyan Nagar, KR Circle, Lingarajapuram and Lowry add four distinct reviewed sites.

Geddalahalli, Jayanthigram Circle and Vaddara Palya remain provisional. The 50 m cutoff is inclusive. Their assigned 50 m radii still need support from evidence of where the water reached. The gap between mapped features measures the infrastructure, and historical or later reports about the location help identify the site. The 21 October 2024 KR Circle observation retains its map point and awaits corroboration for that date. The confirmed May 2023 observation already represents KR Circle among the reviewed sites.

Aryan's file closes the nine-observation review pass. Six reviewed sites and zero verified dry comparisons leave the development cohort open.

## October follow-up

[Aryan's follow-up](../data/evidence/reviews/aryan_oct2024_followup.json) triaged all 31 deferred October rows. It retained 29 as flood evidence or context and excluded two for structural collapse or congestion alone. It also identified 28 report leads, including repeats and ambiguous spans. The estimates in Aryan's follow-up describe feature types. The inventory now includes seven dated observations from this set. Other leads remain in the follow-up file for further checks.

| Lead | Inventory decision |
| --- | --- |
| NL-01 Ramamurthy Nagar underpass, 15 October | The 11 am police advisory and BBMP transport plan identify the ORR underpass. Averaging four historical tunnel portals reproduces latitude 13.01325305 and longitude 77.662252. The farthest portal is 29.3 m away. The 45 m estimate is provisional and awaits peer review. [BBMP transport plan](https://dl.bbmpgov.in/download/CDP.pdf) |
| NL-02 Cantonment railway bridge, 21 October | The High Ground Traffic Police advisory confirms waterlogging. Two groups of Millers Road tunnel spans are recorded as map references. The affected passage is unresolved. |
| NL-08 Windsor Manor, 15 October | Same-day coverage establishes the direction towards Palace Guttahalli. The two mapped crossing references leave the wet segment unresolved. The 19 October corridor mention remains in the follow-up file. |
| NL-09 Nagavara Junction, 2 and 20 October | Two reports establish two dates at one junction. Three historical signal nodes give a reference. Each report leaves the affected part of the interchange unresolved. |
| NL-11 Khoday Underpass, 2 and 20 October | Two dates are grouped under one provisional corridor ID. Reporting identifies the Anand Rao Circle and Lulu Mall approaches. The Old Mysuru Road tunnel pair is a search reference pending a precise match. [2 October report](https://www.deccanherald.com/india/karnataka/bengaluru/waterlogging-after-late-night-showers-3217372) [20 October reporting](https://www.newindianexpress.com/states/karnataka/2024/Oct/21/rain-woes-continue-to-haunt-bengaluru) |
| Panathur, 21 October | The city police advisory was added to the existing observation. It explicitly names the underpass. |

The three borderline September pins and the 21 October KR Circle event remain open. Rainfall-only mentions, reduced flooding and gaps in complaint coverage cannot establish a dry comparison. Use the planned positive-versus-background design if spatially supported, with background identified explicitly. [15 October report](https://www.deccanherald.com/india/karnataka/bengaluru/rains-lash-bengaluru-paralysing-peak-hour-traffic-3232675) [Windsor Manor report](https://www.thenewsminute.com/karnataka/bengaluru-holiday-declared-for-city-schools-on-oct-16-amid-heavy-rainfall) [21 October police advisories](https://www.oneindia.com/bengaluru/bengaluru-traffic-advisory-find-out-which-areas-are-affected-and-roads-closed-3965701.html) [2 October report](https://www.deccanherald.com/india/karnataka/bengaluru/waterlogging-after-late-night-showers-3217372) [20 October report](https://www.deccanherald.com/india/karnataka/bengaluru/homes-flooded-roads-choked-yet-again-after-another-rain-spell-3240856)

## Development eligibility audit

| Dated observation | Inventory decision |
| --- | --- |
| Salem railway bridge on Outer Ring Road, 2 October 2024 | The two historical road–rail crossings locate a provisional 45 m point. The dated event needs corroboration and the pin needs a second review. [Dated flood report](https://www.deccanherald.com/india/karnataka/bengaluru/waterlogging-after-late-night-showers-3217372) [Bridge identity](https://www.newindianexpress.com/bengaluru/2017/Mar/09/waterlogged-roads-see-people-stuck-in-3-hr-jam-traffic-jam-1579389.html) [Railway history](https://api.openstreetmap.org/api/0.6/way/23515902/history.json) |
| Geddalahalli railway underbridge, 15 October 2024 | The BBMP control-room list names the underbridge. Both event-period carriageways and railway spans locate a provisional 50 m point for second review. The 2022 observation uses the same site ID. [BBMP control-room reporting](https://www.newindianexpress.com/cities/bengaluru/2024/Oct/16/65-mm-rain-batters-city) [Western OSM carriageway](https://api.openstreetmap.org/api/0.6/way/537741942/history.json) [Eastern OSM carriageway](https://api.openstreetmap.org/api/0.6/way/452221863/history.json) |

The audit counts reviewed observations and distinct sites, records input hashes, rejects dates outside 2022–2024, and checks the 2 km blocks, 200 m embargo and full 32- and 64-cell inference windows. It checks every owning window reached by an observation’s uncertainty buffer and includes the input halo. Geddalahalli and Vaddara Palya overlap at both sizes. Jayanthigram Circle and Ramamurthy Nagar overlap at 64 cells. Each pair includes a provisional point.

```console
python -m scripts.audit_benchmark --grid runs/phase2/tile/grid.json --mask runs/phase2/tile/valid_mask_30m.tif
```

The report at `runs/benchmark_audit/eligibility.json` finds zero reviewed site centres on valid cells in the current Bellandur mask. It also finds zero reviewed sites with complete predictor context at either patch size. Rerun with expanded aligned masks to check coverage across tile seams. Final fold checks also need the accepted labels and comparison cohort.

The expanded [v0.2 stack](phase2_v02_handoff.md) now covers all six reviewed centres. The independent audit at `runs/benchmark_audit/eligibility_v0.2.json` matched the handoff's eight observation centres and all six distinct 64-cell window bounds. All six sites have full 32-cell context. At 64 cells, five sites are fully valid and Panathur has 4,088 valid input cells out of 4,096. The audit found no overlap or embargo conflict between two reviewed positive sites. Real folds still require the comparison cohort and frozen coverage rules.

The [background sampler](../scripts/sample_backgrounds.py) produces a provisional Parquet manifest with eligibility, weights, exclusion reasons and sampling checksums. It matches candidates by catchment, built-up class and road class. Training uses only its partition's flood evidence. Inner evaluation uses its parent outer-training evidence, and outer evaluation uses the full development inventory passed to the sampler. The fixture verified those scopes, repeat-site grouping and full-window overlap checks. The sampling report flags the 200 m cross-partition embargo separately from the default 100 m background exclusion. A fold conflict requires revision of the spatial design before training. A real run needs a versioned candidate domain that documents study-area, land, predictor coverage and observation-opportunity filters.

## Baseline and split fixture

Logistic regression, Random Forest and XGBoost each scored 54 synthetic sites across three spatial folds. All three models used the same held-out sites, fitted their imputers on training rows and reproduced their predictions after reload. The split checker flagged deliberately shared IDs, overlapping windows and an uncertainty-adjusted embargo violation. The fixture report contains paired predictions and per-fold metrics. Real fold assignment still needs the aligned grid and reviewed support. [Reproduce the baseline checks](../README.md#check-the-cpu-baselines)

## Readiness by workstream

| Workstream | Verified | Open item |
| --- | --- | --- |
| GIS | Public DEM downloaded and sampled. The v0.2 predictor stack passed the automated QGIS checks. [v0.2 handoff](phase2_v02_handoff.md) | Human review of the lake outlines and invalid road cells is pending. The authenticated Earth Engine export remains unverified. |
| Inventory and baselines | 30 dated observations across 23 provisional site IDs. Eight observations at six sites passed review and await cohort freeze. The eligibility audit records counts and window overlap. The three CPU baselines passed on three synthetic folds with common evaluation sites. | Complete point second reviews and corroborate the October 2024 KR Circle and Salem events. The OpenCity municipal hotspot catalog was visible, and the data API returned HTTP 403. Comparison coverage, the aligned grid and real spatial folds are pending. |
| Modelling | The compact FT-Transformer-inspired model and hydrology-aware U-Net passed a synthetic training epoch, validation, tile inference and checkpoint reload on CPU and the RTX A500 Laptop GPU. The U-Net loss ignored unknown and zero-weight pixels. | Time representative workloads on the team's RTX 4000 Ada once the aligned features and reviewed splits are available. Complete model comparison and explanations on supported development folds. |
| Ward and dashboard | The provisional ward table and QGIS layer cover 369 wards and include population, predictor coverage and reviewed flood-site joins. The local Streamlit pilot passed both event-selection tests. | Reconcile mirror names with government notifications. Ward groundwater series, susceptibility exposure and intervention evidence remain pending. |

Ward and population references for the crosswalk and reporting. [Ward vector source](https://bharatlas.com/view/wards_bengaluru_gba) [Official delimitation portal](https://bbmp.gov.in/gba-corporations-delimitation-2025/index.html) [East ward corrigendum](https://data.opencity.in/dataset/863209cb-4ced-4f51-b5c5-156939c50922/resource/4c81c5bc-9fca-4df6-9c82-ae60be3562f7/download/9479.pdf) [CGWB report page](https://cgwb.gov.in/cgwbpnm/publication-detail/1957) [WorldPop India API metadata](https://api.worldpop.org/v3/countries/IND/files?year=2025)

## Provisional ward coverage and population

The run in `runs/ward_analysis/v0.1` contains Parquet and GeoJSON summaries with an input and output manifest. The script repaired eight invalid mirror geometries for analysis and kept corporation and ward IDs as join keys. The v0.2 raster extent fully contains 176 wards, partially intersects 73 and leaves 120 outside. Two of the six reviewed flood sites have uncertainty supports in a single ward. The other four touch multiple wards and remain unassigned.

The WorldPop 2025 native count raster has population data within all 369 wards. Ninety-four contain some NoData, whose area stays outside the reported population support. The sum of the 369 area-weighted estimates agrees with a separate calculation on their combined geometry within 0.01 person. The same check passed for the population inside valid v0.2 predictor cells. These counts are modelled residential estimates on available support.

Five spot checks against WorldPop's polygon API differed by 0.16% to 3.50%. For two of those wards, a direct native-grid cell-centre count reproduced the API totals within 0.1 person. The pipeline uses fractional area overlap as specified in the plan. [WorldPop API reference](https://api.worldpop.org/v3/documentation)

The local ward explorer exports a cited A4 brief using the same display values as the comparison table. Each selected ward gets a map with a scale, population and coverage figures, and links to reviewed flood sources. Verified examples cover a fully contained ward, a partially covered ward, a boundary-crossing site and a ward outside the predictor grid. The report is provisional and labels groundwater evidence as unknown where the ward inputs do.

## Reproduce the local checks

Use Python 3.12 and install the packages in `requirements.txt`. To regenerate the raster, download the two public inputs from the source register and put them at the paths shown below. The checked-in pilot results are enough to open the Streamlit preview. Use a compatible PyTorch installation for the model fixture and `--device cuda` for the CUDA check.

```console
python -m pip install -r requirements.txt
python scripts/build_pilot_raster.py --dem data/raw/pilot/Copernicus_DSM_COG_10_N12_00_E077_00_DEM.tif --wards data/raw/pilot/gba_wards_2025_bharatlas.geojson
python scripts/smoke_test_models.py --device cpu
python -m streamlit run app/pilot_preview.py
```

## Prompt for parallel dataset research

> Research datasets for TETHYS-AI, a Bengaluru urban flood-susceptibility project. Read `implementation.md` and reuse the source IDs in `configs/sources.csv` where applicable. The primary grid is 30 m in EPSG:32643. Use predictors observed through 31 December 2021 and only 2022–2024 evidence for development. The May 2025 outcomes belong to the inventory steward.
>
> Take one lane. **A — Flood inventory:** Find location-specific, dated September 2022 and October 2024 flood evidence, official hotspot resources and genuinely observed comparisons. Deduplicate site-events and record geocode uncertainty and mechanism. **B — Predictors:** Verify GLO-30, MERIT Hydro, Sentinel-2, Dynamic World, dated lakes/drains and optional IMERG. Check exact assets and Bengaluru completeness, and test one small tile. **C — Historical change:** Verify dry-season Landsat coverage for 1988–1992 and 2023–2025, find independent reference material, and check a 2019–2021 predictor only if feasible. **D — Ward and intervention inputs:** Verify GBA geometry and amended ward names, WorldPop, CGWB/India-WRIS station or regional coverage, and dated drain geometry.
>
> Deliver a ranked source table with publisher, exact public URL or asset ID, acquisition dates, coverage, native resolution/CRS, licence, actual access test and result, usable count or coverage, caveats and fallback. Prefer authoritative sources. Distinguish downloads from catalog entries and blocked requests. Include a reproducible sample check and identify P0-ready sources. Use a lane-specific output filename and keep May outcomes out of shared development files.
