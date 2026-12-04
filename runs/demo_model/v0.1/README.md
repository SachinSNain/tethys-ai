# Demonstration model run v0.1 (course demonstration only)

**Not the project benchmark.** Models were trained on the [demonstration labels](../../demo_labels/v0.1/README.md): BBMP/KSRSAC official-list points, which are real but undated, and in one setup synthetic derived points as well. They were then **tested on the 14 verified, dated flood sites**. The city-wide maps in `maps/` are demonstration maps, not validated flood-risk maps; each GeoTIFF carries a `STATUS` tag saying so.

> **Old experiment: do not use in the final submission.** The results below have not been changed. Known problems:
>
> - **Synthetic labels:** one setup uses them, and the final project does not.
> - **Possible holdout information:** project notes date two of the OpenCity lists used for training to July 2025. Do not use these models for the May 2025 test.
> - **Shared backgrounds:** the official-plus-synthetic setup used five background cells for both training and testing. The official-only setup shared none.
> - **Test sites:** "verified" is the saved name. Not every site is confirmed as independently reviewed, and Marathahalli's location is unclear. See [known limits](../../../docs/course_submission_scope.md).

## Setup

- **Inputs:** 9 predictors from the v0.3 stack (elevation, slope, TPI at 90 m and 300 m, NDVI, NDBI, MNDWI, built-up, distance to mapped lake and tank basins), on a 30 m grid.
- **Two training setups:**
  - `official`: 380 official points and 1,140 random background cells.
  - `official_synthetic`: 1,098 official and synthetic points and 3,294 backgrounds.
- **Leakage control:** training labels within 300 m of any verified site were removed (8 and 19 respectively). Backgrounds are at least 300 m from every label.
- **Models:** logistic regression, random forest and XGBoost on the CPU; FT-Transformer and Hydro U-Net on the GPU (RTX A500 Laptop, 4 GB). The whole run took 7 minutes.
- **Test:** each verified site's score is ranked against 2,000 separate random cells. ROC AUC has a bootstrap 95% interval; 0.5 means chance.

## Results

### Test 1: verified sites against random cells anywhere in the city

| Model | `official` AUC (95% interval) | `official_synthetic` AUC |
| --- | --- | --- |
| Logistic regression | 0.86 (0.80–0.90) | 0.89 (0.83–0.94) |
| Random forest | 0.87 (0.82–0.92) | 0.85 (0.77–0.92) |
| XGBoost | 0.85 (0.79–0.91) | 0.86 (0.81–0.92) |
| FT-Transformer | 0.84 (0.74–0.91) | 0.88 (0.83–0.93) |
| Hydro U-Net | 0.88 (0.79–0.95) | 0.79 (0.68–0.89) |
| *Baseline: built-up fraction alone* | *0.82 (0.77–0.86)* | |
| *Baseline: sunken ground (−TPI 90 m)* | *0.72 (0.61–0.83)* | |
| *Baseline: near a lake or tank basin* | *0.51 (0.36–0.64)* | |

**These scores look high, but built-up fraction alone already gets 0.82.** Most of the 14 sites are in built-up areas, but not all: one has a built-up value of only 0.22. Random cells can also be outside built-up areas, so this test can reward a model for finding the built-up city.

### Test 2, the fairer test: verified sites against random built-up cells only (built-up ≥ 0.5)

| Model | `official` | `official_synthetic` |
| --- | --- | --- |
| Logistic regression | 0.62 (0.48–0.74) | 0.72 (0.58–0.84) |
| Random forest | 0.66 (0.54–0.78) | 0.65 (0.50–0.79) |
| XGBoost | 0.63 (0.49–0.77) | 0.69 (0.56–0.81) |
| FT-Transformer | 0.64 (0.48–0.79) | 0.73 (0.60–0.84) |
| Hydro U-Net | **0.77 (0.62–0.88)** | 0.66 (0.52–0.79) |
| *Baseline: sunken ground (−TPI 90 m)* | *0.71 (0.60–0.82)* | |
| *Baseline: built-up fraction* | *0.48 (0.35–0.58)* | |

Saved in `urban_matched_check.json`.

## What this shows

1. **Within the city, the simple "sunken ground" rule (0.71) is about as good as most trained models.** We have not tested why. The U-Net trained on the official list scored highest (0.77), but its interval overlaps the baseline, so with 14 test sites the difference is not established.
2. **Adding synthetic points shifts the models towards TPI.** XGBoost's TPI importance rises from 0.06 to 0.34, because the synthetic points were chosen by TPI. The models are relearning the rule we planted, as expected.
3. **Distance to lake and tank basins does not separate the verified sites (0.51).** We have not tested why, or whether the sites and official lists show different types of flooding.
4. **The intervals are wide, because there are only 14 test sites.** This is the data-limited case: the pipeline works end to end, but a reliable comparison between models needs more verified sites.

## Files

- `metrics.json`: all scores, training sizes and run settings.
- `verified_site_scores.csv`: each verified site's score and percentile, for every model and setup.
- `urban_matched_check.json`: the fairer test above.
- `maps/*.tif`: city-wide demonstration maps (local only; rebuild with the command below).

Reproduce with `python -m scripts.demo_model --epochs 12`. The labels are built by `python -m scripts.demo_labels`.
