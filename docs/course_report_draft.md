# TETHYS-AI Bengaluru Relative Flood Susceptibility Report Draft

**GIS course project · 2 December 2026 · Provisional**

**For the project team and instructor. Contains model results.** The independent BBMP location reviewers should receive the separate [review guide](protocol_v2_audit_guide.md).

## Summary

TETHYS-AI compares parts of Bengaluru with places that BBMP listed as vulnerable to flooding. It combines a real-data model comparison, historical land-cover maps, documented flood reports and a ward explorer. Protocol v2.1 is the real-data baseline. The best model reached **0.690 ROC AUC** on the matched-background comparison, below the original **0.85 target**. XGBoost produced the provisional relative susceptibility map under the selection rule set before the run. Its scores were close to the low-ground rule in the separate check of documented flood sites. These results support comparing locations and identifying places for further investigation. [Saved benchmark results](../runs/protocol_v2/v0.2/results.json)

## O1 Geospatial inputs and flood inventory

The implemented grid uses **30 m cells** and nine inputs describing conditions before 2022. Copernicus GLO-30 supplies elevation, slope and two measures of height relative to nearby ground. Sentinel-2 supplies vegetation, built-up and water indices. ESA WorldCover supplies built-up share, and the dated OpenStreetMap snapshot supplies distance to mapped lake and tank basins. The original 10 m objective was **not done**. The model omits rainfall, topographic wetness index, height above nearest drainage, routed flow, drain distance and former-water extent. The mapped drain layer covered **398 of 842 km**, about **47%**, below the preset **80%** length threshold. It remains useful for descriptive overlays with that coverage gap shown. [Feature manifest](../runs/phase2/v0.3/feature_manifest.json) · [Protocol](protocol_v2.md) · [Drain input check](../runs/drain_input_gate/v0.1/result.json)

The real baseline used **170 BBMP-listed places** and **510 matched background places**. BBMP listing indicates that a place was identified as vulnerable. Individual flood events remain unconfirmed for those labels, and flood status at the backgrounds is unknown. The separate check used **14 documented flood-report sites and 280 matched backgrounds**. The inventory records **20 dated observations at those 14 sites**, mostly underpasses. These were checked by the team with AI help. Independence is uncertain for some checks, and Marathahalli’s exact location remains uncertain. The 14 sites were held out of training, tuning and model selection. The cleaned BBMP row comparison and two-person location audit are **not done**. [Saved role counts](../runs/protocol_v2/v0.2/results.json) · [Flood inventory](../data/interim/flood_inventory.json) · [Course scope and evidence limits](course_submission_scope.md)

## O2 Model comparison and explanation

The experiment compared logistic regression, Random Forest, XGBoost, FT-Transformer and a hydrology-aware U-Net. It held out each of six geographic areas in turn and removed training locations within the specified **1.2 km separation gap** of evaluation locations. Backgrounds were matched by area, built-up level and proximity to major roads. The same **100 m support** defined the location represented by each row. Average precision (AP) measures how well the ranking brings listed places toward the top. ROC AUC measures how often a listed place scores above a background place. The table reports the mean across areas with **95% intervals** based on resampling **2 km blocks**. The intervals capture variation in those blocks. Label uncertainty, retraining and other random seeds add further uncertainty. [Protocol](protocol_v2.md) · [Saved scores and intervals](../runs/protocol_v2/v0.2/results.json)

| Model | Mean AP and 95% interval | Mean ROC AUC and 95% interval |
|---|---:|---:|
| Logistic regression | 0.344 (0.290–0.434) | 0.575 (0.521–0.629) |
| Random Forest | 0.398 (0.345–0.499) | 0.662 (0.607–0.710) |
| **XGBoost, used for the map** | **0.412 (0.359–0.499)** | **0.658 (0.608–0.707)** |
| FT-Transformer | 0.331 (0.284–0.416) | 0.610 (0.559–0.657) |
| Hydrology-aware U-Net | 0.484 (0.413–0.569) | 0.690 (0.629–0.738) |
| Low ground only | 0.353 (0.297–0.437) | 0.590 (0.537–0.639) |

[Saved model comparison](../runs/protocol_v2/v0.2/results.json)

### RQ1 Which measured feature groups contributed most

Terrain had the largest drop in held-out AP when shuffled as a group for each model. For XGBoost, the drops were **0.133** for terrain and about **0.012** each for land cover and distance to mapped water. Correlation between the satellite indices makes their individual rankings hard to interpret. The background design matched on built-up level, which also affects how much additional information the land-cover group contributes. The saved explanation analyses include Shapley values, TreeSHAP and selected Grad-CAM examples. They describe model behaviour within this benchmark. The missing inputs listed under O1 remain **not done** for RQ1. [Saved grouped importance and explanations](../runs/protocol_v2/v0.2/explanations.json) · [Input diagnostics](../runs/protocol_v2/v0.2/diagnostics.json)

### RQ2 Did either deep model improve on the tree benchmark

U-Net led the main comparison by AP and AUC. Its paired AP advantage over XGBoost was **0.072**, with a **95% interval of −0.016 to 0.142**. The paired AUC difference was **0.032**, with a **95% interval of −0.031 to 0.088**. The intervals include both a gain and a loss. FT-Transformer scored below XGBoost on both paired measures in this test. XGBoost had the best mean AP among the models that the map runner could use under the saved rule. The map groups scored ward cells by their relative rank, with the **top 10%** in the high class. [Saved paired comparisons and map selection](../runs/protocol_v2/v0.2/results.json)

In the separate documented-site check, XGBoost’s average rank share was **0.663**, compared with **0.658** for low ground alone and **0.501** for U-Net. Rank share measures the fraction of the matched backgrounds that score below a site. Earlier work had already used these sites, and the sample is small and concentrated in underpasses. The location audit and independent end-to-end rerun are **not done**. The **final test was not run**. [Saved site check](../runs/protocol_v2/v0.2/results.json) · [Remaining work](remaining_work_plan.md)

An exploratory real-data follow-up in v2.2 tested training-only augmentation methods on previously seen areas. No method met the preset decision rule, so v2.1 remains the baseline. The saved comparison defines the controls and intervals. [Saved v2.2 results](../runs/protocol_v2/v0.3_augmentation/results.json) · [Decision record](decisions_log.md)

## O3 Historical change and RQ3 Hotspot overlap

The Landsat method compares dry-season composites for **1988–1992** and **2023–2025** on a common **30 m** grid. Mapped persistent open water was **25.464 km²** and **19.060 km²** in the two periods. Mapped persistent built-up cover was **257.632 km²** and **677.525 km²**. These are mapped class areas. Changes in visible open water can also reflect dry or vegetated lake beds, and the independent review of **165 reference points** is **not done**. The maps therefore have no human accuracy assessment or area-adjusted change estimate. [Method and review design](historical_change_v0.1.md) · [Saved class areas](../runs/historical_change/v0.1/area_summary.csv)

| Spatial relation | Cleaned BBMP places | Matched backgrounds |
|---|---:|---:|
| On mapped former open water | 2 of 175 | 0 of 510 |
| Within 100 m of mapped former open water | 12 of 175 | 21 of 510 |
| Within 25 m of a mapped drain | 35 of 175 | 10 of 510 |
| Within 50 m of a mapped drain | 53 of 175 | 20 of 510 |
| Within 100 m of a mapped drain | 67 of 175 | 44 of 510 |

The listed-place counts use all **175** cleaned places. The matched permutation comparisons use the **170** places in the model dataset. The former-water comparisons were inconclusive. Listed places were more often near the mapped drains, which can partly reflect how the municipal drain department compiled the list. The drain network is incomplete and nearby locations can share spatial characteristics. The original RQ3 claim about verified hotspot overlap with confirmed loss of lakes or wetlands remains **not done**. The figures above describe mapped open-water change and proximity. [Saved overlap counts, intervals and tests](../runs/protocol_v2/v0.2/overlap.json)

## O4 Ward tools and RQ4 Intervention evidence

The saved ward screening covers **369 eligible wards**. It gives equal weight to a ward’s share of high-class cells and its estimated residents in high-class areas, with a sensitivity check that varies the weights. The project estimated **589,122 residents** in high-class areas using WorldPop and area overlap. This is estimated residential exposure to a map class. The overlap method assumes an even population distribution within each population cell. Across the tested weights, **68 wards** always appeared in the top quarter. The ward boundary layer is provisional and needs checking against the official version. [Screening rules](ward_screening_v0.1.md) · [Saved ward summary](../runs/ward_screening/v0.1/summary.json) · [Boundary evidence](datasets_availability.md)

The regional groundwater screening rule flagged **93 of 369 wards**. All use **one shared groundwater assessment**, and **zero eligible wards** have direct groundwater evidence in the saved result. The count therefore reflects susceptibility within a shared groundwater category. Ward-specific groundwater stress estimates, drain-cleaning ranks and recharge-site ranks are **not done**. They require comparable local groundwater records, dated drain and condition evidence, and assessed recharge sites. [Saved groundwater and ward screening counts](../runs/ward_screening/v0.1/summary.json) · [Required evidence](datasets_availability.md)

The Streamlit explorer has provisional ward susceptibility and coverage maps, comparisons, flood evidence, CSV export and cited PDF output. Its historical-change tab shows the real saved 30 m Landsat water and built-up layers. The historical tab and cited ward PDF share the saved ward change figures. Independent accuracy review is **not done**. The detailed susceptibility view needs the original v2.1 raster. That file is missing locally, so the view shows the saved ward summaries. The assistant has a fixed-rule mode and an optional AI path. All eight offline checks passed. Live AI testing is **not done**, so the LLM deliverable remains incomplete. [Ward dashboard](../app/ward_dashboard.py) · [Ward report code](../app/ward_report.py) · [Assistant status and checks](ward_assistant_v0.1.md)

## SYNTHETIC and HYBRID code testing only

The synthetic exercise tested input checks and pipeline wiring. The saved check file records detection of deliberately planted errors. The handoff reports that synthetic training finished and a separate HYBRID run was in progress on the owner’s computer. Saved training summaries were unavailable in this checkout, so the training completion and HYBRID outcome are unconfirmed here. The real v2.1 findings above come from the saved real-data run. [Saved code checks](../runs/synthetic_dry_run/v0.1/checks.json) · [Synthetic practice guide](synthetic_dry_run.md) · [HYBRID guide](hybrid_run.md)

For future testing on real observations, apply consistent event and inspection rules to the training and evaluation labels. Measure evaluation locations’ distance from training sites and report predeclared distance groups separately. These checks are **not done** for the final evaluation. [Remaining work](remaining_work_plan.md) · [Data expansion rules](data_expansion_rules.md)

## Submission and project status

The course submission can describe the documented flood reports, official hotspot context and ward comparison. The exploratory v2.1 layer can be included if the team agrees, with unchecked locations and provisional results shown. Keep private BBMP records and audit sheets outside the submitted materials while reuse terms are unconfirmed. The full project still needs the human checks, recorded approval, an independent run and a frozen evaluation plan. The revised problem statement is a proposed course scope written after the first results were seen. [Course submission scope](course_submission_scope.md) · [Instructor problem statements](instructor_problem_statements.md) · [Remaining work](remaining_work_plan.md)
