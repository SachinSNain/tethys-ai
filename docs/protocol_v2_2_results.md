# Protocol v2.2 results: training-data augmentation

**Location reviewers must not open this file before they finish.** It contains model scores. Rules: [protocol_v2_2_augmentation.md](protocol_v2_2_augmentation.md), committed in `2076e2e` before the real run.

**No method passed the decision rule, so the v2.1 training data, results and map stay unchanged.** This was an exploratory test on areas whose scores had already been seen.

Each method is compared with a 10-model average for the same model. The intervals are adjusted for six comparisons.

| Model | Method | AP change [interval] | AUC change [interval] |
|---|---|---|---|
| Random forest | Location jitter | +.009 [-.051, .057] | +.021 [-.017, .061] |
| Random forest | More backgrounds | -.007 [-.043, .018] | -.004 [-.028, .019] |
| Random forest | Balanced background bagging | +.003 [-.038, .040] | +.018 [-.008, .045] |
| XGBoost | Location jitter | +.006 [-.054, .069] | +.007 [-.037, .050] |
| XGBoost | More backgrounds | -.005 [-.038, .025] | -.000 [-.029, .026] |
| XGBoost | Balanced background bagging | -.010 [-.046, .022] | +.015 [-.013, .034] |

Control scores (AP / AUC): random forest .403 / .669; XGBoost .410 / .664.

- Every interval includes zero. This test found no clear gain, but the wide intervals mean it cannot rule out a small gain or loss.
- AUC rose in four of the six comparisons, but the rule requires a clear AP gain. The rule was not changed after the results were seen.
- Every jittered row was moved successfully, though a small move can stay in the same cell. There were no shortfalls in the extra backgrounds.
- U-Net and FT-Transformer were not tested here. Full results: `runs/protocol_v2/v0.3_augmentation/results.json`.

## Dataset check
The post-v2.1 audit reproduces the saved random forest and XGBoost fold-mean scores to within 0.0001. This does not check every prediction. An early audit version removed verified rows before splitting. That changed which training rows were purged, so its scores were discarded. A regression test now covers this. Results: `runs/protocol_v2/v0.2/dataset_audit.json`.
