# Labelling worksheet: 14 to 20 sites

**30 November 2026 · For team members finding, reviewing and signing off flood sites**

This sheet does not change the inventory and is not a sign-off. All decisions are blank. The rules are in the [cohort expansion plan](cohort_expansion_plan.md).

## Target

| | If Marathahalli stays | If Marathahalli is held |
| --- | ---: | ---: |
| Labelled sites now | 14 | 13 |
| New sites needed | 6 | 7 |

Count unique `site_id` values with status `pending_benchmark_freeze`. Another date at a labelled site does not add a site.

**There are seven candidates with a proposed point of 50 m or less. None is ready to merge.** If Marathahalli is held, all seven would have to pass, so look for replacements at the same time.

## Work queue

"Geometry" means the proposed point was recomputed from event-date OSM history. It does not show where the water was. Enter a name in "Assigned to" and claim the work in `claims_ledger.csv` before starting. For Salem, coordinate with the existing Codex photo claim.

| # | Candidate and date | Checked on 30 November | Still needed | Assigned to |
| --- | --- | --- | --- | --- |
| 1 | Salem railway bridge, 9 Oct 2023 | Geometry matches; Oneindia and The Week read | Independent review; see packet | |
| 2 | Maharani College underpass, 6 May 2024 | Geometry matches; articles could not be opened | Browser read of both articles; see packet | |
| 3 | Horamavu ORR underpass, 9 Oct 2023 | Geometry matches | Same-date police post or independent report for the KR Puram to Nagawara carriageway, not the separate railway underpass | |
| 4 | Kino Theatre underpass, 2 Jun 2024 | Geometry matches | Resolve Friday/Sunday; independent evidence of water in this underpass; support for 45 m. "Slow movement" alone is not flood evidence | |
| 5 | Cauvery Junction underpass, 6 Nov 2023 | Geometry matches | Independent report of water there in the 6 November storm | |
| 6 | Nagawara Junction / Tannery Road, 31 Jul 2024 | Asianet read: "heavy standing water at Nagwara Junction". It dates the rain to Wednesday evening (published Thursday 1 August) but names no source for the flooding | Independent report or photo; confirm ground level, rain as the cause and a 50 m extent. Check for overlap with `nagavara-junction` | |
| 7 | Banaswadi Road petrol bunk, 6 Nov 2023 | Article could not be opened; geometry not rechecked | Browser read; independent report; the bunk's 2023 position; a 50 m extent | |

### New lead to check

A search summary says [Deccan Herald article 3007385](https://www.deccanherald.com/india/karnataka/bengaluru/rain-cripples-parts-of-city-traffic-paralysed-roads-waterlogged-3007385) lists the **Horamavu underpass**. A team member dated this article's rain to **3 May 2024** in row 4 of the [human-read queue](human_read_queue.md), but that note does not mention Horamavu. The page blocks automated reading, so a person needs to check the wording and whether it means the ORR or the railway underpass.

If it is the ORR underpass, propose it as a **separate 3 May 2024 observation**. It cannot corroborate the 9 October 2023 flood.

### Replacement leads

None of these has an accepted point of 50 m or less.

| Lead | What would make it usable |
| --- | --- |
| Sahakar Nagar underpass, 21 Oct 2024 | Evidence showing which of two spans, about 165 m apart, flooded (Codex photo check claimed) |
| Okalipuram, several dates | A photo or report identifying one span, separate from Khoday (Codex photo check claimed) |
| Benniganahalli railway bridge, 8 May or 2 Jun 2024 | Explicit standing water and the exact crossing (Codex photo check claimed) |
| Jayaram Das Junction, 20 Oct 2024 | A confirmed map location and the flooded section. Two site IDs appear in the files: `jayaram-das-junction-mysuru-road` and `jayaramdas-junction`. Reconcile them first |
| Cantonment railway bridge, 21 Oct 2024 | The exact passage and flooded extent |
| Jayanthi Nagar Circle and Vaddarapalya junction, 5 Sep 2022 | **Not near-ready.** In workstream D, Codex proposed `ambiguous_geocode` for both and Claude Code accepted, because the police notice does not identify the flooded approach. The inventory still shows them as `pending_geocode_review`. New location evidence and a new review are needed |

## Review packet 1: Salem railway bridge

- **Record:** `salem-orr-2023-10-09` in `codex_A_2026-11-29_followup.json`, proposed by Codex. Do not use the rejected duplicate in `claude_A2_2026-11-29.json`.
- **Police:** [Oneindia, 10 Oct 2023](https://www.oneindia.com/bengaluru/bengaluru-weather-alert-will-it-rain-today-evening-3655503.html) embeds the Joint CP (Traffic) post of 9 October: "Waterlogging at Salem Bridge, Mahadevpura. Diversions have been made." The original X post was not opened in this check.
- **Second report:** [The Week, 10 Oct 2023](https://www.theweek.in/news/india/2023/10/10/there-is-no-way-out-bengaluru-motorists-struggle-as-heavy-rain-throws-traffic-out-of-gear.html) includes "Salem underbridge at Mahadevapura" among the affected areas. It dates the rain to Monday night. It names no source for the list, so its independence is not established. Oneindia and the post it embeds count as one source.
- **Geometry:** rail way 23515902 v7 crosses ORR ways 1188322173 v1 and 1188322179 v2. The mean is 77.6986687, 12.9730003, which matches the proposal to within 0.1 m. Each crossing is 11.1 m from it.
- **Recorded v0.3 coverage, not rerun:** valid centre; 4,095 of 4,096 cells in the 64-cell window.
- **Reviewer must decide:** does "at Salem Bridge" support a 45 m extent, or could the water have been farther along the approach? If 50 m cannot be defended, choose `hold`.
- **Before merging:** register all source IDs used, plus a new OSM source for the 2023 road versions. `osm_salem_orr24` describes the 2024 versions.

Reviewer: ________ Decision: ________ Reason: ________

## Review packet 2: Maharani College underpass

- **Record:** `maharani-college-underpass-2024-05-06` in `codex_I_2026-11-29.json`, proposed by Codex. Its entry in `codex_I_2026-11-29_reviewed.json` has no decision.
- **Quotes recorded by Codex, not verified in this check:** [Indian Express](https://indianexpress.com/article/cities/bangalore/bengaluru-heavy-rains-waterlogging-traffic-blocks-flight-delays-9313175/) and [Mint](https://www.livemint.com/news/india/bengaluru-rains-waterlogged-roads-fallen-trees-hailstorm-grip-city-days-after-severe-water-crisis/amp-11715006817058.html). Both refused automated reading. One web search found no other report for this date.
- **Geometry:** ways 1167355002 v1 and 1167355003 v1 are both named "Maharani College Underpass". The mean of their ends is 77.5846548, 12.9784164, which matches the proposal. The farthest node is **46.0 m** away, leaving 4 m within the 50 m limit.
- **Recorded v0.3 coverage, not rerun:** valid centre; two full 32-cell windows; 4,091 and 4,096 of 4,096 cells in the 64-cell windows.
- **Browser reader must record:** the date, the exact sentence, the full list of places and the credited source in each article. Matching lists or a shared agency or police source may mean they are not independent.
- **Reviewer must decide:** are the reports independent, or is there an official source? Does the evidence support 50 m? If either fails, choose `hold`.

Reader and notes: ________

Reviewer: ________ Decision: ________ Reason: ________

## How to label one site

1. **Claim it.** Check `data/evidence/candidates/claims_ledger.csv` and add a row for the place and date.
2. **Find the evidence.** Open blocked articles in a normal browser, not through archive copies. Save the URL, publisher, publication date, flood date and a short exact quote. It must say the place was flooded in 2022-2024. Discard all May 2025 content, and do not use undated search results.
3. **Check independence.** Use an official source (`official`) or independent reports (`corroborated`). Reports that repeat one police post count as one source.
4. **Locate the water.** Match the report or photo to one structure, using the OSM version from the flood date. Set the uncertainty from where the water could have been. If it exceeds 50 m, keep the site as context.
5. **Check for duplicates and map coverage.** Check for another name for the same site. Its point cell must be valid. The proposed coverage rule also needs at least 98% valid cells in every owning window at the patch size used.
6. **Write the candidate record.** Use the contract in the cohort plan. Use `pending_benchmark_freeze` and `official` or `corroborated` only when the evidence supports them. Leave the review block empty.
7. **Get an independent review.** Someone other than the proposer fills in only the `review` block of the `_reviewed.json` copy: `reviewer`, `decision`, `notes` and `reviewed_at`. If corrections are needed, the proposer makes them and the corrected record is reviewed before sign-off. Keep other reviews already in the copy.
8. **Sign off.** Register every evidence and location source in `configs/sources.csv`. Then create a sign-off JSON in `data/evidence/signoffs/`, using `signoff_2026-11-30_rr_nagar_arch.json` as the example for a new record. Record the person's actual decision and point to the reviewed file.
9. **Merge.** From the project root, with Python 3.12 and the requirements installed, replace `YOUR_FILE` and run:

   ```console
   python -m scripts.merge_signed_off_candidates --signoff data/evidence/signoffs/YOUR_FILE.json
   ```

   This is for new evidence records, including new dates at existing sites. For a record already in the inventory, use `scripts.apply_signoff_status_changes` with a `status_changes` sign-off; see `signoff_2026-11-30_geddalahalli.json`. That script changes only the status and review note, not the confidence, sources or location.
10. **Audit and count.** Restore or rebuild the v0.3 mask, then run:

    ```console
    python -m scripts.audit_benchmark --grid runs/phase2/v0.3/grid.json --mask runs/phase2/v0.3/valid_mask_30m.tif --valid-context --report-fold-groups --output runs/benchmark_audit/eligibility_v0.3.json
    ```

    Check `reviewed_positive_sites`, the sites passing valid context and `reviewed_fold_groups`. Then rebuild the ward outputs and update the sign-off sheet.

## Reading record

Copy this for each article.

| Field | Entry |
| --- | --- |
| Candidate and flood date | |
| URL, publisher and publication date | |
| Exact quote naming the place and flooding | |
| Source credited in the article | |
| Which structure, approach or side flooded | |
| Photo or landmark | |
| Reader and date read | |

## Stop at 20 only when

- [ ] Marathahalli has been resolved and the count updated.
- [ ] The audit reports at least 20 `reviewed_positive_sites`.
- [ ] Every new site has an independent review and a recorded sign-off.
- [ ] Coverage and fold groups have been checked, and the ward outputs rebuilt.

At 20 sites the project is still below its 30-site level and remains data-limited.
