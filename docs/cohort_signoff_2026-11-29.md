# Cohort sign-off sheet, 29 November 2026

**For a team member. Step 3 of the [cohort expansion plan](cohort_expansion_plan.md).**

Both agents have reviewed each other's candidate files. The records below are the ones both agree should enter the benchmark cohort. Each needs a human decision before Codex merges it into the inventory (workstream F).

## Proposed additions, agreed by both agents

| Record | Site | Event | Evidence (verified by the reviewer) | Point and uncertainty | Effect | Your decision |
| --- | --- | --- | --- | --- | --- | --- |
| `marathahalli-orr-underpass-2023-06-12` | **New:** HAL-Marathahalli underpass | Night of 12 Jun 2023 | Bengaluru City Police post: "HAL-Marathahalli underpass has been water-logged and two cars are stuck" ([TNM, 13 Jun 2023](https://www.thenewsminute.com/karnataka/bengaluru-experiences-waterlogging-again-after-several-hours-rain-178434)) | Mean of four tunnel portals on OSM way 380704970 v9, 40 m | +1 site || **Accepted**, Aryan Malik, 29 Nov 2026 |
| `devinagar-underpass-2024-10-16` | **New:** Devinagar railway bridge on the ORR approach | 15–16 Oct 2024 | Traffic police advisory: "Devinagar railway bridge while approaching the Outer Ring Road, where water accumulation has been noted" ([The South First, 16 Oct 2024](https://thesouthfirst.com/karnataka/bengaluru-deluged-heavy-rain-floods-homes-cripples-city/)) | Midpoint of road tunnel OSM way 559092688 v1, 30 m | +1 site || **Accepted**, Aryan Malik, 29 Nov 2026 |
| `panathur-2023-06-12` | Existing: Panathur railway underpass | Night of 12 Jun 2023 | HAL Airport Traffic Police: "waterlogging happened in Panathur railway bridge" (same TNM article) | Existing reviewed point, 30 m | +1 observation, no new site || **Accepted**, Aryan Malik, 29 Nov 2026 |

**Before signing:** fix the garbled character in the Marathahalli place name (the reviewer's requested change). Devinagar rests on one readable source; a Hindustan Times page that also names it could not be read automatically.

**Signed off and merged, 29 November 2026.**
- The decisions are recorded in [`signoff_2026-11-29.json`](../data/evidence/signoffs/signoff_2026-11-29.json).
- `python -m scripts.merge_signed_off_candidates` appended the three observations to the inventory. Every existing record is unchanged except for the added date windows below.
- The Marathahalli place name now uses an ASCII hyphen.
- Both new points were recomputed from event-period OSM node history, with zero difference.
- The new sources are registered in `configs/sources.csv`.
- The September 2022 storm group now carries `event_window_ist` ["2022-09-04", "2022-09-07"], closing audit item C034. Devinagar's 15–16 October window was applied to its storm group.

## Held: needs a person

| Record | Why held | What would release it |
| --- | --- | --- |
| `geddalahalli-2024-10-15` | Its only source ([New Indian Express, 16 Oct 2024](https://www.newindianexpress.com/cities/bengaluru/2024/Oct/16/65-mm-rain-batters-city)) could not be read by the reviewer | Confirm the article names the Geddalahalli Railway Under Bridge with waterlogging, or add a second readable source |
| Spice Garden, HAL Airport Road (4–5 Sep 2022) | The police advisory gives no flood extent (Codex's review) | A report that fixes where the water was |
| Railway underbridges at Okalipuram, Kasturinagar and Majestic (4–5 Sep 2022) | Dated report verified (Asianet Newsable), but each structure is unnamed in OSM | Identify the exact underbridge, using event-period OSM history or local knowledge |
| Rainbow Drive Layout, Sunny Brooks, DivyaSree 77 Place (4–5 Sep 2022) | Dated reports verified; the sites are mapped complexes, not 50 m points | Polygon-site support in the audit and sampler (Codex), then sign-off as polygon sites |

## Count at the decision gate

| | Sites |
| --- | ---: |
| Reviewed sites today | 6 |
| Added if both additions are signed off | **8** |
| Held items, if all were released | up to 15 more (most need polygon support) |

At 8 sites the gate result is **data-limited** (under 30). Reaching the supported-partial level (30) needs polygon support, readable copies of the Deccan Herald articles, and further dated evidence.
