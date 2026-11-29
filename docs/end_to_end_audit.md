# TETHYS-AI end-to-end audit

## Second-machine run on 29 November 2026 (macOS, fresh clone)

The audit was rerun on a second machine: macOS on arm64, Python 3.12, no QGIS, no GPU, starting from a fresh clone of GitHub `main`. The log is [`check_log_macos_2026-11-29.json`](../runs/end_to_end_audit/check_log_macos_2026-11-29.json). The Windows logs in `check_log.json` are kept unchanged.

**Result: 75 checks. 44 passed, 12 fixture-only, 14 blocked, 5 planned, 0 failed.** Every blocked check is a limit of this machine or of the project:
- No CUDA GPU and no QGIS or GRASS.
- No Earth Engine credentials.
- Gitignored rasters that were not rebuilt here: the v0.2 and v0.3 predictor stacks, the Landsat change maps and the pilot tile.
- No real comparison cohort (a project gap).

C016 still says a fresh machine was not attempted. That text predates this run, and this section is that evidence.

**Rebuilt here and matched to the record**

| Product | Result |
| --- | --- |
| v0.2 and v0.3 validity masks | Byte-identical to the recorded files (`scripts/rebuild_mask_v03.py`; `mask_rebuild_check.json` in each stack folder) |
| Pilot DEM, ward GeoJSON and WorldPop raster | Match their source-register hashes |
| v0.2 eligibility audit | Identical content |
| Ward v0.1 rebuild | Reproduces all non-float fields; floats agree within 1e-9 relative |

**What the second machine exposed and how it was fixed**

- **CRLF hashes.** Python's `csv` writer emits CRLF on every platform. The manifests hashed those bytes, but Git stores LF (`text=auto`), so the groundwater and inventory-lead hashes failed on any fresh clone.
  - The five CSV writers now emit LF.
  - The audit accepts a difference in line endings only, and records when it does.
- **Windows-only expectations.** One report records a mask path with backslashes. The audit now normalises path keys.
- **Checks pinned to the pre-merge inventory** (counts, v0.2 audit, ward v0.1 rebuild, review aids, artifact chain).
  - They now rerun against the inventory version each product records, fetched from Git history by hash.
  - The current chain (v0.3 mask, v0.3 audit, ward v0.3, explorer) is checked against today's inventory.
- **Explorer checks** now follow the run the app reads (ward v0.3) and derive their expectations from it, such as the wards outside the grid, the evidence links and the Panathur dates.
- **Missing local files.** When a gitignored local file is absent, the audit reports blocked instead of failed. A checksum mismatch still fails.
- **Version-control check.** The old check failed unconditionally. It now passes only when every file the explorer reads is tracked in Git.
- **Missing Codex output.** The plan linked to Codex's SAR review copy, `manifest_reviewed.json`, which was never committed. The link is now marked missing.

## Next-phase checks on 29 November 2026

After the [next-phase work](next_phases_plan.md), the audit gained a step for the new outputs and was rerun in full. Results: **102 checks, with 67 passed**, 16 fixture-only, 8 blocked, 9 planned and **2 failed**. Both failures are still the missing Git repository in the project folder (the work itself is on GitHub).

| New check | Result |
| --- | --- |
| Ward groundwater evidence | Passed. All 369 wards are `regional_evidence` from the GWRA 2024 city unit, and wells per ward reproduce by an independent point-in-polygon recount |
| Inventory review aids | Passed. The BBMP list has 174 consecutive entries, and the inventory checksum is unchanged |
| Ward change areas | Passed. 369 wards; class areas sum to valid area; ward former water does not exceed the raster total |
| Citywide v0.3 stack | Passed. The manifest-validating loader accepts it, all 8 reviewed points are valid, and agreement with v0.2 is reported |
| Exploratory benchmark dry run | Fixture-only (exploratory). The sampling manifest is real; positives are dated 2022–2024 only |
| Landsat outputs kept out of predictors | Passed, after narrowing the check: no predictor-building or model-input script, and neither stack manifest, reads historical outputs. The ward-change reporting script legitimately does |

The earlier logs are kept as `check_log_run1.json`. The current log is `check_log.json`.

## Follow-up rerun on 28 November 2026

Codex fixed four groups of findings. The full audit was then rerun (20:28–20:38 IST). The rerun tests behaviour, not the earlier fixed verdicts:
- It runs the profiler with `--manifest` and the input checker on v0.2.
- It reads the dates printed on the Panathur line of the table, a fresh PDF and the saved sample brief.

Results: 97 checks, with **63 passed**, 15 fixture-only, 8 blocked, 9 planned and **2 failed**. Both failures are the missing Git repository (C008, C096).

- **Unchanged files:** all 329 delivered files had the same checksums before and after the rerun.
- **Earlier logs:** the first run's log is kept as `runs/end_to_end_audit/check_log_run1.json`.
- **Check IDs:** the IDs below refer to the rerun log. The original audit text further down uses the first run's IDs.

| Original finding | Verified in the rerun |
| --- | --- |
| Panathur date (first run C035, C088) | **Fixed.** The ward manifest now stores `observation_dates_ist`. The table, a fresh PDF for ward 3:48 and the rebuilt sample brief all show "2022-09-07, 2024-10-15, 2024-10-21" for Panathur (C087). The "2022-09-05" still in the brief belongs to Kalyan Nagar, whose report is genuinely dated 5 September. **Still open:** the inventory keeps the storm-group ID `bengaluru-2022-09-05` without an `event_window_ist`. Record the window so the grouping is explicit (C034, planned). |
| Feature contract (C055) | **Fixed.** Both tools exited 0 with the 9 manifest features and `water_distance` at channel 8 (C054, fixture-only): `python -m scripts.profile_neural_models --manifest runs/phase2/v0.2/feature_manifest.json` and `python -m scripts.check_model_inputs --tile runs/phase2/v0.2`. Without `--manifest`, the profiler still uses the 12-feature fixture, as the README notes. |
| Package pins (C003, C004) | **Fixed.** `requirements.txt` now pins 15 packages, including torch 2.9.1, xgboost, joblib and pillow. All are installed at their pins (C002), and every third-party import is covered (C003). |
| Git (C009, C097) | **Open.** A root `.gitignore` exists, and has since 27 November; the original text below was wrong to say otherwise. There is no Git repository in this folder (C008, C096). |
| Stale status text (C096) | **Fixed.** The README, pilot readiness notes and GPU report describe the current artifacts and the nine-feature profiling commands (C095). The GPU report still records that no RTX 4000 Ada run exists. |

**Still open:** the real comparison cohort and spatial folds, all real model results, RTX 4000 Ada timing, the human reviews (v0.2 maps, 165 Landsat points), ward groundwater, exposure and intervention layers, LLM integration and the final release.

## Original audit

**28 November 2026 · Audited against `implementation.md` · Workstation: Windows 11, 16 CPU threads, NVIDIA RTX A500 Laptop GPU (4 GB), QGIS 3.44.15 with GRASS**

**Scope:** every script, config, data product, report and app built by Claude Code and Codex, using the latest artifacts on disk.

**What was run:** 98 checks in one scripted pass (`runs/end_to_end_audit/tools/run_audit.py`, 19:16–19:26 IST). Every documented command was rerun from the project root with outputs redirected to `runs/end_to_end_audit/work/`. Independent recomputations were added for the lattice, change classes, ward coverage, population and site joins.

**No delivered file changed:** all 320 files under `runs/`, `data/interim/`, `configs/`, `app/`, `docs/` and `scripts/` have the same SHA-256 before and after the audit.

**Basis of each check:**
- **Executed:** run or recomputed during this audit.
- **Existing artifact:** confirmed by reading a delivered file or handoff.

The [check log](../runs/end_to_end_audit/check_log.json) and its [CSV](../runs/end_to_end_audit/check_log.csv) record both for every check.

| Status | Checks |
| --- | ---: |
| Passed | 60 |
| Fixture-only | 14 |
| Failed | 8 |
| Blocked | 8 |
| Planned | 8 |

**Bottom line:** the real data path is sound end to end, from sources through the predictor stack, inventory audit and ward products to the app, PDF and assistant. Every hash link between handoffs matches, and every rerun reproduced the delivered outputs. **The modelling path is still entirely fixture-based.** No comparison cohort, folds, trained model, explanation or susceptibility map exists. That blocks O2, RQ1, RQ2 and Phases 3–4.

## Highest-impact findings

1. **No real benchmark can run yet** (C041, C056–C059, blocked). `runs/benchmark_audit/eligibility_v0.2.json` records 8 reviewed observations at 6 sites, 0 verified dry comparisons and 0 sampled backgrounds. Every model, sampler and profiler check passed only on synthetic data. There is no real `sampling_manifest.parquet`, fold file, trained bundle, out-of-fold prediction, TreeSHAP, permutation SHAP, Grad-CAM or provisional RF map. The six sites are also far below the plan's planning target of at least 100 development positives (`implementation.md` s3.3).

2. **Model tooling does not follow the accepted feature contract** (C055, failed).
   - `scripts/profile_neural_models.py:17` hard-codes 12 features, and `scripts/check_model_inputs.py:22` imports them. Three of those 12 (`twi`, `log_flow` and `hand`) were dropped from v0.2.
   - Profiles therefore do not measure the nine-band model, whose U-Net keeps one prior (`water_distance`, channel 8).
   - The shared adapters themselves are correct on the nine-band stack (C054). They reject a reversed feature order and score exactly the 398,963 valid cells, and a checkpoint reload gives identical scores.
   - **No RTX 4000 Ada result exists.** Every GPU profile, delivered or rerun, names the RTX A500 Laptop GPU (C006, C052, C053).

3. **One reviewed observation shows the wrong date in the app and PDF** (C035, C088, failed).
   - In `data/interim/flood_inventory.json:48`, `panathur-2022-09-07` (dated 7 September 2022) carries `event_id` `bengaluru-2022-09-05`.
   - The ward table and PDF derive dates from event IDs (`app/ward_dashboard.py:130`, used in `app/ward_report.py:289`), so they show "2022-09-05" for this observation.
   - If the ID is a deliberate event grouping, the display should use `event_date_ist`. Otherwise, the ID should be corrected and the ward outputs rebuilt.

4. **Fresh-machine reproducibility is not yet supported** (C003, C004, C009, C017, C097).
   - **Version control:** the project is not a Git repository, although `implementation.md` s12 expects one. *Correction: a root `.gitignore` does exist; the first version of this report said otherwise.*
   - **Location:** it lives in a OneDrive folder. On the first audit pass, `scripts.test_background_sampling` failed with `PermissionError` on the atomic replace at `scripts/sample_backgrounds.py:268`. The same test passed outside OneDrive and on the final pass. The lock is intermittent and comes from the folder, not the code.
   - **Requirements:** `requirements.txt` omits `torch`, `xgboost` (pinned only in README line 55), `joblib` and `pillow`. Four pinned packages (scikit-learn, shapely, xgboost, reportlab) were missing from `.venv` until installed during this session.
   - **Untested:** no second machine has been tried.

5. **Human reviews and accuracy evidence are pending** (C030, C067, planned).
   - **v0.2 visual review:** only the AI builder has inspected the water outlines and the invalid road cells.
   - **Landsat reference sample:** 0 of 165 blind points are labelled, so no historical accuracy exists.
   - **Open-water caveat:** the Landsat "water loss" classes measure open water, so weed cover counts as loss. The handoff states this, and every "lake loss" or "encroachment" mention is negated (C071).

6. **Ward, intervention and release layers are incomplete** (C070, C080, C090, C091, C098, planned).
   - **Groundwater:** `unknown` for all 369 wards.
   - **Missing outputs:** no susceptibility exposure, intervention ranks or historical change joined to wards.
   - **Assistant and release:** the assistant runs in template mode only, with no LLM client. The app has no final mode, and there is no `release/` folder or release manifest.

7. **Some status text is stale** (C096, failed).
   - `README.md:17` calls `app/` a "pilot preview".
   - The README workspace table omits the ward and historical outputs.
   - `README.md:50` presents the 12-feature profile as current.
   - `docs/pilot_readiness.md:3` is dated 27 November but holds 28 November results, and line 119 still says "Visual QGIS check is pending".
   - `implementation.md` §13 is current.

8. **The May 2025 holdout is locked only by absence** (C014 passed; C015 planned). No May 2025 dated record exists in any shared file under `data/` or `runs/`. The inventory dates span 2022-09-05 to 2024-10-22, and the sampler rejects a 2025 date. However, no steward-controlled holdout file is in the workspace, so the final evaluation cannot be prepared or checked here.

## Workstream results

### 1. Environment and source provenance
- **Environment:**
  - **Executed:** Python 3.12.13. All pins in `requirements.txt` are now installed at their versions (C002).
  - **Executed:** all 13 documented CLIs start with `--help` (C008).
  - **Executed:** QGIS 3.44.15 and GRASS 8 are present (C007).
  - **Executed:** PyTorch 2.9.1+cu128 sees only the A500.
  - The `grass` import in `scripts/grass_watershed.py:8` is GRASS's own Python and needs no pin.
- **Provenance:**
  - **Executed:** `configs/sources.csv` has 96 rows with unique IDs and the required fields filled. All 19 local files with recorded checksums match (C010–C011).
  - **Executed:** every inventory `source_id` resolves in the register (C012).
  - **Executed:** development evidence lies within 2022–2024 (C013).
- **Predictor cutoff (executed):** the latest v0.2 feature observation ends on 2021-12-31 (WorldCover 2021 built-up). The OSM snapshot is from 2021-01-01, and Sentinel-2 scenes end on 2021-03-29 (C016).
- **Blocked:** fresh-machine reproduction (C017) and Earth Engine exports (C018; no credentials, local substitutes used).

### 2. GIS pilot and v0.2 predictor stack
- **Ecospace pilot (executed):** rebuilding the raster gave identical values, transform and point samples (C019).
- **v0.1 tile (executed):** it loads through the manifest-validating loader (C020). The handoff zip is intact (C021).
- **v0.2 stack, independent rasterio read (executed):**
  - EPSG:32643, transform `[30, 0, 777120, 0, -30, 1447200]`, 9 × 658 × 608 Float32, NoData -9999.
  - Band order equals the manifest.
  - 398,963 valid cells, and the mask equals all-bands-present (C023–C025).
- **Manifest (executed):** the nine retained bands, the flow-band omission and the former-water omission are explicit (C026). The `water_distance` limitation reads "a mapped lake footprint, not verified permanent water" (C028).
- **QGIS projects (executed, C031–C033):** all three open headless, both in place and from a copied folder, with every layer valid. The copies read their own files, and no project refers to its folder by absolute path.
  - `runs/phase2/tile/phase2_tile_check.qgz`
  - `runs/phase2/v0.2/stack_v02_check.qgz`
  - `runs/historical_change/v0.1/historical_change.qgz`
- **Confirmed from existing artifacts:** v0.2 `qgis_check.json` reports 115/115 (C029), and the flow gates are recorded as failed (C027).

### 3. Flood inventory, split audit and comparison sampling
- **Inventory (executed):**
  - 30 observations, all with unique evidence IDs, across 23 sites.
  - 8 reviewed observations at 6 sites, all within 50 m.
  - Panathur's 3 observations count as one site (C034).
  - The 150 draft rows stay outside the reviewed cohort (C036).
- **Audit rerun (executed):** `python -m scripts.audit_benchmark --grid runs/phase2/v0.2/grid.json --mask runs/phase2/v0.2/valid_mask_30m.tif` reproduced `eligibility_v0.2.json` exactly (C037). The lattice unit test passes (C038).
- **Independent lattice recomputation (executed, C039).** I reimplemented the window lattice (origin 0,0; core = size/2; halo = size/4) and the positive-area uncertainty rule. The results:
  - The six 64-cell window origins match `coverage_report.json`.
  - All six sites have full 32-cell context.
  - Five have full 64-cell context. Panathur has 4,088 of 4,096 valid input cells.
  - No two reviewed sites' 64-cell windows overlap (C040).
- **Sampler, fixture-only (executed):**
  - The test suite passes, including repeat-site grouping, embargo and window conflicts, held-out isolation and rejection of May dates (C042–C043).
  - The CLI output is identical across two runs and to the delivered fixture manifest (C044), and the Parquet output meets the s12 schema (C045).
  - Eligible training backgrounds are at least 100 m from in-partition flood support, recomputed from coordinates (C046).
  - The 200 m embargo and full-window conflicts are reported (C047).
  - Moving a held-out flood point 250 m in a fold the bundled test does not use left that fold's training and inner samples unchanged (C048).
- **Blocked:** no real comparison cohort or fold artifacts exist (C041).

### 4. Baselines, neural models and inference (all fixture-only)
- **Baselines (executed):** logistic regression, RF and XGBoost rerun reproduced `runs/benchmark_fixture/baselines.json` byte for byte (C049).
- **Neural smoke test and profiler (executed, C050–C052):**

| Model | CPU training | A500 GPU training | Peak VRAM allocated |
| --- | ---: | ---: | ---: |
| FT-Transformer | 0.16 s | 4.0 s | 23 MiB |
| U-Net | 16.5 s | 3.5 s | 116 MiB |

  Each figure is one synthetic epoch on 12 features. The transformer is slower on the GPU, probably launch overhead on a tiny job. These numbers are not representative workloads.
- **Adapters on the nine-band stack (executed):** see finding 2 (C054).
- **Contract mismatch (failed):** the profiler still uses 12 features (C055).
- **Blocked (C056–C059):** real training, benchmark metrics, explanations and maps.

### 5. Landsat historical change
- **Rules and inputs (executed):**
  - Rule tests pass: negative input, zero denominator, reflectance scaling, QA bits, harmonization, persistence and grid (C060).
  - `scenes.csv` has 39 Tier 1 January–March scenes: 10 Landsat 5 scenes for 1988–1992 and 29 Landsat 8/9 scenes for 2023–2025 (C061).
  - All 24 output checksums match the manifest (C062).
- **Independent re-derivation (executed, C063):** I recomputed the water and built-up change classes from the four epoch rasters with my own implementation of the rules.
  - Both change rasters are identical, and the common footprint equals "both epochs known".
  - Every count in `area_summary.csv` matches, with each area equal to cells × 0.0009 km².
- **Grid and packaging (executed):**
  - The 15 m offset from the predictor lattice appears in `grid.json` and the handoff (C064).
  - The GeoPackage has 4 layers in EPSG:32643 and 165 reference points (C065).
  - The blind sheet hides map classes, the answer key is a separate file, there are 165 chips and no labels are filled in (C066).
- **Separation (executed):** no predictor code or manifest references the historical outputs, and rasters carry a not-a-predictor tag (C069).
- **Confirmed from the handoff:** cached reproduction gave identical rasters (C072).
- **Planned:** accuracy assessment (C067) and ward overlays of change (C070).

### 6. Ward, population and dashboard
- **Ward table (executed):**
  - The documented build command reproduced `ward_inputs.parquet` and `ward_inputs.geojson` byte for byte, and the manifest input hashes match the current inputs (C073–C074).
  - 369 unique keys in `corporation:ward` format. Table keys equal map keys, and all repaired geometries are valid (C075).
  - Extent classes: 176 full, 73 partial and 120 outside (C076).
- **Independent coverage and population checks (executed):**
  - Predictor extent and valid coverage for a full, a partial and an outside ward agree within 0.1 percentage point, with total ward area as the denominator (C077).
  - Population: the ward sum equals the boundary-union total, and three independently allocated ward totals agree within 0.2% (C078).
  - Site joins: candidate wards match for all six sites. Two are assigned (KR Circle, and Panathur with 3 site-events), and four that cross a ward boundary stay unassigned (C079).
- **App (executed, Streamlit AppTest):**
  - The explorer renders with defaults 3:48 and 1:4 and metrics 176/73/120. The grid-extent filter gives 120 outside wards, and the corporation filter works (C081–C082).
  - The three-ward comparison and the assistant form run without errors (C083).
  - The loader rejects an altered Parquet file, a fixture-status manifest, a missing GeoJSON and a ward-count mismatch (C084).
  - PDF export is blocked when the inventory changes (C085).
- **PDF (executed, checked with pypdf):** one A4 page per ward, with figures equal to the app table and groundwater shown as "Unknown" (C086). Cases tested:
  - a fully covered ward (1:1)
  - a partly covered ward (1:48)
  - a ward with a boundary-crossing site (2:31)
  - a ward outside the grid (1:51)
  - the repeat-site ward (3:48)

  A four-ward PDF and the delivered sample brief also open (C087).
- **Assistant (executed):**
  - Coverage, population and evidence questions are answered with table values and cited URLs, and groundwater returns `unknown`.
  - Risk, ranking, ambiguous and no-ward questions are declined (C089).
- **Failed:** displayed event dates (C088). **Planned:** groundwater, exposure and intervention fields (C080), LLM integration (C090) and final-release gating (C091).

### 7. End-to-end handoff and release
- **Real chain (executed, C092):** every recorded hash link matches the files on disk:
  - predictor mask → eligibility audit and ward manifest
  - inventory → coverage report, eligibility audit and ward manifest
  - `window_lattice.py`, `inference_adapters.py` and the v0.2 manifest → `model_input_check.json`
- **Fixture chain (confirmed):** fixture artifacts carry `data_status: fixture` and stay separate (C093).
- **Links and paths (executed):** relative links in the README, `implementation.md` and docs resolve (C094). No user-specific paths appear in code or configs (C095).
- **Failed:** stale status text (C096), and demo artifacts that are local, unversioned and synced by OneDrive (C097).
- **Planned:** release manifest and rehearsal (C098).

## Readiness by phase

| Phase | Status | Evidence | Blocking gap |
| --- | --- | --- | --- |
| 1. Source readiness and pilot | **Ready** | Pilot reproduced; 19 source checksums verified; dates and cutoff respected | Environment pins incomplete; no Git |
| 2. Analysis-ready inputs and benchmark design | **Partly ready** | v0.2 stack verified and loads in both adapters; audit and lattice reproduced; sampler verified on fixtures | Feature freeze and human review; comparison cohort; real folds and sampling manifest |
| 3. Model comparison and provisional map | **Fixture only** | All five model paths run on synthetic data; adapters score the real stack with random weights | Real training rows; 9-feature profiling; RTX 4000 Ada; SHAP and Grad-CAM; RF map |
| 4. Reference map and May evaluation | **Not started** | Holdout absent from shared files | Frozen model and raster; steward's locked May file |
| 5. GIS, wards and reporting | **Partly ready** | Landsat endpoints verified; ward table, app, PDF and assistant verified on real provisional data | Accuracy labels; change-to-ward joins; groundwater, exposure and intervention; LLM; date bug |
| 6. Release verification | **Not started** | QGIS projects are portable | Git or release package, release manifest, second-machine rehearsal |

| Objective | Status |
| --- | --- |
| O1. GIS stack and inventory | Provisional stack and reviewed inventory verified. The cohort is small and the feature set not frozen |
| O2. Compare and explain models | Fixture only |
| O3. Reconstruct 1990–2025 change | Mapped endpoints verified. Accuracy and hotspot overlap pending |
| O4. Ward tools | Coverage, population, evidence, PDF and template assistant work. Exposure, groundwater, intervention and LLM pending |

| Research question | Status |
| --- | --- |
| RQ1. Feature contributions | Unanswerable without trained models |
| RQ2. Deep models versus best tree model | Unanswerable without trained models |
| RQ3. Hotspot overlap with lost water | Inputs exist, but the overlay is not built and change accuracy is unassessed |
| RQ4. Intervention merit and dual stress | Groundwater is unknown everywhere and no intervention screening exists |

## What can be demonstrated today

- **Ward explorer:** `python -m streamlit run app/ward_dashboard.py` shows the coverage map, filters, ward comparison, CSV download, cited per-ward PDF and template assistant. It runs on real but provisional data.
- **QGIS projects:** the v0.2 predictor stack (`runs/phase2/v0.2/stack_v02_check.qgz`) and the Landsat change products (`runs/historical_change/v0.1/historical_change.qgz`), with review maps.
- **Inventory audit:** rerunning it shows the six reviewed sites, their windows and Panathur's missing context cells.
- **Pipeline mechanics:** the fixture benchmark, sampler and neural profile, labelled as fixtures.

## Claims the evidence supports

**Supported now:**
- **Predictor stack:** a provisional nine-band 30 m stack (EPSG:32643, predictors through 2021) covers the full input windows of six reviewed flood sites. Five have full 64-cell context.
- **Omissions:** flow-derived bands failed preset validation and were omitted. `water_distance` measures distance to mapped lake footprints.
- **Landsat change:** mapped dry-season open-water and built-up areas for 1988–1992 and 2023–2025, on 100% common valid coverage. They are reported as mapped areas and as agreement with named products only.
- **Wards:** coverage and 2025 population for 369 wards, with conserved totals and explicit denominators.
- **Model readiness:** fixture-level evidence that the model and sampling code enforce shared sites, fold-local preprocessing, embargoes, full-window checks and the May lock.

**Not supported yet:**
- any model performance, ranking of models or feature attribution
- any susceptibility map or May 2025 result
- any accuracy for the change maps
- lake loss, encroachment or wetland loss
- ward exposure, groundwater stress or intervention priority
- any RTX 4000 Ada runtime
- reproducibility on another machine

## Shortest ordered fixes for submission

1. **Fix the Panathur event ID or the date display.** Inventory owner: correct `event_id` or confirm the grouping. App owner: show `event_date_ist`. Then rebuild `runs/ward_analysis/v0.1`.
2. **Make the workspace reproducible:**
   - Initialise Git with a `.gitignore` covering `.venv/`, `data/raw/` and large rasters.
   - Work outside OneDrive, or stop syncing `runs/`.
   - Pin `torch`, `xgboost`, `joblib` and `pillow`.
3. **Freeze the feature contract.** Complete the human visual review of v0.2 and decide on `water_distance`. Then have `profile_neural_models.py` and `check_model_inputs.py` read feature names from the manifest instead of a 12-feature constant.
4. **Build the comparison cohort.** Create a versioned candidate domain and a real sampling manifest and folds. Otherwise, declare the data-limited submission in `implementation.md` s13 now. This is the critical path for O2, RQ1 and RQ2.
5. **Run the real models.** Paired logistic regression, RF and XGBoost, then the nine-feature FT-Transformer and reduced U-Net. Profile on the RTX 4000 Ada, add SHAP and Grad-CAM, and produce the provisional RF map.
6. **Freeze and evaluate.** Freeze the model and reference raster. The steward then opens the locked May 2025 file once.
7. **Assess the Landsat maps.** Label the 165 Landsat reference points blind, report accuracy, and add area-weighted change summaries by ward for RQ3.
8. **Complete the ward layers.** Add groundwater evidence (or a declared unknown), exposure and intervention screening. Add an LLM or a disclosed template fallback, and a final-mode gate in the app.
9. **Release.** Update `README.md` and `docs/pilot_readiness.md`, write the release manifest, and rehearse on a second machine.

## Reproduce this audit

From the project root, with `.venv` and QGIS 3.44 installed (about 10 minutes):

```console
.venv\Scripts\python.exe runs\end_to_end_audit\tools\run_audit.py
```

The script rewrites only `runs/end_to_end_audit/check_log.*`, `logs/` and `work/`. PDF text extraction uses a temporary `uv` environment with `pypdf`, so it needs network access on the first run.
