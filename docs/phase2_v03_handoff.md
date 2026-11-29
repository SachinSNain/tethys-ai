# Phase 2 predictor stack v0.3 (citywide)

**29 November 2026 · Provisional candidate · Benchmark cohort not frozen**

v0.3 applies the **unchanged v0.2 method and validation rules** to the whole GBA 2025 ward extent. Only the grid, output folder and version label differ.

- **Same bands:** the nine v0.2 predictors, in the same order.
- **Same omissions:** `twi`, `log_flow` and `hand` failed the frozen flow gates again, and former water is still omitted.
- **Same caveat:** `water_distance` is distance to a mapped lake footprint, not to verified permanent water.

Everything in the [v0.2 handoff](phase2_v02_handoff.md) on sources, dates, gates and interpretation still applies.

## Grid

| | v0.2 | v0.3 |
| --- | --- | --- |
| Extent | Six reviewed sites plus margin | GBA 2025 ward bounding box plus 1.5 km, snapped to 64-cell window cores |
| Size | 608 × 658 cells (18.2 × 19.7 km) | **1,312 × 1,280 cells (39.4 × 38.4 km)** |
| Transform | `[30, 0, 777120, 0, -30, 1447200]` | `[30, 0, 765120, 0, -30, 1456320]` |
| Valid cells | 398,963 of 400,064 | **1,675,971 of 1,679,360** (99.8%) |

Both grids share the zero-anchored 30 m lattice, and the v0.2 extent lies wholly inside v0.3, offset by 304 rows and 400 columns.

## Gates (frozen rules from `configs/phase2_v02_validation.json`)

| Gate | Area | Value | Result |
| --- | --- | ---: | --- |
| Water: WorldCover recall | Citywide | 0.901 | Pass (≥ 0.80) |
| Water: Sentinel-2 MNDWI recall | Citywide | 0.952 | Pass |
| Flow: mapped drain recall | Bellandur | 0.523 | Fail (≥ 0.70) |
| Flow: major channel precision | Bellandur | 0.361 | Fail (≥ 0.70) |
| Flow: D8 channels near GRASS | Bellandur | 0.776 | Fail (≥ 0.80) |
| Flow: GRASS channels near D8 | Citywide / Bellandur | 0.934 / 0.801 | Pass |

Full values are in `validation_report.json`. The post-build false-water diagnostic, which is not a gate, again flags weakly supported mapped water:
- 46.9% of mapped water cells citywide, and 27.4% around Bellandur, have a water or wetland signal within one cell.
- 151 of 317 mapped patches have under 10% support.

## Coverage

- **Reviewed observations:** identical to v0.2. All 8 points are valid, five sites have fully valid 64-cell windows, and Panathur has 4,088 of 4,096 (`coverage_report.json`).
- **All 30 inventory observations** (`coverage_all_observations.json`): every one of the 17 with coordinates lies inside v0.3 with a valid point cell. The other 13 have withheld or unresolved geocodes, and 8 observations have fully valid windows.

## Agreement with v0.2 on their overlap (`comparison_with_v02.json`)

| Band | Identical cells | 99th percentile difference | Largest difference |
| --- | ---: | ---: | ---: |
| `ndvi`, `ndbi`, `mndwi`, `water_distance` | 100% | 0 | 0 |
| `built_up` | 99.3% | 0 | 0.33 |
| `elevation` | 1.5% | 0.18 m | 0.54 m |
| `slope` | 0.8% | 0.24° | 0.74° |
| `tpi_90m`, `tpi_300m` | under 0.1% | 0.17–0.18 m | 0.49–0.56 m |

No band disagrees on which cells are valid. The terrain bands differ by a fraction of a metre. A likely cause is GDAL's approximate reprojection giving slightly different results on a larger extent, but this is not confirmed. For the same reason, `built_up` differs where 10 m WorldCover pixels straddle 30 m cell edges. Use **one stack version per experiment**: v0.2 and v0.3 values are close but not interchangeable.

## Checks

| Check | Result |
| --- | --- |
| QGIS 3.44.15 headless, the unchanged v0.2 check script run through `scripts/qgis_for_stack.py` | 115/115 passed, including the independent GDAL recomputation of `water_distance` |
| Model-input check (`check_model_inputs --tile runs/phase2/v0.3`) | Passed: 9 manifest features, `water_distance` prior at channel 8 |
| Review maps | Rendered in `review_maps/`. **Human review pending** |

## Ward inputs on the citywide mask

`runs/ward_analysis/v0.2` was rebuilt with the existing ward builder on the v0.3 mask:
- **Extent:** all 369 wards now lie fully inside the predictor extent. With v0.2, only 176 did and 120 were outside.
- **Valid coverage:** every ward has at least 94.4% valid predictor coverage, and only 10 wards are below 99%.
- **Population:** 6.04 of 6.05 million estimated residents live where predictors are valid. Totals still reconcile with the ward union.
- **App:** the explorer still reads `runs/ward_analysis/v0.1`. Switching it is the app owner's decision.

## Reproduce

From the project root (first run: about 4 GB of downloads and about 2 hours, most of it the Sentinel-2 clips):

```console
python -m scripts.reproduce_v03
```

The v0.2 stack, its scripts and its recorded checksums are unchanged.

### Rebuild the mask without QGIS

The validity mask needs only the Sentinel-2 bands. On any platform, run:

```console
python -m scripts.rebuild_mask_v03
```

The script rebuilds the mask from the 54 pinned scenes and checks the result against the recorded scene-list hash, per-scene clear fractions, valid-cell count and file hash. On 29 November 2026 it reproduced `valid_mask_30m.tif` byte for byte on macOS (`mask_rebuild_check.json`).

