# Decisions and assumptions

Record important choices, when they were made and whether model results had been seen. Add new rows instead of changing old ones.

| Date | Decision | Reason | Had we seen Protocol v2 results on real data? |
| --- | --- | --- | --- |
| 1 Dec 2026 | Add a separate benchmark instead of verifying every training site by hand | Manual checking is too slow, and the proposal uses an official BBMP/GBA list. The verified-site benchmark stays the same | No. Earlier demo results were known |
| 1 Dec 2026 | Replace the v2.0 lists with BBMP's 2020-21 list | Its publication date is known. Project notes date the OpenCity flood-prone and low-lying uploads to July 2025, after the locked event | No |
| 1 Dec 2026 | Use OpenCity's flood-vulnerable list only as a shared-origin check | Most of its points closely match BBMP's 2020-21 list, so it is not independent | No |
| 1 Dec 2026 | Leave out missing or clearly wrong coordinates; never guess replacements | Wrong locations would add wrong training examples | No |
| 1 Dec 2026 | Set the section-distance limit at 15 km | The other coordinates are within 12.5 km. The ten excluded points are at least 17.5 km away | No. The coordinates had been checked |
| 1 Dec 2026 | Use the same 100 m support for every row | Using BBMP's varying radius only for listed places could reveal the label. The radius still keeps background places away | No |
| 1 Dec 2026 | Do not use severity as a training weight | It does not measure label reliability. Severe points are tested separately | No |
| 1 Dec 2026 | Keep the nine pre-2022 inputs and 30 m grid | The flow layers failed their checks, later maps could include changes after the floods, and resampling height data does not add detail | No |
| 1 Dec 2026 | Do not use rainfall in the main map | IMERG's grid is too coarse, and the map does not predict separate flood events. Suitable pre-2022 gauge data could be tested later | No |
| 1 Dec 2026 | Compare features in three groups | NDVI, NDBI and MNDWI overlap strongly (VIF 19-53), so their individual rankings are unreliable | No. Only inputs had been checked |
| 1 Dec 2026 | Keep the 1.2 km training gap and add a 2.4 km sensitivity test | 1.2 km keeps U-Net patches apart, but several inputs stay similar over longer distances. The 2.4 km test was set before the input check | No |
| 1 Dec 2026 | Use fixed settings, with no tuning | The dataset is small. If tuning is added later, it must use only inner training areas and have its rules set first | No |
| 1 Dec 2026 | Keep full BBMP point data out of Git | No reuse licence was found | No |
| 1 Dec 2026 | Keep May 2025 with a human steward until everything is frozen | Looking at it earlier could affect the final test | No |
| 1 Dec 2026 | Keep the first v2.1 results unchanged, with XGBoost as the provisional map model | This follows the model-selection rule set before the run. The 0.85 target was not met | **Yes.** No settings were changed |
| 1 Dec 2026 | Correct the number of modelled BBMP places from 171 to 170 | One cleaned place had no usable map data, and the saved code had already left it out | **Yes.** This corrected the documentation, not the rules or results |
| 1 Dec 2026 | Test three training-only augmentations against a 10-model average. Keep v2.1 because none met the rule | Rules were committed first (`2076e2e`). Made-up flood places were not used | **Yes, v2.1.** The augmentation results had not been seen when the rules were set |
| 1 Dec 2026 | Screen wards using high-class share and residents in high-class areas. Leave groundwater out of the score | All wards share one groundwater result. Rules were committed first (`fee4343`) | **Yes, v2.1 and its ward susceptibility table.** Residents in high-class areas and screening ranks had not been calculated |
| 1 Dec 2026 | Do not rank drain cleaning or recharge | The required drain and site evidence is missing | **Yes, v2.1** |
| 1 Dec 2026 | Let app hash checks accept LF or CRLF in text files only | Git changed line endings, so the app could not open on macOS. Parquet files must still match exactly | Does not affect results |
| 1 Dec 2026 | Keep AI answers optional and off by default, and check each claim in code | It protects privacy, controls cost and limits unsupported answers. The live service has not been tested | Does not affect results |
| 1 Dec 2026 | Set the rules for new sources before searching (`b883b9f`). The first search accepted none | No list met the date, location and new-information rules. A 2023 paper is on hold because its PDF was created in October 2026 | **Yes, v2.1 and v2.2.** Scores were not used to judge sources |
| 1 Dec 2026 | Do not use the 2021 OSM drains as a model input | The limits were set first (`21792df`). The layer maps 398 of 842 km (47%), below the 80% limit. It passed the other two checks, but all three were required | **Yes, v2.1, v2.2 and the earlier drain-overlap result.** This check used no labels or scores |
| 2 Dec 2026 | Leave out the seven low-urgency datasets | The current pipeline does not need them. Do not claim results that need them | **Yes, v2.1 and v2.2** |
| 2 Dec 2026 | Use clearly marked SYNTHETIC data to test the full pipeline, with no real labels | It tests the code while data requests are pending. Reviewer answers, approvals and May 2025 records are never made up. Committed before training (`2cd0a4a`) | **Yes, v2.1 and v2.2.** No synthetic-run scores had been seen |
| 2 Dec 2026 | At the team's request, train a separate HYBRID development run on real and synthetic data | Test only on real v2.1 rows. Synthetic rows cannot outnumber real training rows. Reviewed sites are not trained on or scored. Committed before training (`7df8928`). It is not a project result, because the made-up pattern was written after v2.1 and favours low, built-up land | **Yes, v2.1 and v2.2.** No HYBRID scores had been seen |

## Assumptions to check

- The printed BBMP coordinates use WGS 84.
- Being on the list means BBMP considered a place vulnerable. It does not confirm a flood or its cause.
- The 100 m support is close enough for most places. The location audit and 50 m and 200 m tests will help check this.
- Roads mapped in 2021 roughly show where flooding may be noticed or reported. This does not remove all reporting bias.
- The inputs are from before 2022, but may miss changes before the later verified floods.
