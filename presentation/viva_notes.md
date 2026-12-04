# TETHYS-AI: viva notes

Short answers to likely questions. Every number comes from the project outputs. The sources are listed at the end.

---

## 1. What does "susceptibility" mean here? Is it a flood probability?

No. The model learns how closely a place resembles the **listed vulnerable places**:
- 175 places from the BBMP 2020–21 list
- 9 places from the KSNDMC 2018 list

The score is relative, so it ranks places against each other. It does not give a chance of flooding. A Low cell is not "safe". It only looks less like the listed places.

## 2. What does "High = top 10%" mean?

The Random Forest gives a score to every 30 m cell inside the 369 wards. Cells are then ranked:
- **High:** the top 10% of scored cells
- **Medium:** the next 20%
- **Low:** the remaining 70%

These classes are thresholds on the ranking, chosen by us. They are not physical cut-offs, so by design exactly 10% of the city is High.

**Which wards have the most High area?** Ranking by area and ranking by percentage give different answers:
- **By area:** Kengeri 1.6 km², Kempapura 1.4 km², Rajarajeshwari Nagara 1.3 km².
- **By percentage:** Seshadripuram 95%, Sangolli Rayanna 88%, K.P. Agrahara 88%. These are small central wards with only 0.17–0.37 km² of High area each, so percentage ranking favours small wards.

The km² figures come from `ward_susceptibility.csv`: share of cells in High × scored cells × 900 m².

## 3. How were the "ordinary" (background) places chosen? Could they flood?

There are **3 ordinary places for every listed place** (552 in total). Each one is matched to its listed place:
- **Same test area.** The city is split into 6 areas for testing, and each ordinary place sits in the same area as its listed place.
- **Same built-up level.** The built-up share falls in the same bin. Bin edges are 0.2, 0.4, 0.6 and 0.8.
- **Not on mapped water.** WorldCover distance to water is greater than 0.

They also had to meet distance rules, and the random draw is reproducible:
- At least 300 m from every BBMP point, or the point's listed radius if that is larger. This is the documented rule in `configs/protocol_v2.json`. The code adds one 30 m grid cell as a margin, because it measures distances between cell centres.
- At least 200 m from one another.
- Random seed 42.

**They could flood.** Their flood status is unknown, because they are simply "not on the list". So the model separates *listed* from *not listed*, not *flooded* from *never flooded*. This is the main reason the scores are moderate.

## 4. Why is accuracy (75.1%) so close to the "all not listed" baseline (75.0%)?

- The 700 test places are 175 listed and 525 not listed. Calling every place "not listed" is right 525 times out of 700, which is 75.0%.
- The model labels the top 25% of scores in each area as "listed". That gives:
  - 88 true positives, 87 false positives
  - 87 false negatives, 438 true negatives
  - Accuracy 75.1%, recall 0.50, precision 0.50
- Accuracy is therefore misleading for this kind of class balance. We report:
  - **AUC 0.730**, a ranking quality where 0.5 is random
  - **Kappa 0.34**, agreement beyond chance. It was 0.23 with the 9 base features.

## 5. Which model is best? Why did deep learning do worse?

AUC is averaged across the 6 test areas:

| Model | AUC, 36 features (95% range) |
|---|---|
| Random Forest | 0.730 (0.67–0.78) |
| Logistic regression | 0.711 (0.65–0.75) |
| XGBoost | 0.703 (0.65–0.75) |
| U-Net | 0.651 (0.59–0.70) |
| FT-Transformer | 0.629 (0.58–0.68) |

A paired block bootstrap (500 repeats) compares the models on the same resamples:
- **RF vs Logistic:** +0.019 (−0.014 to +0.052). The range includes 0, so there is no clear difference.
- **RF vs XGBoost:** +0.027 (−0.005 to +0.055). The range includes 0, so there is no clear difference.
- **RF, Logistic and XGBoost vs U-Net and FT-Transformer:** all of these ranges stay above 0. For example, RF − FT is +0.100 (+0.041 to +0.153) and RF − U-Net is +0.079 (+0.027 to +0.128).

**What to say:** Random Forest, Logistic regression and XGBoost performed similarly. All three clearly beat both deep-learning models.

**Why deep learning did worse:**
- There are only 736 labelled places, and only a few hundred are used for training in each fold. Deep models need far more data.
- All models used fixed settings with no tuning, so the deep models could not be adapted to this data. This was deliberate, so that the test set stays honest.
- The inputs are 36 tabular features per place, and tree-based models are known to do well on small tabular datasets.

## 6. Which feature groups helped?

We added each Earth Engine group alone to the 9 base features (Random Forest, AUC gain × 100):

| Group | Gain (95% range) |
|---|---|
| Terrain | +5.5 (1.3 to 9.3) |
| Soil | +3.7 (1.0 to 6.4) |
| Water history (JRC) | +2.5 (0.4 to 4.6) |
| Built-up & buildings | +2.8 (−0.9 to 6.0) |
| Rainfall (CHIRPS) | +2.7 (−0.6 to 5.3) |
| Rainfall (IMERG) | −0.2 (−1.4 to 1.0) |

- **Terrain** means three layers:
  - MERIT Hydro height above the nearest stream
  - MERIT Hydro upstream area
  - ALOS landform index
- **All 27 Earth Engine features together** raised Random Forest's AUC by 0.077, from 0.653 to 0.730. The 95% range is 0.026 to 0.121, from the same paired block bootstrap on the saved predictions.
- The gains are **not additive**. They sum to about 17, but all 27 features together add 7.7, because the groups overlap in what they tell the model.

## 7. Some layers are dated after the lists. Does that matter?

The labels come from the KSNDMC 2018 list and the BBMP list published in June 2020. Several inputs are later:
- Sentinel-2 2019–21
- WorldCover 2021
- Dynamic World and the rainfall series to 2021
- The **2022 drain map**

Most of these describe slow-changing land conditions, so a year or two makes little difference.

The drain map is the main concern. It comes from the same BBMP department and is fully after the lists. **We tested this**: we reran Random Forest on the same splits without the two drain features.
- **AUC:** 0.730 → 0.723, a difference of 0.007.
- **95% range:** −0.009 to +0.023, which includes zero.

So the drain features do not drive the result.

## 8. How do you know the test is fair?

- **Spatial cross-validation.** The city is split into 6 areas, and each model is always tested on an area it never trained on. A 1.2 km gap is purged between training and test places.
- **Frozen test set.** The 700 test places were fixed before the Earth Engine features were added.
- **Training-only additions.** The 36 extra KSNDMC-2018 places and their ordinary places are used only for training, never for testing.
- **No tuning.** The model settings stayed fixed for every run.

## 9. Did you check the map against real floods?

Only loosely. We have 14 documented flood-report sites from 2022–24.
- **All 14 sites:** 5 fall in High, 3 in Medium and 6 in Low. By area share you would expect 1.4 in High.
- **Fully independent sites:** 4 of the 14 are within 300 m of a listed training place, so only 10 are truly independent.
  - Of those 10, 3 fall in High, against 1.0 expected (p ≈ 0.07).

The direction is encouraging, but the sample is too small to prove anything. Collecting more dated flood reports is our first item of future work.

## 10. How accurate are the lake and built-up change maps?

The study area is the GBA ward bounding box plus 1.5 km, which is 1,451 km². We compared our maps with other satellite products:

| Map | Period | Compared with | Balanced agreement |
|---|---|---|---|
| Water | 2023–25 | ESA WorldCover 2021 | 95% (90% of water found, 99.6% of land kept) |
| Water | 1988–92 | – | No agreement check |
| Built-up | 1988–92 | WSF Evolution | 92% |
| Built-up | 2023–25 | WorldCover + Impact Observatory | 97% |

- Agreement is not field accuracy. All three figures are optimistic, which I checked in `scripts/build_historical_change.py`:
  - **Built-up:** the Random Forest classifier was trained on labels from WSF Evolution, WorldCover and Impact Observatory, the same products it is compared with.
  - **Water:** a single MNDWI threshold (0.01) was tuned to match WorldCover 2021, the same map it is compared with. Only one value was tuned, so the optimism is probably smaller than for built-up.
  - **Mitigation:** both were scored on held-out spatial blocks that the fitting did not use. This limits the optimism but does not remove it.
- A 165-point blind reference sample is ready for a proper accuracy check, but it has not been labelled yet.

## 11. Where does Brinkmann's 93–97% accuracy come from?

That figure is **their** result, from 123 sample plots in their own study. We cite it as background. Slide 2 shows their paper title, their Fig. 7a, and their lake-area and built-up findings. The 93–97% accuracy appears only in the speaker notes, marked as theirs. We used their approach of dry-season Landsat scenes. We do not claim their accuracy for our maps.

## 12. What would you do with more time?

1. Collect more dated, independent flood reports so we can validate the map properly.
2. Label the 165 reference points to get a field-style accuracy figure for the Landsat maps.
3. Add KSNDMC rain-gauge data and drain-condition data from KSRSAC/BBMP.

---

**Sources:**
- `runs/benchmark_2015_2021/v0.4/results.json`
- `results_unet.json`
- `diagnostic_no_drains.json`
- `ward_susceptibility.csv`
- `runs/historical_change/v0.1/`
- The background-sampling rules in the v0.3/v0.4 benchmark scripts
