# Protocol v2.1: BBMP vulnerable-point benchmark

**1 December 2026 · For the TETHYS-AI team and course instructor · Proposed, awaiting team approval**

**New here? Start with the [team plan](START_HERE_v3.md).** The first run is complete, but its results are provisional and kept in a separate file. **Location reviewers must not open them.**

## Summary

We train and compare five models using **BBMP's 2020-21 list of vulnerable points**. The models learn how those places differ from similar background places. We test them in parts of the city they did not train on.

- **Label 1:** the place is on BBMP's list. **It is not a confirmed flood.**
- **Label 0:** a matched background place. **Its flood status is unknown. It is not "dry" or "non-flooded".**
- **Separate check:** 14 verified flood sites from 2022-2024, never used for training.
- **Final test:** May 2025, still locked.

The output is a **relative susceptibility map**. It is not a forecast or the chance of flooding. The verified-site benchmark is separate and keeps its own rules, 30- and 100-site targets, and count of 14.

## Why we chose this list

The proposal says to use a BBMP/GBA list of about 210 flood-prone places. This list closely matches that description:

- **Source:** BBMP's Storm Water Drain department, *List of vulnerable points identified for the year 2020-21*. Citizen Matters published the [PDF](https://citizenmatters.in/wp-content/uploads/2020/06/SWD-Vul-lat-long-details-18.5.2020-1.pdf) with [this article](https://citizenmatters.in/bengaluru-rain-flooding-stormwater-drains-vulnerable-areas-list/) on 5 June 2020.
- **Timing:** the list came before the 2022-2024 verified floods and May 2025, so those events could not have influenced it. The same places may still appear again. Report repeat and nearby places separately in the final test.
- **Details:** most rows have coordinates and a listed radius. All rows have a severity group.
- **Limits:** the article calls these vulnerable stormwater drains. The PDF does not explain how the points were chosen. Some may relate to drain or lake overflow rather than rain-driven street flooding, and some remarks mention low-lying land.

Version 2.0 used the OpenCity flood-vulnerable and flood-prone lists. **It was replaced before any Protocol v2 model ran on real data.** Project notes date the flood-prone and low-lying uploads to July 2025, after the locked event. Neither list is used unless the holdout steward clears it. Most OpenCity flood-vulnerable points closely match the 2020-21 list, so we use that list only as a shared-origin check, **not as independent evidence**.

## How we clean the list

| Step | Rows or places |
| --- | ---: |
| Rows in the PDF (58 severe, 151 moderate) | 209 |
| No coordinates | -8 |
| More than 15 km from the middle of their BBMP section | -10 |
| Outside the project's ward area | -2 |
| **Usable points** (55 severe, 134 moderate) | **189** |
| Places after grouping points within 100 m | **175** |
| Within 300 m of a verified site, so kept out of training and the main test | -4 |
| Places before checking map data | 171 |
| No usable map data | -1 |
| **Places used for training and testing** | **170** |

- The article reports 211 entries, two more than the PDF. Both missing entries are in its RR Nagara count. Its severe total and other four area counts match the PDF.
- **We never correct or guess coordinates.** Every excluded row keeps its printed values and has a reason.
- The 15 km rule was set after checking the coordinates, before any Protocol v2 model ran on real data. The ten excluded points are at least 17.5 km from their section's middle point. All other points with coordinates are within 12.5 km. This catches clear errors, but not smaller ones. The location audit checks for those.
- Some names and remarks span several lines. Remarks may be incomplete, and their keyword flags are only hints. Check audit names against the PDF.
- **Reuse terms are not confirmed.** The PDF, names, coordinates, full dataset and audit sheets stay in `data/raw/`, which Git ignores. Only credited counts, test-area boundaries and results without BBMP names or coordinates go into Git. Result IDs and 2 km block numbers do not give exact BBMP locations.

## The dataset

`data/raw/protocol_v2/dataset.csv` has one row per place, with nine inputs averaged over cells within 100 m. Grouped places average the values around their points. U-Net uses 32 x 32-cell patches around the same points.

| Data | Source | Features |
| --- | --- | --- |
| Height | Copernicus GLO-30 | Elevation, slope, height compared with land within 90 m and 300 m |
| Satellite images, January-March 2019-2021 | Sentinel-2 | NDVI (plants), NDBI (built-up signal), MNDWI (water signal) |
| Land cover | ESA WorldCover 2021 | Built-up share |
| Map of lakes | OpenStreetMap, 1 January 2021 | Distance to a mapped lake or reservoir |

**Every model input shows conditions from before 2022.** The map grid uses 30 m squares. Resampling 30 m height data to 10 m would not add real detail.

**Only rows with the role `listed` or `background` are used to train models.** Rows for the 14 verified sites and their background places are for the separate check only.

### What about rainfall and flood timing?

**The main map does not need the time of each flood.** It asks which places are more susceptible in general, not when they will flood.

| Data | Needed now? | Why |
| --- | --- | --- |
| BBMP points and the nine inputs | **Yes** | Used to train and test the models |
| Dates of the verified floods | **Yes, for evidence** | Used to check the sites, not as model inputs |
| Average rainfall across the city | **Optional** | Needs enough pre-2022 rain-gauge data to show differences between areas. IMERG's grid is about 10 km wide, so it is too coarse to show local differences |
| Rainfall for each flood, such as totals over 1, 3, 24 or 72 hours | **Not for this map** | Needed for an event forecast, along with exact flood times and places known to have flooded or stayed dry during each event |
| Drain capacity, blockages and water levels | **Useful, but not available** | Would help explain or simulate flooding |

Because rainfall, TWI, HAND, drain distance and lost lakes are not inputs, **RQ1 cannot rank them**. TWI, HAND and flow use flow routing that failed the project's checks. They should not be added unless they pass. The current lost-lake layer uses 2023-2025 images, so it is used only for later analysis.

## How training and testing work

All settings are in [`configs/protocol_v2.json`](../configs/protocol_v2.json). **They were committed before any Protocol v2 model ran on real data.** Earlier demo results were already known. The code was tested on random predictors, and the real predictors were checked without using labels or model scores.

1. **Choose background places:** aim for three per BBMP place. Match them by test area, built-up level and whether a major road is within 100 m. They must be inside a ward, outside mapped water, within 30 m of a mapped 2021 road, and at least 200 m from each other. **They must also be outside each usable BBMP point's listed radius, at least 300 m from each usable BBMP point, and at least 300 m from each verified site.** Report any shortages. BBMP places do not have to be near a road, so some differences may remain.
2. **Use the same 100 m support for every row.** The listed radius varies from 10 m to 1 km. Using it only for BBMP places could reveal the label. U-Net labels only the support cells and ignores unknown pixels. HAND is never used to make labels.
3. **Test in six areas**, with at least 24 BBMP places each. Train each model on the other areas, after removing training places within 1.2 km of any test place, measured as the larger east-west or north-south distance. U-Net's training and test patches cannot overlap.
4. **Use fixed model settings.** There is no tuning. Training data alone sets the missing values and scaling. BBMP severity is not used as a weight because it does not measure label reliability.
5. **Compare the models:** average precision (AP) is the main score, followed by ROC-AUC. Both are averaged across the six areas. Confidence intervals and paired differences resample 2 km blocks within each area. They do not include changes from new labels, retraining or different random seeds. F1, precision, recall, specificity against background and kappa use a cutoff chosen in an inner area, then a model refitted on more data. Treat these as approximate.
6. **Compare simple scores:** built-up share, low ground and nearness to mapped lakes.
7. **Check the verified sites:** use the model that did not train on each site's area. Compare the site with the matched verified-check backgrounds found in that area, aiming for 20 per site. This does not choose the model. Earlier demos used these sites, most are underpasses, and the Marathahalli location is uncertain. **Do not call them a new hidden test.**
8. **Choose the map model:** use the simplest eligible model within 0.01 AP of the best eligible model. U-Net is compared, but it cannot make the v2.1 map because the map code does not use its patch scoring.
9. **Make the map:** refit the chosen model without verified sites or nearby training places. High is the top 10% of ward cells, medium is the next 20%, and low is the rest. Ties can change the exact shares.

### Sensitivity tests

Logistic regression, Random Forest and XGBoost also run with:

- 50 m and 200 m supports
- severe points only
- points without `low lying`, `tackled` or water-related words, as three separate tests
- points with a listed radius of 200 m or less
- points near an OpenCity flood-vulnerable point
- a 2.4 km training gap
- random backgrounds from across the city. **This test is easier, so do not use it as the main result**

If an area has fewer than two BBMP places in a test, that test is skipped. These results do not choose the main model.

### Explain the models

- **Main RQ1 result:** compare terrain, land cover and distance to water as three groups. Each group's features are shuffled together, and we measure how much AP drops.
- **More detail:** permutation importance for every model, exact interventional Shapley values for logistic regression, Random Forest, XGBoost and FT-Transformer, TreeSHAP for XGBoost, and Grad-CAM for U-Net. Shapley values use up to 20 held-out places and 20 training places per area. They are exact for those places and the models' score scale.

The [input check](../runs/protocol_v2/v0.2/diagnostics.json) found VIFs of 53 for NDVI, 30 for MNDWI and 19 for NDBI. **Their individual importance rankings are unreliable.** The feature-group rule was added after this check and before any model scores. Seven inputs stay similar over roughly 3.5-10.5 km, so places near area borders may still be alike despite the 1.2 km gap. No features were removed because of these checks. **None of these results show what causes flooding.**

### Lost lakes and drains

The overlap results include counts, totals and confidence intervals. A permutation test compares BBMP places with background places, shuffling labels only within the same area, built-up level and major-road group. It does not fully account for nearby places being similar. The five results are not adjusted for multiple tests.

The Landsat maps compare 1988-1992 with 2023-2025 and still need human accuracy checks. OpenStreetMap drain data is incomplete. BBMP's drain department made the list, so places near drains may be more likely to appear on it. **Drain overlap does not show that drains caused flooding.**

## Check 40 locations

Two people check the same random sample of 40 BBMP points separately. Neither may see the model results first. The sample covers both severity groups and all six areas, as evenly as the group sizes allow. Follow the [audit guide](protocol_v2_audit_guide.md).

It passes if, after disagreements are settled, at most 10% of locations are wrong and at most 25% are unsure. Report the 95% confidence intervals. **This checks locations, not whether they flooded.** If it fails, fix the location rules for the full list, record why, and draw a new sample. Never remove points because of model results.

## Keep May 2025 locked

- **Do not search for, collect, open or save May 2025 flood locations or details.** If any appear, stop reading and record only how many items you discarded.
- One human steward keeps any records outside this repo. Keep them away from people and AI working on the models, training data or settings.
- Freeze the model, map, cutoffs and test rules before opening the records.
- Report repeat, nearby and new places separately. The BBMP list is older than the event, but this alone does not make the test valid. Its locations and dates also need checking.

## What we can say

> "We used BBMP's 2020-21 list of vulnerable points to train five models and tested them in separate parts of Bengaluru, using matched background points with unknown flood status. We separately checked 14 verified flood sites from 2022-2024. The map shows how similar places are to BBMP-listed places, not their chance of flooding."

**Do not say** that the BBMP points are confirmed floods, background places are dry, the map predicts the next flood, a feature caused flooding, or one model is better when the difference is unclear. Precision, specificity and kappa use background places, not confirmed dry sites. **AUC above 0.85 is a target, not a promised result.** Report the matched-background score even if it is lower.

## Run it

Use Python 3.12 from the project root and install `requirements.txt`.

```console
python -m scripts.bbmp_points
python -m scripts.hotspot_inventory
python -m scripts.test_protocol_v2
python -m scripts.rebuild_predictors_v03
python -m scripts.hotspot_diagnostics
python -m scripts.hotspot_benchmark
python -m scripts.hotspot_overlap
```

The first command downloads the PDF if needed and checks that it is the same version. The fourth downloads about 5 GB and needs at least 9 GB of free space. Skip it if you already have the correct v0.3 files and the 1 January 2021 OpenStreetMap extract needed for roads. After the 40-point check, run `python -m scripts.hotspot_audit`, then run the benchmark and overlap steps again to update their status and results.

| File | In Git? | Contents |
| --- | --- | --- |
| `data/raw/protocol_v2/points.csv` | No | Every BBMP row, including excluded rows and reasons |
| `data/raw/protocol_v2/dataset.csv` | No | The model table: place roles, labels and nine inputs |
| `data/raw/protocol_v2/audit/` | No | Location audit sheets |
| `runs/protocol_v2/v0.2/inventory_summary.json`, `folds.json` | Yes | Counts, hashes and test areas |
| `runs/protocol_v2/v0.2/diagnostics.json` | Yes | VIF, correlations and variograms |
| `runs/protocol_v2/v0.2/results.json`, `explanations.json` | Yes, after a run | Scores, comparisons and explanations |
| `runs/protocol_v2/v0.2/held_out_predictions.csv` | Yes, after a run | Held-out scores without BBMP names or coordinates. Background IDs include their grid cells |
| `runs/protocol_v2/v0.2/overlap.json`, `ward_susceptibility.csv` | Yes, after a run | Overlap and ward results |
| `runs/protocol_v2/v0.2/susceptibility_*.tif` | No | Provisional maps |

## What is left

| Project part | Still needed |
| --- | --- |
| **Protocol and data** | Team and, if needed, instructor approval; location audit; reuse terms |
| **RQ1 and RQ2** | Review the model results and explanations. Missing inputs cannot be ranked |
| **RQ3** | Human checks of historical maps, including named lost lakes; more complete drain data |
| **RQ4** | Population exposure and groundwater data, with the dates and limits shown. Use GBA's 369 wards. If using a recharge-potential index instead of groundwater stress, ask the instructor about changing RQ4. Test how different weights affect rankings |
| **Dashboard and RAG** | Add approved results. The assistant should use only project data, cite its sources and say when information is missing |
| **Report** | Methods, results, limitations, figures and all four research questions |
| **Final test** | Freeze everything, then let the steward open May 2025 |

| Team member | Agree / disagree | Date | Notes |
| --- | --- | --- | --- |
| Kabir Ahuja | | | |
| Aryan Malik | | | |
| Sachin Nain | | | |
| Naman Jindal | | | |
| Course instructor, if needed | | | |

If any rule changes after model results have been seen, create a new protocol version, explain why and rerun everything. Keep the old results. Save completed audit sheets separately before making a new sample. Record important choices in the [decisions log](decisions_log.md). **Location reviewers should not open that log until they finish.**
