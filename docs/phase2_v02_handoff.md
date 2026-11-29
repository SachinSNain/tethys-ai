# Phase 2 predictor stack v0.2

**28 November 2026 · Provisional candidate · Benchmark cohort not frozen**

A nine-band, 30 m stack in EPSG:32643 that contains the 64-cell U-Net input windows of all six reviewed flood sites. `twi`, `log_flow` and `hand` failed validation and are left out. `water_distance` now uses dated lake outlines. It passed the completeness gates but has a false-water caveat. No flood outcome or May 2025 record was used to build predictors; the inventory was read only to place and check windows.

## Deliverables in `runs/phase2/v0.2/`

| File | Contents |
| --- | --- |
| `predictors_30m.tif` | Float32 cloud-optimized GeoTIFF, NoData -9999 |
| `valid_mask_30m.tif` | 1 = all nine predictors present. Predictor validity only |
| `feature_manifest.json` | Band order, source dates, definitions, omissions, former-water decision, input, output and code checksums, Sentinel-2 scene list |
| `grid.json` | 608 columns × 658 rows, transform `[30, 0, 777120, 0, -30, 1447200]`, bounds 777120, 1427460, 795360, 1447200 |
| `coverage_report.json`, `.md` | Each reviewed observation and its windows |
| `validation_report.json` | Gate values and the post-build water diagnostic |
| `qgis_check.json`, `model_input_check.json` | Check results |
| `*.geojson`, `stack_v02_check.qgz` | Dated water and drain vectors, points, window footprints, QGIS project |
| `review_maps/` | Three QGIS renders over the 2019–2021 composite |
| `diagnostics/` | Rejected flow layers and composite. **Not predictors** |

Band order: `elevation, slope, tpi_90m, tpi_300m, ndvi, ndbi, mndwi, built_up, water_distance`.

## Coverage of reviewed sites

Selection: `benchmark_status = pending_benchmark_freeze`, which gives eight observations at six sites. A required window is the 64-cell owning window of any cell touched by a point's uncertainty circle (`scripts/window_lattice.py`). Each observation needs one window, and its central core contains the circle.

| Site | Observations | Window origin (row, col) | Inside stack | Valid input cells | Valid core cells |
| --- | ---: | --- | ---: | ---: | ---: |
| Panathur | 3 | 480, 512 | 4096/4096 | **4088/4096** | 1024/1024 |
| Kalyan Nagar | 1 | 160, 288 | 4096/4096 | 4096/4096 | 1024/1024 |
| KR Circle | 1 | 352, 96 | 4096/4096 | 4096/4096 | 1024/1024 |
| Lingarajapuram | 1 | 224, 224 | 4096/4096 | 4096/4096 | 1024/1024 |
| Thindlu | 1 | 32, 32 | 4096/4096 | 4096/4096 | 1024/1024 |
| Lowry | 1 | 256, 416 | 4096/4096 | 4096/4096 | 1024/1024 |

All six footprints are inside the stack. **Five sites have fully valid windows.** Panathur has 8 invalid context cells, from the three Sentinel-2 bands. All point and uncertainty-circle cells are valid. Whole stack: 398,963 of 400,064 cells are valid.

The 1,101 invalid cells fail the five-clear-observation rule. They are not scattered at random: the review maps show many along a runway and some road corridors, probably from the cloud classification rejecting dark surfaces (not verified). Check this before scoring road locations.

"Valid" means the retained values exist. It does not mean they are accurate.

## `water_distance`

Source: OpenStreetMap as of **2021-01-01T21:42:03Z** (Geofabrik `india-210101`). Latest edit among the elements read: December 2020 for water areas and drain lines. Areas of at least 1 ha tagged `natural=water` or `landuse=reservoir`; areas tagged as wastewater, flowing, intermittent or seasonal are excluded. The 1 January 2022 extract was rejected because its data run to 2022-01-01T21:21:26Z. This source omits mapping added during 2021.

Gates: at least 80% of independent open-water cells (patches of 11 cells or more) within 60 m of selected water.

| Reference | Whole stack | Bellandur area | Old JRC ≥ 50% source (stack / Bellandur) |
| --- | ---: | ---: | --- |
| WorldCover 2021 water | 97.9% | 82.5% (close to the limit) | 64.2% / 20.3% |
| Sentinel-2 MNDWI > 0 | 99.4% | 100% | 82.2% / 76.0% |

**Caveat, found after the gates were applied.** The gates test missed water only. As a separate diagnostic, only 45% of mapped water cells on the stack (27% around Bellandur) have an MNDWI or WorldCover water or wetland signal within one cell, counting diagonal neighbours. 84 of 134 mapped patches have under 10% support, holding 3,339 of 13,006 mapped water cells. In the review maps, much of Bellandur Lake shows a bright vegetation signal, which could be weed cover or a drained bed. Some small outlines lie over ground that does not look like water, and some thin channel-shaped areas without a water-type tag were selected. Read the band as **distance to a mapped lake footprint**, not to verified permanent water. Decide before the feature freeze whether that meaning is acceptable.

## Flow-derived bands: omitted

Priority-flood D8 routing on GLO-30, compared with mapped OSM drains and streams and with GRASS 8.5.0 `r.watershed` single-flow routing on the same elevation.

| Gate | Required | Whole stack | Bellandur |
| --- | ---: | ---: | ---: |
| Mapped drain cells within 60 m of a channel | 0.70 | **0.627** fail | **0.503** fail |
| Ratio to chance | 2.0 | 3.81 | 3.08 |
| Major channels within 60 m of a drain or water | 0.70 | **0.467** fail | **0.360** fail |
| D8 channels within 45 m of GRASS | 0.80 | 0.922 | **0.783** fail |
| GRASS channels within 45 m of D8 | 0.80 | 0.917 | **0.796** fail |

`twi`, `log_flow` and `hand` share this routing, so all three are omitted. The routes do better than chance and the two methods mostly agree across the stack, but that is not enough. Around Bellandur, both methods draw straight and crossing paths over the flat lake surface. OSM drain coverage is unverified, so these results mean **not validated**, not that every channel is wrong. A retry would need verified dated drain geometry and a conditioned elevation model, evaluated as a new version.

## Former water

**Omitted.** No 1988–1992 water layer has been produced or checked, and the earlier source review found no independent reference for that epoch. Per `implementation.md` section 4.2, report RQ1 without a former-water attribution; the RQ3 overlap analysis is unaffected. Drain distance or density and rainfall climatology are also not included.

## Effects on models

- Both model paths take 9 features. Read names and order from the manifest.
- Of the U-Net's three planned hydrology priors, **only `water_distance` remains** (channel 8, zero-based). Results from this stack should not be described as a test of the planned hydrology-aware design.
- `scripts/check_model_inputs.py` and the fixture profiler still assume 12 features. Use `scripts/check_stack_v02_inputs.py` for v0.2. The shared adapters load this stack unchanged.

## Sentinel-2 source change

54 January–March acquisitions, 2019-01-04 to 2021-03-29, all processing baseline 02.12 from Microsoft Planetary Computer (the earlier Amazon source was too slow here). SCL classes 4–6, at least five clear observations, 10 m median, no cloud-edge dilation. On two matched acquisitions, optical bands correlated with the v0.1 source's files at 0.995 or higher; median differences were at most 25 digital numbers (0.0025 reflectance), and clear/not-clear classification agreed on 99.97% of pixels. This is a two-scene spot check. v0.1 and v0.2 composites are not identical products.

## Checks

| Check | Result |
| --- | --- |
| QGIS 3.44.15, headless | 115/115: checksums, grid, band order, source and scene dates, vector edit dates, NoData, mask, point lookups, window footprints, project save |
| Independent distance check | GDAL rasterization and proximity inside QGIS reproduced `water_distance` within one cell everywhere (largest difference 6.3 m) |
| Model inputs | Shared adapters load the stack; all six required windows read without padding. Random weights, so no skill result |
| Visual review | Inspected by the AI assistant that built the stack. **Human review pending** |

## Validation rules

`configs/phase2_v02_validation.json` was written before any v0.2 water or routing result, although the v0.1 maps had been seen. Thresholds are provisional engineering judgements. Revision 2 changed only the OSM source. The water support diagnostic was added after the results and did not change any pass or fail.

## Reproduce

From the project root, with Python 3.12, `requirements.txt`, PyTorch, and QGIS 3.44 with GRASS installed (set `QGIS_ROOT` if needed). Windows only.

```console
python -m scripts.reproduce_v02
```

A second full run on this machine, with cached downloads, reproduced all three rasters and four vector files byte for byte. A fresh-machine run has not been tested. The first run downloads about 4 GB. Finished downloads are reused, and the saved scene lists pin the composite; on a new machine, the scene catalogues are queried again, so compare the result with the manifest's scene list and checksums. The v0.1 tile and the pilot are not rewritten.

## Open items

1. Human visual review, including the water outlines and invalid road cells.
2. Decide the meaning and use of `water_distance`; consider lake outlines verified against dated imagery.
3. Verified dated drain geometry before any new flow bands.
4. RTX 4000 Ada profile (not run).
5. Fold assignment, comparison locations and labels remain under review. Footprint coverage here says nothing about separation between folds.

## Attribution

© OpenStreetMap contributors (ODbL; the vector files and `water_distance` derive from OSM, so check ODbL terms before redistribution). Copernicus DEM GLO-30 Public. Contains modified Copernicus Sentinel data 2019–2021. © ESA WorldCover project 2021 (CC BY 4.0).

## Rebuild the mask without QGIS

`python -m scripts.rebuild_mask_v03 --stack runs/phase2/v0.2` rebuilds `valid_mask_30m.tif` from the pinned Sentinel-2 scenes (about 1 GB). It checks the result against the record. On 29 November 2026 it was byte-identical (`mask_rebuild_check.json`).
