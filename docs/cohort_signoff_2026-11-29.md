# Cohort sign-off sheet, 29 November 2026

**For a team member. Step 3 of the [cohort expansion plan](cohort_expansion_plan.md).**

Both agents have reviewed each other's candidate files. The records below are the ones both agree should enter the benchmark cohort. Each needs a human decision before Codex merges it into the inventory (workstream F).

## Proposed additions, agreed by both agents

| Record | Site | Event | Evidence (verified by the reviewer) | Point and uncertainty | Effect | Your decision |
| --- | --- | --- | --- | --- | --- | --- |
| `marathahalli-orr-underpass-2023-06-12` | **New:** HAL-Marathahalli underpass | Night of 12 Jun 2023 | Bengaluru City Police post: "HAL-Marathahalli underpass has been water-logged and two cars are stuck" ([TNM, 13 Jun 2023](https://www.thenewsminute.com/karnataka/bengaluru-experiences-waterlogging-again-after-several-hours-rain-178434)) | Mean of four tunnel portals on OSM way 380704970 v9, 40 m | +1 site | **Accepted**, Aryan Malik, 29 Nov 2026 |
| `devinagar-underpass-2024-10-16` | **New:** Devinagar railway bridge on the ORR approach | 15–16 Oct 2024 | Traffic police advisory: "Devinagar railway bridge while approaching the Outer Ring Road, where water accumulation has been noted" ([The South First, 16 Oct 2024](https://thesouthfirst.com/karnataka/bengaluru-deluged-heavy-rain-floods-homes-cripples-city/)) | Midpoint of road tunnel OSM way 559092688 v1, 30 m | +1 site | **Accepted**, Aryan Malik, 29 Nov 2026 |
| `panathur-2023-06-12` | Existing: Panathur railway underpass | Night of 12 Jun 2023 | HAL Airport Traffic Police: "waterlogging happened in Panathur railway bridge" (same TNM article) | Existing reviewed point, 30 m | +1 observation, no new site | **Accepted**, Aryan Malik, 29 Nov 2026 |

**Before signing:** fix the garbled character in the Marathahalli place name (the reviewer's requested change). Devinagar rests on one readable source; a Hindustan Times page that also names it could not be read automatically.

**Signed off and merged, 29 November 2026.**
- The decisions are recorded in [`signoff_2026-11-29.json`](../data/evidence/signoffs/signoff_2026-11-29.json).
- `python -m scripts.merge_signed_off_candidates` appended the three observations to the inventory. Every existing record is unchanged except for the added date windows below.
- The Marathahalli place name now uses an ASCII hyphen.
- Both new points were recomputed from event-period OSM node history, with zero difference.
- The new sources are registered in `configs/sources.csv`.
- The September 2022 storm group now carries `event_window_ist` ["2022-09-04", "2022-09-07"], closing audit item C034. Devinagar's 15–16 October window was applied to its storm group.

## Codex desk verification, 29 November 2026 (made before the sign-off, synced after it)

- **Marathahalli — flood confirmed, point held.** The original English and Kannada police posts date the incident to 12 June 2023. Event-period OSM ways 380704970 v9 and 380787521 v9 place the four ORR underpass portals around **12.956930° N, 77.701134° E**, with the farthest portal 21.8 m from their mean. BBMP identifies a separate HAL underpass at the Old Airport Road–Suranjan Das Road junction, about 4.4 km from the ORR candidate. It was open by January 2023. The police posts do not name the junction or give a map pin. Hold the point until the dated report or a geolocatable image distinguishes the structures. [English police post](https://x.com/BlrCityPolice/status/1668301540959076352) · [Kannada police post](https://x.com/BlrCityPolice/status/1668299028428357632) · [BBMP project drawings](https://site.bbmp.gov.in/departmentwebsites/Eng/pdf/roles/SFC%20OAR.pdf) · [HAL opening report](https://www.newindianexpress.com/cities/bengaluru/2023/Jan/26/hal-underpass-in-bengaluru-opened-to-traffic-2541379.html) · [OSM carriageway 1](https://www.openstreetmap.org/way/380704970/history) · [OSM carriageway 2](https://www.openstreetmap.org/way/380787521/history)
- **Devinagar — flood and crossing verified for the candidate.** Both 16 October reports link the flooding to the ORR-bound railway crossing and trace back to the same police advisory. The event-period tunnel was 13.0 m between portals. Its midpoint is **13.046838° N, 77.571885° E**, about 0.7 m from the mapped track intersection and 73 m from the Devinagara bus stop. The police's flood-prone-site list supports the local name. The 30 m radius is an estimate around the crossing based on the direction in the advisory. The wet extent is unmeasured. [South First](https://thesouthfirst.com/karnataka/bengaluru-deluged-heavy-rain-floods-homes-cripples-city/) · [Published police quotation](https://www.hindustantimes.com/cities/bengaluru-news/bengaluru-rain-five-dangerous-underpasses-to-avoid-during-showers-in-city-full-details-101729060700364.html) · [Police list reporting](https://timesofindia.indiatimes.com/city/bengaluru/bengaluru-traffic-police-identify-180-waterlogging-spots-seek-bbmp-intervention/articleshow/112506737.cms) · [OSM tunnel](https://www.openstreetmap.org/way/559092688/history) · [OSM rail](https://www.openstreetmap.org/way/638957161/history) · [OSM bus stop](https://www.openstreetmap.org/node/2112118319/history)

Both candidate centre cells checked in this review are valid on the v0.3 grid. That check establishes predictor coverage.

## Open question after sign-off

**For Aryan.** Codex's desk verification above was made locally and was not visible when the decisions were signed.

| Record | Signed decision | Codex finding | Please confirm |
| --- | --- | --- | --- |
| `marathahalli-orr-underpass-2023-06-12` | Accepted | **Browser check, 30 Nov: UNCLEAR, low confidence.** Neither police post has a photo or video; the units named point both ways (the JB Nagar inspector to the Suranjan Das underpass, ACP Whitefield to the ORR junction), and a third underpass project sits near the Marathahalli railway overbridge. The flood is confirmed, but the police posts do not say which HAL underpass flooded. The candidate is the ORR junction; the separate HAL–Suranjan Das Road underpass is about 4.4 km away and was open by January 2023. | Keep the acceptance (8 sites), or hold it as `ambiguous_geocode` (7 sites) until a dated report or photo fixes the crossing |

Devinagar's acceptance matches Codex's verification and needs no change.

## Second sign-off, 30 November 2026

**Standing authority (Sachin Nain, 30 Nov 2026):** a record accepted by an independent second reviewer (Claude Code, Codex or a separate Claude in Chrome session, never its own proposer) is merged under Sachin's sign-off without a separate request.

After the [human-read queue](human_read_queue.md) was answered, Sachin Nain signed off two more sites.

| Record | Site | Evidence | Status |
| --- | --- | --- | --- |
| `geddalahalli-2024-10-15` | Geddalahalli railway underbridge | NIE, 16 Oct 2024: the control-room list names "Geddalahalli Railway Under Bridge" (queue row 3). Proposed by Codex; accepted by Claude Code after the read. 50 m point. | **Merged.** Status upgraded with `python -m scripts.apply_signoff_status_changes --signoff data/evidence/signoffs/signoff_2026-11-30_geddalahalli.json`. The point cell is valid. Its two 32-cell windows have 1,021 and 1,012 of 1,024 valid cells, so it depends on the valid-context rule, like Panathur |
| `shivananda-circle-railway-underpass-2023-11-06` | Shivananda Circle railway underpass | NIE, 7 Nov 2023 (queue row 1). Proposed by Claude Code; **second review by an independent Claude in Chrome session (accept)**, since Codex was unavailable. | **Merged** (`signoff_2026-11-30_shivananda.json`). Valid point cell, full 32-cell context |
| `shivananda-circle-railway-underpass-2022-10-20` | same site | TOI, 20 Oct 2022 (queue row 17) | **Reviewer hold:** current OSM shows a flyover nearby and the tunnel tag removed. Claude Code's response, in the review file, is that the way was `tunnel=yes`, `layer=-1` on both event dates, and only in Nov 2025 was the rail re-tagged as a bridge over the road. Needs the reviewer's recheck or a Street View image of the dip |
| `ramamurthy-nagar-underpass-2024-05-03` | Ramamurthy Nagar underpass, ORR | Oneindia (verified verbatim), ABP (police list, read by Codex), Deccan Herald "worst affected" (team member and browser read). Proposed by Codex; accepted with changes by Claude Code. 45 m at the ORR tunnel portals. | **Merged** (`signoff_2026-11-30_ramamurthy.json`). Full 32- and 64-cell context |
| `rr-nagar-arch-mysuru-road-2024-05-09` | RR Nagar Arch, Mysuru Road | Traffic police post quoted by Hindustan Times (team member read, row 8); CurlyTales cites the same report. Proposed by Claude Code from a browser lead; accepted with changes by a second, independent Chrome session. 50 m at Rajarajeshwari Arch node 248614815. | **Merged** (`signoff_2026-11-30_rr_nagar_arch.json`). Valid point; its 32-cell window has 1,023 of 1,024 valid cells. Caveat: a stalled flyover construction at the junction may have aggravated drainage |
| `kadubeesanahalli-underpass-2023-06-12` | Kadubeesanahalli underpass, ORR | HAL Airport Traffic Police post: "completely filled with rain water" (quoted by TNM); Bangalore Mirror. Proposed by Codex (revised from 55 m to 50 m); accepted by Claude Code after recomputing the portals from OSM history. | **Merged** (`signoff_2026-11-30_kadubeesanahalli.json`). Its 32-cell windows have 1,019 and 1,017 of 1,024 valid cells. **Shares a 64-cell window and diagnostic block with Panathur, about 1.3 km away, so the two must sit in the same fold** |
| `khoday-ksr-railway-subway-2024-09-21`, `-10-02`, `-10-20` | Khoday underpass, covered railway tunnel ("KSR Railway Subway Bridge") | Three official @blrcitytraffic posts with photos showing deep water and stuck vehicles in the striped tunnel, matched to Street View by an independent browser session. Accepted by Claude Code after checking the event-period tunnel (way 1190621348, 1.5 m) and v0.3 coverage. 30 m. | **Merged** (`signoff_2026-11-30_khoday.json`). Full 32- and 64-cell context. **Shares a 64-cell window and block with Shivananda, so the two must sit in the same fold.** The open ramp about 158 m west (16 and 27 Oct 2024) is held for an independent photo check. The older ambiguous `khoday-underpass-corridor` rows are superseded |

**Shivananda resolved (30 Nov):** Codex confirmed the 6 Nov 2023 observation at the Hare Krishna Road railway underpass. Contemporary reports call it the Shivananda underpass and describe its exit toward Nehru Circle. The separate 31 May 2023 Nehru Circle lead stays on hold until it has a precise location.

**Shivananda identity check (30 Nov):** Confirmed for the 6 November 2023 observation. The resident association describes the railway underbridge exit toward Nehru Circle, and the follow-up identifies the same gratings with Shivananda Circle. Event-period way 372083754 v3 is the Hare Krishna Road tunnel at that crossing. The separate May 2023 Nehru Circle lead remains held. [December account](https://bangaloremirror.indiatimes.com/bangalore/cover-story/grate-full-dead/articleshow/106254511.cms), [January follow-up](https://bangaloremirror.indiatimes.com/bangalore/others/grate-expectations-met-as-railway-underpass-issue-resolved/articleshow/106583266.cms), [OSM history](https://www.openstreetmap.org/way/372083754/history)

**Count: 14 reviewed sites, 19 observations** ([eligibility audit](../runs/benchmark_audit/eligibility_v0.3.json), [ward v0.3](../runs/ward_analysis/v0.3/manifest.json) rebuilt on this inventory). It drops to 13 if Marathahalli is held.

## Held: needs a person

| Record | Why held | What would release it |
| --- | --- | --- |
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
