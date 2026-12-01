# Protocol v2.2: training-data augmentation test

**Written and committed before any augmentation run on real data.** It contains no model scores.

## Why
The v2.1 dataset has 170 listed places. A check made after v2.1 suggested that more training data might help, and that changing only a model's seed can move its scores. This test asks whether training-only augmentation helps by more than that. v2.1 data, settings, results and map stay unchanged.

**This is exploratory.** The six areas and their v2.1 scores have already been seen, so a gain here is not independent proof.

## What stays the same
- The v2.1 rows, nine inputs, 100 m support, six areas and 1,200 m purge, and random forest and XGBoost settings.
- Scores use only the original listed and background rows in the held-out area. Test rows are never augmented.
- The 14 verified sites are never trained on, scored or used to choose a method. They only affect the purge, as in v2.1. May 2025 stays locked.

## What is compared
Each method averages 10 models. The whole process is repeated 5 times with different seeds. Predictions are averaged across repeats before the final comparison.

| Method | Change to the training data |
|---|---|
| Control | None. Only the model seed changes |
| Location jitter | Each model moves every row, of both labels, by up to 100 m. All points in a grouped place move together |
| More backgrounds | Adds 3 matched backgrounds per listed place, for about 6 in total |
| Balanced background bagging | Each model uses all listed places and an equal number of random backgrounds. It tests sensitivity to background choice, but does not correct wrong labels |

- **Every new or moved training point** must be at least 1,200 m (Chebyshev) from every evaluation row, including verified sites and their backgrounds.
- Moved backgrounds and extra backgrounds must also stay outside the v2.1 exclusion distances. A moved row must be on valid map cells. If 20 attempts fail, it stays where it was.
- Moved backgrounds do not have to stay near roads or keep the same matching group. This could weaken the matching.
- The 100 m jitter limit equals the support radius. It is **not** a measured location error.

**Not used:** SMOTE or other made-up flood places, the 776 synthetic low-ground points, OpenCity points as extra labels, and the July 2025 lists. U-Net already uses rotations and flips. This test does not cover U-Net or FT-Transformer.

## Decision rule
Compare each method with the control for the same model (6 comparisons). It passes only if:
1. mean AP rises by at least 0.01;
2. the lower end of the paired 2 km block-bootstrap interval for the AP gain is above 0, adjusted for 6 comparisons (99.17% each); and
3. mean AUC does not fall by more than 0.01.

If none passes, keep the v2.1 training data. If one passes, it is only a **candidate** for a later protocol version. This test does not replace the v2.1 map. Report every result, including those that did not help. The intervals do not cover all uncertainty from repeated use of these areas.

## Run
```console
python -m scripts.test_augmentation
python -m scripts.hotspot_augmentation
```
Location reviewers must not open the output in `runs/protocol_v2/v0.3_augmentation/` before they finish.
