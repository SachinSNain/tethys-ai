# Landsat historical change v0.1

**28 November 2026 · Provisional · Not accuracy assessed**

Dry-season (January–March) open water and built-up maps for **1988–1992** and **2023–2025**, and change classes on their common valid footprint. Built from Landsat Collection 2 Level-2 at 30 m. This follows `implementation.md` **section 9** (lake loss, wetland evidence and built-up change). Section 8 covers susceptibility inference.

These are reporting layers for RQ3 and ward summaries. **They are not susceptibility predictors.** They sit on a different lattice from the predictor stack, and every raster is tagged `use = historical reporting only; not a susceptibility predictor`. The v0.2 stack was checksummed before and after each build and is unchanged.

## Results on the common valid footprint (1,451 km², 100% of the grid)

| Layer | 1988–1992 | 2023–2025 |
| --- | ---: | ---: |
| Persistent open water | 25.5 km² | 19.1 km² |
| Intermittent open water | 28.7 km² | 10.7 km² |
| Persistent built-up | 257.6 km² | 677.5 km² |
| Intermittent built-up | 298.0 km² | 111.8 km² |

| Water change | km² | Built-up change | km² |
| --- | ---: | --- | ---: |
| Stable water | 11.7 | Stable built-up | 212.8 |
| Water gain | 2.1 | New built-up | 320.3 |
| Water loss, built-up now | 0.4 | Built-up to non-built (likely error) | 31.0 |
| Water loss, other now | 8.0 | Stable non-built | 484.0 |
| Intermittent or uncertain | 35.9 | Intermittent or uncertain | 370.5 |
| Stable non-water | 1,393.3 | Persistent water in an epoch | 32.9 |

These are **mapped** areas: no accuracy assessment has been done and they are not area-adjusted estimates. The intermittent and uncertain classes are large, especially for 1988–1992 built-up, so read the persistent figures as a core extent with wide uncertainty around it.

**What "water loss" means.** The maps detect **open surface water**. A lake bed covered by weeds or drained is not open water. At Bellandur, the 1988–1992 map shows open water over most of the bed. In 2023–2025, the western part shows bright vegetation and only the eastern lobe is open water. Much of the 8.0 km² of "loss, other now" may be weed cover on lakes that still exist, not land reclamation. **Do not report it as lake loss or encroachment** without the reference review.

## Deliverables in `runs/historical_change/v0.1/`

| File | Contents |
| --- | --- |
| `water_1988_1992.tif`, `water_2023_2025.tif` | Band 1: 0 absent, 1 intermittent, 2 persistent, 255 unknown. Bands 2–3: water years, valid years |
| `built_1988_1992.tif`, `built_2023_2025.tif` | Same classes; band 4 is mean built-up probability (%) |
| `water_change.tif`, `built_change.tif` | Change classes above; 255 outside the common valid footprint |
| `common_valid_footprint.tif` | 1 = valid in both epochs |
| `composite_*.tif`, `observations_*.tif` | Median reflectance (6 bands, NoData -9999); clear observations and valid years |
| `historical_change.gpkg` | Persistent water per epoch, former water (mapped loss plus possible former water from historical intermittent water), blind reference points |
| `historical_change.qgz` | Styled QGIS project with relative paths |
| `scenes.csv`, `coverage.csv`, `area_summary.csv`, `cross_checks.csv`, `sensitivity.csv` | Summary tables |
| `reference_review/` | Blind review sheet, chips and stratum areas. The answer key is in a separate file |
| `manifest.json`, `grid.json`, `qgis_check.json` | Checksums of inputs, code and outputs; fitted values; checks |
| `review_maps/` | Six QGIS renders |

All rasters are Cloud Optimized GeoTIFFs in EPSG:32643. **Grid:** 1286 × 1254 cells, transform `[30, 0, 765165, 0, -30, 1456095]`, covering the GBA 2025 ward layer's bounding box plus at least 1.5 km. This is the native Landsat lattice, so reflectance is never resampled. Its pixel edges are offset by **15 m** from the predictor lattice. Ward layers should use area-weighted intersection; cells cannot be matched to predictor cells one-to-one.

## Method

**Scenes.** 39 Tier 1 scenes from WRS-2 path 144, row 51, with scene cloud cover of 60% or less. The historical epoch has 10 Landsat 5 TM scenes covering all five years. The recent epoch has 29 Landsat 8/9 OLI scenes. Landsat 7 is excluded. Scene IDs, dates and clear fractions are in `scenes.csv`.

**Masking.** `QA_PIXEL` fill, dilated cloud, cirrus, cloud, cloud shadow and snow are rejected, as is saturation in any used band (`QA_RADSAT`). Reflectance is `DN × 0.0000275 − 0.2`; values above 1.0 are rejected and negative values are kept. Three historical scenes have only 50–69% clear cells despite low scene cloud scores.

**Indices.** Each index is `(a − b) / (a + b)`, with an explicit mask where `|a + b| < 1e-4`, so valid negative inputs survive. Tests cover a negative input and a zero denominator. In the build, 54 values outside ±1 were clipped and no zero denominators occurred.

**Harmonization.** Bands are mapped by wavelength. Built-up features apply the Roy et al. (2016) ETM+ to OLI regression to TM, as an approximation. For water, a preset rule compares the two epochs on 340 pseudo-invariant JRC lake cells. Regression lowered historical MNDWI by 0.20 relative to recent water, while no adjustment differed by only 0.008. **The water index therefore uses no adjustment.** With the regression, historical persistent water would be 17.1 km² instead of 25.5 km², so this choice matters (`sensitivity.csv`). For built-up, the unadjusted run changes persistent area by +1.6% for 1988–1992 and −3.1% for 2023–2025.

**Water.** A year counts as water where MNDWI > **0.01** and MNDWI > NDVI. The threshold was fitted on WorldCover 2021 references from fit blocks. The minimum patch is **2 cells**, though the fit was almost flat across candidates. Held-out agreement with WorldCover is 0.95 balanced, with 90% of water detected and 99.6% of land kept. False water reaches 3.6% on the darkest 10% of land.

**Built-up.** A random forest (300 trees, seed 42) uses six harmonized bands plus NDVI, NDBI and MNDWI. It was trained on 2,000 built-up and 2,000 non-built cells per epoch. Historical labels come from WSF Evolution and recent labels from WorldCover 2021 agreeing with Impact Observatory 2023. Held-out agreement with those products is 0.92 for 1988–1992 and 0.97 for 2023–2025, which passes the preset adequacy rule, so the layer is a classifier output rather than a spectral proxy. These figures measure agreement with the training products, not accuracy. MNDWI carries 43% of the feature importance.

**Persistence.** For each epoch, per-year medians are classified. A cell is persistent if it is positive in at least 2 years and at least 60% of its valid years. It is absent if it is never positive, intermittent otherwise, and unknown with fewer than 2 valid years or fewer than 3 clear observations.

**Pre-registration.** `configs/historical_change_v0.1.json` was written before any composite or classification was computed. Revision 2 changed only the pseudo-invariant water rule: occurrence 95, 2-cell erosion became occurrence 80, 1-cell erosion. JRC occurrence peaks at 96 on this grid, so the original rule left no cells. The change was decided from JRC cell counts alone. The JRC "any water" cross-checks were added after the first build and do not affect any map.

## Cross-checks against independent products (agreement, not accuracy)

None of these products was used to fit the layer it checks. All except Impact Observatory are partly or wholly Landsat-derived, and none is time-matched exactly.

| Check | Mapped area the product confirms | Product area the map finds |
| --- | ---: | ---: |
| 1988–1992 water vs JRC first-year water (any) | 75.5% | 82.0% |
| 2023–2025 water vs JRC 2021 water (any) | 68.9% | 63.5% |
| 2023–2025 water vs Impact Observatory 2023 water | 94.4% | 53.0% |
| Mapped water loss vs JRC lost water | 44.6% | 31.5% |
| Mapped water gain vs JRC new water | 58.1% | 13.6% |
| 1988–1992 built-up vs GHSL 1990 (fraction ≥ 0.5) | 18.7% | 98.3% |
| 2023–2025 built-up vs WSF 2019 (fraction ≥ 0.5) | 57.5% | 96.5% |

Impact Observatory and WorldCover count weed-covered lake surface as water, which explains the 53% figure. GHSL measures built surface, not settlement extent, so a low "confirmed" share is expected. The 1 km block correlation is 0.94 against GHSL 1990 and 0.95 against WSF 2019. The water loss and gain classes agree only moderately with JRC.

**Visible problems in the review maps:**
- **Rural speckle:** scattered "new built-up" cells in distant farmland, probably bare fallow fields in the dry season.
- **Green spaces:** "built-up to non-built" patches over city parks and campus green space, probably errors in the 1988–1992 map.
- **Intermittent built-up:** large areas of farmland in 1988–1992.

The classifier was not retuned after these were seen.

## Reference sample (separate from fitting)

165 points, stratified by change class within the common valid footprint. Each point is at least 150 m from any fit cell and 300 m from other points. Every target was met. `reference_review/review_sheet_blind.csv` hides the map classes and lists points in random order. Each point has a chip showing both epochs in false and true colour. Reviewers should also use dated high-resolution imagery, such as Google Earth historical imagery, and Survey of India sheets for 1988–1992 where available. The stratified design allows area-adjusted estimates once labels exist (`stratum_areas.csv`).

**No accuracy figures exist yet.** Accuracy needs blind human labels on this sample, entered by someone other than the builder.

## Claims

| Claim | Status |
| --- | --- |
| Mapped area by class on the common valid footprint, with coverage | Supported, labelled provisional and not accuracy assessed |
| Agreement with the named products | Supported, as agreement only |
| User's or producer's accuracy; area-adjusted change with confidence intervals | **Not supported** until the reference sample is reviewed |
| Lake loss or reclaimed lake area | **Not supported**: maps detect open water; weed cover counts as loss |
| Wetland loss | **Not supported**: no independent historical wetland evidence |
| Encroachment, legal status, drainage capacity | **Not supported by this design** |
| Seasonality outside January–March; impervious fraction | **Not supported** |
| Use as a susceptibility predictor | **Not allowed** for this version. A former-water predictor would need a separate 2019–2021 epoch and a new feature version |

## Checks

| Check | Result |
| --- | --- |
| Rule tests (index, scaling, QA bits, harmonization, persistence, grid) | 7/7 passed |
| QGIS 3.44.15 headless | 86/86: checksums, grid, tiling, class values, NoData, unknown exactly outside the footprint, areas recomputed, GeoPackage feature counts, reference points via QGIS identify, blind sheet, chips, project reload with relative paths, maps |
| Reproduction | A second full run with cached downloads reproduced all 11 rasters byte for byte |
| Protected files | v0.2 predictor stack and flood inventory unchanged |
| Visual review | By the AI that built the layers. **Human review pending** |

## Reproduce

From the project root, with Python 3.12, `requirements.txt` (now including `scikit-learn==1.9.1`) and QGIS 3.44. Windows only.

```console
python -m scripts.reproduce_historical_change
```

The first run downloads about 0.7 GB, and the full pipeline takes about 15 minutes on 16 cores. The pinned scene list in `data/raw/historical_change/.../scenes.json` is reused on later runs. On a new machine, the catalogue is searched again, so compare against the manifest scene list and checksums. Not tested on a fresh machine.

## Open items

1. Blind human review of the 165 reference points, then accuracy and area-adjusted estimates.
2. Decide how to report open-water loss on weed-covered lakes, such as a separate vegetated-lake class reviewed against dated imagery.
3. Review rural built-up speckle and the built-to-non-built class before using built-up change in ward ranks.
4. Hotspot overlay (§9.5–9.6) and ward summaries are owned elsewhere. Use `former_water` and the change rasters with area weighting, and carry the "open water" meaning and provisional status.
5. Optional: a post-monsoon window or intermediate epochs (P2), after endpoint review.

## Attribution

Landsat imagery courtesy of the U.S. Geological Survey. WSF Evolution and WSF 2019 © DLR (CC BY 4.0). JRC Global Surface Water v1.4 © EC JRC/Google. GHSL © European Union (CC BY 4.0). ESA WorldCover 2021 (CC BY 4.0). Impact Observatory/Esri 10 m land cover (CC BY 4.0).
