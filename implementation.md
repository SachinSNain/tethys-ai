# TETHYS-AI implementation plan

- **Project** · Explainable machine learning and Transformers for urban flood hotspot mapping and intervention planning in Bengaluru
- **Project brief** · TETHYS-AI GIS project proposal for Bengaluru
- **Pilot results** · [Pilot readiness](docs/pilot_readiness.md)

**Delivery window** · The existing six-to-seven-day submission target sets the time limit. Phase exit checks govern handoffs. See the [current phase](#current-phase) for verified progress and blockers.

> **Proposed change, 1 December 2026:** [Protocol v2](docs/protocol_v2.md) adds a separate benchmark using BBMP's 2020-21 vulnerable points for training and held-out testing. These are not confirmed floods. The verified sites become a secondary check. If the team approves it, its rules replace the development-label, sampling, split, tuning and model-selection rules below **for that benchmark only**. The verified-site inventory, its evidence rules and the 30- and 100-site targets do not change. May 2025 stays locked. Until approved, Protocol v2 results are provisional.

## 1. Scope and research design

Produce a city-scale map of **urban pluvial flood susceptibility**, meaning the relative tendency of a location to experience rainfall-driven surface flooding under the conditions represented by the inventory. The core map uses static or long-term predictors and supports planning. Live warnings, event timing, water depth, return periods and drain capacity require additional observations or hydraulic modelling and are outside this implementation. Use **susceptibility** for the model output, **exposure** for the population and assets in susceptible areas, and **intervention priority** for a documented combination of evidence layers.

| Proposal objective | Implementation | Evidence at delivery |
| --- | --- | --- |
| O1. GIS stack and inventory | Align features on a 30 m primary grid. Curate official hotspots and evidence from the September 2022, October 2024 and May 2025 events. | Grid manifest, feature dictionary, flood inventory, observation coverage map, data QA report |
| O2. Compare and explain models | Run logistic regression as a simple reference and compare Random Forest, XGBoost, FT-Transformer and a hydrology-aware U-Net on common spatial blocks. Evaluate the frozen candidate on May 2025. | Fold assignments, out-of-fold predictions, metrics with uncertainty, SHAP and applicable Grad-CAM |
| O3. Reconstruct 1990–2025 change | Map historical and recent lake water extent and built-up cover at Landsat scale. Overlay dated and official hotspot inventories with lake-loss and drain-buffer layers. | Change maps, accuracy assessment, overlap counts and rates with denominators and uncertainty |
| O4. Deliver ward tools | Aggregate susceptibility, exposure, change and groundwater evidence. Rank desilting inspections and recharge feasibility investigations. Serve results and ward PDFs through Streamlit and a retrieval-augmented assistant. | QGIS project, ward and candidate tables, interactive dashboard, cited assistant responses and PDF export |

Research questions drive the final analysis. RQ1 asks which feature groups contribute to held-out predictions and how consistently. RQ2 asks whether either deep model improves on the strongest tree baseline under the same split and observation-level metrics. RQ3 asks how much of the documented hotspot inventory overlaps mapped lost lake or wetland extent, with drain overlap reported separately. RQ4 asks where each intervention merits investigation and how many wards have evidence of both high susceptibility and groundwater stress.

The retrospective susceptibility map uses predictors observed through 31 December 2021, with dated 2022–2024 records for development and May 2025 for final event evaluation. Show the predictor vintage on all map and report views. The historical change and ward reporting layers have their own vintages. Start at 30 m on a versioned study boundary in WGS 84 / UTM Zone 43N (`EPSG:32643`). Freeze pilot settings before model comparison and record changes in the project configuration. [Phase plan](#13-phase-based-build-and-delivery-plan) [Configuration to freeze](#15-configuration-to-freeze)

| Priority | Six-day scope |
| --- | --- |
| P0 · Submission | Verified 30 m stack and inventory, spatial benchmark with logistic regression, RF, XGBoost and FT-Transformer, U-Net experiment or documented pilot limitation, basic SHAP and applicable Grad-CAM, frozen susceptibility raster and May evaluation, historical endpoint analysis with reference review, ward and intervention evidence, local dashboard, source-backed LLM assistant and PDF. If the LLM is unavailable or fails grounding, ship the deterministic fallback and report the LLM deliverable as incomplete. |
| P1 · After P0 | Feature-group ablation, richer explanations and historical accuracy assessment, fold/seed map stability, intervention-weight sensitivity, and deeper retrieval or LLM evaluation. |
| P2 · Stretch | 10 m comparison, intermediate historical epochs, dense-mask segmentation, repeated seeds, broad tuning, event forecasting, embeddings and public deployment. |

### System flow

```mermaid
flowchart LR
    A[Earth Engine imagery and climate] --> B[Aligned predictor rasters]
    C[GIS boundaries, drains and terrain] --> B
    D[Flood observations and coverage] --> E[Frozen development folds]
    D --> M[Locked May 2025 observations]
    B --> F[Logistic, RF, XGBoost, FT-Transformer and U-Net]
    E --> F
    F --> G[Development evaluation, explanations and frozen raster]
    G --> N[Final May evaluation]
    M --> N
    A --> H[1990 to 2025 lake and built-up analysis]
    G --> I[Ward statistics and intervention screening]
    H --> I
    J[Groundwater and exposure data] --> I
    I --> K[QGIS maps and Streamlit dashboard]
    K --> L[Cited ward assistant and PDF reports]
```

## 2. Data acquisition and provenance

Create `configs/sources.csv` before combining datasets. Record `source_id`, publisher, source URL or Earth Engine asset ID, retrieval date, version, observation and publication dates, spatial coverage, native resolution, CRS, licence, usage restrictions, expected files, checksum, owner, access status, usable record count or raster coverage, priority and fallback. Preserve immutable raw snapshots. Keep separate predictor, label and reporting manifests, and reject label-derived predictors.

| Source | Intended use and checks |
| --- | --- |
| BBMP/GBA hotspot lists, Bengaluru Traffic Police advisories, dated public reports | Preserve original records and source citations. Use dated, attributable events with adequate positional certainty for benchmark labels. Treat the proposal's approximate official hotspot count as an acquisition lead. Record the actual deduplicated count and gaps. Check the official drain master plan for mapped low-lying areas and corroborate reporting dates. [BBMP drain master plan](https://data.opencity.in/dataset/1d0768dd-c964-48fc-bee0-087ec40ce926/resource/7f847755-a4ab-4ee4-b4e7-410e1e6a2323/download/ec7703be-3579-4d8b-be48-8fe022a3a2b7.pdf) |
| BBMP/GBA/municipal boundaries and stormwater drains | Freeze the study extent and ward reporting version independently. Verify ward geometry and IDs against the GBA final-notification portal. If a licensed ward vector is unavailable, use a verified archival ward layer with its vintage displayed and publish its coverage. For drains, obtain a dated municipal network where possible. OpenStreetMap waterways may fill a documented sensitivity layer, with coverage and licence recorded. Keep drainage geometry with unverified vintage out of the benchmark feature stack. [GBA ward delimitation portal](https://bbmp.gov.in/gba-corporations-delimitation-2025/index.html) [BBMP drain master plan](https://data.opencity.in/dataset/1d0768dd-c964-48fc-bee0-087ec40ce926/resource/7f847755-a4ab-4ee4-b4e7-410e1e6a2323/download/ec7703be-3579-4d8b-be48-8fe022a3a2b7.pdf) |
| Sentinel-1 GRD and Sentinel-2 surface reflectance | Use same-orbit Sentinel-1 scene pairs and usable cloud-free Sentinel-2 where available for event evidence. Build a separate pre-cutoff Sentinel-2 composite for spectral predictors. [Sentinel-1 catalog](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S1_GRD) [Sentinel-2 collections](https://developers.google.com/earth-engine/datasets/catalog/sentinel-2) |
| Copernicus GLO-30, Cartosat where accessible, and MERIT Hydro | Start with Copernicus surface elevation at roughly 30 m. Compare Cartosat only if coverage, vintage and permissions are adequate. Use MERIT Hydro HAND (height above nearest drainage) and upstream area at about 90 m as regional proxies. Record the acquisition coverage for each terrain layer. [Copernicus DEM catalog](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_DEM_GLO30_2024_1) [MERIT Hydro catalog](https://developers.google.com/earth-engine/datasets/catalog/MERIT_Hydro_v1_0_1) |
| Dynamic World and ESA WorldCover | Use pre-cutoff Dynamic World built-class frequency or built-class probability summaries as **built-up proxies**. Keep WorldCover 2020 as a cross-check. Quantify mapped built area at neighborhood scales. An impervious fraction requires independent impervious reference data. [Dynamic World catalog](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1) [Sentinel and WorldCover catalog](https://developers.google.com/earth-engine/datasets/catalog/sentinel/) |
| Landsat Collection 2 surface reflectance and JRC Global Surface Water v1.4 | Use Landsat 5–9 as available to reconstruct water and built-up change through 2025. Use the selected JRC v1.4 product as corroboration through 2021 and retain its valid-observation mask. [USGS Landsat surface reflectance](https://www.usgs.gov/landsat-missions/landsat-collection-2-surface-reflectance) [JRC v1.4 catalog](https://developers.google.com/earth-engine/datasets/catalog/JRC_GSW1_4_GlobalSurfaceWater) |
| GPM IMERG V07 and KSNDMC gauges | Derive rainfall climatology from complete pre-cutoff years. Request gauge metadata, timestamps and records, then check temporal completeness and overlap. Reserve event totals for context or a separately validated event-conditioned experiment. IMERG is a coarse regional measurement at approximately 0.1° and may show limited variation within Bengaluru. [NASA IMERG Earth Engine catalog](https://developers.google.com/earth-engine/datasets/catalog/NASA_GPM_L3_IMERG_V07) |
| CGWB, India-WRIS and aquifer maps | Request groundwater depths, monitoring well coordinates, well type/date metadata and relevant aquifer or assessment-unit polygons. Use approved public reports and mapped regional evidence where station data are sparse. [CGWB Bengaluru aquifer mapping report](https://cgwb.gov.in/cgwbpnm/publication-detail/1957) |
| WorldPop and authorized public infrastructure layers | Choose a documented reference year close to the reporting period. Keep WorldPop at its source support and treat it as estimated residential exposure. Roads and public facilities add separate asset measures where coverage is known. [WorldPop R2025A catalog](https://developers.google.com/earth-engine/datasets/catalog/WorldPop_GP_100m_R2025A_v1_pop) |

Use an authoritative municipal footprint consistent with the proposal's source coverage. Process upstream terrain and drainage context beyond the boundary, then clip publication layers to the study footprint. Where reporting wards extend beyond that footprint, record `ward_area_coverage_pct`, show partial coverage and exclude weakly covered wards from citywide ranks. If ward boundaries change between sources, join observations by geometry and publish the boundary date with the composite key `boundary_version + corporation_id + ward_id`. Never merge wards by name alone. Test validity, duplicates, overlaps, gaps and exclusions before accepting the boundary and drain network.

### Phase 1 source and pilot readiness gate

- Verify access and licensing with one real 30 m export and one traceable geocode. Count usable, independently geocoded sites by event, label type and geography from the sources accessed so far. Record likely gaps and access requests for official coordinates, dated observations, historical drains, ward vectors and monitoring wells. Treat the proposal's approximate hotspot count as a source lead.
- Start with GLO-30, Sentinel-2, MERIT Hydro, Dynamic World or WorldCover, Landsat and suitable water history. Use dated, attributable reports when official coordinates are missing. Use the documented archival ward option when necessary and regional groundwater evidence or an unknown status where direct measurements are unavailable. Treat IMERG, gauges and Cartosat as conditional additions.
- Close the source and pilot phase with the source register, a working environment, site-count estimates and recorded blockers. Accept the feature stack and freeze the supported cohort during the analysis-ready inputs phase. If coverage or independent site counts fall short, narrow the pilot using development evidence. If a defensible spatial split remains unavailable, publish descriptive maps and documented model experiments with benchmark status marked unavailable.

## 3. Flood inventory and sampling

### 3.1 Collect, geocode and reconcile evidence

1. Create one raw evidence record per advisory, list entry, map annotation or image observation. Keep `evidence_id`, `event_id`, local event date/time, publication date, source IDs, original place text, geometry, positional uncertainty in metres, evidence type, reviewer and permission to publish. Use `Asia/Kolkata` for event dates and UTC for scene timestamps.
2. Geocode junctions, underpasses and road segments in QGIS. Save the source and method, preserve segment geometry where appropriate and assign precision based on the source detail. Second-review all admitted benchmark geocodes, including ambiguous sites, duplicates and possible non-pluvial incidents. Keep coarse neighborhood observations for context and use a provisional 50 m uncertainty cutoff for point labels.
3. Create `site_id` clusters from shared place identity and spatial proximity, checking opposite carriageways, multilevel crossings and nearby distinct flooding mechanisms. Merge duplicate reports into one `site_id × event_id` record with all source IDs intact. Keep undated official hotspots in a mapped inventory and overlay analysis. If a record has independently verified 2022–2024 attribution, it may enter development. Retain repeated events for documentation and evaluate by site where dependence matters.
4. Classify observations as confirmed or corroborated positive, likely positive, covered comparison, background or unknown. A covered comparison needs evidence of an observable, apparently dry location in an event or an explicit documented field observation. Date and scope remain attached. Unreported areas remain unknown. Label permanent open water and ambiguous lake edges separately. Record fluvial, sewage and uncertain incidents for audit and exclude them from the primary pluvial benchmark unless there is credible pluvial evidence.

### 3.2 Construct satellite evidence

- Start with the September 2022 Mahadevapura event. Inventory scenes relative to onset and peak. Select compatible Sentinel-1 GRD scenes by mode, polarization, pass and relative orbit, then compare the event acquisition with a dry pre-event reference with valid overlapping coverage. Work consistently in decibels or linear power and document thresholds and targets. Screen radar shadows, layover, permanent water, known wet ground and urban double-bounce ambiguity. Use Sentinel-2 or dated corroboration when available.
- Store permanent water, transient water candidates, observable comparison footprint and unknown visibility separately. Save timestamp differences, scene IDs and confidence masks with every derived product. A late overpass or missing image leaves parts of the event unobserved. Use a stratified visual review of detections and misses. Keep tentative masks as weak labels in a declared experiment and use independent observations for any claimed external accuracy.
- Use post-event radar, optical and event reports only for labels or evaluation context. Exclude any band, distance raster or other derivative of the inventory and event inundation from predictor exports.

### 3.3 Fix the evaluation unit before sampling

Use one static development row per unique site. **A site with an eligible confirmed or corroborated 2022–2024 pluvial flood is positive.** A dry observation at the same site during another event stays in the event evidence table. A static covered comparison requires credible dry evidence with comparable observation opportunity and no eligible development positive at that site.

Preserve positive point or polygon geometry. For accurately geocoded point locations, extract the central cell in training. For polygons, extract a capped, spaced set of interior cells with site-normalized weights. Before splitting, group related sites with overlapping support or a shared raster cell. Where opposite labels collide in one cell, review the evidence and grid support, then exclude unresolved conflicts from the benchmark and log them. At evaluation, use the median valid score within each fixed observation geometry or point uncertainty buffer. Apply one minimum valid-coverage rule to all models and report exclusions. Keep exact-point extraction as a sensitivity test.

Create a covered comparison cohort with the same spatial support and similar observation opportunity as positives. Match by catchment, built-up setting and road access where appropriate, including difficult urban sites. When credible dry evidence is sparse, use a **positive-versus-background benchmark** and report covered comparisons and background separately.

- **Evaluation background:** Freeze the outer benchmark using declared coverage, matching rules and a provisional 100 m exclusion around eligible development positives. For an inner validation cohort, use only evidence inside its parent outer-training partition. Increase the distance where location uncertainty warrants it. Excluding near-positive backgrounds can make discrimination easier. Specificity in this benchmark describes the sampled background, rather than citywide dry locations.
- **Training background:** Start with the candidate pool before positive-based exclusions. Assign candidates to split geometries first. For each inner and outer training partition, apply positive-based exclusions using only evidence in that training partition. Apply class balancing or weights only there, with caps per source, site and polygon. Construct the final refit cohort from eligible development data using the same training policy.
- Aryan freezes and hashes `sampling_manifest.parquet` with shared training and evaluation eligibility, weights, seeds and reasons for exclusion. Each primary model uses the same sites per split. Use the locked May cohort only for final evaluation. If time permits, compare 50 m, 100 m and 200 m exclusion policies on development data.

The inventory and benchmark owner stewards the May 2025 event file. Freeze its event window, duplicate resolution, observation support and usable cohort before modelling. Keep its outcomes outside development sampling, threshold tuning, feature selection and error review. At final evaluation, flag earlier observations at the same location and report results separately for previously recorded and new sites. Treat the latter as unseen-site evidence within May 2025. If no credible comparison cohort exists for the event, evaluate hotspot capture and spatial rank without deriving negative-class metrics.

**Inventory gate:** Publish independent site counts by confidence, class, event and fold alongside coverage, geocode review and deduplication logs. Aim for at least 100 development positives and preferably 200 or more, 1–3 eligible comparison or background sites per positive, ideally 20–30 or more of each class per validation fold, and about 30 or more distinct May sites. These are planning targets. With only 30–50 reliable development positives, prioritize logistic and tree models and label deep results exploratory. Reduce the fold count or narrow the supported pilot extent when justified by coverage. Keep the May holdout and report uncertainty from actual independent sites.

## 4. GIS feature production

### 4.1 Specify the common grid

- Snap the study bounding box to a single 30 m lattice origin. Write `[30, 0, x_min, 0, -30, y_max]`, dimensions, band order, NoData, validity and study masks, tile index and pixel-centre convention to `grid.json`. Use `EPSG:32643` for analysis and Earth Engine `crs` with `crsTransform` for consistent exports. Use `EPSG:4326` for GeoJSON exchange and `EPSG:3857` for Leaflet display. [Earth Engine image export guide](https://developers.google.com/earth-engine/guides/exporting_images)
- Give each band a unit, reference window, native resolution, resampling rule, data-quality requirement and valid range. Use nearest neighbour for class labels and masks. Use an appropriate continuous method for surface predictors and area-weighted means or sums for aggregate fractions and counts. Derive flow and slope at terrain resolution, then align the resulting bands. Preserve categorical flow direction within its original routing grid.
- Track the native support of Sentinel-2 bands (10–20 m), GLO-30 and Landsat (~30 m), MERIT Hydro (~90 m) and IMERG (~0.1°). Limit the displayed zoom to what the predictors and label precision support. For an optional 10 m run, use the same origin, observation supports and folds, with comparable physical neighborhoods and patch sizes. At 10 m a fixed extent has nine times as many cells as at 30 m.

### 4.2 Build the pre-event feature stack

| Feature group | Implementation |
| --- | --- |
| Terrain | Mosaic DEM tiles into a metric working grid, inspect seams and derive elevation, slope in degrees, and topographic position index `elevation - neighborhood mean` at proposed 90 m and 300 m radii. Mark terrain impacted by building surfaces or uncertain edits. |
| Local hydrology | In QGIS/GRASS or SAGA, keep the original DEM for terrain and possible depression analysis. Build a separately conditioned DEM on the upstream domain for flow routing. Inspect pits, flats and known culverts, and document the routing method and depression policy. Calculate log flow accumulation and topographic wetness index `ln(a / max(tan(slope_radians), epsilon))` with specific contributing area `a` in metres and a documented slope floor. Flag edge-truncated catchments and compare routing with contours and authoritative drains. GLO-30 includes structures and may miss underpasses. [Copernicus DEM catalog](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_DEM_GLO30_2024_1) |
| Regional hydrology | Align MERIT HAND and upstream area, document channel support, and test whether their grouped ablation improves or weakens performance. Group highly correlated terrain and hydrology features for interpretation. [MERIT Hydro catalog](https://developers.google.com/earth-engine/datasets/catalog/MERIT_Hydro_v1_0_1) |
| Lakes and drains | Compute distance in metres to pre-cutoff permanent lake edges and independently verified drain lines, plus local mapped drain density or distance-decay channels. Flag areas with incomplete network mapping. Use a lake-loss predictor only from epochs ending by the reference cutoff, such as 1988–1992 vs. 2019–2021. Use the 2025 loss product in the overlay analysis. |
| Spectral and land cover features | Use `COPERNICUS/S2_SR_HARMONIZED` with cloud/shadow QA, a pinned same-season pre-2022 window and a minimum clear-observation count. Compute NDVI `(B8-B4)/(B8+B4)`, NDBI `(B11-B8)/(B11+B8)` and MNDWI `(B3-B11)/(B3+B11)`. Align bands at their appropriate support, mask zero denominators and document 20 m SWIR support. Use Dynamic World bands to derive clearly named proxies such as `built_probability_mean`, `built_class_frequency` and `neighborhood_built_fraction`. Keep observation counts as QA. [Sentinel-2 surface reflectance](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED) [Dynamic World catalog](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1) |
| Rainfall climatology | If the pilot shows useful spatial variation, add one or two IMERG summaries from complete years in 2001–2021, such as monsoon mean and upper-tail daily depth. Convert mm/hour to half-hour depths using 0.5 hours. Pin stream, units, complete-day policy and aggregation timezone. Use IST for event comparisons. Keep May rainfall with event context and use a separate experiment for event-conditioned inputs. [IMERG V07 catalog](https://developers.google.com/earth-engine/datasets/catalog/NASA_GPM_L3_IMERG_V07) |

Start with roughly 12–18 variables from elevation, slope, TPI at 90 m and 300 m, TWI, log flow accumulation, HAND, NDVI, NDBI, MNDWI, built-up proxies and distance to pre-cutoff water. Add dated drain distance or density and climatology where supported. Include the 1988–1992 versus 2019–2021 former-water predictor only if it passes QA by the Phase 2 feature freeze. Otherwise, record its omission in the common feature manifest and continue training. The 2023–2025 endpoint is for historical analysis. Adding a dated predictor later requires a separately versioned development comparison. If omitted, report RQ1 without a former-water attribution and retain the RQ3 overlap analysis.

Freeze the terrain tool and version, D8 or multiple-flow routing, fill/breach policy, contributing-area units, conversion to specific contributing area, slope floor, accumulation transform (start with `log1p` for nonnegative values), TPI radii, upstream domain, halos and edge flags. For example, convert cell-count accumulation to area using cell area before dividing by the documented effective contour width. Check units and finite values on the pilot tile.

Pilot the Sentinel-2 composite over a common season in 2019–2021. Freeze dates, cloud/shadow QA, minimum clear observations, reducer and resampling using imagery coverage and QA. Align the optical and Dynamic World periods where practical and preserve SWIR support.

Keep **input validity**, **flood observation coverage** and **model applicability** distinct. Input validity describes predictor availability, observation coverage describes which locations could be labelled, and applicability describes similarity to the development predictor distribution. Flood reporting density and observation opportunity are for sampling and QA. Optional predictor-missing flags follow the fitted feature schema.

The fixed benchmark uses predictor observations through 2021. Record release lag to clarify the retrospective design. If a verified pre-cutoff drain layer is unavailable, use dated hydrography or water-distance layers for modelling and current drains for reporting overlays. All four primary models use the same ordered predictor list. The logistic reference uses a declared subset. If expected predictors lack coverage, publish coverage flags and freeze a reduced common stack before comparisons. A contemporary predictor map would require a separate version and evidence of temporal transfer.

### 4.3 Export and verify

1. Pilot a tile covering a known waterlogged area and a contrasting upland. Test cloud masks, realistic value ranges, drain/lake alignment and sample extraction against QGIS. Keep May evidence locked throughout.
2. Use Earth Engine batch exports for satellite and climate composites and GeoTIFF tiles. Record task IDs, success, configuration hash and retry history. Use local Rasterio/GDAL to validate dimensions, transform, band order, masks and metadata, and to combine local terrain and vector-derived layers. Process neighborhoods with halos so seams do not distort gradients or distance features.
3. Export the aligned stack with a separate validity and study mask. Treat categorical unknown, zero and numeric nodata distinctly. Write predictor tiles as cloud-optimized GeoTIFFs (COGs), labelled training tables as Parquet, and vectors as GeoPackage. Generate previews, field summaries, native-resolution annotations and NoData coverage by ward.
4. Run a reproducible round trip from a coordinate to grid row/column, tile, extracted feature vector and QGIS display. Verify common grids and the expected dtype, matching CRS, expected checksums and exact input band order before training and inference.

## 5. Spatial splits and experiment controls

1. **Freeze the benchmark.** Create a versioned evaluation manifest for 2022–2024 and store the May 2025 event separately. Assign the site and all of its observations to one development group. If uncertainty buffers, polygon footprints or common source polygons cross blocks, merge the affected groups or reserve examples for a sensitivity set. Keep each observation, polygon and its derived samples together.
2. **Build contiguous folds.** Pilot 2 km blocks grouped into three geographically distinct folds when supported by independent site counts. Balance positive and comparison sites while keeping neighboring groups together where appropriate. Check catchments, spatial autocorrelation and patch footprints. Save block geometries, assignments and class counts. Wider blocks or leave-catchment-out can test sensitivity where coverage allows.
3. **Check both inner and outer splits.** Apply the initial 200 m embargo independently of label class. Assert separation by site group, evidence, source polygon, uncertainty support and supervised cells. For U-Net, test full source-window intersections, including context and padding, using the same tiling rule as final inference. Remove violating windows and freeze supported evaluation sites for all paired models before training. Pilot 32 or 64 cells at 30 m, using smaller supported windows or a narrower cohort if needed. Log lost sites and patches for every split.
4. **Fit and tune inside each training partition.** Use the corresponding sampling-manifest rows and fit imputers, scalers, encoders and weights on that partition alone. Use spatially supported inner validation for hyperparameters, early stopping, optional calibration and outer-fold binary thresholds. If a defensible inner split is unavailable, use prespecified settings and fixed training duration and withhold tuned thresholds, or label the run exploratory. Keep outer outcomes and May outside early stopping.
5. **Keep the comparison paired.** Use the same feature universe, label sources, observation supports and outer folds for all four primary models. Report the logistic reference on the same evaluation sites and disclose its smaller feature set. Report additional weak labels, modalities or context inputs as separate experiments. If U-Net lacks defensible spatial support, record its exploratory result separately and retain a paired table for the supported models.
6. **Lock the release candidate.** Follow Section 7 for ranking, refit and threshold transfer. Freeze and hash the bundle, sampling and preprocessing records, reference raster, binary threshold status and map/capture cutoffs before scoring May once. Record May-informed changes as post-hoc experiments.

## 6. Model implementation

Use Python with NumPy, Pandas or PyArrow, Rasterio, GeoPandas, scikit-learn, XGBoost, PyTorch and SHAP. Use Earth Engine for catalog processing and batch exports and QGIS/GRASS or SAGA for DEM processing and map QA. Run logistic regression, RF and XGBoost on CPU with bounded parallelism. Verify CUDA on the team's NVIDIA RTX 4000 Ada Generation workstation and lock compatible dependencies before running one PyTorch job at a time. NVIDIA specifies 20 GB of VRAM for this GPU. [NVIDIA RTX 4000 Ada specifications](https://www.nvidia.com/en-us/products/workstations/rtx-4000/)

### 6.1 Common training contract

- Store a numeric tensor or table with a fixed `feature_names` order, labels and optional confidence or site-normalization weights. Keep IDs, location, acquisition window and fold metadata outside model features. Preserve a true NoData mask. Within usable pixels, impute eligible missing continuous values with training-fold medians and append missingness flags where reliable. Apply robust scaling for the neural models using training-fold statistics. Required fields or areas with poor support trigger a NoData score according to the QA policy.
- Combine class and site-normalization weights once. Record class ratios, unique sites, polygons, pixels, effective weights, seeds, source versions and GPU timings. Start with a fixed seed of 42 and one prespecified run per model. Record reproducibility tolerance and environment because GPU runs can vary. Keep fitted transforms in each model bundle.
- Include a prevalence-only metric reference and a required compact logistic regression baseline. Compare the four main architectures using the same feature set and tuning budget.
- During pilot readiness, verify CUDA and run forward, backward and checkpoint-reload checks for each neural model. Before committing to the paired comparison, time one representative training and validation epoch per model and a tiled inference run. Record peak allocated and reserved VRAM, data-loading time and wall-clock time. Allocate time for folds, final refitting and map inference. Cache patches on a local SSD where possible.
- Use PyTorch automatic mixed precision when the smoke run shows stable loss and gradients. For FP16 use gradient scaling. Choose batch sizes by measured throughput and memory headroom. Keep model width and patch size tied to validation quality and spatial separation. [PyTorch automatic mixed precision guide](https://docs.pytorch.org/docs/stable/notes/amp_examples.html)

### 6.2 Logistic regression, Random Forest and XGBoost

| Model | Starting run | Bounded tuning |
| --- | --- | --- |
| Logistic regression | Use a declared subset such as slope, HAND, TWI and one built-up proxy, standardized on the training partition. Evaluate on the same sites as the primary models. | Use fixed regularization for the first comparison. |
| Random Forest | 400 trees, square-root feature subsampling, minimum leaf size 5, unrestricted depth and recorded sample weights. Produce the first end-to-end map. | Compare leaf sizes or a depth limit only after the initial comparison. |
| XGBoost | `binary:logistic`, `hist` tree method, depth 4, learning rate 0.05, at most 500 trees, `subsample=0.8`, `colsample_bytree=0.8`, and 20 rounds of patience on inner data. | Save the selected tree count or best iteration and use it consistently for predictions. Keep outer folds and May outside early stopping. [XGBoost estimator guide](https://xgboost.readthedocs.io/en/stable/python/sklearn_estimator.html) |

Keep per-fold fitted preprocessors and model files. Save the exact input feature order and check prediction consistency after reloading. Hand off an RF bundle for a clearly labeled provisional map during model comparison while the other models train. Use the designated development comparison to select the release model.

### 6.3 FT-Transformer

Use one token per feature **within a single pixel**. The model learns interactions such as low HAND with high built-up fraction and short distance to drains. Its base input is a row with `F` features. Spatial context comes from GIS-derived neighborhood features in the common stack. [Gorishniy et al., FT-Transformer paper](https://arxiv.org/abs/2106.11959)

| Component | Implementation |
| --- | --- |
| Tokenizer | For numeric feature `j`, compute `token_j = x_j * weight_j + bias_j`, with learnable vectors of width `D`. Treat binary flags as numeric tokens. If categorical variables are later justified, give each an embedding and a documented unknown category. |
| Sequence | Stack `F` tokens and append a learned `[CLS]` token. The encoder input shape is `[batch, F + 1, D]`. The feature-specific tokenizer identifies each feature. |
| Encoder | Start at `D=32`, two Transformer blocks and four attention heads. Try width 64 if the development pilot supports it. Use residual connections, per-token layer normalization, feed-forward layers and dropout. Describe material simplifications and label an adapted implementation FT-Transformer-inspired where appropriate. |
| Head | Take the final `[CLS]` representation through normalization and a small head to one logit per cell. Apply sigmoid for scoring and use `BCEWithLogitsLoss` during training. Keep score interpretation tied to the observed sampling design. |
| Optimizer | Start with AdamW at `3e-4`, weight decay `1e-4`, dropout 0.15–0.20, batch size 64–128, at most 60 epochs and patience of 10 epochs on inner-site average precision. Reduce width or depth if the pilot shows overfitting. |

Run shape and feature-order checks, a tiny overfit test and finite-gradient checks. Report runtime and parameter count. Measure seed variability only if repeated runs are feasible. Package an inference wrapper with the same imputation and scaling used in training.

### 6.4 Hydrology-aware U-Net

Adapt the cited hydrological-prior approach to Bengaluru pluvial flooding. Use urban evidence and drainage-aware feature maps. Start with a U-Net encoder/decoder with skip connections, bilinear upsampling, up to four downsampling stages and one logit per output cell. [Wang et al., hydrological-prior U-Net](https://www.mdpi.com/2072-4292/17/9/1540)

1. Use `[batch, channels, height, width]` input and pilot 32 × 32 or 64 × 64 cells at 30 m, giving 0.96 km or 1.92 km per side. A 128 × 128 window would span 3.84 km at 30 m and 1.28 km at 10 m. Choose by geographical coverage and full-footprint separation rather than memory alone. Start with channel width 32 or smaller. Inject dated lake/drain geometry, HAND or local convergence channels drawn from the common feature stack at the input and decoder scales. Test input-only and hydrology-removed variants separately if time allows.
2. Rasterize only reliable point cells and sampled polygon interiors. Ignore all unknown pixels, uncertain edges and invalid imagery. Select valid logits and targets before BCE, normalize by total valid weight and skip empty batches. Test that changing ignored targets or predictions leaves the loss unchanged. Correct duplicate supervision across overlapping training patches with weighting or sampling caps. Reserve Dice and dense segmentation metrics for separately verified dense masks.
3. Verify candidate patch footprints before freezing splits, then build final indices from the frozen assignments. Cache imagery and masks by tile. Transform directional fields consistently with any spatial augmentation. Start with AdamW, stable mixed precision and batch size 8. Test 4 or 16 according to memory and measured throughput. Early-stop on inner-site average precision.
4. Freeze patch size, stride, padding, valid context, NoData and edge handling. Start with a central-crop runner where each output cell has one owning window. Use the same patch lattice and scoring logic for validation and final inference, applying the fold context restrictions in validation. Generate pixel scores before taking the common site median. Freeze any site exclusions before comparison. Verify matching scores with identical context, full valid-cell coverage, and clean seams. If blending is used, verify normalized weights. If the U-Net comparison lacks support, document its pilot and select from the supported models.

### 6.5 Experiments and what they test

| Experiment | Question |
| --- | --- |
| Same-stack, same-cohort RF, XGBoost, FT-Transformer and hydro-aware U-Net | Do model architecture and spatial context improve held-out discrimination? |
| Input-only U-Net and hydrology-ablated models | Does decoder prior injection help relative to the same inputs, and do the hydrological variables add value as a feature family? |
| Group removals for terrain, drains and lakes, built-up and rainfall | Do the candidate drivers add predictive signal on held-out blocks? |
| 10 m versus 30 m, stricter labels and alternate background rules | How sensitive are rankings and metrics to map grid, observation quality or comparison design? |
| Weak satellite mask training, subject to usable evidence | Do additional weak labels help without contaminating independent validation? |
| Optional event-conditioned prototype | If several events have dated rain, consistent coverage and reliable wet/dry labels, test antecedent 3 h, 24 h and 72 h precipitation under event-wise splits with a specified issue time. Use only observations available at that issue time. Keep this experiment outside the static benchmark. |

## 7. Validation, model selection and explainability

### Spatial evaluation and decision rules

- Compute **average precision (AP)** per outer fold on the same supported sites and use the unweighted fold mean for ranking. Report fold AP, positive-rate baseline, ROC-AUC, class counts, fold ranges and paired differences. Use spatial-group resampling intervals where supported. Pooled out-of-fold AP is supplementary because fold sizes and score scales may vary. Report F1, precision, recall, specificity, Cohen's kappa and confusion counts only where the fold has an operating threshold fitted from its own inner development scores. Label positive-versus-background metrics explicitly. **ROC-AUC > 0.85** remains the proposal's research target. [Scikit-learn AP documentation](https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html) [Cross-validated prediction guidance](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.cross_val_predict.html)
- All supported models, including logistic regression, are eligible for the release map. Freeze the practical equivalence margin before comparison, starting at 0.01 absolute AP. Among models within that margin of the best mean AP, prefer the simplest tier (logistic, trees, FT-Transformer, U-Net), then higher mean ROC-AUC within a tier and fixed model order for any exact tie (RF before XGBoost). Show paired differences and uncertainty alongside the decision. The margin encodes a practical preference. Report RQ2's comparisons against the trees and both neural results or limitations regardless of the map winner. If logistic wins, explain standardized coefficients as associations and disclose its compact feature subset.
- If appropriate covered comparisons are adequate, fit a simple calibrator on inner or cross-fitted development scores, plot a reliability curve and report Brier score on valid comparison data. State which sampling distribution it applies to. Under background sampling or unknown population prevalence, publish a relative susceptibility score and class labels without a citywide probability interpretation.
- Compare model performance by source confidence, location uncertainty, geography, built-up stratum and coverage where each group has sufficient support. Review false positives and negatives only in development folds while preparing release. Sample geographical failure cases such as underpasses, lake edges, missing drains and radar-shadow areas.

### Final refit and binary threshold

1. Use the frozen default configuration or choose from configurations tested on the same supported inner splits by highest mean inner AP. Break ties with the predeclared configuration order. For early-stopped models use the median recorded best number of rounds or epochs for the chosen configuration, rounded to the nearest integer with halves rounded up and a minimum of one. Where inner validation is unsupported, use the fixed duration set in the pilot.
2. Fit preprocessing and the selected model on all eligible development data. Build final training weights from that cohort and keep the full fitted pipeline with the artifact.
3. Choose a release binary threshold only when development-only cross-fitted scores are on compatible scales and transfer to the full refit is defensible. Evaluate F1 at the distinct cross-fitted site scores using `score >= threshold`, and choose the highest maximizing threshold. Before comparison, freeze the acceptable score shift and how to check it on matched development sites scored by the cross-fitted models and final refit. Record the score scale and any development-only calibration procedure. If transfer cannot be supported, mark `binary_threshold_status: withheld` and publish rank-based metrics and map classes. Preserve the corresponding inner-derived thresholds for outer-fold reporting. The release threshold is an operating point for the benchmark sampling design.
4. Freeze the chosen bundle and fitted preprocessing, feature order, reference raster, binary threshold or withheld status, map and top-area cutoffs, and checksums before opening May. Store enough detail for a teammate to reproduce the selection, refit and threshold using development records alone.

### Locked May 2025 evaluation

- Score each eligible May site with the median over its frozen valid support. Report the event window, predictor vintage, uncertainty and exclusions, with separately reported all-site, repeat-site and new-site results. Record the distance in metres from site support to the nearest eligible development site support. If counts allow, report a prespecified subgroup of new sites at least 200 m from development site support, with the distance and support rule frozen before opening May. This subgroup measures geographic separation at the declared distance.
- For high, medium-or-high and top 5%, 10% and 20% area capture, report nominal and realized area share, eligible May sites, captured sites and capture rate. Use frozen cutoffs and the site median. Add AP and ROC-AUC when the event has credible pre-frozen comparison support, and threshold metrics only when the release binary threshold is supported. Positive-only reporting uses capture and ranks. Independent satellite comparisons require documented scene timing, visibility and source independence.

### Explainability and uncertainty

- Deliver basic TreeSHAP for RF/XGBoost and seeded permutation SHAP for FT-Transformer on bounded, stratified held-out development samples. Use training-only reference samples. Fix and record the output scale, verify additivity, and compare magnitudes across models only when explained output scales are compatible. Publish individual and grouped ranks for correlated drivers and signed site examples. Compare ranks across folds and run group removals where feasible. [TreeSHAP documentation](https://shap.readthedocs.io/en/latest/generated/shap.TreeExplainer.html) [Permutation SHAP documentation](https://shap.readthedocs.io/en/latest/generated/shap.PermutationExplainer.html)
- For U-Net, apply Grad-CAM to a defined output logit or mean logit over a fixed region within a held-out patch, with a named decoder convolutional layer. Save the target region and co-registered overlays. Compare patterns for correct positives, false positives and misses. Use occlusion or weight randomization on representative cases as a sanity check. Grad-CAM localizes spatial evidence and feature-group ablations assess channel-level contributions. [Grad-CAM paper](https://openaccess.thecvf.com/content_iccv_2017/html/Selvaraju_Grad-CAM_Visual_Explanations_ICCV_2017_paper.html)
- Report attribution as predictive association and prioritize consistency across held-out blocks and available ablations. For P0, explicitly disclose geographic and feature-space extrapolation. For P1, pilot a per-feature training-range diagnostic using fold-training statistics for validation and final development statistics for release. Freeze the rule before May. Show applicability, observation coverage, input validity and fold/seed disagreement separately. If applicability limits ranking eligibility, freeze the eligible domain before testing and publish excluded coverage.

## 8. Citywide inference and final GIS products

1. Use the tiled runner to deliver an RF preview labelled provisional during model comparison. Run final inference from the frozen model, predictor version and valid-area mask. Batch tabular inputs. For U-Net, use the same anchored lattice, stride, context, padding, crop or normalized blend, edge handling and NoData policy used for held-out scoring. Check both scoring paths on a common fixture and confirm coverage and clean seams.
2. Score supported land and mark permanent water, invalid predictions and out-of-study areas distinctly in the coverage layer. Publish a Float32 score COG and a categorical COG with explicit NoData. Record seed, predictor vintage through 2021, inputs, units and cutoffs. The map depicts susceptibility on that reference stack. Publish any fold or seed disagreement as a stability measure alongside coverage.
3. Freeze the valid mapped land domain and quantile implementation before May, initially using linear interpolation over cell scores. For map classes, use low below P70, medium from P70 through P90 and high above P90. Ties at P70 and P90 enter medium. For top-area capture use P95, P90 and P80 for the 5%, 10% and 20% budgets, including every cell at or above each cutoff. Report realized shares, which can exceed the nominal budgets. Site capture uses the same inclusive cutoff on the site median. The binary operating threshold has its own selection procedure.
4. Generate QGIS layouts for the study area, observation coverage, susceptibility and stability, lake/built-up change, ward statistics and intervention shortlists. Include scale, north arrow, legend, reference date, source attribution and native support. Provide one full-city extent and a detailed pilot view showing layers and uncertainty. Use a color palette with distinguishable classes and a separate unknown/NoData style.

## 9. Lake loss, wetland evidence and built-up change

1. **Complete the two endpoints first.** Build 30 m Landsat Collection 2 surface-reflectance composites for 1988–1992 and 2023–2025. Add 1998–2002, 2008–2012 or 2018–2020 only after endpoint QA. Use comparable dry seasons, provisionally January–March after pilot verification, and test a comparable post-monsoon window if time allows. Map sensor bands by wavelength and apply cloud, shadow, fill and saturation QA plus reflectance conversion `DN × 0.0000275 − 0.2`. Compute Landsat normalized indices with `ee.Image.expression()` and an explicit denominator mask so valid negative input values survive masking. Test a valid negative-input pixel and a zero denominator. Track Landsat 7 scan gaps, cross-sensor differences, minimum observation counts and per-epoch valid support. [USGS reflectance scaling](https://www.usgs.gov/faqs/how-do-i-use-a-scale-factor-landsat-level-2-science-products) [USGS QA bands](https://www.usgs.gov/landsat-missions/landsat-collection-2-quality-assessment-bands) [Earth Engine normalized-difference documentation](https://developers.google.com/earth-engine/apidocs/ee-image-normalizeddifference)
2. **Classify historical and recent water consistently.** Start with MNDWI plus spectral rules. Fit thresholds and minimum patch size on reviewed lake, dry-land, bare-ground and shadow examples. Require water or change persistence across distinct years and retain stable water, gains, water-to-built, water-to-other, seasonal, uncertain and unknown classes as appropriate. Use JRC v1.4 for corroboration through 2021 and recent Landsat/Dynamic World to cross-check 2023–2025. Use independent time-matched maps or imagery for validation. Map wetland loss only where independent historical evidence identifies wetlands. [JRC v1.4 catalog](https://developers.google.com/earth-engine/datasets/catalog/JRC_GSW1_4_GlobalSurfaceWater)
3. **Measure built-up change with a common method.** Start with a small supervised RF classifier on harmonized visible, NIR and SWIR bands plus spectral indices, using fit references from both epochs. Freeze feature mapping, thresholds or classifier settings, and persistence rules after the imagery pilot. Check bare-ground confusion using independent reference sites and recent Dynamic World as a cross-check. If fit references are inadequate, publish a clearly labelled spectral proxy with limitations. Compute change on common valid support and publish transitions with confidence and reference counts. Refer to mapped former water extent when reporting spatial overlap.
4. **Validate the change products.** Aim for roughly 100–150 independently reviewed stratified reference locations across stable water, stable land, gains, losses and built-up transitions. Track time-matched references, reviewer confidence and actual counts. Keep reference evaluation separate from threshold fitting. Report confusion and user/producer accuracy where supported. Report area and percentage change over common valid support and use area-adjusted estimates only if the sampling design supports them.
5. **Overlay the present inventory.** Intersect each unique eligible site with former water extent. Report exact and possible overlaps under location uncertainty. Repeat for 25 m, 50 m and 100 m analytical drain buffers. Report both/one/neither on joint valid support, and report excluded and unknown sites for each layer. RQ3's denominator is all unique eligible sites with valid change coverage. Use the corresponding drain-coverage denominator for drain-only rates. Report May-only, official-list and deduplicated total cohorts separately where supported.
6. **Put overlap in context.** Compare observed overlap with matched locations that have similar catchment, built-up setting and reporting opportunity, or report available area fractions where matching is infeasible. Use spatially grouped uncertainty estimates where coverage supports them. Proximity and surface-water loss describe spatial associations. Capacity loss, responsibility and legal encroachment require separate records or inspection.

## 10. Ward summaries and intervention screening

### 10.1 Ward statistics

Overlay the pinned ward geometry with valid susceptibility land. Compute mean and upper-tail score, area in each class, and high-susceptibility fraction with **valid mapped land area** as its denominator. Calculate valid score coverage against in-scope land, plus boundary coverage against total ward area. Report event counts per square kilometre, distinct sites, mapped lake-loss area, nearby mapped drain length and documented evidence gaps. Use fractional cell areas or area-weighted intersections where they affect results. Estimate residential exposure by allocating population counts by area overlap at native support, using documented within-cell assumptions, and check totals before and after allocation. Overlay road length and public facilities by source and year when coverage allows. Keep each layer's date, denominator and coverage with the resulting statistic.

Report ward predictor validity, flood observation coverage and available applicability flags separately. If the frozen applicability rule restricts ranks, publish each ward's applicable land share and the resulting eligibility denominator.

For groundwater, check well location and type, datum, depth units, measurement season, matched years and station count. Use matched-season anomalies or documented official assessment evidence. In depths below ground, a positive anomaly represents deepening. Use two wells and three comparable years as provisional screening minima for ward observations and state the limits of any inferred trend. Use `direct_observations`, `regional_evidence`, `insufficient_data` or `unknown`. Preserve regional unit IDs, mapped scale and spatial match so regional evidence shared by multiple wards is traceable to the same source. Incomplete evidence leaves the stress value unknown. Interpolate only when coverage supports it and validation at held-out wells is feasible. [CGWB Bengaluru aquifer mapping report](https://cgwb.gov.in/cgwbpnm/publication-detail/1957)

For the dual-stress count, publish the provisional definition before comparing locations. For example, require at least 70% coverage of total ward area and 70% valid susceptibility coverage within its in-scope land, a high-susceptibility fraction in the upper quartile of eligible wards, and groundwater stress supported by the adopted source and threshold. Use a documented official assessment class or a pilot threshold frozen on comparable well anomalies. Report the number meeting both criteria, the number of eligible wards with joint evidence, and the number with unknown groundwater status. Sensitivity to boundary vintage, data gaps and stress cutoffs belongs with RQ4.

### 10.2 Desilting and recharge priorities

Create two transparent tables for ward and candidate-level results. Publish raw inputs, units, coverage, source IDs, transformations, score, rank, eligibility rationale and next verification step. Scale continuous drivers to 0–1 using fixed bounds from the pilot, clipping out-of-range values and reversing direction for drivers that decrease priority. Define categorical mappings explicitly. Document shared units, bounds and monotonic directions before scoring. Required missing inputs yield `needs_data` or `needs_field_review`, with the missing fields named and ranks limited to comparable eligible records. Verify that missing data cannot improve a rank.

| Intervention | Candidate generation and screening | Proposed weights for pilot |
| --- | --- | --- |
| Drain desilting inspection | Pilot stable 100–200 m segments of dated primary and secondary drains. Freeze the buffer, valid scoring support and minimum coverage. Measure recurrence as the fraction of comparable observed events with a nearby corroborated hotspot, with an explicit denominator and dates. Overlay nearby susceptibility and exposed roads or residents. Include documented condition where available. | 0.40 susceptibility, 0.25 recurrence, 0.20 exposure, 0.15 condition. If condition is widely missing, publish a separately labelled three-factor ranking with weights 40/85, 25/85 and 20/85 across the entire comparable cohort. Use fixed weights per cohort. |
| Recharge feasibility investigation | Start with authorized candidate areas or feasible, publicly mapped parcels paired with aquifer and runoff evidence. Screen out known contamination and hard physical exclusions. Keep sites with unknown hydrogeology, access, source-water quality or wastewater mixing in `needs_field_review`. Provide the shortlist to qualified municipal and hydrogeology reviewers for infiltration testing, water-quality checks, pretreatment feasibility, setbacks and permissions. | 0.35 groundwater stress, 0.25 verified hydrogeologic suitability, 0.25 opportunity to capture suitable runoff, 0.15 nearby susceptibility benefit proxy. Publish ward-level investigation needs if site evidence is insufficient. |

For ward desilting priority, use 60% length-weighted mean eligible reach score and 40% fraction of eligible drain length above a fixed priority cutoff, with adequate mapped and scored coverage. For ward recharge priority, take the **median eligible candidate score**. Groundwater already contributes at candidate level. Report groundwater evidence and the dual-stress indicator separately. Disclose correlated drivers and treat all weights as policy assumptions. Where candidate evidence is sparse, publish the ward investigation status and supporting evidence. As P1, compare equal and perturbed weights and report rank ranges or top-quartile stability. Field review and approvals govern design, and untreated or sewage-contaminated runoff is excluded from recharge screening. [CGWB artificial-recharge guidance](https://cgwb.gov.in/en/aquifer-rejuvenation)

## 11. Streamlit dashboard, assistant and PDF reports

Build a local Streamlit app from immutable precomputed GIS products. Use Leaflet via Folium or streamlit-folium, bounded raster previews or local tiles, Parquet/GeoPackage tables queried with Pandas or DuckDB, and ReportLab for PDFs. Organize four views around susceptibility, ward analysis, historical change and the assistant. Earth Engine processing and model training run offline. Validate version, status and checksums before loading products. Restrict the provisional RF map and fixtures to explicit development mode. Display objective limitations and disable unsupported claims in final reports and assistant answers.

### Dashboard workflows

1. Open a map with susceptibility and a clear legend. Toggle coverage, observed hotspots, historical and recent water, lake loss, drains and ward boundaries. Show source, acquisition period and uncertainty on relevant layers. Offer an accessible ward table with the same data.
2. Find a ward by name and corporation, then display observed cases, valid coverage, susceptibility, exposure, groundwater evidence and intervention screening. Compare selected wards and filter by availability or priority. Handle duplicate names, partially covered wards and absent data.
3. Inspect candidate evidence and score components, switch between desilting and recharge and download the permitted tables or QGIS layers. Use aggregate views for sensitive or source-restricted locations.
4. Generate a ward PDF with the boundary and analysis vintage, map and legend, metrics with denominators, explanations, intervention evidence, sources and unknowns. Use a deterministic template populated from the same data as the UI, with links and page-break checks. Print a sample that includes a partially covered ward and test relevant local-script font support if aliases are included.

### Retrieval-augmented assistant

- Test an approved LLM endpoint with a small mock query during setup. Record access status and configure request time and cost limits. Use the LLM to phrase answers grounded in verified table results and retrieved sources.
- Index vetted, versioned ward summaries, methodology and public source excerpts by `source_id`, `ward_key`, title, date and release. Resolve ward names through a deterministic lookup and ask the user to disambiguate duplicate names. Use allowlisted read-only table queries for all statistics and rankings. Use keyword and metadata retrieval initially, with optional embeddings only if evaluation shows a benefit.
- Return structured output with an answer, metric IDs, evidence source IDs and coverage notes. Require each numeric claim to match the data result and require citations for claims from retrieved material. Treat retrieved text as evidence. Keep assistant instructions, credentials and authority outside the indexed corpus. Reject unsupported citations and preserve the numerical output from the structured query.
- Produce the same ward facts with deterministic templates when the LLM is unavailable or fails grounding. Label template mode in the interface and record incomplete LLM integration in submission status if applicable. Handle timeouts, missing evidence, ambiguous ward names and requests outside the model's date or scope. Manage credentials through the local environment and use read-only queries.
- Evaluate a fixed question set covering ward lookup, numeric values, comparison, evidence dates, unknown groundwater, dependency failures, misleading retrieved text and requests for unsupported claims. Require every tested numeric answer and citation to resolve to the correct product version and every unknown case to surface the limitation.

## 12. Repository, execution and data contracts

Suggested structure for implementation:

```text
GIS_Project/
  README.md
  implementation.md
  pyproject.toml
  .env.example
  .gitignore
  configs/                # project.yml, sources.csv, features.yml, models.yml, scoring.yml
  gee/                    # Earth Engine compositing, coverage and batch export scripts
  src/tethys/             # Inventory, features, splits, training, evaluation, inference, wards
  scripts/                # Data prep, split, train, evaluate, map and ward entry points
  qgis/                   # Portable project, styles, processing recipes and layouts
  app/                    # Streamlit, map views, assistant, PDF templates
  tests/fixtures/         # Small shared datasets for independent stage tests
  data/                   # raw/, interim/, processed/
  runs/                   # Versioned manifests, logs, predictions, checkpoints, metrics
  release/                # Reviewed GIS, dashboard and report products
```

Define independently runnable stages for data prep, inventory and splits, benchmark and neural training, evaluation, tiled inference, change analysis, ward summaries and publication. Each command should accept explicit input and output paths and write a versioned manifest. The proposed structure describes implementation targets. Prepare the inventory and grid in parallel, then join real inputs for training. Freeze the model with its reference raster before evaluating May. Start change classification once imagery and domain are pinned, and run hotspot overlays when both inputs are released. Use schema-compatible fixtures to test each stage without Earth Engine credentials or a GPU. Keep fixture and benchmark products separate.

| Artifact | Required fields or checks |
| --- | --- |
| `sources.csv`, `grid.json`, `features.yml` | Stable source IDs, observation windows, checksums, grid transform, band order, units, native support and resampling |
| `inventory.gpkg` and `labels.parquet` | `site_id`, event and evidence IDs, geometry or grid row/column, confidence, observed coverage, label type, positional uncertainty and inclusion status |
| `folds.gpkg`, `splits.parquet` and locked holdout file | Fold/block IDs, group keys, spatial supports, exclusions and checksums. Keep test outcomes separately under Aryan's stewardship until final scoring. |
| `sampling_manifest.parquet` | `split_version`, `outer_fold`, optional `inner_fold`, `site_id`, `partition`, `label_type`, `sampling_seed`, `exclusion_policy`, `weight`, `eligible`, `exclusion_reason`, and source/geometry links. Include refit membership. Every run records the checksum. |
| `oof_predictions.parquet` and benchmark metrics | Run/model/fold/site IDs, truth, score, threshold, label source, coverage, eligibility and final event status in a separate test table |
| Model bundle and `run.json` | Weights, fitted preprocessing, model configuration, ordered feature schema and hash, training/sampling manifest, output scale, seed, code revision, dependencies, metrics, threshold status and input hashes |
| Raster and vector release | Score and classes, predictor validity and flood observation coverage, optional applicability and stability diagnostics, change COGs, licensed GeoPackage layers and web previews |
| `wards.parquet`, candidate tables and `release.json` | Boundary version, units, periods, denominators, coverage, evidence IDs, status, scoring version and artifact paths/checksums |
| QGIS, dashboard and PDFs | Portable layers/styles, release metadata, readable legends, source citations and reconciled public values |

Agree an adapter interface at kickoff. Use `load_bundle(path)` to restore the full fitted pipeline. The tabular adapter takes `[N,F]` rows and returns `[N]` scores. The spatial adapter takes `[B,C,H,W]` windows with context and validity masks and returns `[B,H,W]` pixel scores for the common crop/blend runner. Record the accepted dtype, NoData handling and score scale. Verify reload, feature order and known-tile output. Kabir owns the runner and Aryan and Sachin own their model adapters.

Track runs in `runs/experiments.csv` or Parquet. Record run/model IDs, inner and outer folds, feature/split versions, sampling-manifest and config hashes, seed, status, runtime, AP and ROC-AUC where measured, artifact path and failure reason. In run metadata record fold class counts and best iteration or epoch. Aryan maintains the register with updates from model owners and keeps May outcomes in the separate test register.

Record machine-readable `data_status` (`fixture` or `real`), `release_status` (`provisional` or `final`), `benchmark_status` (`supported`, `incomplete` or `unavailable`), predictor cutoff where applicable, version, checksums and objective status/limitations. Require real, final artifacts for final app and PDF publication. Reject fixture and provisional artifacts unless explicit development mode is enabled. A final data-limited release publishes available evidence with unsupported metrics omitted and limitations shown.

Agree on a shared storage location and permissions during setup. Use Git for code, configuration and documentation. Pin Python, PyTorch, CUDA and QGIS/GDAL versions after smoke tests. Cache Earth Engine exports and processed tiles by input/configuration hash. Verify and publish completed stage outputs atomically. Use immutable releases, checksums, relative QGIS paths and a changelog. Keep restricted records, large rasters, checkpoints and credentials in their appropriate storage. Include placeholder environment variables in `.env.example`.

Budget storage from `bounding-box cell count × float32 bands × 4 bytes` before compression, plus masks, derived exports, patches, caches and checkpoints. A 100 km² extent contains roughly 111,111 cells at 30 m or 1,000,000 at 10 m. Use chunked inference, compressed rasters, bounded parallel jobs and saved checkpoints for reliable retries.

## 13. Phase-based build and delivery plan

The submission deadline remains the outer time limit. Work advances when a phase has the inputs it needs and its exit checks pass. Each person owns a runnable deliverable, contributes one peer review and presents their own results. Rebalance bounded tasks at the benchmark-readiness check based on actual effort.

### Current phase

**Status as of 29 November 2026. Phase 1 reached its pilot gate. Phase 2 is active, and provisional Phase 5 products exist.** **Cohort update, same day:**
- **Reviewed cohort: 8 sites, 11 observations.** Marathahalli, Devinagar and a Panathur repeat were signed off by Aryan and merged ([sign-off](docs/cohort_signoff_2026-11-29.md)). That is still under the 30-site gate, so the route is data-limited unless more sites are signed off.
- **Polygon support:** the audit and sampler now accept polygon sites ([design](docs/polygon_site_design.md)).
- **AI-assisted Landsat review:** it flags the 1988–1992 built-up layer as over-predicted ([review](docs/reference_review_ai_v0.1.md)).
- **Rebuilt on a second machine:** the v0.3 mask was rebuilt without QGIS, byte-identical to the record. The mask-based eligibility audit ran, ward v0.3 was built on the merged inventory, and the explorer now reads it. Details are in the [cohort plan](docs/cohort_expansion_plan.md). The provisional citywide v0.3 stack covers all 369 wards and every geocoded inventory observation, using the unchanged v0.2 method. Progress against the [next-phase plan](docs/next_phases_plan.md) is tracked there. The benchmark still needs a feature freeze, more reviewed sites, a comparison cohort and verified folds.

An [end-to-end audit](docs/end_to_end_audit.md) reran every documented command and recomputed key results independently: 97 checks, with 63 passed, 15 fixture-only, 8 blocked and 9 planned. The real data path works across handoffs, from sources to the predictor stack, inventory audit, ward tables, app, PDF and template assistant, and every recorded hash link matches. **Modelling is still fixture-only.** No comparison cohort, folds, trained model, explanation or susceptibility map exists, which blocks O2, RQ1, RQ2 and Phases 3–4. The two failures, a missing Git repository, are resolved by publishing the workspace to [GitHub](https://github.com/SachinSNain/tethys-ai).

| Done and verified | Pending |
| --- | --- |
| Pilot raster and v0.2 inventory audit reproduce exactly. The six reviewed sites' 32- and 64-cell windows were recomputed independently. An [exploratory dry run](docs/benchmark_dry_run_v0.1.md) took a real candidate domain, sampling manifest and spatial folds through all three baselines. | A real comparison cohort and frozen folds with enough reviewed sites, or a declared data-limited submission (s13). The dry-run scores are at chance and are not results. |
| v0.2 stack: grid, band order, NoData, mask and the 2021 cutoff verified. Nine bands; flow bands and former water omitted with reasons. [Citywide v0.3](docs/phase2_v03_handoff.md): 1,312 × 1,280 cells, 99.8% valid, same bands and gate outcome, QGIS 115/115. | Human visual review of v0.2 and v0.3; decide the meaning of `water_distance`; choose the stack version and freeze the feature set. |
| Model tools read the nine-band manifest (`water_distance` at channel 8). Baselines, sampler and neural paths pass fixture checks. | Real training, metrics, SHAP and Grad-CAM, RF map, RTX 4000 Ada timing, reference raster and locked May evaluation. |
| Landsat change: 39 scenes, change classes and area tables recomputed exactly; 165-point blind review package ready. [Ward change summaries and the RQ3 site overlay](docs/ward_change_v0.1.md) are built: 0 of 6 reviewed sites overlap mapped former water or lie within 100 m of a mapped drain. | Blind labels and accuracy before any overlap rate is reported; matched-location context (s9.6); more reviewed sites for the RQ3 denominator. |
| Ward table rebuilds byte for byte; coverage, population and site joins verified; explorer, PDF (with corrected Panathur dates) and template assistant tested. Ward inputs rebuilt on the v0.3 mask put all 369 wards inside the grid. [Groundwater](docs/groundwater_evidence_v0.1.md) is `regional_evidence` for every ward (GWRA 2024 city unit, over-exploited); the wells cover only two years. | Exposure and intervention screening; LLM or disclosed fallback; final-release mode; app owner to switch to ward v0.2 and show groundwater status. |
| Requirements pinned; QGIS projects open from moved copies. [Inventory review aids](docs/inventory_leads_v0.1.md): 174 BBMP flood-prone leads and a 20-observation geocode worklist. | Second review of geocodes and more reviewed sites; `event_window_ist` for the storm-grouped Panathur report; release manifest; second-machine rehearsal. |

| Phase | Evidence in the workspace | Remaining work |
| --- | --- | --- |
| **1. Source readiness and pilot** | Source register, reproducible 30 m Ecospace point-to-raster check, initial ward join and working Python environment. The May 2025 event is reserved for final evaluation. [Pilot readiness](docs/pilot_readiness.md) | The pilot gate is met. Source and coverage gaps carry into Phase 2. |
| **2. Analysis-ready inputs and benchmark design** | The provisional v0.2 stack has nine ordered 30 m bands, a validity mask and a manifest. The audit found valid centres and full 32-cell windows at all six reviewed sites. Five have full 64-cell context. Panathur has eight missing halo cells. The flow bands failed validation and were omitted. Former water was also omitted. The background sampler passed fixture checks. [v0.2 handoff](docs/phase2_v02_handoff.md) [Development eligibility audit](docs/pilot_readiness.md#development-eligibility-audit) | Complete human visual review, decide whether to retain mapped lake-footprint distance and freeze the valid-context rule. Expand the reviewed cohort and document a real candidate domain and comparison cohort. The inventory has zero verified dry sites and zero real sampled backgrounds. Verify spatial folds and freeze the sampling manifest where supported. |
| **3. Model comparison and provisional map** | Logistic regression, Random Forest and XGBoost passed three synthetic spatial folds. The Transformer and U-Net passed fixture profiling on CPU and the RTX A500 Laptop GPU. The shared adapters read the v0.2 feature order and its window grid. [CPU fixture](docs/pilot_readiness.md#baseline-and-split-fixture) [GPU report](docs/phase2_gpu_report.md) | Profile the RTX 4000 Ada with the accepted feature contract. The real model comparison, explanations and provisional susceptibility map depend on Phase 2 inputs. The v0.2 U-Net has one lake-distance prior, so results on this stack would describe a reduced configuration. |
| **4. Reference map and held-out evaluation** | May 2025 remains reserved. | Freeze the selected model and reference raster before opening the holdout. May scoring is pending. |
| **5. GIS, wards and reporting integration** | Provisional 30 m Landsat maps compare dry-season open water and built-up cover across 1988–1992 and 2023–2025. The handoff includes 165 blind review points. The Streamlit explorer, cited PDF and local template assistant use the same ward coverage, population and flood evidence for all 369 wards. [Landsat handoff](docs/historical_change_v0.1.md) [Ward coverage and population](docs/pilot_readiness.md#provisional-ward-coverage-and-population) | Complete independent reference review and use area-weighted historical joins for provisional ward summaries. Complete the boundary name crosswalk, ward susceptibility and exposure summaries, groundwater inputs and intervention screening. LLM integration and final app/PDF release remain pending. |
| **6. Release verification and rehearsal** | The provisional GIS handoff includes a portable QGIS project and reproduction instructions. [Tile handoff](docs/phase2_tile_handoff.md) The audit opened all three QGIS projects from moved copies and reproduced the documented outputs on this workstation. Code, docs and demo-sized outputs are on GitHub. [Audit](docs/end_to_end_audit.md) | Assemble the final release and verify the demo, manifest and outputs on a second team environment where possible. |

### Ownership and independent starting points

| Owner | Owns | Can run independently now |
| --- | --- | --- |
| **Kabir Ahuja** | Earth Engine exports, common 30 m grid and feature stack, Landsat change, tiled map runner, QGIS methods and layouts | Export and validate the core features and masks. Start the historical endpoints and test the map runner with a fixture scorer. |
| **Aryan Malik** | Flood inventory and splits, logistic regression, RF, XGBoost, TreeSHAP, paired metrics, May holdout and hotspot overlap | Resolve priority geocode and coverage gaps, prepare split and sampling code and run baseline fixture tests. Keep May outcomes in the restricted holdout. |
| **Sachin Nain** | FT-Transformer, hydrology-aware U-Net, inference adapters, RTX training, Transformer SHAP and U-Net Grad-CAM | Verify the team CUDA environment, profile fixture runs and prepare input adapters and full-window leakage checks. |
| **Naman Jindal** | Ward and exposure joins, intervention rules, Streamlit, source-backed answers, PDF and release manifest | Reconcile the ward crosswalk, verify groundwater and exposure coverage, test the assistant endpoint and exercise the dashboard with a fixture raster. |

Kabir reviews ward geometry and zonal calculations. Naman checks source IDs and whether benchmark results are understandable in the app. Aryan checks neural split compliance and prediction rows. Sachin verifies raster band ordering and the map runner on a known tile. Each owner verifies their own results, source citations and reproduction steps. Naman assembles the package from those contributions.

### Phase outputs and exit checks

| Phase | Work and handoff | Exit check |
| --- | --- | --- |
| **1. Source readiness and pilot** | Record access and licences, get a real tile and traceable geocode, estimate usable sites, reserve May and run the GIS, model and ward fixtures. | Real pilot tile, working environment, source register, site counts and documented blockers. |
| **2. Analysis-ready inputs and benchmark design** | Kabir exports the aligned stack and valid masks, records feature order and the former-water decision. Aryan reviews and deduplicates development evidence. Aryan and Sachin verify site groups, inner and outer splits, background sampling and full patch footprints. | Versioned grid and feature manifest, labels, splits, sampling checksum and verified fold footprints for supported comparisons. Publish an explicit data-limited decision if the available evidence cannot support a defensible split. |
| **3. Model comparison and provisional map** | Aryan runs the logistic, RF and XGBoost baselines. Sachin times and runs the paired neural models and prepares explanations. Kabir generates the provisional RF map when supported. Naman can integrate that map in development mode. | Paired predictions, metrics, measured runtimes, documented exclusions and a supported model selection record or an unavailable benchmark status. |
| **4. Reference map and held-out evaluation** | The selected model owner delivers the refit and preprocessing bundle. Kabir generates the reference raster. Aryan verifies the freeze and scores May once. | Verify model and raster hashes, coverage, cutoffs and threshold status before opening May. Record May capture and supported metrics with repeat and new sites reported separately. |
| **5. GIS, wards and reporting integration** | Kabir delivers validated change and drain layers. Aryan reconciles hotspot overlaps. Naman combines validated ward inputs, intervention evidence, assistant outputs and cited PDF reports. | One release version across GIS layers, ward tables and app/PDF outputs, with coverage and evidence gaps visible. |
| **6. Release verification and rehearsal** | All owners transfer run instructions, results and limitations. Naman assembles the local demo and submission. | Portable QGIS project, local app, report, smoke pipeline and release manifest verified on a second team environment where possible. |

Keep shared contracts in Section 12. Use a small fixture for each interface, including aligned tiles with NoData, separated blocks with both classes, ward IDs, a fixture score raster and source records. Give each shared artifact one owner and communicate schema changes before replacing a version. Continue with fixtures or independent work while upstream items are pending. Rerun dependent stages when accepted inputs arrive.

### Model-to-map handoff

Close the supported comparison, record the model choice, deliver the refit bundle, generate the reference raster and verify the freeze record in that order. Use measured runtime and the remaining delivery window to set internal handoff targets. If the selected refit cannot finish and another supported model can be refit and verified, record the fallback while May is locked. If no model can be frozen, record the unavailable model evaluation and use the data-limited release.

### Work limits and fallback decisions

- **Data and scale.** Start at 30 m and publish the actual extent, feature set and coverage. Reserve 10 m for P2. Narrow the pilot or deliver descriptive GIS products if the reviewed labels or coverage cannot support comparison.
- **Model comparison.** Run fixed settings first on supported folds. Use measured training time to prioritize paired FT-Transformer and U-Net results on the shared RTX workstation. Document a U-Net run as exploratory if there is insufficient spatial or compute support. Preserve spatial safeguards and the May holdout.
- **Historical and ward outputs.** Finish the two Landsat endpoints first. Use traceable evidence for ward and candidate scores. Use a coverage or investigation view where rankings lack support.
- **Demo and stretch work.** Prioritize the Section 1 core deliverables, use the documented assistant fallback if required, and reserve capacity for release verification and rehearsal.

| Delivery level | Evidence to submit |
| --- | --- |
| Full submission | Five model experiments, applicable explanations, supported May evaluation, historical change, ward screening, local dashboard, grounded LLM and PDF |
| Supported partial submission | Supported benchmarks and available neural results, documented pilot limitations, supported map and May results, historical endpoints, ward evidence and local app/PDF. Disclose any deterministic assistant fallback. |
| Data-limited submission | Verified inventory, descriptive GIS products and supported historical analysis, plus any exploratory model work. Record unavailable validation, coverage limitations and missing intervention evidence. |

Record the delivery level and status of each proposal objective in the release.

## 14. Verification and fallback rules

| Test area | Pass condition and fallback |
| --- | --- |
| Source and inventory coverage | Essential access, licence and vintage are recorded. All benchmark geocodes are reviewed, distinct site counts reconcile, and all exclusions trace to evidence. Use the positive-versus-background benchmark when covered comparisons are sparse. |
| Sampling and leakage | Verify matching sampling hashes and site eligibility across paired runs. Test that held-out outcomes cannot change training backgrounds, weights or transforms. Assert inner and outer spatial separation by site, polygon, uncertainty support, supervised cells and full windows. Keep May outcomes outside all development inputs and logs. |
| GIS alignment and resolution | Verify CRS, transform, dimensions, dtype, band order, NoData, masks and checksums. Check seams and distinguish predictor validity, observation coverage and applicability. Verify cutoff compliance and the former-water inclusion or omission. Publish effective support and compare resolutions if both runs are complete. |
| Model reproducibility | Verify both adapter shapes and reloads on a known tile. Reproduce selection, refit duration and threshold or withheld status from development records. For U-Net, test ignored pixels, identical-context scores in validation and tiled inference, supported-cell coverage, seams and normalized blend weights when used. |
| May freeze | Verify hashes for the final model, raster and cutoffs before opening May. Check repeat/new and distance diagnostics, exclusions, denominators and realized top-area shares. Mark unavailable outcomes with a reason if comparisons or the entire evaluation lack support. |
| Satellite and historical uncertainty | Preserve unknown visibility. Check the Landsat index on negative-input and zero-denominator cases. Calculate change on common valid historical support and review reference samples independently. Reconcile distinct-site overlap counts and denominators. |
| Ward calculations | Manually reconcile a full-coverage ward, a boundary-crossing/partially covered ward and a groundwater-unknown ward against sources. Confirm missing values cannot increase rank. |
| Intervention evidence | Reproduce scores from fixed weights and confirm the ward recharge rank is the median eligible candidate score. Verify missing inputs cannot raise ranks and regional evidence retains its unit ID. Include field-verification needs and reconcile dual-stress counts with the joint denominator. |
| Dashboard, RAG and PDF | Reject fixture/provisional inputs in final mode and test those rejection paths. Reconcile the PDF legend, dates, values and source IDs with the app. Test unknown coverage, duplicate names and LLM failure or unsupported output. |
| Release | A teammate opens the portable QGIS project, runs the smoke pipeline, views a ward and exports its PDF on another team environment. Reconcile all four objectives and research questions against results or explicit limitations. |

### Final deliverables checklist

- [ ] Verified sources, frozen grid and feature manifests, primary 30 m stack, deduplicated and reviewed inventory, and observation coverage. Include the 10 m comparison if completed.
- [ ] Paired model results with sampling checksums, inner and outer isolation checks, saved selection/refit records, trained bundles, basic SHAP and applicable Grad-CAM. Report U-Net pilot or other benchmark limitations where needed.
- [ ] Locked May 2025 evaluation after the reference raster, cutoffs and threshold status are frozen. Report repeat/new sites, separation diagnostics, exclusions and actual capture shares with the eligible counts.
- [ ] Continuous susceptibility and low/medium/high map with coverage, documented effective resolution and QGIS layouts.
- [ ] 1990–2025 water and built-up change outputs, reference accuracy checks, site-based lake-loss and drain overlap statistics.
- [ ] Ward susceptibility/exposure summaries, groundwater evidence, eligible dual-stress count and separate desilting and recharge screening tables.
- [ ] Local Streamlit dashboard with real verified inputs, source-grounded LLM assistant or disclosed template fallback, and cited PDF reports reconciled against the app.
- [ ] Reproduction instructions, tested fixtures, versioned release manifest and final write-up addressing O1–O4 and RQ1–RQ4.

## 15. Configuration to freeze

Record pilot-confirmed values in `configs/project.yml`, `configs/features.yml`, `configs/models.yml` and `configs/scoring.yml`, together with the run, date, owner and rationale for deviations. Freeze data, features, geometry, evaluation supports, splits and initial model settings before the paired model comparison. Freeze the selected refit and its final thresholds before opening May. All settings below are starting values.

| Decision | Starting value |
| --- | --- |
| Extent and CRS | One verified study boundary and reported ward vintage. `EPSG:32643` for analysis. |
| Primary and optional grids | 30 m primary, 10 m P2 on the same snapped origin |
| Dates | Predictors through 2021-12-31, development in 2022–2024, May 2025 locked |
| Spatial design | Three outer folds where supported, 2 km blocks, initial 200 m embargo plus full inner/outer footprint checks. Prespecified fixed settings/duration if inner support is inadequate. |
| Sampling and observation support | 50 m point uncertainty cutoff. Median valid site score. Separate evaluation and fold-training background policies, initial 100 m exclusion with uncertainty adjustment, seed and sampling hash. |
| Selection and reproducibility | All supported models eligible. Mean outer-fold AP, 0.01 AP equivalence margin, Section 7 tie order and seed 42. |
| Final refit and binary cutoff | Freeze inner configuration rule, median best duration or fixed pilot duration, cross-fitted threshold method, transfer checks and withheld status where unsupported. |
| Model starts | RF 400 trees, FT-Transformer width 32 with two blocks, U-Net 32 or 64 cells at 30 m. See Section 6 for optimizer settings and logistic/XGBoost references. |
| U-Net scoring | Freeze patch dimensions, stride and lattice origin, valid context, padding, crop or blend, edges and NoData. Start with central crop. |
| Terrain and optical | Tool/version, routing, DEM conditioning, units, contour width, slope floor, TPI and halos. Sentinel-2 2019–2021 pilot dates, season, QA, clear-observation minimum, reducer and resampling. |
| Historical and predictor epochs | 1988–1992 and 2023–2025 reporting endpoints with frozen built-up classifier and independent reference set. Former-water predictor requires 2019–2021 evidence ready by the feature freeze. |
| Map classes and May capture | Fixed valid land and quantile method. P70/P90 class ties in medium. Include ties at P95/P90/P80 for top-area capture. Freeze new-site distance rule, starting at 200 m. |
| Applicability | P0 extrapolation caveat. P1 training-range diagnostic and documented ranking eligibility if used. |
| Ward coverage | Provisional 70% boundary and 70% valid in-scope land coverage gates |
| Recharge ranking | Median eligible candidate score, separate groundwater evidence and dual-stress reporting |
| Compute and release | CPU baselines, verified RTX 4000 Ada, local Streamlit, measured model-to-map handoff targets, release status checks and verified submission |

## 16. Delivery risks

Ratings are planning estimates. Update them after source access checks and representative runtime measurements. Assign open mitigations to the corresponding workstream owner.

| Risk | Estimated likelihood | Impact | Response |
| --- | --- | --- | --- |
| Too few dated flood labels | High | Critical | Count independent sites during pilot readiness and cohort preparation. Narrow the supported benchmark or report descriptive findings. |
| Sparse covered comparisons | High | Critical | Use a documented positive-versus-background benchmark and publish coverage. |
| Unavailable historical drains | High | High | Use verified dated hydrography or water proxies for modelling and current drains for overlay. |
| Groundwater or candidate evidence gaps | High | High | Use mapped regional evidence at its scale, report unknowns and publish investigation needs where appropriate. |
| Neural overfitting or sparse supervision | High | High | Use compact models, masked loss and supported spatial folds. Report exploratory results separately. |
| Earth Engine export delays | Medium | High | Start 30 m tiled exports early and reuse verified cached results. |
| Historical classification error | Medium | High | Use valid-support masks and independent time-matched reviews. |
| ROC-AUC below proposal target | Medium | Medium | Report observed metrics and limitations on the frozen benchmark. |
| Integration delays | Medium | High | Freeze interfaces, develop against fixtures and integrate a real provisional RF map when a supported RF run is available. |
| LLM access or grounding failure | Medium | Medium | Test during setup and disclose any template fallback used in the release. |
| GPU runtime or memory limits | Low–medium | Medium | Measure real speed and memory, use compact patches, AMP and saved checkpoints. |
| QGIS portability issues | Medium | Medium | Keep relative paths and test the packaged project in a second team environment. |
