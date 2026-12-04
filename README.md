# TETHYS-AI

**Working on `v3`? Start with the [team plan and run guide](docs/START_HERE_v3.md).** Location reviewers must not open model results before they finish.

TETHYS-AI is a GIS project for mapping relative urban flood susceptibility and supporting ward-level intervention planning in Bengaluru. The planned benchmark compares logistic regression, Random Forest, XGBoost, FT-Transformer and hydrology-aware U-Net on spatially separated development sites.

The project has a provisional nine-band predictor stack, a reviewed flood inventory, Landsat change maps and a local ward explorer. Model runs so far use fixtures. May 2025 is reserved for final evaluation.

- [Phase plan and team handoffs](implementation.md#13-phase-based-build-and-delivery-plan)
- [Pilot findings and reproduction steps](docs/pilot_readiness.md)
- [Provisional v0.2 predictor stack and reproduction steps](docs/phase2_v02_handoff.md)
- [Provisional Landsat historical change and reproduction steps](docs/historical_change_v0.1.md)
- [End-to-end audit and follow-up](docs/end_to_end_audit.md)
- [Protocol v2: proposed benchmark using BBMP's 2020-21 vulnerable points](docs/protocol_v2.md), its [location audit guide](docs/protocol_v2_audit_guide.md) and the [decisions log](docs/decisions_log.md)
- [Source register](configs/sources.csv) and [working flood inventory](data/interim/flood_inventory.json)

## Workspace layout

| Path | Contents |
| --- | --- |
| `app/` | Streamlit ward explorer, pilot preview, PDF, fixed-rule answers and optional AI assistant ([details](docs/ward_assistant_v0.1.md)) |
| `configs/` | Source register and shared configuration |
| `data/evidence/` | Draft evidence and original review submissions |
| `data/interim/` | Working flood inventory |
| `data/raw/pilot/` | Local pilot rasters and downloaded reference data |
| `docs/` | Pilot notes and local project proposal |
| `gee/` | Earth Engine exports |
| `research/source_review/` | Original local source-research package |
| `scripts/` | Raster preparation, neural models and verification tools |
| `runs/phase2/v0.2/` | Provisional predictor stack and validity mask |
| `runs/historical_change/v0.1/` | Provisional Landsat outputs and reference review package |
| `runs/protocol_v2/v0.2/` | Protocol v2.1 counts, test areas, input checks and provisional results. BBMP point locations are not in Git |
| `runs/ward_analysis/v0.1/` | Provisional ward table, geometry and sample report |
| `runs/benchmark_*/`, `runs/model_profiles/` | Benchmark audit, fixture outputs and device profiles |

The review submissions retain their original filenames and text for provenance. Use the working inventory above for current decisions.

For the 2015–2021 estimated rainfall and drainage input set, see the [scenario build guide](docs/scenario_2015_2021.md).

## Run the local preview

Use Python 3.12 from the project root.

```console
python -m pip install -r requirements.txt
python -m streamlit run app/pilot_preview.py
```

The preview reads the [pilot results](runs/pilot/pilot.json) and can open without cloud credentials. To regenerate the raster locally, use the public DEM and ward vector listed in the source register and the command in the pilot notes. The neural tools use PyTorch 2.9.1. For the tested Windows CUDA configuration, install `torch==2.9.1` with `--index-url https://download.pytorch.org/whl/cu128` before installing the project requirements.

## Profile the neural models

Run the fixture profile from the project root with a compatible PyTorch build. It trains one epoch, scores a synthetic raster tile, verifies checkpoint reload and records wall time and CUDA memory where available.

```console
python -m scripts.profile_neural_models --manifest runs/phase2/v0.2/feature_manifest.json --output runs/model_profiles/v02_fixture_cpu.json
python -m scripts.profile_neural_models --manifest runs/phase2/v0.2/feature_manifest.json --device cuda --amp --output runs/model_profiles/v02_fixture_cuda.json
python -m scripts.check_model_inputs --tile runs/phase2/v0.2 --output runs/benchmark_audit/v02_input_check.json
```

The v0.2 manifest selects nine synthetic features for profiling and identifies the single lake-distance prior. The input check uses the real tile with fixture weights. Earlier profiles used the 12-feature fixture. Real comparisons require reviewed sites and verified folds.

## Check the CPU baselines

```console
python -m scripts.smoke_test_baselines
```

The script runs logistic regression, Random Forest and XGBoost on the same synthetic sites, using fold-local preprocessing. It checks for shared sites, blocks, evidence and source polygons, as well as uncertainty-adjusted embargo violations and overlap between full raster windows. The fixture report is written to `runs/benchmark_fixture/baselines.json`.

Audit the real development inventory against the available predictor mask.

```console
python -m scripts.audit_benchmark --grid runs/phase2/v0.2/grid.json --mask runs/phase2/v0.2/valid_mask_30m.tif --output runs/benchmark_audit/eligibility_v0.2.json
python -m scripts.test_window_lattice
```

The v0.2 audit writes site counts, diagnostic blocks, full 32- and 64-cell U-Net source windows, overlap checks and counts of valid predictor cells. Repeat `--mask` for aligned tiles that share a lattice. The audit also accepts an explicit `--inventory` path.

## Check background sampling

```console
python -m scripts.test_background_sampling
python -m scripts.sample_backgrounds --input runs/benchmark_fixture/background_sampling/input.json --output-dir runs/benchmark_fixture/background_sampling
```

The fixture writes `sampling_manifest.parquet` and `sampling_report.json`. The input JSON shows the required contract: EPSG:32643 sites with unique IDs, 2022–2024 positive point evidence, background candidates, matching fields for catchment, built-up class and road class, and block assignments for outer and optional inner folds. Build the real candidate domain from accepted predictor coverage and documented observation opportunity before passing it to the sampler. The sampler defaults to one background per positive per matching stratum and a 100 m exclusion measured from flood support. It reports shortfalls and split conflicts for review before a benchmark freeze.

## Build the provisional ward inputs

Use the ward GeoJSON from source `gba_wards_2025` and the 2025 India population counts raster from source `worldpop_india_2025`. Use the native population counts, with approximately 100 m cells in EPSG:4326. The India file is about 778 MB. [Source register](configs/sources.csv) [WorldPop data and licence](https://api.worldpop.org/v3/about)

```console
python -m scripts.build_ward_inputs --wards data/raw/pilot/gba_wards_2025_bharatlas.geojson --population data/raw/ward_analysis/ind_pop_2025_CN_100m_R2025A_v1.tif --predictor-mask runs/phase2/v0.2/valid_mask_30m.tif --inventory data/interim/flood_inventory.json --output-dir runs/ward_analysis/v0.1
```

The Parquet table and QGIS-ready GeoJSON use corporation ID and ward ID as the join key. The manifest records input and output hashes, geometry repairs, reviewed flood-site assignments and population reconciliation against the union of all wards. The pipeline allocates counts by fractional cell area and computes the population estimate within the valid predictor area. The outputs keep groundwater status unknown and leave susceptibility exposure and intervention ranks pending.

The explorer reads `runs/ward_analysis/v0.3`. Build it on the citywide mask and the current inventory with:

```console
python -m scripts.build_ward_inputs --wards data/raw/pilot/gba_wards_2025_bharatlas.geojson --population data/raw/ward_analysis/ind_pop_2025_CN_100m_R2025A_v1.tif --predictor-mask runs/phase2/v0.3/valid_mask_30m.tif --inventory data/interim/flood_inventory.json --output-dir runs/ward_analysis/v0.3 --version ward-inputs-v0.3
```

Without Windows or QGIS, rebuild and verify the v0.3 mask first with `python -m scripts.rebuild_mask_v03`. It downloads about 4 GB of pinned Sentinel-2 clips and checks the result against the recorded hash.

The explorer also reads `runs/ward_screening/v0.1` ([rules](docs/ward_screening_v0.1.md)). Location reviewers must not open the app before they finish, because it shows model results.

Open the local ward explorer after building the ward outputs.

```console
python -m streamlit run app/ward_dashboard.py
```

Filter the coverage map by corporation or grid extent, compare up to four wards, and inspect the reviewed sites. Download the selected ward rows as CSV or choose **Download cited ward brief** for a PDF with one page per ward. The PDF includes a ward map, the figures shown in the explorer and links for the reviewed evidence. The app checks the manifest and file hashes before loading the provisional run. The PDF uses the inventory snapshot recorded in the ward manifest.

The **Susceptibility** tab uses the saved ward summaries and opens the 30 m class map if the original `runs/protocol_v2/v0.2/susceptibility_class.tif` is present and matches the run checksum. The **Historical change** tab shows saved 30 m Landsat layers and ward summaries. The PDF includes the same historical ward figures and Landsat source. Keep the original Git-ignored water and built-up rasters beside the manifest in `runs/historical_change/v0.1` for raster previews. The tabs explain coverage and review limits.

Open **Assistant** to query the selected wards. Try `Compare predictor coverage`, `Compare population`, `Show reviewed flood evidence` or `Groundwater status`. Template mode works locally and returns the saved table values and their citations. The assistant reports unavailable evidence as unknown and declines requests for unsupported predictions or rankings.

Pilot sources include Copernicus GLO-30 Public 2021, OpenStreetMap contributors under ODbL, and OpenCity ward data mirrored by bharatlas. Source links and terms are in the source register. [Copernicus DEM](https://registry.opendata.aws/copernicus-dem/) [OpenStreetMap attribution](https://www.openstreetmap.org/copyright) [Ward data](https://bharatlas.com/view/wards_bengaluru_gba)
