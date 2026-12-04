# Dataset availability

**TETHYS-AI · checked on 2 December 2026**

This file lists the data needed for the full project, what we have, and how urgently we need the rest. It is based on the project proposal, `implementation.md`, `configs/sources.csv`, the v3 plans and a check of the main data files. It contains no model scores or private BBMP locations. It does not change the dataset or the v2.1 method.

## Summary

- **We have enough data to run the current v2.1 pipeline**, from training to the provisional map, ward screening and app. Its results are provisional.
- **We do not have enough data for everything in the proposal.** The main gaps are flood evidence, independent checks, drains, groundwater and recharge sites.
- **16 datasets still need work:** 8 high and 8 medium urgency. Some are missing. Others are incomplete, need checking or need rebuilding.
- **The 7 low-urgency datasets are left out** (decision on 2 December 2026). The current pipeline does not need them.
- **Three high-urgency items to start first:** the 40-location check (H1), the May 2025 steward (H2), and requests for flood and non-flood records (H3 and H4).

### What the labels mean

Urgency shows **how soon we need the data**, not how easy it is to get. Only remaining datasets have a label.

| Urgency | Meaning |
| --- | --- |
| 🔴 **High** | A main objective, research question or final check cannot be properly completed without it. Start now |
| 🟠 **Medium** | It fills an important gap, but the current pipeline can run without it if we state the limit |
| 🟢 **Low** | It is optional, outside the main scope, or we have a usable alternative |

| Status | Meaning |
| --- | --- |
| **Available** | We have what the current pipeline needs. This does not mean it is fully checked or licensed for sharing |
| **Partial** | We have some of it, but it is incomplete, unchecked or only suitable for limited use |
| **Rebuild** | It was made before, but the files were not found in either checked copy |
| **Missing** | We do not have usable data. A catalogue link or news report does not count |

## 1. What the full pipeline needs

| Pipeline step | Data needed | Current position | Remaining items |
| --- | --- | --- | --- |
| **1. Flood labels (O1)** | Dated flood locations, official lists, places checked and found not flooded, and location checks | **Partial** | H1, H3, H4, M8 |
| **2. Map inputs (O1, RQ1)** | Terrain, water flow, land cover, lakes, drains and rainfall, all from before 2022 | **Partial.** Nine inputs are ready. Drains, rainfall, TWI/HAND and former lakes are not inputs | H5, M1, M2, M3, M4 |
| **3. Train and compare models (O2, RQ2)** | Listed and background places, map inputs and separate test areas | **Available** for v2.1. The dataset is small | H3, H4 |
| **4. Final test (O2)** | May 2025 flood records, locked until everything is frozen | **No confirmed dataset.** Locked | H2 |
| **5. Lake and built-up change (O3, RQ3)** | Old and recent Landsat maps, plus independent lake, wetland and built-up references | **Partial.** Accuracy has not been checked | H6, M5 |
| **6. Ward results and priorities (O4, RQ4)** | Wards, population, groundwater, drains, drain condition and recharge sites | **Partial.** Ward screening works. Drain-cleaning and recharge rankings cannot be made | H5, H7, H8, M6, M7 |
| **7. Dashboard, PDF and assistant (O4)** | Checked outputs from steps 1-6 and approved project text | **Partial.** Historical maps and ward summaries are available locally. The original 30 m susceptibility raster and live assistant testing are outstanding | Earlier steps and the original v2.1 raster |

## 2. Datasets we have

**Where the files are:**
- **Project folder:** `tethys-ai-main` on this computer.
- **Git:** the `v3` branch. Some newer files may not be in the project folder.
- **Temporary copy:** the working copy used for v3. **It may be deleted, so back up or download these files again.** They are not in Git or the project folder.

### Flood labels

| Dataset | What we have | Where | Status and limits |
| --- | --- | --- | --- |
| BBMP vulnerable points, 2020-21 | PDF with 209 rows. 189 usable points became 175 grouped places; **170 are used** | Project folder; private | **Available, not location-checked.** These are not confirmed floods. Reuse terms are not confirmed |
| Background places | 510 for the main dataset and 280 for the separate check | Project folder, in `dataset.csv`; private | **Available.** Their flood status is unknown. **They are not confirmed non-flooded places** |
| Final modelling table | 974 rows: 170 listed, 510 background, 14 verified and 280 verified background | Project folder; private | **Available** for v2.1 |
| Reviewed floods, 2022-2024 | **14 sites** from 20 reviewed observations. The inventory has 41 observations in total | Git and project folder | **Partial.** This is a separate check only, never training data. Most sites are underpasses, and Marathahalli's location is uncertain |
| OpenCity flood-vulnerable list | Points in the demo files | Git and project folder | **Cross-check only.** It shares much of its data with the BBMP list, so it is not independent |

### Map inputs

| Dataset | Used for | Where | Status and limits |
| --- | --- | --- | --- |
| Combined nine-input map and valid-data mask, v0.3, 30 m | Model training and maps | Project folder | **Available.** The map was rebuilt. Its file hash differs from the original, but its layer summary statistics match |
| Copernicus GLO-30 elevation, 2 tiles | Elevation, slope, TPI at 90 m and 300 m | Temporary copy | **Available.** It includes buildings and trees, and may miss underpasses |
| Sentinel-2, January-March 2019-2021, 54 scenes | NDVI, NDBI, MNDWI | Temporary copy | **Available** |
| ESA WorldCover 2021, 10 m | Built-up share | Temporary copy | **Available.** Built-up land is not a direct measure of impervious surface |
| OpenStreetMap India, 1 January 2021 | Lakes, roads and drain lines | Full download: temporary copy. Lake and drain extracts: Git and project folder. Processed road grid: project folder | **Available.** Lake distance is an input. Roads are used to choose background places. **Drain lines are for reports only** |

### Change, wards and reports

| Dataset | What we have | Where | Status and limits |
| --- | --- | --- | --- |
| Landsat change, 1988-1992 and 2023-2025 | Vector maps, ward tables, summaries and the original rasters in this workspace | Git and project folder | **Partial.** Raster integrity checked (M5). Independent accuracy review remains open (H6). Reporting use only |
| Change cross-checks: JRC water, WSF, GHSL and Impact Observatory | Saved comparison tables. The source rasters were not found | Git and project folder | **Available as results only.** They do not replace a human accuracy check |
| GBA 2025 wards | 369 wards | Git and project folder | **Partial.** They come from a mirror and need an official check (M6) |
| WorldPop 2025 | Population raster, plus ward totals | Raster: temporary copy. Ward totals: Git and project folder | **Available.** These are modelled estimates of where people live |
| Ward screening | Susceptibility, population and screening results | Git | **Available, provisional.** Location reviewers must not open it |
| CGWB groundwater, GWRA 2024 and well tables | One city-wide result and 149 well records. Of these, 142 were matched to wards | Git and project folder | **Partial.** It cannot show groundwater differences between wards (H7) |
| v2.1 susceptibility map and held-out predictions | Map, ward summary and model outputs | Map: project folder. Other outputs: Git | **Available, provisional.** Location reviewers must not open them |
| Text used by the assistant | Approved sections from four project documents | Git | **Available.** The live AI service has not been tested |

## 3. Datasets still needed

### 🔴 High urgency

| ID | Dataset | Needed for | Current status | Where to get it or next step | If we cannot get it |
| --- | --- | --- | --- | --- | --- |
| **H1** | **Location-check results for 40 BBMP points**, from two people who have not seen scores or maps | Trusting the training locations (O1, O2) | **Missing.** The sheets were blank when last checked on 1 December | Two people work separately, following `protocol_v2_audit_guide.md`. **AI answers do not count as either reviewer** | Say that locations are unchecked and all results are provisional |
| **H2** | **May 2025 flood records**, with locations, dates and sources | Final test of the frozen model (O2) | **Locked.** No steward or complete set is confirmed | Name a steward outside the modelling team now. **Only the steward may collect or hold the records. Nobody else, including AI tools, may search for or open them before everything is frozen** | Say that the final test was not run. Do not replace it with data already used |
| **H3** | **More dated, exact flood locations from 2022-2024** | Stronger flood evidence and checks (O1, O2) | **Partial:** 14 reviewed sites. This separate benchmark has targets of 30 and 100 sites | Ask BBMP/GBA, Traffic Police and KSNDMC. Ask WRI India about its reported 2013-2020 flood-event data. Review each site separately. **Do not add sites to v2.1** | Keep the 14-site check and report its limits |
| **H4** | **Places checked during a flood event and found not flooded**, with dates | Real flood and non-flood comparisons (O1, O2) | **Missing.** Background places do not replace these | Ask BBMP/GBA, Traffic Police and KSNDMC for dated inspection records. A place missing from a list does not count | Keep the background places and say that their flood status is unknown |
| **H5** | **Complete official drain map from before 2022**, separating existing and planned drains | Drain distance (RQ1), drain overlap (RQ3) and drain-cleaning ranks (RQ4) | **Partial.** 2021 OSM has 398 km in the wards, or **47%** of BBMP's official 842 km. It failed the preset 80% check | Ask BBMP/GBA, BDA or KSRSAC for the lines, survey date and method. OpenCity's "2022" maps are on hold because their survey date is not proven | Keep drains out of the model. Use OSM for reports and state its gaps |
| **H6** | **Independent references for lake, wetland and built-up change**, including the 165-point human review | Change-map accuracy (O3) and lost lakes or wetlands (RQ3) | **Partial.** All 165 human answers are blank. An AI-assisted review exists, but it is not an independent human check | A person reviews the 165 points using images from the right years. Look for Survey of India maps and dated lake or wetland records | Say "mapped open-water change, accuracy not checked". Do not call it confirmed lake or wetland loss |
| **H7** | **Local groundwater records**, with well locations, depths, seasons and at least 3 comparable years | Finding wards with both flood and groundwater stress (RQ4) | **Partial.** One city-wide result. The well tables cover only 2023-2024, and the plan needs at least 2 wells and 3 years for each ward | Ask CGWB, India-WRIS and the Karnataka groundwater department | Show the city-wide result. Do not claim ward differences |
| **H8** | **Possible recharge sites**, with land access, aquifer and soil suitability, runoff, water quality and contamination data | Recharge-site ranking (O4, RQ4) | **Missing** | Ask BBMP/GBA, BWSSB, CGWB and the Karnataka groundwater department. Qualified experts must check the sites | Do not rank sites. Keep `needs_site_evidence` |

### 🟠 Medium urgency

| ID | Dataset | Needed for | Current status | Where to get it or next step | If we cannot get it |
| --- | --- | --- | --- | --- | --- |
| **M1** | **Rain-gauge records for 2010-2021**, with station locations, times and quality notes | Rainfall input for RQ1 | **Missing.** A 2022 paper used 51 KSNDMC stations for 2010-2019, but we do not have the records | Ask KSNDMC or IMD. Check coverage, gaps and differences between areas | Leave rainfall out. RQ1 cannot rank it |
| **M2** | **MERIT Hydro HAND and upstream area**, about 90 m | Regional water-flow inputs for RQ1 | **Hold.** Bands, access route and terms confirmed. Local data and QA are pending | See the public-data check below | Leave out HAND. Our own TWI, HAND and flow layers failed their checks |
| **M3** | **More detailed terrain, with underpasses and culverts** | Water flow and low points that 30 m elevation data may miss | **Missing** | Ask BBMP/GBA or Survey of India. Check whether any Cartosat terrain data is suitable. It may still miss underpasses | Keep GLO-30 and state this limit. Do not draw underpasses from flood labels |
| **M4** | **Former-water map using only pre-2022 images**, such as 1988-1992 compared with 2019-2021 | Testing former lakes as a model input (RQ1) | **Hold.** The archive has candidate scenes for both periods. The separate map and its accuracy checks are pending | See the public-data check below | Leave it out of RQ1. Keep the separate RQ3 overlap analysis |
| **M5** | **Landsat water and built-up change rasters** | Historical views, rechecking O3 and the final GIS files | **Available locally for provisional reporting.** All 11 raster hashes match the saved run. Independent accuracy review is pending | Keep the original rasters with their manifest. Use the historical tab in the app | Use saved ward tables and vector maps on checkouts without the rasters |
| **M6** | **Official GBA ward boundaries and IDs** | Checking ward totals and reports (O4) | **Partial.** 369 wards from a mirror; 8 shapes needed repair | Compare names, IDs and shapes with the official GBA notice and files | Keep the mirror, name its source and mark it provisional |
| **M7** | **Drain condition, cleaning, blockage, capacity and encroachment records** | Drain-cleaning priorities and encroachment evidence (O4, RQ4) | **Missing.** Reported city totals do not show the condition of each drain section | Ask the BBMP/GBA Storm Water Drain department for dated records linked to each drain section | If H5 and repeat-flood data are available, use the plan's separate three-factor ranking. Otherwise, keep `needs_drain_evidence`. Closeness alone does not prove encroachment |
| **M8** | **More official lists of vulnerable or waterlogging-prone places** | A larger set of listed places (O1) | **Missing.** Reports mention other lists, but we have no complete list that passes our rules | Ask BBMP/GBA, Traffic Police and KSNDMC. Use `data_expansion_rules.md` and remove repeats. **Do not add the reported totals together** | Keep the 170 listed places. Call the study small and exploratory |

### Public-data check, 2 December 2026

The project drive had about 220 GB free. The review queried public documentation and Landsat catalogue metadata. No new raster was downloaded, accepted or added to v2.1.

- **M2.** MERIT Hydro v1.0.1 supplies `hnd` (metres above drainage) and `upa` (upstream area in km²) at 3 arc seconds. The provider's standalone download requires registration, a licence choice and a password. Options are CC BY-NC 4.0 and ODbL 1.0. The Bengaluru study area falls within the 10–15°N, 75–80°E tile. Two 6,000 × 6,000 float32 tiles would be 288 MB uncompressed, but the provider bundles tiles into much larger packages. The Google Earth Engine catalogue exposes both bands for a study-area export with an authorised project. Package size and export access were not verified. Before acceptance, pin the licence and source version, inspect CRS, NoData, units and study-area coverage, and compare channels and elevation patterns against dated evidence. At this resolution, use it only for regional drainage context. Record native resolution when aligning to 30 m. [MERIT Hydro documentation and data policy](https://global-hydrodynamics.github.io/MERIT_Hydro/) · [Earth Engine catalogue](https://developers.google.com/earth-engine/datasets/catalog/MERIT_Hydro_v1_0_1)
- **M4.** USGS Landsat Collection 2 Level-2 is public-domain imagery. A metadata-only query for Landsat 8 Tier 1, path/row 144/051, January–March and up to 60% scene cloud cover found 6 candidate scenes in 2019, 6 in 2020 and 5 in 2021. The saved Landsat run lists 10 Landsat 5 scenes from 1988–1992. The 17 later-period scenes would take about 439 MB for eight uncompressed 16-bit clipped bands on the saved grid, before intermediate outputs or source-read overhead. Actual transfer size and per-pixel clear observations remain untested. Use the existing pre-2022 and historical scenes only for a separate build. Freeze screening, cloud and saturation masks, sensor harmonisation, minimum clear years/observations and water thresholds before looking at model scores. Check mapped water with dated independent references and retain uncertainty classes. The 2023–2025 endpoint is reserved for the reporting workflow. [USGS product and access details](https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products) · [Planetary Computer Landsat catalogue](https://planetarycomputer.microsoft.com/dataset/landsat-c2-l2) · [Saved historical scene list](../runs/historical_change/v0.1/scenes.csv)
- **M5.** The original files were recovered locally after the earlier missing-file entry. All 11 GeoTIFFs matched the manifest SHA-256 and grid (EPSG:32643, 30 m, 1,286 × 1,254). The two change maps contain their six classes, declare NoData as 255 and match the common valid footprint across 1,612,644 cells. The rasters total about 88 MB and are Git-ignored. These checks establish file integrity and coverage. Independent accuracy review remains pending. [Saved manifest](../runs/historical_change/v0.1/manifest.json) · [Historical-change methods and limits](historical_change_v0.1.md)

### 🟢 Low urgency: left out of the project

**Decision, 2 December 2026:** we will not collect or rebuild these. Do not claim any result that needs them. Saved reports and tables from earlier work (L3 and L6) can still be used, with their stated limits.

| ID | Dataset | Needed for | Current status | Why we can leave it out |
| --- | --- | --- | --- | --- |
| **L1** | GPM IMERG rainfall, about 10 km | Regional rainfall background | **Missing** | It is too coarse to show local street-level differences. M1 is more useful |
| **L2** | Dynamic World | Another built-up layer | **Missing** | WorldCover 2021 is already used |
| **L3** | Sentinel-1 flood evidence rasters for 2022 and 2024 | Extra flood checks | **Rebuild.** Reports are saved, but the rasters were not found | Past results gave little help with built-up areas. They must not be used as confirmed flood labels |
| **L4** | Landsat maps between the two main periods, such as 1998-2002, 2008-2012 and 2018-2020 | A more detailed change timeline | **Missing** | The two main periods come first. A 2019-2021 input map is covered by M4 |
| **L5** | Schools, hospitals and other public facilities, with dates and coverage | Extra ward exposure measures | **Missing** | Population estimates are already available |
| **L6** | Saved source rasters for JRC, WSF, GHSL and Impact Observatory | Repeating the change cross-checks | **Rebuild.** The comparison tables are saved, but the rasters were not found | Download them again only if these checks need to be repeated |
| **L7** | Event rainfall, water depth, drain flow and live sensor data | Forecasts or flood simulation | **Missing** | These are outside the main map's scope. Other dates may be requested, but the May 2025 lock still applies. Flood locations and dates are covered by H3 |

### K-GIS check, 2 December 2026

An AI web reader read the [sectors](https://kgis.ksrsac.in/kgis/sectors.aspx) and [downloads](https://kgis.ksrsac.in/kgis/downloads.aspx) pages of K-GIS, run by KSRSAC. **No data was downloaded, accepted or added.** No flood-location layers were opened.

| Item | What is listed | Status |
| --- | --- | --- |
| **M6** | Ward and town boundaries, chosen by district | **Hold.** Bengaluru coverage, date and match with the current GBA wards are not confirmed |
| **M1** | Rain-gauge and weather stations | **Hold.** Rainfall records for 2010-2021 were not found |
| **H7** | Observation wells and a link to the Antarjala Dashboard | **Not checked.** Well type and depth records are not confirmed |
| **H6** | Wetland layer | **Hold.** No date, so it cannot show change since 1990 |
| **H8** | Water-harvesting structures. No download link was visible | **Hold.** Existing structures do not show which new sites are suitable |
| **H5, M3, M7** | No stormwater drain, detailed terrain or drain-condition layer was found on these two pages | **Not found there.** Sewer lines are not stormwater drains |

**Terms:** commercial use is not allowed. The site warns of legal action for data leaks or misuse, and no permission to share the data was found. Ask KSRSAC before using or publishing it, and **keep its files out of Git**. The layer, metadata and Web API pages were not checked.

**Follow-up, 2 December 2026.** The [K-GIS data access review](kgis_data_access_review.md) also covers the official Layers, Metadata, Master Tables, Web API documentation and the public Antarjala login page. It found a ward code schema, a groundwater observation-well entry and a generic Drainage entry. Bengaluru coverage, dates and reuse permission remain open. The [draft KSRSAC request](kgis_data_access_review.md#draft-request-to-ksrsac) asks for those details without requesting flood-location records.

### Synthetic data for code tests

**None of the items above is available because of synthetic data.** The [practice run](synthetic_dry_run.md) and [combined run](hybrid_run.md) use made-up data to test the code. Their scores, maps and rankings are not project results. A dataset that never arrives must be left out of the real version, not replaced with synthetic data.

## 4. Permissions and backups

These are not new datasets, but they affect what we can use or share:

1. **BBMP and Citizen Matters reuse terms are not confirmed.** Keep the PDF copy, point names, coordinates, `dataset.csv` and audit sheets out of public Git.
2. **The cleaned BBMP list still needs a human comparison with the PDF.** This is separate from H1.
3. **Back up the files found only in the temporary copy:** GLO-30, Sentinel-2, WorldCover, the full OSM download and the WorldPop raster. They total about 6 GB, so check free space first.
4. **Record credits, dates and reuse terms for every source.** A download link is not permission to share the data.
5. The [draft data requests](data_request_templates.md) now cover drain maps and condition, groundwater, recharge sites, and the other records held by outside organisations. They are unsent.

## 5. Plan for the high and medium items

**Keep v2.1 as the baseline and carry on with the report while this work happens.** Agree one data cut-off date as a team, and leave enough time before submission to check, build and run a new version. Anything not checked by then uses its fallback in section 3.

| Step | What to do | Items | Who | Done when |
| --- | --- | --- | --- | --- |
| **1. Set up** | Choose two location reviewers who have not seen scores or maps, and a May 2025 steward outside the modelling team. Set the data cut-off date. Back up the temporary files | H1, H2 | Team | Names, date and backup are recorded |
| **2. Send requests** | Finish the templates, add the missing items and send one joint request to each organisation. Ask for no May 2025 data | H3, H4, H5, H7, H8, M1, M3, M6, M7, M8 | One person sends and tracks them | Each sent date and reply is recorded |
| **3. Human checks** | Two people separately check the 40 BBMP locations. Another reviewer checks the 165 lake and built-up points without seeing the answer key. Look for dated lake and wetland records | H1, H6 | Human reviewers | H1 has a pass or fail result, and H6 accuracy is reported |
| **4. Public data** | Find or rebuild the change rasters. Get MERIT HAND. Try the pre-2022 former-water map. Compare wards with official sources | M2, M4, M5, M6 | Data team; Claude can help with processing | Each item is accepted, held or rejected, with a reason |
| **5. Check replies** | Save the original files, hashes and terms. Check dates, meaning, coverage, locations and repeats without using model scores | H3, H4, H5, H7, H8, M1, M3, M7, M8 | Data team, plus a second checker | Each dataset is accepted, held or rejected |
| **6. Decide once** | At the cut-off, choose a path below. Do not test inputs one by one to see which improves the score | Items that passed | Team | The decision is recorded before any new model run |
| **7. Build** | Update ward outputs with accepted data. Drain-cleaning and recharge rankings need all their required evidence. Update the app, PDF and report | H5, H7, H8, M5, M6, M7 | Project team | Each result has the evidence it needs, or its fallback is used |
| **8. Final test** | Freeze the method, model, map, cutoffs and test rules. Then the steward runs May 2025 once | H2 | Steward | The result is reported, even if it is poor |

### Choose one path at step 6

| What happened | What to do |
| --- | --- |
| **H1 passed, and there is no new model data** | Keep v2.1. Rerun the model, lake and drain steps to update their status |
| **H1 failed** | Fix the location method for the **full list**, not just the 40 points. Make a new version and check a new sample. Keep the old sheets and results |
| **H1 was not done** | Keep v2.1 and mark the locations unchecked and the results provisional |
| **New data passed and would change the training places, backgrounds, model inputs or 14-site check** (H3, H4, H5, M1, M2, M3, M4 or M8) | Put all accepted changes into **one v3.0**. Commit its rules first, and keep v2.1. Compare both on the same v2.1 test rows, with matching train/test gaps, as required by `data_expansion_rules.md`. Those areas have already been seen, so any gain is exploratory |
| **Only ward or reporting data passed** (H6, H7, H8, M5, M6, M7, or H5 used only in reports) | Update and version the affected outputs. Do not retrain the models |

If H1 failed and new model data also passed, fix the locations first, then include both changes in the same new version. If both model and reporting data passed, do both of the steps above. Never add flood sites to training and also use them as a separate check. Checked non-flooded records apply only to their recorded places and dates. Do not treat them as places that never flood.

**Do not delay the report while waiting for replies.** If a dataset arrives after the cut-off, record it for future work.

## 6. Before adding any dataset

1. **For new flood-place lists, follow `data_expansion_rules.md`.** The exact version must be proven to have been public before 1 May 2025. Private replies from agencies may not meet this rule. If so, keep them on hold. Any rule change needs team approval and a new version before the data is used.
2. Model inputs must show conditions from **before 2022**, and must pass quality and coverage checks **before** any model test.
3. Never guess locations or use made-up flood places. Do not choose data because it improves a score.
4. Any new training data or model input needs a **new protocol version**. Save the rules first, keep v2.1 and compare both fairly.
5. Except for the steward's locked set, do not search for or use May 2025 flood details. Never train on the 14 reviewed sites.

**Update this file when a dataset arrives, is checked or is rejected. Record the date and evidence. Do not mark a dataset as available based only on a link, news report or AI answer.**
