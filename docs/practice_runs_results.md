# Practice run results: SYNTHETIC and HYBRID

**These are not project results.** They only show that the code works from start to finish. Do not report these scores as flood findings, and do not use them to choose real models, inputs, settings or data. The real, provisional result is still **protocol v2.1**.

**Location reviewers must not open this file or `runs/synthetic_dry_run/` or `runs/hybrid_run/`.**

## 1. Synthetic-only run (`runs/synthetic_dry_run/v0.1/`)

All labels and requested datasets were made up. The nine base inputs, grid, wards, roads and ward populations are real. This run does not read BBMP places, the 14 reviewed sites or any May 2025 records.

| Model | AP | AUC |
| --- | ---: | ---: |
| XGBoost (practice map) | .664 | .707 |
| Random forest | .652 | .709 |
| U-Net | .616 | .663 |
| FT-Transformer | .563 | .626 |
| Logistic regression | .540 | .588 |

- About 44% of evaluation rows are positive. I recalculated the scores from the saved predictions, and they matched to within 0.0001.
- With shuffled labels, AUC was .504–.536 for LR, RF and XGBoost. The neural models were not tested this way.
- Synthetic holdout: AUC .662, AP .449, 300 sites. **Design problems:** holdout sites had 1 inspection, but training sites had 3, and their positive rates differed (28% vs 43%). No holdout site was at least 1.2 km from a training site.
- v0.1 has been used and is frozen (`freeze.json`). Any change needs a new version and folder.

## 2. Combined real and synthetic run (`runs/hybrid_run/v0.1/results.json`)

Training used the real v2.1 rows plus synthetic rows, capped at 1:1. **Testing used only the 680 real v2.1 rows (170 listed, 510 background).** Values are AP / AUC. Ranges are 95% intervals.

| Model | Real only (v2.1) | Combined | AP change | AUC change |
| --- | --- | --- | --- | --- |
| Logistic regression | .344 / .575 | .354 / .584 | +.010 [-.012, +.042] | +.009 [-.011, +.031] |
| Random forest | .398 / .662 | .399 / .656 | +.001 [-.079, +.066] | -.006 [-.064, +.055] |
| XGBoost | .412 / .658 | .376 / .652 | -.036 [-.105, +.036] | -.005 [-.060, +.048] |
| FT-Transformer | .331 / .610 | .353 / .610 | +.021 [-.045, +.076] | +.001 [-.066, +.062] |
| U-Net | .484 / .690 | .430 / .648 | -.053 [-.124, +.038] | -.042 [-.106, +.032] |

- **Every change interval includes zero**, so adding synthetic data did not clearly help or hurt any model.
- When RF and XGBoost were trained on real rows only, with the four synthetic inputs added, AP rose by +.016 and +.015. Both intervals include zero. The added inputs contain no real measurements, so **a small score increase alone does not show that an input is useful.**
- This run's development map uses random forest. **The project map is still the v2.1 XGBoost map.**
- **Checked:** all recorded hashes match. The `real_only` scores exactly match the saved v2.1 results, and the v2.1 files have not changed. **Not checked:** the combined scores were not recalculated independently, because per-row predictions were not saved. The next version should save them using private-safe IDs.

## Limits for both runs

- The planted synthetic pattern was written **after** the v2.1 results were seen, and it favours low, built-up land.
- Synthetic values do not show real conditions at real places.
- The test areas had already been seen.

## Not in Git

`SYNTHETIC_score.tif` and `HYBRID_score.tif` stay local, because `.tif` files are gitignored.

## 3. HYBRID v0.2: balanced mixing and nested tuning (`runs/hybrid_run/v0.2/`)

Rules: `configs/hybrid_run_v0_2.json`, committed before any v0.2 scores were seen. Changes from v0.1:
- Classes are balanced inside each source.
- Tuning chooses the synthetic weight (0, 0.1, 0.25, 0.5 or 1) and small model-setting grids.
- The neural models can also pretrain on synthetic data, then fine-tune on real data.

All choices were made by leave-one-area-out validation on real training rows only. A **tuned real-only** control uses the same tuning with the synthetic weight fixed at 0. Every held-out prediction is saved, and **all scores were recalculated from those files and matched exactly**.

**Disclosure:** a smoke test before the run printed test-area-0 scores for settings cut down to 1–2 epochs. The rules were already fixed, and nothing was changed afterwards.

Values are AP / AUC on the same 680 real test rows. Ranges are 95% intervals.

| Model | v2.1 | Tuned real-only | Tuned hybrid | Hybrid − real-only, AP |
| --- | --- | --- | --- | --- |
| Logistic regression | .344 / .575 | .480 / .717 | .484 / .715 | +.004 [-.020, +.027] |
| Random forest | .398 / .662 | .410 / .682 | .396 / .668 | -.014 [-.030, +.001] |
| XGBoost | .412 / .658 | .386 / .656 | .378 / .660 | -.008 [-.037, +.018] |
| FT-Transformer | .331 / .610 | .310 / .584 | .353 / .625 | **+.042 [+.008, +.079]** |
| U-Net | .484 / .690 | .493 / .725 | .496 / .717 | +.002 [-.049, +.043] |

**What the synthetic rows did:**
- They clearly helped only FT-Transformer, which was the weakest model. It mainly brought FT back to about its v2.1 level.
- For the other four models, the change was close to zero.
- In 12 of the 30 area-and-model choices, tuning chose a synthetic weight of 0.

**Why logistic regression jumped. This is a diagnostic on already-seen test areas, not a selection.** I refitted it with each input set:

| Inputs | AP / AUC |
| --- | --- |
| Four v2.1 inputs | .343 / .575 |
| Nine real inputs | .404 / .650 |
| Nine real + four synthetic layers | .480 / .717 |

- The first part of the gain comes from **real inputs** that v2.1 logistic regression did not use, such as elevation and 300 m TPI. This idea should be tested in a v3.0 run whose rules are fixed first.
- The second part comes from the **synthetic map layers**. Those layers contain no real drain, rain or low-point information. On their own, none separates the real labels well: each single-layer AUC is at most .56. The made-up rain fields and low points are smooth across the city, so they most likely act as **location proxies**. They let the model pick up where BBMP-listed places cluster, rather than real flood causes.
- The same caution applies to the tuned real-only U-Net (.725), because it also uses the four synthetic layers.
- **These gains must not be reported as real improvements.**

**Conclusion:** mixing synthetic data more carefully did not make it a reliable source of real improvement. v2.1 remains the real, provisional result.
