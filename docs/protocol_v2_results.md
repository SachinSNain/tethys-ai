# Protocol v2.1: first results

> **Stop if you are checking the 40 locations, or may do so later.** Finish that check before reading this file.

**Provisional · 1 December 2026 · For the project team and instructor**

These results use the settings and code committed in `720856a`. The team has not recorded its approval, and the location check is not complete. **Label 1 means a place is on BBMP's 2020-21 vulnerable list. It is not a confirmed flood. The flood status of background places is unknown.**

## Main findings

1. **The 0.85 AUC target was not met.** U-Net had the highest matched-background AUC, **0.690**. The map model, XGBoost, scored **0.658**.
2. **We cannot say U-Net is clearly better than XGBoost.** The uncertainty ranges for their differences in both AP and AUC include zero. FT-Transformer scored lower than XGBoost, and neither difference range includes zero.
3. **Terrain mattered most for all five models.** Land cover mattered less in this test. Background places were matched on built-up level, so **this does not mean built-up land has no effect on flooding**.
4. **The verified-site check is uncertain.** XGBoost's average rank share was 0.663. Low ground alone scored 0.658. U-Net scored 0.501, about the same as chance.
5. **The map is provisional and exploratory.** Do not use it to warn people or decide which places are safe.

## Model comparison

The test used 170 BBMP places and 510 matched background places across six held-out areas. Each score is the average across those areas. Ranges are 95% intervals from resampling 2 km blocks. They do not cover label errors, retraining or different random seeds. About 25% of rows in each area are BBMP places, so a random ranking would have an AP of about 0.25.

| Model | AP | AP range | ROC-AUC | AUC range |
| --- | ---: | --- | ---: | --- |
| **Hydrology-aware U-Net** | **0.484** | 0.413-0.569 | **0.690** | 0.629-0.738 |
| **XGBoost (used for the map)** | **0.412** | 0.359-0.499 | **0.658** | 0.608-0.707 |
| Random Forest | 0.398 | 0.345-0.499 | 0.662 | 0.607-0.710 |
| *Low ground only* | 0.353 | 0.297-0.437 | 0.590 | 0.537-0.639 |
| Logistic regression | 0.344 | 0.290-0.434 | 0.575 | 0.521-0.629 |
| FT-Transformer | 0.331 | 0.284-0.416 | 0.610 | 0.559-0.657 |
| *Nearness to mapped lakes only* | 0.311 | 0.271-0.387 | 0.509 | 0.458-0.568 |
| *Built-up share only* | 0.274 | 0.230-0.347 | 0.516 | 0.460-0.563 |

| Difference | AP difference and range | AUC difference and range |
| --- | --- | --- |
| U-Net minus XGBoost | +0.072 (-0.016 to 0.142) | +0.032 (-0.031 to 0.088) |
| FT-Transformer minus XGBoost | -0.081 (-0.147 to -0.023) | -0.048 (-0.106 to -0.002) |
| Random Forest minus XGBoost | -0.014 (-0.045 to 0.029) | +0.004 (-0.027 to 0.030) |
| XGBoost minus low ground | +0.059 (-0.013 to 0.140) | +0.068 (0.010 to 0.133) |
| U-Net minus low ground | +0.131 (0.056 to 0.191) | +0.100 (0.039 to 0.160) |

These ranges are not adjusted for making several comparisons. **XGBoost was the highest-scoring model allowed to make the map.** No simpler eligible model was within 0.01 AP. U-Net could not be chosen because the map code does not use its patch scoring. This rule was set before the run. Choosing XGBoost does not prove it is better than Random Forest or U-Net.

**Results change across the city.** XGBoost's AUC ranges from 0.539 to 0.788 across the six areas. U-Net's ranges from 0.593 to 0.841.

Using fixed cutoffs, Cohen's kappa is only **0.058-0.172**. Precision is 0.280-0.435, and recall is 0.505-0.736. Each cutoff was chosen in another area, then the model was refitted. The scores are approximate, and the background labels are not confirmed dry places. **Use the ranking results. Do not use these cutoffs for decisions.**

## Verified-site check

There are 14 sites. Each is compared with 20 background places. A score of 0.5 is about the same as chance.

| Model | Average rank share | Range | Sites in top quarter |
| --- | ---: | --- | ---: |
| FT-Transformer | 0.679 | 0.484-0.841 | 8 of 14 |
| **XGBoost** | **0.663** | 0.518-0.778 | 6 of 14 |
| *Low ground only* | 0.658 | 0.520-0.791 | 8 of 14 |
| Logistic regression | 0.633 | 0.510-0.760 | 7 of 14 |
| Random Forest | 0.583 | 0.442-0.717 | 6 of 14 |
| *Built-up share only* | 0.565 | 0.447-0.683 | 3 of 14 |
| U-Net | 0.501 | 0.371-0.640 | 3 of 14 |
| *Nearness to mapped lakes only* | 0.417 | 0.272-0.574 | 3 of 14 |

This is a small check. Most sites are underpasses, earlier demos used them, and Marathahalli's exact location is uncertain. The ranges resample sites as if they were independent, so they may be too narrow. **The sites did not choose the map model, and this is not a new hidden test.**

## What affected the model scores?

The main RQ1 result shows how much AP drops when a whole feature group is shuffled. A larger drop means that model relied on the group more. Do not compare exact values between models. Small negative values suggest little measurable effect.

| Model | Terrain | Land cover | Distance to water |
| --- | ---: | ---: | ---: |
| Logistic regression | **0.080** | -0.005 | -0.012 |
| Random Forest | **0.114** | 0.008 | 0.001 |
| XGBoost | **0.133** | 0.012 | 0.012 |
| FT-Transformer | **0.052** | 0.018 | -0.024 |
| U-Net | **0.209** | -0.019 | -0.013 |

Elevation and height compared with land within 300 m have the two highest Shapley values for Random Forest, XGBoost and FT-Transformer. Their order differs between models. NDVI, NDBI and MNDWI overlap strongly, so do not rely on their individual rankings. Elevation may also reflect where places are in the city. **These results show patterns in the BBMP list, not causes of flooding.**

For U-Net's highest-scoring BBMP examples, 11.3% of Grad-CAM was inside the 100 m support, which covers 3.6% of the patch. For its lowest-scoring examples, the share was 0.2%. **This only describes selected examples and does not prove what the model understood.**

RQ1 does **not** test rainfall, TWI, HAND, drain distance or lost lakes, because they are not model inputs.

## Sensitivity tests

These tests use three models and fixed settings. They did not choose the main model. Each value is AUC, with AP in brackets.

| Test | Places | Logistic regression | Random Forest | XGBoost |
| --- | ---: | ---: | ---: | ---: |
| **Main test: 100 m support, 1.2 km gap** | **170** | 0.575 (0.344) | 0.662 (0.398) | 0.658 (0.412) |
| 50 m support | 170 | 0.576 (0.374) | 0.655 (0.400) | 0.639 (0.380) |
| 200 m support | 170 | 0.615 (0.343) | 0.702 (0.460) | 0.685 (0.438) |
| Severe points only | 51 | 0.568 (0.385) | 0.657 (0.442) | 0.620 (0.405) |
| Without `low lying` remarks | 161 | 0.552 (0.330) | 0.683 (0.424) | 0.675 (0.426) |
| Without `tackled` remarks | 156 | 0.584 (0.339) | 0.675 (0.425) | 0.630 (0.399) |
| Without water-related words | 158 | 0.589 (0.353) | 0.663 (0.380) | 0.638 (0.355) |
| Listed radius up to 200 m | 121 | 0.610 (0.368) | 0.686 (0.411) | 0.661 (0.433) |
| Near an OpenCity flood-vulnerable point | 147 | 0.606 (0.374) | 0.711 (0.453) | 0.661 (0.390) |
| 2.4 km training gap | 170 | 0.582 (0.358) | 0.650 (0.398) | 0.654 (0.430) |
| **Easier test: random citywide backgrounds** | 170 | 0.791 (0.554) | 0.849 (0.617) | 0.848 (0.624) |

**Do not report 0.849 as the main result.** Random background places include less built-up parts of the city, so they are easier to tell apart. Scores are lower when the model has to separate similar places. Do not switch to the 200 m result just because it is higher. Some tests have different places and backgrounds, so small score changes may not mean much. The severe-only test has as few as five BBMP places in one area.

## Lost lakes and drains

| Measure | BBMP places | Matched backgrounds | Matched difference | p-value |
| --- | ---: | ---: | ---: | ---: |
| On mapped former water | 2 of 175 (1.1%) | 0 of 510 | +1.2 points | 0.064 |
| Within 100 m of mapped former water | 12 of 175 (6.9%) | 21 of 510 (4.1%) | +2.9 points | 0.148 |
| Within 25 m of a mapped drain | 35 of 175 (20.0%) | 10 of 510 (2.0%) | +17.5 points | 0.0002 |
| Within 50 m of a mapped drain | 53 of 175 (30.3%) | 20 of 510 (3.9%) | +25.5 points | 0.0002 |
| Within 100 m of a mapped drain | 67 of 175 (38.3%) | 44 of 510 (8.6%) | +29.0 points | 0.0002 |

The BBMP rates use all 175 cleaned places. The matched differences and p-values use the 170 places in the model dataset. Five measures were tested without adjustment, and the test does not fully account for nearby places being similar.

- **Former water:** we cannot be confident that the rates differ. The maps compare 1988-1992 with 2023-2025 and still need human checks. They may miss small lakes.
- **Drains:** BBMP places are much more likely to be near mapped drains. This is expected because **BBMP's drain department made the list**. It does not prove that drains caused flooding. The drain map is also incomplete.

## Checks made

- The saved settings and code match commit `720856a`.
- Recalculating fold-average AP and AUC from the saved predictions matched every model and baseline to within 0.0001.
- No verified sites or their backgrounds were used for training.
- The closest training and test places were 1,200 m apart, as required.
- The dataset has 974 unique rows and no missing inputs. All background groups were filled. One cleaned BBMP place had no usable map data.
- All 13 groups of automated tests passed.
- These checks do not replace a separate rerun, a comparison of the cleaned list with the PDF, or the location audit.

## For the report

> "Using 170 places from BBMP's 2020-21 vulnerable list and 510 matched background places, the models reached average held-out AUCs of 0.575-0.690. U-Net scored highest, but its advantage over XGBoost was uncertain. XGBoost made the provisional map under a rule set before the run. Terrain was the most important feature group for all five models. We did not meet the 0.85 target, and a separate check of 14 verified sites was uncertain. The map shows similarity to BBMP-listed places, not flood probability."

**Do not change this version to improve its scores.** New rainfall, drain or terrain data, or a different map model, needs a new protocol version with rules set before a full rerun. Report both sets of results. Keep May 2025 locked.

Full outputs: [results](../runs/protocol_v2/v0.2/results.json), [explanations](../runs/protocol_v2/v0.2/explanations.json), [overlap](../runs/protocol_v2/v0.2/overlap.json) and [ward table](../runs/protocol_v2/v0.2/ward_susceptibility.csv).
