# What is left to do

**1 December 2026.** This file contains no model scores, so location reviewers may read it. **They must not open result files or the app before they finish.**

## Current position
- **We continue with the current dataset:** 170 BBMP-listed places and 510 backgrounds for training and testing. The 14 verified flood sites and their 280 backgrounds are a separate check only.
- **No new data source has been accepted.** The new-data search does not block the rest of the project.
- All results are **provisional**.

## 1. Needed to finish the project
Suggested owners come from the [team plan](START_HERE_v3.md#5-who-does-what). **Agree on names first.**

| Order | Task | Suggested owner | Done when | Name / status |
| --- | --- | --- | --- | --- |
| 1 | Choose two location reviewers who have not seen scores or maps, and a May 2025 steward outside the modelling work | Team | Names are agreed | |
| 2 | [Check the 40 locations](START_HERE_v3.md#6-check-the-40-locations) | The two reviewers, working separately | The audit stage gives a pass or fail result | |
| 3 | Compare every cleaned BBMP row with the PDF. Do not tell the location reviewers what you find | Aryan and another checker | Reading errors are reported before anything changes | |
| 4 | Approve the method, and ask the instructor if needed | Team; location reviewers after task 2 | The decision is recorded | |
| 5 | Ask BBMP/GBA and Citizen Matters about reuse | One person | Replies are saved | |
| 6 | Run the project on a second computer | Kabir and Sachin | Differences are reported | |
| 7 | Review results, explanations and limits (RQ1 and RQ2) | Aryan and Sachin, if not location reviewers | The writing does not claim too much | |
| 8 | Check the historical lake maps by hand (RQ3) | Kabir | Accuracy and limits are recorded | |
| 9 | Review ward screening and agree its weights (RQ4) | Naman and Kabir | Missing drain, recharge and local groundwater evidence is stated | |
| 10 | Add detailed susceptibility and historical change views | Naman | The app matches the saved data | Implemented with saved historical rasters and ward summaries. Original 30 m susceptibility raster outstanding |
| 11 | Test the AI assistant live ([guide](ward_assistant_v0.1.md)). It may cost money | Someone with approved API access | Answers are checked against sources | Eight offline checks passed. Live integration incomplete |
| 12 | Write the report, using the [weakness register](weakness_register.md) | Everyone | All objectives, research questions and limits are covered | [Draft ready for team review](course_report_draft.md) |
| 13 | Freeze the model, map, cutoffs and test rules | Everyone | The commit and file hashes are recorded | |
| 14 | Run the May 2025 test once, only after task 13 | Steward | The result is reported, even if poor | |

**If the location check fails:** do not fix only the sampled places. Follow the [audit guide](protocol_v2_audit_guide.md). A data change needs a new version and a full rerun.

## 2. Optional: more data
Do this only if there is time. See the [prompts](ai_research_prompts.md) and [search log](data_source_search_log.md).

| Task | Status |
| --- | --- |
| Prompts 1 and 2 | Reports received. No source accepted |
| Rain-gauge catalogue page | Not checked in the Prompt 2 report |
| Prompt 3, research papers | Partly done |
| Prompt 4, drain and rainfall data | Not run |
| Prompt 5, check reports | Not run. Needed before relying on any report finding |
| [Data requests](data_request_templates.md) | **Not sent.** Also ask for the lists below |
| [Public-data check](datasets_availability.md#public-data-check-2-december-2026) | M2 and M4 held. Original M5 rasters checked locally for provisional reporting |
| [Ward evidence intake](ward_evidence_intake.md) | Code and tests in place. Waiting for accepted real replacement files |

**Add to the requests before sending:**
- KSNDMC: the original of the list printed on 30 August 2018, its date and method, and the 2017 and 2019 lists mentioned in reports.
- BBMP/GBA: the 2019 list reported as 182 places, and later yearly lists up to 2024.
- Traffic police: the 2023 list reported as 65 places and the 2024 list reported as 113.
- WRI India: the data behind the reported 372 hotspots and 1,167 flood events for 2013-2020. Ask for its sources and method.

These counts are leads. Do not add them together.

**If a source passes the [data expansion rules](data_expansion_rules.md):** save v3.0 rules before running any model, keep v2.1, and compare both on the same test rows.

## 3. If something cannot be finished
| Missing | What to say in the report |
| --- | --- |
| Location check | Locations are unchecked and all results stay provisional |
| New data | The study uses 170 listed places and is exploratory. The search was incomplete |
| Live AI test | AI integration is incomplete. Fixed-rule answers are available |
| Drain or recharge evidence | These rankings were not made |
| Lake-map check | RQ3 is provisional, with no accuracy assessment |
| May 2025 test | The final test was not run, and the data stays locked |
