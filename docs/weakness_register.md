# Weakness register

**1 December 2026.** This file contains no model scores, so location reviewers may read it. They must not open linked result files. No project can remove every weakness. Each one here is **fixed**, **measured**, **limited by a rule** or **open**. Update this file when something changes, and do not delete old problems.

| # | Weakness | What we have done | Status | What would close or improve it |
| --- | --- | --- | --- | --- |
| 1 | Listed places are not confirmed floods | Labels, app and PDF say so. Verified sites are a separate check | **Limited by a rule** | Dated flood records from official sources |
| 2 | Background places may also flood | They are called "unknown", never "dry". Training with balanced groups of backgrounds was tested | **Measured** | Dated records of places checked and found not flooded |
| 3 | Only 170 listed places | Simple models are included, with uncertainty ranges and a learning curve. Deep models are exploratory | **Open** | New official places. See the [search log](data_source_search_log.md) and [requests](data_request_templates.md) |
| 4 | Some BBMP locations may be wrong | Clear errors are removed. Coordinates are never guessed | **Open** | The 40-location check by two people who have not seen scores |
| 5 | Many listed radii are larger than the 100 m support | 50 m and 200 m support, and a limit on listed radius, were tested | **Measured** | Exact flooded areas |
| 6 | Location in the city may explain part of the results | Separate test areas and gaps are used. Simple location-only checks were run | **Measured, not removed** | New rules for a later version, set before testing, such as matching backgrounds on distance from the centre |
| 7 | Nearby train and test places may be too similar | There is a 1.2 km gap around evaluation rows and a 2.4 km sensitivity test. Some inputs stay similar over longer distances | **Measured, not removed** | Larger gaps or more cities, if there is enough data |
| 8 | The same test areas have been seen more than once | Every later test on them is called exploratory. Rules are committed first | **Limited by a rule** | The locked final test |
| 9 | Results can change with the random seed | Ten-seed checks were run for random forest and XGBoost | **Measured for these two models** | The same check for the deep models |
| 10 | An early audit removed verified rows before splitting | The bug was fixed, its scores were discarded and a regression test was added | **Fixed** | Keep running the test |
| 11 | Augmentation might make the data look better than it is | Only training data was augmented, against a fair control. No flood places were made up, and no method was adopted | **Limited by a rule** | Use the same rules for any new method |
| 12 | Some satellite inputs overlap strongly | They are explained as a group | **Measured** | Do not use single-input rankings as the main result |
| 13 | Drain data is incomplete | The 2021 OSM layer maps 47% of BBMP's official length. It failed the [preset limits](drain_input_gate.md) and is not an input | **Open** | An official drain map proven to show pre-2022 conditions |
| 14 | There is no rainfall input | The map shows general susceptibility, not events | **Open** | KSNDMC gauge records for 2010-2021 that pass quality checks |
| 15 | Lake-change maps have no human accuracy check | They are provisional and are not model inputs | **Open** | Finish the human review points |
| 16 | Groundwater has one value for the whole city | It is left out of the ward score, with a warning | **Limited by a rule** | Enough well data for each ward |
| 17 | Ward ranks depend on the chosen weights | Five weightings were tested, and each ward shows its rank range | **Measured** | Agree the weights with people who would use the ranks |
| 18 | There is not enough evidence for drain-cleaning or recharge ranks | No ranks were made up | **Limited by a rule** | Drain condition, repeat flooding, and recharge site and water-quality data |
| 19 | AI answers could be wrong | AI is off by default. Code checks sources, ward names and many numbers, but cannot prove that a sentence is true | **Open** | Live testing by someone with API access |
| 20 | Reuse terms for BBMP data are unclear | Raw names and coordinates stay private | **Open** | Permission or clear terms |
| 21 | May 2025 could leak into the work | Rules and app filters help, and nothing from it was used in this search | **Limited by a rule** | Name a human steward who keeps it locked |
| 22 | The team has not approved the method | Results are marked provisional | **Open** | Recorded approval from the team, and from the instructor if needed |

## Before anyone calls the project final
1. Two people finish the 40-location check **without seeing scores**.
2. A person checks the pages that refused automated reading, and the team sends the data requests.
3. If new places pass the rules, write and commit the v3.0 rules, then run both versions on the same test rows.
4. Finish the human checks, live AI test and any agreed model tests.
5. The team agrees and freezes the method, model, map, cutoffs and final-test rules.
6. The steward opens the locked test **once**. Report the result even if it is poor.

**Do not say:** "no loopholes", "accurate flood prediction", "confirmed flood sites" for the BBMP list, or "dry places" for the background.
