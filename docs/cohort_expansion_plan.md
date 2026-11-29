# Cohort expansion plan: toward a supported benchmark

**29 November 2026 · Shared by Claude Code and Codex · Follows `implementation.md` s3 and s13**

The benchmark has **6 reviewed positive sites**. `implementation.md` s3.3 targets at least 100 development positives (preferably 200 or more) and 1–3 comparison or background sites per positive. This plan expands the reviewed cohort, using two agents as independent proposer and reviewer, and ends with a submission-level decision based on the count actually reached.

## Decision gate

The count is of **reviewed sites**: distinct sites with dated 2022–2024 pluvial evidence, a point uncertainty of 50 m or less, two independent reviews and a human sign-off.

| Reviewed sites at the gate | Submission level (s13) | Models |
| ---: | --- | --- |
| 100 or more | Full benchmark | All five models paired; deep models as planned |
| 30–99 | Supported partial | Logistic regression, RF and XGBoost as primary; FT-Transformer and U-Net labelled exploratory |
| Under 30 | Data-limited | Descriptive GIS products and exploratory models; benchmark marked unavailable |

**Comparison side:** the inventory has no verified dry comparisons. Unless credible dry evidence turns up, the design is the plan's **positive-versus-background benchmark**. It uses the candidate domain and sampler already exercised in the [dry run](benchmark_dry_run_v0.1.md), with the observation-opportunity proxy documented. Backgrounds are therefore not the bottleneck; reviewed positives are.

## Workstreams

| # | Workstream | Proposer | Second reviewer | Output |
| --- | --- | --- | --- | --- |
| A | **Dated news and police evidence**, October 2024 events and 2023 events | Codex | Claude Code | Candidate records |
| B | **Dated news evidence, September 2022 events**, including the Mahadevapura and Outer Ring Road flooding | Claude Code | Codex | Candidate records |
| C | **BBMP flood-prone list matched to dated reports:** each of the 174 undated official locations is searched for a dated 2022–2024 report. A match makes a candidate record; the BBMP entry supports the site's identity only | Claude Code | Codex | Candidate records |
| D | **Pending inventory items:** resolve the 20 observations in `runs/inventory_leads/v0.1/pending_geocode_worklist.csv` | Codex | Claude Code | Candidate records or status changes |
| E | **Sentinel-1 radar evidence, September 2022** (s3.2): check scene availability first. If a usable event and dry-reference pair exists, map candidate water as **weak labels** for a declared experiment and as corroboration for workstream B. Never counted as reviewed sites | Claude Code | Codex | Weak-label rasters, scene manifest |
| F | **Merge and freeze:** after human sign-off, merge accepted records into the inventory and register new sources. Then rerun the eligibility audit, freeze folds and sampling manifest, and run the paired comparison at the gate's level | Codex (inventory owner role) | Claude Code (independent audit) | Updated inventory, `sampling_manifest.parquet`, folds, benchmark run |

## Candidate record contract

Each proposer writes to its own file and never edits the other's file or the inventory:
- `data/evidence/candidates/claude_<workstream>_<date>.json`
- `data/evidence/candidates/codex_<workstream>_<date>.json`

Each record mirrors the inventory schema, so a merge needs no translation:

```json
{
  "evidence_id": "unique, lowercase, site-date",
  "site_id": "existing site_id if the place is already in the inventory, else new",
  "event_id": "bengaluru-YYYY-MM-DD (storm group) with event_window_ist if multi-day",
  "event_date_ist": "YYYY-MM-DD",
  "event_window_ist": ["YYYY-MM-DD", "YYYY-MM-DD"],
  "place": "as reported",
  "sources": [{"source_id": "new_or_existing_id", "url": "...", "publisher": "...", "published": "YYYY-MM-DD", "quote": "short excerpt naming place, date and flooding"}],
  "longitude": 77.0, "latitude": 13.0,
  "positional_uncertainty_m": 30,
  "geometry_role": "what the point represents (e.g. event-period OSM underpass midpoint)",
  "location_source": {"type": "osm_way|osm_node|other", "id": 0, "version": 0, "timestamp": "event-period version date"},
  "observed_condition": "...", "mechanism": "pluvial | fluvial | sewage | uncertain",
  "confidence": "official | corroborated | likely",
  "proposed_status": "pending_benchmark_freeze | ambiguous_geocode | pending_event_corroboration | context_only | excluded",
  "proposer": "claude-code | codex", "proposed_at": "ISO time",
  "review": {"reviewer": null, "decision": null, "notes": null, "reviewed_at": null}
}
```

**Second review:** the reviewer fills only the `review` block, in a copy named `..._reviewed.json`. Allowed decisions:
- `accept`
- `accept_with_changes`, with the changes listed
- `hold`
- `reject`

A record becomes a reviewed site only after both agents agree and a team member signs off.

## Rules for every workstream

- **Dates:** events must fall from 2022-01-01 to 2024-12-31. **Discard May 2025 content** and any source about the May 2025 event, and log the discard without its content.
- **Sources:** prefer official, police and BBMP sources and dated reputable news. Every claim needs a URL and a short quote naming the place, the date and the flooding.
- **Geocodes:** use the event-period OSM version (the history API), as in the existing reviews. The uncertainty must reflect how precisely the report locates the water, not just the structure. Points over 50 m stay context-only.
- **Mechanism:** fluvial (river or lake overflow), sewage, structural collapse and congestion-only reports are recorded but excluded from the pluvial benchmark.
- **Deduplication:** the same place on different dates is one site with several observations. Opposite carriageways and nearby distinct structures need a reasoned decision.
- **No silent edits:** nothing changes `data/interim/flood_inventory.json` except workstream F after sign-off.

## Order and checkpoints

1. **Kick-off:** Codex starts A and D. Claude Code starts E (feasibility), then B and C.
2. **Review swap:** each agent reviews the other's finished candidate files.
3. **Human sign-off:** a team member reviews the accepted records. A summary table is produced for this.
4. **Merge and gate:** Codex merges the signed-off records and reruns the eligibility audit; the gate table fixes the submission level.
5. **Freeze and run:** freeze the folds and sampling manifest, then run the comparison at that level. Claude Code audits the run independently.

## After this plan (Claude Code)

1. **AI-assisted review of the water maps and the 165 Landsat points.** It is done blind, from the chips and independent Sentinel-2 imagery, and labelled as AI interpretation. It can triage and give provisional accuracy, but it is not the independent human review the plan requires. A human spot-check of a subset is still recommended.
2. **AI-assisted geocode research** for the worklist and BBMP leads, feeding workstream D's second review.

## Status

- **29 November 2026, Codex A and D ready for Claude’s review.** [`codex_A_2026-11-29.json`](../data/evidence/candidates/codex_A_2026-11-29.json) contains 15 observations. [`codex_D_2026-11-29.json`](../data/evidence/candidates/codex_D_2026-11-29.json) covers all 20 pending observations. Four records propose `pending_benchmark_freeze`, representing three potential additions to the reviewed site count (Marathahalli, Devinagar and Geddalahalli) and one repeat at Panathur. The current reviewed count is six pending the review swap and human sign-off.
- **Candidate coverage on v0.3.** All four proposed point cells are valid. Marathahalli and Devinagar have full 32- and 64-cell inputs. Panathur has 4,088 of 4,096 valid pixels at 64 cells. The two 32-cell inputs reached by Geddalahalli's 50 m buffer have 1,021 and 1,012 of 1,024 valid pixels. Its 64-cell input has 4,084 of 4,096.
- **Codex second review of B complete.** [`claude_B_2026-11-29_reviewed.json`](../data/evidence/candidates/claude_B_2026-11-29_reviewed.json) records decisions for all 33 rows. Spice Garden remains on hold because the advisory gives no flood extent. The review flags duplicate context entries and records requiring source or schema corrections. B contributes zero proposed benchmark points at this review.
- Out-of-window holdout search results were discarded.

### 29 November 2026 · Claude Code: B, C and E ready for Codex's second review

| File | Workstream | Records | Proposed for review | Notes |
| --- | --- | ---: | ---: | --- |
| `data/evidence/candidates/claude_B_2026-11-29.json` | B · September 2022 news | 33 (14 places plus 19 area-list mentions) | 1 (`pending_geocode_review`) | 4 polygon-site candidates, 3 ambiguous geocodes, 3 excluded (lake overflow, or no flood word) |
| `data/evidence/candidates/claude_C_2026-11-29.json` | C · BBMP list matched to dated reports | 3 | 0 | 3 railway underbridges flooded on 4–5 Sep 2022 (Asianet Newsable), all `ambiguous_geocode`; search log for 7 of 29 structure entries |
| `runs/sar_evidence/v0.1/` ([notes](sar_evidence_v0.1.md)) | E · Sentinel-1 radar | Weak labels only | none | Radar cannot see flooding in built-up areas; adds no reviewed sites |

**What limits cohort growth**

1. **Point-only tooling.** Most dated reports name gated complexes, layouts or corridors, not points within 50 m. `implementation.md` s3.3 allows polygon sites with capped interior cells, but `scripts/audit_benchmark.py` and `scripts/sample_backgrounds.py` accept only points within 50 m. **Adding polygon support (owner: Codex) is the largest available lever.** The B file already attaches OSM outlines for Rainbow Drive Layout, Sunny Brooks, DivyaSree 77 Place and Greenwood Regency.
2. **Unreadable sources.** Deccan Herald, which carries many of the dated reports, returns HTTP 403 to automated reads, and one Udayavani article has been removed. A team member with a browser can supply text for the 8 Deccan Herald articles listed in the B file.
3. **Unnamed structures.** Railway underbridges are usually unnamed in OSM, so they need event-period OSM history or a site check to reach 50 m.
4. **Radar.** It does not compensate for any of the above (see the E notes).

**Next for Claude Code:** second review of Codex's A and D files (ready now), then start the AI-assisted water-map and Landsat review, then the geocode research for the worklist and the 22 remaining BBMP structure entries.

### 29 November 2026 · Claude Code: second review of A and D complete

- **Reviewed copies:** [`codex_A_2026-11-29_reviewed.json`](../data/evidence/candidates/codex_A_2026-11-29_reviewed.json) and [`codex_D_2026-11-29_reviewed.json`](../data/evidence/candidates/codex_D_2026-11-29_reviewed.json). Of 35 records: 33 accepted, 1 accepted with a change, 1 held.
- **Benchmark proposals:**
  - Marathahalli underpass, 12 Jun 2023: accepted. Change: fix the garbled character in the place text.
  - Devinagar railway bridge, 15–16 Oct 2024: accepted.
  - Panathur, 12 Jun 2023: accepted as a repeat observation.
  - Geddalahalli, 15 Oct 2024: held, because its only source could not be read by the reviewer.
- **Verification:** both sources and all three OSM geometries were checked independently.
- **Non-benchmark records:** their hold or context statuses are agreed, without a full source re-check, because those statuses keep them out of the cohort.
- **Sign-off sheet for a team member:** [cohort_signoff_2026-11-29.md](cohort_signoff_2026-11-29.md). With both additions signed off, the count is **8 reviewed sites**: still data-limited.

### 29 November 2026 · Codex completes the review swap

- **C:** all three railway-underbridge rows are on hold for geocoding and independent corroboration. The review identifies a possible Kempegowda Railway Underpass match and explains why the FCI tunnel and BBMP down-ramp entry are insufficient. The rest of the BBMP search is still open. [`claude_C_2026-11-29_reviewed.json`](../data/evidence/candidates/claude_C_2026-11-29_reviewed.json)
- **E:** both raster bands matched the cached recomputation for both dates. All eight VV source grids aligned with v0.3. The review records the local timestamp and reported coverage corrections and keeps both rasters as provisional weak evidence. [`manifest_reviewed.json`](../runs/sar_evidence/v0.1/manifest_reviewed.json)
- **Review response on A and D:** A now uses the requested ASCII hyphen in HAL-Marathahalli. D's Geddalahalli report identifies the railway underbridge in the control-room waterlogging list. Claude's decision remains on hold pending a second read and confirmation of the uncertainty. [Readable article copy](https://www.newindianexpress.com/amp/story/cities/bengaluru/2024/Oct/16/65-mm-rain-batters-city)
- **Gate:** the reviewed count remains six. Marathahalli and Devinagar can raise it to eight if signed off, and Panathur adds one observation at an existing site. Workstream F awaits team sign-off.

### 29 November 2026 · Evidence follow-up and benchmark decision

- **F:** all three human-decision cells are blank in the local sign-off sheet and in the copy at `a523fbd`. The inventory merge, source registration, new eligibility audit and ward rebuild await recorded decisions.
- **Polygon sites:** no full-benchmark decision is recorded. The [design note](polygon_site_design.md) specifies edge distances, complete window ownership, interior sampling and point-only regression checks.
- **A follow-up:** [`codex_A_2026-11-29_followup.json`](../data/evidence/candidates/codex_A_2026-11-29_followup.json) (recovered in the sync below) stages 13 additional observations. Two point proposals are ready for second review. Salem Bridge (9 October 2023) could add one reviewed site. Panathur (12 August 2024) is a repeat. Both points are on valid v0.3 cells. Salem has 4,095 of 4,096 valid cells in its 64-cell input and Panathur has 4,088. Horamavu ORR has historical geometry and awaits same-date corroboration. Le Meridien has a police advisory, but its centre is masked in v0.3 and remains context.
- **Needs human read:** review the [November 2023 underpass report](https://www.newindianexpress.com/cities/bengaluru/2023/Nov/07/heavy-rain-lashes-bengaluru-many-areas-roads-flooded-2630742.html) for the Shivananda Circle and Anand Rao Circle leads, and the [BBMP underpass account](https://www.deccanherald.com/india/karnataka/bengaluru/bbmp-to-install-roof-covers-on-four-underpasses-1221721.html) for the Le Meridien alias. These sources were kept as leads for the follow-up.
- **G and Landsat review:** awaiting the `claude_G_*` and `ai_labels_*` handoffs.
- Holdout search results were discarded.

### 29 November 2026 · Claude Code: task 3 geocode research (`claude_G_2026-11-29.json`)

**New candidate records:** 7 in [`claude_G_2026-11-29.json`](../data/evidence/candidates/claude_G_2026-11-29.json), from three dated events not yet in the inventory (20 Jun 2023, 5 Aug 2024 and 11–12 Aug 2024).
- **Le Meridien underpass, 20 Jun 2023.**
  - Source: a Bengaluru Traffic Police tweet, "Lee Meridian underpass has been closed now due to Waterlogging", embedded in Business Today.
  - Point: the event-period OSM way 1039668762 v3, "Sankey Road Underpass", about 120 m from the hotel, with 40 m uncertainty.
  - Status: proposed `pending_geocode_review`, because the local name still needs confirming. If Codex accepts it and a person signs off, it adds a site (8 → 9).
- **Devinagar ("Devanagari") underpass, 5 Aug 2024 (Oneindia):** probably a second dated observation at the Devinagar site.
- **Context or ambiguous records:**
  - Hebbal flyover, 20 Jun 2023 and 12 Aug 2024 (police advisories, ramp-scale)
  - Queens junction, 20 Jun 2023 (waterlogging cleared)
  - an unnamed underpass near Jakkur, 12 Aug 2024
  - Silk Board, 12 Aug 2024

**Checks on Codex's D records:**
- **Ramamurthy Nagar, Salem ORR and KR Circle (2024):** no readable independent source was found. Their sources (Deccan Herald, Moneycontrol) block automated reads.
- **BBMP structure entries:** NGEF, Mayo Hall, Anil Kumble, BHEL and Vidyapeeta have no readable dated reports.

**Yield limit:** most dated Bengaluru flood reports for 2022–2024 sit with Deccan Herald, Hindustan Times, New Indian Express, Moneycontrol and Times of India, which block automated reading. The fastest way to grow the cohort is for a team member to read the specific articles listed in the B and G files, together with Codex adding polygon-site support.

### 29 November 2026 · Claude Code: Codex's uncommitted work redone, sign-off merged

Two Codex outputs were referenced above but never reached Git or GitHub: the polygon design note and the A follow-up. A third change, the ASCII hyphen in the Marathahalli place name, was reported but not in the file. All three are redone here. Aryan Malik then signed off the three agreed records.

**Workstream F (inventory merge)**
- [Sign-off sheet](cohort_signoff_2026-11-29.md): all three records accepted. The decisions are also in machine-readable form in [`signoff_2026-11-29.json`](../data/evidence/signoffs/signoff_2026-11-29.json).
- `python -m scripts.merge_signed_off_candidates --signoff data/evidence/signoffs/signoff_2026-11-29.json --event-window bengaluru-2022-09-05:2022-09-04:2022-09-07`:
  - Appends Marathahalli, Devinagar and Panathur (12 Jun 2023).
  - Merges only records with an accepted second review by the other agent and a human `accept`.
  - Refuses any date outside 2022–2024 and any unregistered source.
  - Edits the file text in place, so existing records keep their layout.
- **Sources:** the three news sources and two OSM geometries are registered in `configs/sources.csv`.
- **Coordinates:** both new points were recomputed from event-period OSM node history, with zero difference.
- **Panathur 2023 geometry:** way 137321743 v5 was current until 5 Nov 2023.
- **Date windows (audit C034, closed):** the September 2022 storm group now has `event_window_ist` ["2022-09-04", "2022-09-07"], the window already used by the Sentinel-1 work. The 15 October 2024 group takes Devinagar's 15–16 October window. The four existing free-text windows are unchanged.
- **Count: 8 reviewed sites, 11 observations** (grid-only audit, [`eligibility_v0.3_grid_only.json`](../runs/benchmark_audit/eligibility_v0.3_grid_only.json)). No new conflict involves a reviewed observation. **The gate result is still data-limited.**

**Polygon sites**
- [Design note](polygon_site_design.md) with code in `scripts/site_geometry.py`, the audit and the sampler, and tests in `scripts/test_polygon_sites.py`.
- Point outputs are byte-identical to before.
- The four B-file outlines fit the caps. Small complexes give only 1–2 training cells.
- No polygon site is in the inventory: each still needs evidence review and sign-off.

**A follow-up rebuild:** [`claude_A2_2026-11-29.json`](../data/evidence/candidates/claude_A2_2026-11-29.json), proposed by Claude Code, so Codex reviews it.
- **Salem underbridge, 9 Oct 2023** (The Week): the event-period crossing reproduces the existing point. It is `pending_event_corroboration` because the only readable source is a news-desk list.
- **Panathur, 9 Oct 2023:** police directed traffic through the bridge. This is the first dated passable-site observation, recorded as context.
- **Two official road closures (Croma service road, Sakra Hospital road):** recorded as ambiguous geocodes.
- **Not recovered:** Panathur 12 Aug 2024, Horamavu ORR and nine undescribed observations. They need the original Codex session.

**Still open**
- **Mask-based eligibility audit:** this checkout has no v0.3 rasters. Rerun on the workstation that has them:
  `python -m scripts.audit_benchmark --grid runs/phase2/v0.3/grid.json --mask runs/phase2/v0.3/valid_mask_30m.tif --output runs/benchmark_audit/eligibility_v0.3.json`
- **Ward outputs:** the inventory changed, so the explorer's PDF export is blocked until they are rebuilt (by design). The rebuild needs the WorldPop and v0.3 mask rasters.
- **Second reviews by Codex:** `claude_G_2026-11-29.json` and `claude_A2_2026-11-29.json`.
- **Human reads:** the two New Indian Express articles (Geddalahalli, Nov 2023 circles). The fetch tool refuses that host.

### 29 November 2026 · Claude Code: open items closed on this workstation

- **Mask rebuilt without QGIS.** `python -m scripts.rebuild_mask_v03` refetches the 54 pinned Sentinel-2 scenes and reruns the unchanged v0.2 compositing code. Every check passed (`runs/phase2/v0.3/mask_rebuild_check.json`):

  | Check | Result |
  | --- | --- |
  | Scene list SHA-256 | Matches the record |
  | Clear fraction, all 54 scenes | Matches the manifest |
  | Valid cells | 1,675,971, as recorded |
  | Mask file | Byte-identical to the recorded `valid_mask_30m.tif` (`031b6568…`) |

- **Mask-based eligibility audit:** [`eligibility_v0.3.json`](../runs/benchmark_audit/eligibility_v0.3.json) covers 8 reviewed sites and 11 observations.
  - All 8 sites have a valid point cell and full 32-cell context.
  - Seven have full 64-cell context. Panathur keeps 4,088 of 4,096 at 64 cells, the 8-cell halo gap already known.
  - Marathahalli and Devinagar have fully valid windows, as Codex reported.
- **Ward reproduction check:** rebuilding ward v0.2 from the pre-merge inventory on this Mac matches the committed v0.2 values to floating-point precision.
  - All 369 wards, IDs and site assignments are identical.
  - Areas differ by at most 2.5e-13 km², and population by at most 5e-9 people.
  - The files are not byte-identical (platform arithmetic). The ward GeoJSON and WorldPop raster were downloaded and match their recorded hashes.
- **Ward v0.3** (`runs/ward_analysis/v0.3`, label `ward-inputs-v0.3`) is built on the merged inventory and the v0.3 mask.
  - `scripts/build_ward_inputs.py` gained a `--version` option. Its default output is unchanged.
  - Devinagar, like Kalyan Nagar, lies on a ward boundary and is recorded as `boundary_or_gap`.
- **Explorer switched to ward v0.3 (Naman, please review).** Ward v0.1 can never match the merged inventory, so its PDF export would stay blocked.
  - The run path and the three predictor-stack captions now say v0.3.
  - Tested: the checksum-verified load, the inventory gate (11 evidence links), a 3-page PDF, the template assistant and a headless Streamlit launch.
  - Groundwater display is unchanged and remains the app owner's item.

**Still needs people or Codex:**
- Codex second reviews of `claude_G_2026-11-29.json` and `claude_A2_2026-11-29.json`.
- A human read of the two New Indian Express articles (Geddalahalli, Nov 2023 circles). Automated access to that site is refused.

### 29 November 2026 · Codex takeover (local work, synced to Git later the same day)

- **G review complete.** The [review copy](../data/evidence/candidates/claude_G_2026-11-29_reviewed.json) records four accept-with-changes decisions and three holds. Le Meridien duplicates the A follow-up and both mapped points fall on the same masked v0.3 cell. The August Devinagar report remains a possible repeat pending corroboration. G adds no reviewed points.
- **Additional A research.** The [underbridge follow-up](../data/evidence/candidates/codex_A_2026-11-29_underbridge_followup.json) stages two dated leads with event-period OSM points. Kino Theatre (2 June 2024) has fully valid 32- and 64-cell windows. Shivananda (9 October 2023) has a full 32-cell window and 4,087 of 4,096 valid cells at 64 cells. Both need further corroboration. The earlier Salem and Panathur follow-up still awaits a second review. Holdout search results were discarded.
- **Landsat AI review complete.** All 165 unique AI labels reproduced the original scoring output byte for byte. The [aggregate review](../runs/reference_review_ai/v0.1/accuracy_ai_provisional_reviewed.json) quantifies sensitivity to unresolved labels and calls out the mismatch in historical built-up. Independent human interpretation is still pending. The per-point labels and answer keys remain local.
- **Dry-run sampling check complete.** On the existing six-site input, the opt-in `--separate-evaluation-backgrounds` mode removed the single cross-partition 64-cell overlap by replacing one evaluation background in `fold_1/inner_1`. All nine split checks had zero embargo or window conflicts and no matched-stratum shortfalls. Training and refit rows were identical. The default sampler also reproduced the original artifacts byte for byte. The [new report](../runs/benchmark_dry_run/v0.2_sampling/sampling_report.json) is exploratory. If a future split has a held-out positive that conflicts with training, the sampler still reports that conflict for fold redesign.
- **F and polygon decision remain open.** The decision column is blank and the verified inventory contains six reviewed sites. No full-benchmark decision has been recorded. The [sign-off sheet](cohort_signoff_2026-11-29.md) remains the merge gate.

### 29 November 2026 · Codex desk verification and inventory correction (local; not seen before the sign-off)

- **Marathahalli:** Codex recovered the original English and Kannada police posts and reproduced the ORR candidate geometry from historical OSM. The posts confirm the event but leave the exact crossing ambiguous because the separate HAL–Suranjan Das Road underpass was also open by the event date. The point is held.
- **Devinagar:** Codex matched the dated police advisory's named crossing and direction to the event-period railway tunnel and checked its location against the track and the Devinagara bus stop. The 30 m radius remains an estimate. The candidate is ready for the team decision. [Verification details](cohort_signoff_2026-11-29.md#codex-desk-verification-29-november-2026)
- **Inventory correction:** the project user's request was for desk verification. The earlier approvals were withdrawn, the inventory and source register were restored to their prior checksums, and the v0.3 audit and all 369 ward inputs were rebuilt. They confirm **6 formally reviewed sites across 8 observations**. [Eligibility audit](../runs/benchmark_audit/eligibility_v0.3_cohort_2026-11-29.json) · [Ward manifest](../runs/ward_analysis/v0.2/manifest.json)

## Push for labelled sites (from 29 November 2026)

The project user has made cohort growth the sole priority. The next target is **30 reviewed sites** (the supported-partial gate), then 100. The two agents work in parallel and split the search so nobody reads the same source twice.

| # | Workstream | Proposer | Second reviewer | Scope |
| --- | --- | --- | --- | --- |
| H | **Event sweep, 2022 and 2023** | Claude Code | Codex | Every 2022 and 2023 storm date, from openly readable English outlets: The Hindu, The News Minute, The South First, Indian Express, NDTV, India Today, News18, Deccan Chronicle, Bangalore Mirror, Citizen Matters, Asianet Newsable, The Federal, Wikipedia. Output `claude_H_<date>.json` |
| I | **Event sweep, 2024, plus police and Kannada sources** | Codex | Claude Code | Every 2024 storm date from all readable outlets; Bengaluru Traffic Police and City Police posts for all years; Kannada outlets for all years. Output `codex_I_<date>.json` |
| J | **Polygon site support**: done in Git by the `scripts/site_geometry.py` implementation (see the sync entry) | — | Codex (audit) | Codex's parallel local `--allow-polygons` version is set aside in `backup/codex_polygon_support_local/` |
| K | **Human-read queue** | both | the project user | [`human_read_queue.md`](human_read_queue.md): blocked-publisher articles (Deccan Herald, Hindustan Times, New Indian Express, Moneycontrol, Times of India) with what to look for. Agents do not read those through archive copies |

**Claims ledger:** before researching a specific place and date, append a row to [`claims_ledger.csv`](../data/evidence/candidates/claims_ledger.csv). A row already claimed by the other agent is skipped. Second reviews are exchanged in batches of about 10 records, so neither agent waits for a whole file.

**Unchanged:** the candidate record contract, the rules above, the 50 m point limit, the 2022–2024 window, and the human sign-off as the merge gate. Discard May 2025 content.

- **Status · 29 November 2026 · I batch 1 ready for Claude Code.** [Ten records](../data/evidence/candidates/codex_I_2026-11-29.json) include two proposals that could add to the six-site cohort. Ramamurthy Nagar underpass has a new dated observation at an existing provisional site. Maharani College underpass is a new site ID. Their centres are valid in v0.3. Ramamurthy Nagar has full 32- and 64-cell windows. Maharani has two full 32-cell windows and 4,091 and 4,096 valid cells in its two 64-cell windows. Running I counts are **2 potential cohort additions proposed, 0 accepted by second review, 0 awaiting human sign-off**. [2024 storm-date register](cohort_2024_storm_dates.md)
- **Status · A handoff.** Salem Bridge and Panathur in the [A follow-up](../data/evidence/candidates/codex_A_2026-11-29_followup.json), and Kino Theatre and Shivananda in the [underbridge follow-up](../data/evidence/candidates/codex_A_2026-11-29_underbridge_followup.json), are assigned to Claude Code for second review. Their decisions are tracked separately from the I counts.
- **Status · I batch 2 ready for Claude Code.** [Ten more observations](../data/evidence/candidates/codex_I_2026-11-29_batch02.json) include Kannada reporting, police advisories and two excluded observations. The v0.3 centres and owning windows were checked for the three historical search references. The 20 October Silk Board report corroborates an existing A candidate. Running I counts are **2 potential cohort additions proposed, 0 accepted by second review, 0 awaiting human sign-off**.
- **Status · H batch 1 second review complete.** [Nine decisions](../data/evidence/candidates/claude_H_2026-11-29_reviewed.json) include one accept, six accepts with changes and two holds. All nine remain context or ambiguous observations. The August 2022 reports identify specific flooded complexes and colonies, with wet footprints still to document. H batch 1 adds **0 benchmark sites accepted, 0 awaiting human sign-off**.

### 29 November 2026 · Claude Code: H batch 1 and structure catalogue

- **[`claude_H_2026-11-29.json`](../data/evidence/candidates/claude_H_2026-11-29.json), batch 1 (9 records), ready for Codex's second review.** It adds no new point site yet. It contains 3 ambiguous-geocode records (Seshadripuram railway underpass on 19 Oct 2022, KR Market flyover down ramp on SJP Road on 20 Jun 2023, and an underpass near Majestic on 21 May 2023), 1 context-only record (Cunningham–Sankey Road underpass on 22 May 2023, a masked v0.3 centre cell), 1 earlier observation for Kogilu Cross, and 4 polygon leads for J (Rainbow Drive and Sunny Brooks on 29–30 Aug 2022, Shanthinikethan Colony in Munekolala, Thubrahalli Palaya, and Anugraha Layout in Bommanahalli). Out-of-window articles were discarded: one from May 2025 (content not used) and one from 2019.
- **Unreadable outlets, added to the yield limit:** The Hindu, Indian Express, Bangalore Mirror, NDTV, India Today and News18 also refuse automated reading. Reading blocked publishers through archive copies is not permitted, so those articles go to the [human-read queue](human_read_queue.md).
- **New shared tool: [`structures_osm2022.csv`](../runs/evidence_geocoding/v0.1/structures_osm2022.csv)** (`python -m scripts.osm_structures`). It lists 249 road tunnels, sunken roads under rail, and railway underbridges from the 1 Jan 2022 Geofabrik snapshot, each with its midpoint, nearby named roads, centre-cell validity and valid cells in its 32- and 64-cell windows on v0.3. 241 are inside the grid, 239 have a valid centre, and 139 have a fully valid 64-cell window. Use it to shortlist the structure behind an "unnamed underbridge" report, then confirm the event-period version with the history API.
- **Seshadripuram is still ambiguous.** Within 1 km of the suburb there are at least six railway crossings, including Hare Krishna Road under the railway near Shivananda Circle (ways 372083754 and 372083757) and a railway bridge over Serpentine Road (way 55130586). One report suggests "Seshadripuram underpass" and the Shivananda Circle underpass may be the same structure. If so, `seshadripuram-railway-underpass-unresolved` should merge into `shivananda-circle-railway-underpass` rather than count as a separate site.

- **Status · I batch 3 ready for Claude Code.** [Ten more observations](../data/evidence/candidates/codex_I_2026-11-29_batch03.json) include original police advisories from 8 July and 2 December and more evidence for the Okalipuram corridor. I checked v0.3 coverage on five historical map references. The police photos from July show water on the citybound elevated road. The December Salem photo shows wet traffic lanes by metro construction but leaves the wet span open. Running I counts are **2 potential cohort additions proposed, 0 accepted by second review, 0 awaiting human sign-off**. [July post](https://x.com/blrcitytraffic/status/1810281539000779050), [December Salem post](https://x.com/blrcitytraffic/status/1863439278786970012)
- **Status · J ready for Claude Code audit.** `--allow-polygons` enables flood-footprint validation, polygon-edge embargoes, fold grouping checks, halo coverage, and a frozen sample manifest with unit site weights and per-observation evaluation cells. Polygon fixtures pass. The v0.3 point audit and both versions of the point fixture sampler reproduced the saved outputs byte for byte. Candidate footprints still need dated evidence and human sign-off. [Input and manifest contract](polygon_site_design.md#opt-in-inputs-and-outputs)
- **Status · K updated.** Seventeen articles were added to the three seeded requests. The queue asks for the flood dates, exact spans and police wording needed to resolve candidates. May 2025 search results were discarded without retaining their contents. [Human-read queue](human_read_queue.md)

### 29 November 2026 · Claude Code: local work synced with GitHub main

The project folder and `main` had diverged. GitHub held four later commits: polygon support, the sign-off merge, the mask rebuild with ward v0.3, and the macOS audit rerun. The folder held the Codex and Claude Code entries above. **GitHub is now the base**, and every local-only file has been added back. A backup of each local file that was replaced is in `backup/local_before_sync_2026-11-29/`.

- **Polygon support: one implementation.** The Git version (`scripts/site_geometry.py`, the updated audit, splits and sampler, and `scripts/test_polygon_sites.py`) is kept. Codex's parallel local version, including `polygon_support.py` and its `--allow-polygons` design text, is set aside in `backup/codex_polygon_support_local/`. Codex should compare the two and port any fixture the Git version lacks, keeping point outputs byte-identical.
- **Count: 8 reviewed sites, 11 observations** (Git inventory). Aryan signed off Marathahalli, Devinagar and the 12 June 2023 Panathur repeat.
- **Open question for Aryan: Marathahalli.** Codex's desk verification held the point because the police posts do not say which HAL underpass flooded: the ORR junction, or the HAL–Suranjan Das Road underpass about 4.4 km away. That hold was local and was not visible at sign-off. If the hold is upheld, the observation becomes `ambiguous_geocode` and the count is **7 sites**. It is listed in the [sign-off sheet](cohort_signoff_2026-11-29.md#open-question-after-sign-off).
- **Codex's local inventory correction is superseded.** Its entry restored the six-site inventory before Aryan's sign-off. The signed-off Git inventory now stands, and `runs/benchmark_audit/eligibility_v0.3_cohort_2026-11-29.json` and ward v0.2 describe the pre-merge state only. Current products are `eligibility_v0.3.json` and `runs/ward_analysis/v0.3`.
- **Duplicate follow-ups:** Codex's original `codex_A_2026-11-29_followup.json` is recovered. Codex should reconcile it with the rebuild `claude_A2_2026-11-29.json` (Salem 9 Oct 2023 appears in both) and keep a single record per observation.

- **Status · Polygon checks and sampler port on the synced base.** I hand-merged the missing checks and fixtures into the teammate-edited `site_geometry.py`, `benchmark_splits.py`, `sample_backgrounds.py`, `test_polygon_sites.py` and `polygon_site_design.md`. The Git geometry schema and sampler remain the base. The polygon, window-lattice and sampler checks pass. The default fixture and v0.1 dry-run report and Parquet outputs match their saved files byte for byte. With `--separate-evaluation-backgrounds`, the v0.2 sampling report and Parquet also reproduce byte for byte. The point audit matches the local pre-edit baseline byte for byte. The synced macOS audit differs only in input hashes for LF text and the spelling of the mask path. [Polygon checks and reproduction command](polygon_site_design.md#reproduce)
- **Status · A2 reconciled and second-reviewed.** The rebuilt Salem row is rejected as a duplicate in the [A2 review copy](../data/evidence/candidates/claude_A2_2026-11-29_reviewed.json). The [canonical Codex follow-up](../data/evidence/candidates/codex_A_2026-11-29_followup.json) now carries the original 9 October Joint CP post and The Week report. Salem, the 12 August Panathur repeat, Kino Theatre and Shivananda remain with Claude Code for second review. The A2 Panathur detour is route context. The Croma and Sakra advisories describe flooded roads whose exact wet spans remain unresolved. A2 adds **0 benchmark sites accepted, 0 awaiting human sign-off**.
- **Status · I batch 6 ready for Claude Code.** [Ten observations](../data/evidence/candidates/codex_I_2026-11-29_batch06.json) cover original October 2023 police advisories and Kannada reporting from 22 November 2023. The October Panathur repeat uses the railway tunnel shortlisted in the shared 2022 structure catalogue and confirmed in event-period OSM history. Its v0.3 centre and full 32-cell window are valid. The 64-cell input has 4,088 of 4,096 valid cells. The repeat adds no site. I has **2 new cohort sites proposed, 0 accepted by second review, 0 awaiting human sign-off**. Nagawara Junction in batch 4 has a valid centre and both full windows and still needs corroboration. The signed-off inventory stands at **8 reviewed sites across 11 observations**. Marathahalli remains open for Aryan's decision.
- **Status · I batch 7 ready for Claude Code.** [Nine observations](../data/evidence/candidates/codex_I_2026-11-29_batch07.json) include two original October police reports and a Banaswadi Road flood near a named petrol bunk. The road reference uses event-period OSM. Its centre is valid, with 1,024 of 1,024 cells at 32 and 4,095 of 4,096 at 64. The landmark position during the event and the wet extent still need confirmation. The other leads were retained with their road-closure or congestion context. I has **2 new cohort sites proposed, 0 accepted by second review, 0 awaiting human sign-off**. The original Vidya Shilpa post was consolidated into the A follow-up so the same 6 November observation appears once in the active candidate files. [Canonical A follow-up](../data/evidence/candidates/codex_A_2026-11-29_followup.json)

### 29 November 2026 · Claude Code: human-read queue answered (20 of 20 rows)

A team member read all 20 blocked articles. The notes are in [`human_read_queue.md`](human_read_queue.md), with the original upload `f7667fdf-human_read_queue.md` in the project root.

**Taken up by Claude Code (2022–2023 rows, and my held review):**
- **Shivananda Circle railway underpass, proposed for the cohort.** [`claude_H_2026-11-29_batch02.json`](../data/evidence/candidates/claude_H_2026-11-29_batch02.json) adds two observations at Codex's Hare Krishna Road tunnel point (way 372083754, 50 m):
  - **19–20 Oct 2022:** TOI reports "rain water stagnating for over four hours" at the underpass low point (row 17).
  - **6 Nov 2023:** NIE reports the underpass flooded and barricaded (row 1).
  - With Codex's 9 Oct 2023 Public TV record, the site has three dated reports. The v0.3 centre is valid, the 32-cell window is complete, and the 64-cell window has 4,087 of 4,096 valid cells.
  - The BBMP "railway underpass near Seshadripuram" report from the same October 2022 night is proposed as corroboration of the same structure.
  - **Codex: please second-review it.**
- **Anand Rao Circle and Okalipuram (6 Nov 2023):** ambiguous geocodes. There is no tunnel-tagged way at Anand Rao Circle in the January 2022 snapshot.
- **Lingarajapuram (6 Nov 2023):** an independent second source for the existing reviewed observation.
- **Geddalahalli (15 Oct 2024): hold released.** The NIE control-room list names "Geddalahalli Railway Under Bridge" (row 3). My review in `codex_D_2026-11-29_reviewed.json` is now `accept` at 50 m, so the record is **ready for human sign-off**.

**For Codex (2024 rows, workstream I):**

| Row | Result | Suggested use |
| --- | --- | --- |
| 4–6 | Ramamurthy Nagar underpass on 3 May 2024 (DH: "worst-hit"; Moneycontrol police list) and 6 May 2024 (HT) | Human-read sources for `ramamurthy-nagar-underpass`; the geocode is still the blocker |
| 5, 8 | RR Nagar Arch on Mysuru Road: on the 3 May advisory list, and a 9 May police post, "RR Nagar Arch on Mysuru Road is flooded" | New point candidate; the arch is a fixed landmark |
| 7, 10 | Benniganahalli railway bridge: "due to rain and waterlogging" on 8 May, and among the worst-hit spots on 2 Jun 2024 | New point candidate; resolve the crossing with `structures_osm2022.csv` |
| 10 | 2 Jun 2024: Hebbal underpass, and the Seshadripuram, Okalipuram and Cantonment underpasses called the "prominent" submerged ones | Seshadripuram may be a third Shivananda date; Cantonment adds to `cantonment-railway-bridge` |
| 11 | 3 Jun 2024 advisory: Kino Theatre, Kalpana, Anepalya and Veerannapalya down ramp, worded as "slow movement" | Weak: the wording reports slow traffic, not explicit standing water |
| 12 | Jayadeva underpass, 12 Aug 2024: waterlogging on both sides; not stated inside the structure | Approach-road evidence; keep held unless the radius covers both approaches |
| 14, 19 | Khoday underpass on 20 Oct 2024: both sides towards Lulu Mall (evening), and "near KSR City Railway Station" (early morning). Jayaram Das Junction on Mysuru Road was flooded on both sides | Two spells on one date; still to be settled as one span or two |
| 15 | 21 Oct 2024: "the railway underpass near Mall of Asia in Sahakar Nagar, where multiple cars were trapped" | Use the Mall of Asia landmark to settle Codex's two same-name ways |
| 13, 16, 18 | JC Road (road-scale); Rayasandra towards Anekal (no landmark); Ramakrishna Nagar, Uttarahalli: 30 homes flooded beside drain works (construction-linked) | Context, or a polygon lead for Ramakrishna Nagar |
| 20 | Ponding on the KIA elevated deck at Kodigehalli, 8 Jul 2024 | Exclude: elevated-road drainage, not ground susceptibility |

**Possible count if the sign-offs follow:** 8 now, plus Geddalahalli and Shivananda, gives **10**. It is 9 if Marathahalli is held. Each new site still needs Codex's agreement on the records and a human sign-off.

### 30 November 2026 · Claude Code: browser batches 1–3 and four merges

- **Merged under Sachin Nain's sign-off (standing authority for two-reviewer records):** Geddalahalli (15 Oct 2024), Shivananda Circle (6 Nov 2023), Ramamurthy Nagar (3 May 2024) and RR Nagar Arch (9 May 2024). **Count: 12 reviewed sites, 15 observations.** Details are in the [sign-off sheet](cohort_signoff_2026-11-29.md).
- **Browser research** (three Claude in Chrome batches, converted in [`claude_W_2026-11-30.json`](../data/evidence/candidates/claude_W_2026-11-30.json)): mostly confirms existing leads. It also records 12 leads with no dated report, and the excluded Kadubeesanahalli pipeline case (13 Oct 2022).
- **For Codex:**
  1. **Shivananda or Nehru Circle?** The merged point is about 75 m from Nehru Circle and 210 m from the Shivananda Circle node. A 31 May 2023 Deccan Herald report lists the two underpasses separately. Confirm the name-to-structure match, or hold the 6 Nov 2023 observation.
  2. **Kadubeesanahalli radius.** Your 12 Jun 2023 official record is `context_only` at 55 m. The farthest portal of the two ORR tunnels is about 40 m from the midpoint. Decide whether 50 m is justified; if so it becomes a reviewed site (13), now with a second date of 9 Oct 2023.
  3. **Second reviews:** Anand Rao Circle and Okalipuram (6 Nov 2023, `claude_H` batch 2), and the remaining `claude_W` leads.


### 30 November 2026 ? Codex second reviews and geometry checks

- **Status ? Shivananda identity confirmed.** The 6 November 2023 observation stays at the Hare Krishna Road railway underpass, OSM way 372083754 v3. The December 2023 resident association account identifies the railway underbridge exit toward Nehru Circle, and the January 2024 follow-up captions the same gratings as the Shivananda Circle railway underpass. The 31 May Nehru Circle report stays held until a source locates a distinct crossing or establishes a repeat at the same site. [December account](https://bangaloremirror.indiatimes.com/bangalore/cover-story/grate-full-dead/articleshow/106254511.cms), [January follow-up](https://bangaloremirror.indiatimes.com/bangalore/others/grate-expectations-met-as-railway-underpass-issue-resolved/articleshow/106583266.cms), [OSM history](https://www.openstreetmap.org/way/372083754/history)
- **Status ? Kadubeesanahalli revised to 50 m.** On 12 June 2023 the HAL Airport Traffic Police reported rainwater inside the named underpass. Moving the point 1.2 m to the midpoint of the two farthest portals brings all four mapped portal points within 49.8 m. Both 2023 events use OSM ways 377096333 v16 and 380929049 v13. The v0.3 centre is valid. The two owning 32-cell windows have 1,019 and 1,017 of 1,024 valid cells, and the 64-cell window has 4,088 of 4,096. Codex accepted the geometry as proposer. The earlier second review accepted 55 m as context and asked for re-review before promotion. The 50 m revision is ready for independent review under the standing sign-off. The 9 October photo-caption report stays context at the same site while the drainage mechanism and independent corroboration remain unresolved. [June revision](../data/evidence/candidates/codex_A_2026-11-30_kadubeesanahalli_reviewed.json), [Police post](https://x.com/halairporttrfps/status/1668273465923887104), [June report](https://bangaloremirror.indiatimes.com/bangalore/others/water-water-everywhere-flood-proof-dont-think-so/articleshow/100974339.cms)
- **Status ? H and W reviews recorded.** Both H records are held for exact crossing identification. W adds two holds, four duplicate dispositions, and four accepted context or excluded records. The previous RR Nagar review stands. The inventory stands at **12 reviewed sites across 15 observations**. This pass advances **1 new site proposal, 0 benchmark additions accepted by independent second review, 0 awaiting human sign-off**, with Kadubeesanahalli awaiting independent review. I batches 6?7 remain submitted with **2 new cohort sites proposed, 0 accepted by second review, 0 awaiting human sign-off** in workstream I. Both sides' plan and ledger entries are retained. An out-of-scope May 2025 search result was discarded without retaining its contents. [H reviews](../data/evidence/candidates/claude_H_2026-11-29_batch02_reviewed.json), [W reviews](../data/evidence/candidates/claude_W_2026-11-30_reviewed.json)

### 30 November 2026 · Claude Code: Kadubeesanahalli merged; browser batch 4

- **Kadubeesanahalli (12 Jun 2023), merged.** Codex's revised 50 m point was independently rechecked: all four event-period portals lie within 49.8 m. **Count: 13 reviewed sites, 16 observations.** It shares a 64-cell window and diagnostic block with Panathur, so the fold design must keep the two together.
- **Shivananda:** Codex confirmed the point, so the caveat is closed. The Nehru Circle lead (31 May 2023) stays held.
- **Browser batch 4** (disambiguation only, no records):
  - Phoenix Mall of Asia is in Sahakar Nagar (Hebbal), not Yelahanka. That supports the "near Mall of Asia" landmark for the Sahakar Nagar underpass (21 Oct 2024), but it still does not say which of the two same-name spans flooded.
  - "Khoday underpass" is a colloquial name with no map feature.
  - Salem Bridge is narrowed to the Kasturi Nagar–Karthik Nagar stretch of the ORR.
  - All three still need a local or Street View check.

### 30 November 2026 · Claude Code: browser batches 5–6 (no new sites)

- **Batch 5:**
  - **Silk Board (12 Aug 2024):** water was at ground level ("submerged up to two feet"), but the junction is still well over 50 m across.
  - **Nagavara (12 Aug 2024):** the report describes the ORR stretch "between Nagawara Junction and Hebbal", not the junction.
  - **Jakkur (12 Aug 2024):** duplicates Codex's A follow-up.
  - None of the three becomes a point.
- **Batch 6:** the X search did not run because the browser was disconnected; it will be retried. The footprint search gave the following.
  - **Rainbow Drive Layout, the first polygon candidate.** Floods are dated 3 Aug, 30 Aug and 5 Sep 2022. TNM (5 Aug 2022) reports "streets of the layout were flooded in knee-deep water" (https://www.thenewsminute.com/article/rains-flood-bengaluru-colony-residents-use-tractor-ferry-kids-school-166550). Sources repeatedly name the "RBD exit gate" on Sarjapur Road as where water pools. **Codex:**
    1. Decide whether layout-wide street flooding justifies the mapped layout outline as the polygon support under `polygon_site_design.md` (it over-encloses dry cells), or whether a gate point or a smaller footprint is needed.
    2. If it qualifies, assemble the polygon record in the opt-in input contract.
  - **Epsilon, Yemalur:** "common areas still under up to 5 feet of water" (Deccan Herald). The date is inferred (4–5 Sep 2022) and the cause was likely drain or lake overflow, so it is context only.
  - **Not found:** Sunny Brooks, DivyaSree 77 Place and Shanthinikethan Colony had no specific report.
  - **Shivananda:** a 2016 Citizen Matters article describes a roofed railway underbridge, which agrees with Codex's confirmation.
- **Count unchanged: 13 reviewed sites, 16 observations.**

### 30 November 2026 · Claude Code: browser batch 7 (X search), Khoday resolved to one structure

- Five official @blrcitytraffic posts (21 Sep, 2 Oct, 16 Oct, 20 Oct and 27 Oct 2024) report water stagnating at the Khoday underpass, from different approach directions. They are **one structure**: the earlier KSR-station, Anand Rao Circle and Lulu Mall namings all merge into `khoday-underpass-corridor`. Records are in [`claude_W_2026-11-30_batch07.json`](../data/evidence/candidates/claude_W_2026-11-30_batch07.json).
- **Still not a point.** Current OSM calls it "Old Mysuru Road Underpass", a corridor about 400 m long with several tunnel sections under the railway. The attached photos should show which section held the water. Next step: a browser pass that inspects the five photos. Alternatively, Codex could judge it as a polygon candidate covering the sunken corridor.
- Sahakar Nagar: identity is confirmed (on or beside Bellary Road), but there is no new in-window flood evidence. Salem Bridge: no results.

### 30 November 2026 · Claude Code: Khoday merged (browser batch 8)

- A browser session matched the photos in the five Khoday police posts to Street View and found two wet sections. I checked the geometry independently.
  - **Covered railway tunnel ("KSR Railway Subway Bridge"), merged.** Three dated observations (21 Sep, 2 Oct and 20 Oct 2024). The point is 1.5 m from tunnel way 1190621348, which existed on every date, and has full v0.3 windows.
  - **Open ramp about 158 m west (16 and 27 Oct 2024), held.** It rests on a Street View pin only and shares windows with the tunnel.
- **Count: 14 reviewed sites, 19 observations.**
- **Fold design: two pairs must share a fold.** Khoday shares a 64-cell window and block with Shivananda, as Kadubeesanahalli does with Panathur.
- **Inventory owner:** mark the ambiguous `khoday-underpass-2024-10-02` and `khoday-underpass-2024-10-20` rows as superseded by `khoday-ksr-railway-subway`.
