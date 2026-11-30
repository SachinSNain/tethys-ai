# Protocol v2: official-hotspot benchmark

**1 December 2026 · For the TETHYS-AI team and course instructor · Proposed, awaiting team approval**

## Summary

Verifying every training site by hand is too slow. After detailed evidence checks, the project has 14 verified sites. Its own rules call anything below 30 data-limited and need 100 or more for a full benchmark.

Protocol v2 trains and compares the models using **official flood hotspots**. The 14 verified sites become a small, separate check. May 2025 stays locked for the final test.

**These hotspots are not verified floods.** The source lists do not give flood dates, and we have not checked their locations. The verified-site benchmark keeps its own rules, inventory and count. Official hotspots never count as reviewed sites.

## Why this fits the proposal

The proposal lists the BBMP/GBA list of about 210 flood-prone locations first among its flood inventory sources. It also lists police advisories, geocoded news and satellite data. It asks for spatial block testing and validation on May 2025 hotspots. It does not require a separate review of each training site. The stricter evidence rules were added in `implementation.md`.

| Proposal goal | Protocol v2 |
| --- | --- |
| **O1. Features and flood inventory** | Cleaned official hotspots, with dated evidence kept separate. Uses the existing nine-band 30 m v0.3 stack, within the proposal's 10-30 m range. TWI, HAND, rainfall and drain distance are not in this stack |
| **O2 and RQ2. Compare models** | Logistic regression, Random Forest, XGBoost, FT-Transformer and hydrology-aware U-Net, all tested on the same held-out areas |
| **O2 and RQ1. Explain the models** | Permutation importance for every model, exact TreeSHAP for XGBoost and Grad-CAM for U-Net. Random Forest and FT-Transformer do not have SHAP results in v2.0. Missing features cannot be ranked |
| **O3 and RQ3. Lake loss and drains** | Overlap counts with denominators for all hotspots. Provisional until the Landsat maps are reviewed. The map compares 1988-1992 with 2023-2025 |
| **O4 and RQ4. Ward tool** | A provisional map and ward table for later use in the app. Flood and groundwater priorities, interventions and app integration still need work |

## What each dataset is for

| Data | Amount | Use |
| --- | ---: | --- |
| Flood-vulnerable list | 191 points | Training and held-out testing |
| Flood-prone list | 70 points | Training and held-out testing |
| Low-lying list | 127 points | **Not used as positives.** Low ground does not prove flooding, and terrain is a model input. One sensitivity test keeps backgrounds away from these points |
| Verified sites | 14 | Separate check, **never used for training** |
| May 2025 | Locked | Final test only |
| Synthetic points | 776 | **Not used.** They were chosen using a terrain feature the models also use |
| Sentinel-1 water maps | Not used | They cannot see street flooding in dense built-up areas |

The 261 points come from the existing cleaned file, which had already removed duplicates within 30 m. Points within 100 m are grouped into **252 places**. Seven are within 300 m of a verified site, so they are not used for training or testing. This leaves **245 development places** across 102 two-kilometre blocks.

Some names may describe a whole area (111 points), or include a water-related word (42 points). **These are keyword hints, not findings.** The main test includes them, and sensitivity tests leave each group out. The lists may include drain or lake overflow as well as rain-driven street flooding, because we have not checked what caused flooding at each place.

## How the comparison works

All settings are in [`configs/protocol_v2.json`](../configs/protocol_v2.json). **They were committed before any Protocol v2 model was run.** Models use fixed settings and are not tuned. Earlier demo results were already known, so this is not a study designed without seeing any earlier results.

1. **Location size:** use the average predictor values within 100 m. Repeat with 50 m and 200 m for logistic regression, Random Forest and XGBoost. Background points use the same rule. U-Net learns and is scored on the cells within 100 m, but still sees its full input patch.
2. **Background points:** choose three per hotspot, matched by test area, built-up level and whether a major road is nearby. They must be inside a ward, outside mapped water, within 30 m of a mapped 2021 road, and at least 300 m from listed hotspots and verified sites. **Their flood status is unknown. They are not dry sites.** Any shortages are reported. Hotspots do not have to be within 30 m of a road, so some difference between the groups may remain.
3. **Held-out areas:** use six compact areas with 34-51 hotspots each. No two-kilometre block is split. Training points must be at least 1.2 km away, measured in the larger of the east-west and north-south distances. This prevents U-Net's training and test patches from overlapping.
4. **Main scores:** average precision (AP) is the main score, followed by ROC-AUC. Both are averaged across the six areas. Confidence intervals resample two-kilometre blocks within each area. They do not account for new labels, retraining or different random seeds.
5. **Other scores:** F1, precision, recall, specificity against background and Cohen's kappa use a cutoff chosen in a separate inner area. The model is then refitted, so treat these scores as approximate.
6. **Simple comparisons:** test built-up level, low ground and distance to lakes on their own. Report how each model differs from the best tree model and from the built-up and low-ground checks.
7. **Verified sites:** test each site with the model that did not train on its area. Compare it with matched background points in that area, aiming for 20 per verified site. Earlier demos used these sites, and most are underpasses. This is a **secondary check, not a new hidden test**, and it is not used to choose the model.
8. **Choose the map model:** find the best average AP, then choose the simplest eligible model within 0.01 of it. U-Net is compared, but it cannot make the v2.0 map because the map code does not use its patch scoring. This rule was set before the results.
9. **Map:** refit the selected model without using verified sites or nearby training points. The top 10% of scored ward cells are high, the next 20% are medium and the rest are low. These are **relative groups, not flood probabilities**. Tied scores can change the exact shares.

Sensitivity tests use logistic regression, Random Forest and XGBoost. They cover both distances, leaving out area or water names, using only the flood-prone list, keeping backgrounds away from low-lying points, and using random backgrounds from across the city. **The random-background test is easier. Do not use it as the headline result.** Sensitivity results are not used to choose the main model.

## Check the locations

Two people independently check the same random sample of **40 points**. The sample covers both lists and all six areas. They check whether each location matches its name and whether the name describes a single spot or a wider area. They must not see model scores. Follow the [audit guide](protocol_v2_audit_guide.md).

The check passes if, after disagreements are settled, at most **10%** of locations are wrong and at most **25%** are unsure. Report both rates with their 95% confidence intervals. **This checks locations, not whether a flood happened.** With 40 points, the intervals will be wide. Even 0 wrong out of 40 gives an upper limit of about 9%.

If it fails, fix the location method across the full list, record the change and draw a new sample. Do not only correct the sampled points. **Never remove points because of model results.** Results stay provisional until the team approves the protocol and the check passes.

## Protect the May 2025 test

**We cannot yet show that the official lists were made before May 2025.** OpenCity's pages blocked our automated check. Search summaries gave conflicting dates: one gives February 2023 for the dataset, while others give November 2025 for the current files or updates. They also list the licence as "Other (Public Domain)". We have not checked any of this on the source pages.

- [ ] A team member opens the [dataset page](https://data.opencity.in/dataset/flooding-locations-in-bengaluru-urban) and saves the dates, source, licence and any version history for each file. They must not open or record May 2025 flood details.
- [ ] Ask OpenCity, KSRSAC or BBMP/GBA when the locations were chosen. An older copy would help only if its points can be matched to ours and its date can be confirmed.
- [ ] Keep May 2025 locked until the model, map and cutoffs are frozen.
- [ ] If we cannot prove the lists are older, report May 2025 as a **possibly overlapping check**. Do not call it an independent test or say that the model predicts new floods.

Even if the lists are older, May 2025 may repeat known hotspots. Report repeat and new locations separately.

## What we can and cannot say

**We can say:** "The models rank places by how similar they are to Bengaluru's official flood hotspots. We tested them in areas held out from training, against matched background points, and made a separate check using 14 verified flood sites."

**Do not say:**
- that 261 floods or hotspots were verified
- that background points are dry or did not flood
- that scores are flood probabilities, or that the map predicts the next flood
- that a feature or overlap caused flooding
- that a model is better if its difference from another model is unclear
- that May 2025 is independent unless the list dates are proven

The lists reflect what officials recorded, so they may miss places where flooding is reported less often. **ROC-AUC above 0.85 is the proposal's target, not a promised result.** Report the matched result even if it is lower.

## Run it

Use Python 3.12 from the project root and install `requirements.txt`.

```console
python -m scripts.hotspot_inventory
python -m scripts.test_protocol_v2
python -m scripts.rebuild_predictors_v03
python -m scripts.hotspot_benchmark
python -m scripts.hotspot_overlap
```

The third command rebuilds the nine predictor bands without QGIS or GRASS. It needs about 5 GB of downloads and at least 9 GB of free space. Skip it if you already have the correct v0.3 predictor and mask files. It checks input hashes, the mask and each band's summary values, but does not compare every cell with the original file.

After all 40 points have been checked, run:

```console
python -m scripts.hotspot_audit
```

Then rerun the benchmark so its status includes the location check.

| File in `runs/protocol_v2/v0.1/` | Contents |
| --- | --- |
| `hotspots.csv`, `hotspots.geojson` | Official hotspots with new unique IDs |
| `folds.json`, `inventory_summary.json` | Test areas, counts and input hashes |
| `audit/` | Two blank review sheets and one sheet for agreed answers |
| `results.json` | Model scores, differences, verified-site check, sensitivity tests and map details |
| `explanations.json` | Permutation importance, TreeSHAP and Grad-CAM summaries |
| `cohort.csv`, `held_out_predictions.csv` | Every row used, with its held-out scores |
| `ward_susceptibility.csv` | Ward averages and share of high-scoring cells |
| `overlap.json` | Overlap with former water and mapped drains |
| `susceptibility_*.tif` | Local map files, not stored in Git |

Model results appear only after the benchmark has been run.

## Approval and next steps

| Team member | Agree / disagree | Date | Notes |
| --- | --- | --- | --- |
| Kabir Ahuja | | | |
| Aryan Malik | | | |
| Sachin Nain | | | |
| Naman Jindal | | | |
| Course instructor, if needed | | | |

1. **Everyone:** read this plan and record your decision. Ask the instructor whether the change needs approval.
2. **Two reviewers:** complete the location check without seeing any model results. A third person can help settle disagreements.
3. **One team member:** check when the official lists were made.
4. **Kabir:** review the predictor rebuild and historical maps.
5. **Aryan and Sachin:** check the test areas, training separation and model results.
6. **Naman:** after the results are approved, connect the ward table to the app and PDF. Keep the provisional labels.
7. **Everyone:** freeze the model, map and cutoffs before opening May 2025.

Manual site reviews, including Cantonment on `v2`, can continue, but training does not depend on them. Adding a verified site changes the inventory, background exclusions and verified-site check, and may reserve more hotspots. Rebuild the hotspot files and rerun the benchmark **before freezing the results**. If the audit sample changes, the new sample must be checked too. Completed audit sheets are not overwritten, so save them separately before creating a new sample.

Any rule change after results are seen needs a new protocol version, a reason and a full rerun. Keep the old results, including any that look worse.
