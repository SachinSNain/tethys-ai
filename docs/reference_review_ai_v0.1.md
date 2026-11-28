# AI-assisted review of the Landsat change maps and water outlines v0.1

**29 November 2026 · PROVISIONAL · Not the independent human review in `implementation.md` s9.4**

AI interpreters labelled the 165 blind Landsat reference points and a sample of the OSM water outlines. They saw review images only: no map classes, strata or answer keys. This gives a fast, structured second look at the change maps. **It is not an accuracy assessment.**
- **Same intelligence:** the labellers are the same kind of AI that built the maps.
- **Partly the same data:** the 1988–1992 panels come from the classifier's own Landsat composites.
- **Added independence:** the recent period also uses a separate sensor (Sentinel-2, 7 Feb 2024, 10 m).

A person should spot-check a sample before any figure is reported, starting with 1988–1992 built-up.

## Landsat reference points (165 of 165 labelled)

Label confidence: 22 high, 112 moderate, 31 low. Points the labeller marked unclear, and cells the map marks intermittent, are left out of each comparison. Counts are unweighted, because the sample strata over-represent rare classes.

| Map layer | Points compared | Agreement | Mapped "yes" confirmed (user's) | Reference "yes" found (producer's) |
| --- | ---: | ---: | ---: | ---: |
| Open water 1988–1992 | 135 | 0.99 | 1.00 | 0.97 |
| Open water 2023–2025 | 150 | 0.96 | 0.93 | 0.87 |
| Built-up 1988–1992 | 129 | 0.78 | **0.15** (5 of 34) | 1.00 |
| Built-up 2023–2025 | 135 | 0.87 | 0.79 | 0.89 |

| Change stratum | Points | Decided | Supported | Note |
| --- | ---: | ---: | ---: | --- |
| Stable water | 20 | 17 | 16 | |
| Water gain | 15 | 7 | 6 | Many unclear |
| Water loss, built-up now | 15 | 8 | 7 | 3 are lake beds that are not open water now |
| Water loss, other now | 15 | 7 | 7 | **8 of 15 are lake beds with a vegetated or dry surface in 2024** |
| New built-up | 25 | 19 | 18 | |
| Stable built-up | 20 | 15 | 5 | Most were judged not built-up in 1988–1992 |
| Built-up to non-built | 10 | 5 | 0 | Confirms these are map errors |

**What this suggests, provisionally:**

1. **The open-water maps hold up well in both periods.**
2. **Much of the mapped "water loss, other now" is weed-covered or dry lake bed, not land reclamation.** That confirms the warning in the Landsat handoff. RQ3 should treat these cells as loss of open water, not of lake extent.
3. **The 1988–1992 built-up map over-predicts strongly.** Most mapped 1990 built-up cells were judged not built-up, probably dry fallow land. This explains the weak "stable built-up" and "built-to-non-built" results. If a human check confirms it, the historical built-up layer needs re-fitting, for example with better 1990 training references or a stricter persistence rule, before built-up change is used.
4. **Area-adjusted estimates** use a stratified estimator over the sample strata, counting unclear labels as not meeting the test:
   - Open water lost: 4.6 km² (95% interval 2.3–7.0), against 8.4 km² mapped.
   - New built-up: about 690 km² (555–826), against 320 km² mapped. The gap comes mostly from the over-predicted 1990 built-up map.

**Caution:** judging 30 m built-up from 1990 Landsat is hard for any interpreter. The "not built-up" calls may be biased, so this is the first thing a person should check.

## Files and reproduction

`runs/reference_review_ai/v0.1/`:
- `sheets/`: 165 blind six-panel sheets
- `labels/batch_*.json`: the blind labels
- `point_comparison_ai_provisional.csv`: labels joined to map classes
- `accuracy_ai_provisional.json`: the figures above

Reproduce from the project root:

```console
python -m scripts.reference_review_chips
python -m scripts.score_ai_reference
```

The labels themselves come from AI interpreters and are kept as data. Rerunning the scoring script reproduces the figures. **Per-point labels, the map-class comparison and the sampling keys stay out of the shared repository**, so that human reviewers can still label the same points blind; only aggregate figures are shared.

## Invalid predictor cells (v0.3)

All 3,389 invalid v0.3 cells lack only `ndvi`, `ndbi` and `mndwi`. Terrain, built-up and water distance are present everywhere.
- **Clear observations:** a median of 3 (interquartile range 2–7), against 44 for valid cells. The five-clear-observation rule therefore removes them.
- **Not mainly roads:** only 29% of them are built-up (median built-up fraction 0). They are not mainly roads and runways, as the v0.2 notes had guessed.
- **Probable cause:** the Sentinel-2 scene classification rejects these pixels as dark, shadowed or cloudy in most scenes. This is not confirmed scene by scene.

**Practical effect:** the model loader drops these cells, so any reviewed site whose window touches them (for example the 8 cells at Panathur) needs the planned valid-context rule.

## OSM water outlines behind `water_distance` (v0.3)

A seeded sample of 45 of the 263 outlines inside the stack was drawn by open-water support, meaning the share of each outline's cells with MNDWI > 0 in the 2019–2021 composite. A blind AI interpreter classified each from the 2019–2021 composite and the 7 Feb 2024 Sentinel-2 scene.

| Support band | Outlines in stack | Sampled | Open water | Partly open | Vegetated lake bed | Dry lake bed | Not a lake | Unclear |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Under 10% | 155 | 20 | 1 | 3 | 7 | 8 | 0 | 1 |
| 10–50% | 47 | 15 | 6 | 9 | 0 | 0 | 0 | 0 |
| 50% or more | 61 | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| **Weighted estimate** | **263** | | **33%** | **20%** | **21%** | **24%** | **0%** | **3%** |

**Finding:** none of the sampled outlines covers something other than a lake or tank basin. The weakly supported outlines are real basins that were dry or weed-covered in 2019–2021, not mapping errors.

**Other observations:**
- **Outline fit** is good where there is open water, but partial for 14 of the 20 low-support basins. The outline covers the basin plus some surrounding land, or misses part of it.
- **Outline errors:** a few outlines are offset from the water, and one sits on a strip beside the lake.
- **Change by 2024:** two basins filled and two were drained or became vegetated.

**Proposed meaning of `water_distance`:** distance to mapped lake and tank basins as of January 2021, whatever their surface state. Tanks are the city's natural depressions, so the feature is hydrologically meaningful. It is not a measure of open water. The team should adopt this wording, or reject the feature, at the feature freeze.

`runs/reference_review_ai/v0.1/water_outlines/` holds the sheets, the blind labels (`labels.json`) and `summary_ai_provisional.json`. The sampling key is kept separately for scoring. Reproduce the sheets with `python -m scripts.water_outline_review`.
