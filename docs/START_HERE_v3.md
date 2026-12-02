# Start here: TETHYS-AI v3 team plan

**For all teammates · 1 December 2026 · No model scores are shown in this file**

This guide explains the project, how to run it and what to do next. Read the [full protocol](protocol_v2.md) before changing any rules.

> **Are you checking the 40 locations?** Do not open `docs/protocol_v2_results.md`, the decisions log, or any results, predictions, explanations, ward scores or maps until you finish. Do not run the `models` or `all` stage. Follow the [audit guide](protocol_v2_audit_guide.md).

## 1. What we are doing

We want to map which parts of Bengaluru are **more similar to places BBMP listed as vulnerable**. The map shows relative susceptibility. It does not show the chance of flooding or predict when a flood will happen.

```text
BBMP 2020-21 vulnerable places (label 1) + similar background places (label 0)
    -> add nine map details to each place
    -> train on some areas and test on another
    -> compare five models
    -> check 14 verified flood sites separately
    -> make a provisional map and ward table
```

- **Label 1:** on BBMP's vulnerable list. **This does not confirm a flood.**
- **Label 0:** a similar background place. **We do not know whether it flooded. Never call it dry or safe.**

## 2. What is in the dataset

| Rows | Count | Use |
| --- | ---: | --- |
| `listed` | 170 | Training and testing |
| `background` | 510 | Training and testing, three for each listed place |
| `verified` | 14 | Separate check only |
| `verified_background` | 280 | Separate check only, 20 for each verified site |
| **Total** | **974** | |

**The main dataset has 680 rows.** Only use `listed` and `background` rows to train models. **Do not use every row with label 1.** The 14 verified sites also have label 1, but must never be used for training.

| Source | What we use it for |
| --- | --- |
| BBMP Storm Water Drain department list, 2020-21 | Vulnerable places, coordinates, severity and radius |
| Copernicus GLO-30 | Elevation, slope and two local height measures |
| Sentinel-2, January-March 2019-2021 | NDVI, NDBI and MNDWI |
| ESA WorldCover 2021 | Built-up share |
| OpenStreetMap, 1 January 2021 | Distance to lakes; roads used only to choose background places |
| GBA 2025 wards | Study area and ward table |
| Verified 2022-2024 inventory | 14-site separate check |

The BBMP PDF has 209 rows. We exclude 20: 8 have no coordinates, 10 have clearly wrong locations, and 2 are outside the ward area. The remaining 189 points form 175 places. Four are too close to verified sites, and one has no usable map data, which leaves 170. **We never guess locations.**

**The map does not need flood times or rainfall.** Predicting a specific flood would need rainfall for that event, exact flood times, and places known to have flooded or stayed dry. This project does not predict specific floods, and it cannot rank rainfall in RQ1.

## 3. Set up the project

You need Git and **Python 3.12**. Clone `v3`:

```console
git clone -b v3 https://github.com/SachinSNain/tethys-ai.git
cd tethys-ai
```

**macOS or Linux:**

```console
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

**Windows PowerShell:**

```console
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

These commands use the CPU, so you do not need a GPU.

### Get the map data

**Option A, recommended:** ask the project owner for these three files. Put them at the paths shown. Git ignores them.

| File | SHA-256 |
| --- | --- |
| `runs/phase2/v0.3/predictors_30m.tif` (about 65 MB) | `ec0d8c0401655ca028c090df256e885be6a0fa9369769d5c8194df30f84d58d7` |
| `runs/phase2/v0.3/valid_mask_30m.tif` | `031b65684546f3567d442810690813b22205467b5c36039d0eb4dd19b769155c` |
| `data/raw/phase2/v02/roads_2021_v03_grid.npz` | `b291722f25f88e15830b45a4c24bd876e9d18135643ab224fef2f9f272f8ef17` |

Check each file with `shasum -a 256 FILE` on macOS, `sha256sum FILE` on Linux, or `Get-FileHash FILE` in PowerShell. Replace `FILE` with its path. **If a value does not match, do not use that file.** These map files come from public data and do not contain BBMP points. Keep the data source credits when sharing them.

**Option B:** use the `map-data` command below to make the map layers. It downloads about 5 GB and needs at least 9 GB of free space. The `models` stage will then make the road file, which takes a few extra minutes. The rebuilt files may have different hashes, but the layers must pass the script's checks.

The `prepare` stage downloads the BBMP PDF from Citizen Matters and checks that it is the correct version. **If this fails, ask the project owner for the PDF privately. Do not use a different version.**

## 4. Run it

Run one stage at a time from the project folder:

```console
python -m scripts.run_protocol_v2 status
python -m scripts.run_protocol_v2 prepare
python -m scripts.run_protocol_v2 map-data
python -m scripts.run_protocol_v2 models
```

| Stage | What it does | What to expect |
| --- | --- | --- |
| `status` | Shows which files you have. It does not check their contents | Some may be missing at first |
| `prepare` | Cleans the BBMP list, makes the areas and 40-point sheets, and runs the tests | 209 source rows, 189 points, 175 places; **all 13 test groups pass** |
| `map-data` | Makes the map layers, or skips this if the files are there | All nine layers pass if they are rebuilt |
| `models` | Checks the inputs, builds the dataset, runs five models and tests lake and drain overlap | About 15-20 minutes after the road file is ready; timing varies |

**`models` replaces the saved results.** Make a new branch before running it. If you only want to test your setup, do not commit the new results. Different computers may give slightly different scores, especially for neural models. **Do not change the rules to make the scores match or improve.** Report any difference, along with your operating system and package versions.

If a stage fails, stop and send the full error. Do not edit the data, settings or hashes to get around a check. Never use `git add .`. **Do not add anything from `data/raw/` to Git.**

### Where to find the outputs

| File | Contents | Safe for Git? |
| --- | --- | --- |
| `data/raw/protocol_v2/points.csv` | All BBMP rows, including why rows were excluded | **No** |
| `data/raw/protocol_v2/dataset.csv` | The 974-row dataset | **No** |
| `data/raw/protocol_v2/audit/` | 40-point check sheets | **No** |
| `runs/protocol_v2/v0.2/inventory_summary.json` | Counts and file hashes. It shows 171 places before the map-data check leaves 170 | Yes |
| `runs/protocol_v2/v0.2/results.json` and other output files in that folder | Model results. **Location reviewers must wait** | Yes, except map `.tif` files |
| `runs/protocol_v2/v0.2/susceptibility_*.tif` | Provisional maps to open in QGIS | No |

We have not found permission to publish the BBMP point data. Keep it private, and credit BBMP and Citizen Matters.

## 5. Who does what

The plan suggests owners based on existing roles. **Agree on the names as a team.** Anyone who has seen the scores or maps cannot review the 40 locations. If all four teammates have seen them, ask two suitable people outside the team. Do not assign location review to someone who needs to work on model results first.

| # | Task | Suggested owner | Finished when | Name / status |
| --- | --- | --- | --- | --- |
| 1 | Read the [protocol](protocol_v2.md), agree or suggest changes, and ask the instructor if approval is needed | Everyone, but **location reviewers wait until after task 2** | Decisions are recorded | |
| 2 | Check the 40 locations separately | Two people who have not seen the results | Both sheets and the agreed sheet are complete, and the `audit` stage gives a result | |
| 3 | Compare every cleaned BBMP row with the PDF. Do not tell location reviewers what you find | Aryan and another checker | Any reading errors are reported before the rules or data are changed | |
| 4 | Ask BBMP/GBA and Citizen Matters about reuse. Check data source credits | One person | Replies and terms are saved | |
| 5 | Run the project on another computer. Check the map layers and train/test separation | Kabir and Sachin | Results and differences are reported | |
| 6 | Review the model results, explanations and limits | Aryan and Sachin, unless they are location reviewers | RQ1 and RQ2 are written without claiming too much | |
| 7 | Check the historical maps and named lost lakes | Kabir | Accuracy and RQ3 limits are recorded | |
| 8 | Add ward exposure and groundwater or recharge data. Test different weights | Naman and Kabir | RQ4 rankings show dates, missing data and how weights affect them | |
| 9 | Add approved map and ward results to the app and PDF. Add cited RAG answers | Naman | The app, PDF and saved data match, and missing information is clear | |
| 10 | Write the report | Everyone | All objectives, research questions and limits are covered | |
| 11 | Freeze the model, map, cutoffs and May test rules | Everyone | A frozen commit and file hashes are recorded | |
| 12 | Open May 2025 only after task 11 | Separate human steward | Repeat, nearby and new places are reported separately | |

Choose a May 2025 steward **now**. They must keep any records outside this repo and away from the model team and AI tools. **Nobody should search for May 2025 locations.**

## 6. Check the 40 locations

1. Run `python -m scripts.run_protocol_v2 prepare`, or get the sheets privately. Both reviewers must use the same points.
2. Reviewer A fills in `reviewer_a.csv`, and Reviewer B fills in `reviewer_b.csv`. They work separately.
3. Compare the two sheets. Settle any differences, then fill in all 40 rows of `agreed.csv`.
4. Run:

   ```console
   python -m scripts.run_protocol_v2 audit
   ```

5. Share `audit_result.json` and send the three sheets privately. **If it passes**, someone who was not a location reviewer reruns `models` to update its status. **If it fails**, do not just fix the sampled points. Follow the audit guide.

The check passes with at most 4 of 40 locations wrong and at most 10 unsure. It checks locations, **not whether a place flooded**.

## 7. Rules everyone must follow

1. Never train on the 14 verified sites or use them to choose a model.
2. Never search for, collect or use May 2025 locations or details before the final freeze.
3. Never call BBMP points confirmed floods, or background places dry.
4. Do not change rules, features, points or cutoffs to improve the scores. **Any rule change now needs a new version, a reason and a full rerun. Keep the old results.**
5. Report the matched-background score as the main result, even if the 0.85 target is missed. The random citywide test is easier, so it is not the main result.
6. Keep results and maps marked **provisional** until the team approves the protocol and the location check passes.
7. Do not say the map predicts the next flood, or that a feature caused flooding.
8. Do not put private data, login details, completed audit sheets or May 2025 records in Git.

The old site-by-site plan on `v2` is separate. Cantonment can still be reviewed there, but this work does not depend on it. Adding a verified site here would need a new protocol version and a full rerun, because results have already been seen. Keep the old results.

## 8. Save changes safely

Use a separate branch for each task. Replace `your-task`, `FILE_1` and `FILE_2`:

```console
git switch v3
git pull --ff-only
git switch -c your-task
git status
git add FILE_1 FILE_2
git diff --cached
git commit -m "Describe your change"
git push -u origin your-task
```

Check that the staged changes contain **no private data**. Ask a teammate to review your branch before it is merged into `v3`. Do not force-push.

## 9. If you use an AI tool

Give it access to this project, fill in the task, then paste:

````text
Work on the TETHYS-AI project from the v3 branch. First, check that this is the correct branch or a task branch made from it.

My task: [PASTE ONE TASK FROM SECTION 5]
Am I a location reviewer, or could I become one? [YES OR NO]

Start by reading docs/START_HERE_v3.md.
- If I answered YES, do not read or run model results, explanations, predictions, ward scores, maps, the decisions log, results.json or docs/protocol_v2_results.md. Read docs/protocol_v2_audit_guide.md and help only with checking locations. Do not use the models or all stage. I must check the evidence and choose every answer myself. Do not fill in my name, decisions or review date for me.
- If I answered NO, read docs/protocol_v2.md, configs/protocol_v2.json and docs/decisions_log.md. Read docs/protocol_v2_results.md only if the task needs it.

Rules:
1. Do not restart completed work. Check what is there before suggesting changes.
2. Never search for, open or use May 2025 flood locations or details. If any appear, stop reading and report only the number of items discarded.
3. Only use rows with role "listed" or "background" for training. Never use verified sites for training, tuning or model selection.
4. BBMP points are not confirmed floods. Background places have unknown flood status.
5. Do not change rules, data, settings or cutoffs to improve scores. If a rule needs changing, explain why and ask me. It needs a new version and a full rerun.
6. Never guess coordinates, sources, results, permissions or anyone's approval. Say when you cannot check something.
7. Keep data/raw and all BBMP point data out of Git and outside services. Do not use git add . or force-push.
8. Run the relevant tests. If something fails, show me the error and do not bypass the check.

First, explain the task, list the files you need and suggest a short plan. Wait for my approval before changing files or running long jobs. Do not commit or push without my permission.
````

## 10. Project status

| Part | Status |
| --- | --- |
| BBMP list, map layers and dataset | Done; PDF row check, location audit and reuse terms still needed |
| Five models, explanations and provisional map | First run done; needs review |
| Lake and drain overlap | First run done; source maps need checking |
| Location audit and team approval | **Not done** |
| Dataset check and training-data augmentation test | **Done.** [Rules](protocol_v2_2_augmentation.md), without scores. v2.1 stays unchanged. Location reviewers must not open the result files |
| RQ4 ward screening | **Provisional.** [Rules](ward_screening_v0.1.md). Groundwater is one city-wide result. Drain-cleaning and recharge rankings still need evidence |
| Ward app, CSV and PDF | **Done for provisional data.** Location reviewers must not open the app before they finish |
| AI assistant | **Built; offline tests pass.** [Guide](ward_assistant_v0.1.md). Someone with API access still needs to test it live |
| Other app views in the plan, such as detailed maps and historical change | **Not finished** |
| Search for more listed places | **Optional and partly done; no new source accepted.** [Rules](data_expansion_rules.md), [log](data_source_search_log.md), [AI prompts](ai_research_prompts.md) and [unsent requests](data_request_templates.md) |
| What is left | [Remaining work plan](remaining_work_plan.md) |
| Drain layer as a model input | **Failed its preset limits.** Use it for reports only ([limits](drain_input_gate.md)) |
| Data still needed | [Dataset availability and plan](datasets_availability.md). Low-urgency items are left out |
| Practice run with made-up data | **Finished (v0.1, frozen).** [Guide](synthetic_dry_run.md) · [Results](practice_runs_results.md). **Not real results** |
| Combined real and synthetic run (HYBRID) | **v0.1 and v0.2 finished. Careful mixing and tuning (v0.2) still gave no reliable real gain.** [Guide and steps for adding real data](hybrid_run.md) · [Results](practice_runs_results.md). **Not project results** |
| Known weaknesses | [Weakness register](weakness_register.md) |
| Final report | **Not finished** |
| May 2025 test | **Locked** |

**Start with tasks 1-4.** Choose the two location reviewers first, so they do not see the results.
