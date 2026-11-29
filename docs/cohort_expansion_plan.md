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
- **E:** both raster bands matched the cached recomputation for both dates. All eight VV source grids aligned with v0.3. The review records the local timestamp and reported coverage corrections and keeps both rasters as provisional weak evidence. `manifest_reviewed.json` (Codex's review copy; never committed, so the corrections it records are not in the repository)
- **Review response on A and D:** A now uses the requested ASCII hyphen in HAL-Marathahalli. D's Geddalahalli report identifies the railway underbridge in the control-room waterlogging list. Claude's decision remains on hold pending a second read and confirmation of the uncertainty. [Readable article copy](https://www.newindianexpress.com/amp/story/cities/bengaluru/2024/Oct/16/65-mm-rain-batters-city)
- **Gate:** the reviewed count remains six. Marathahalli and Devinagar can raise it to eight if signed off, and Panathur adds one observation at an existing site. Workstream F awaits team sign-off.

### 29 November 2026 · Evidence follow-up and benchmark decision

- **F:** all three human-decision cells are blank in the local sign-off sheet and in the copy at `a523fbd`. The inventory merge, source registration, new eligibility audit and ward rebuild await recorded decisions.
- **Polygon sites:** no full-benchmark decision is recorded. The [design note](polygon_site_design.md) specifies edge distances, complete window ownership, interior sampling and point-only regression checks.
- **A follow-up:** `codex_A_2026-11-29_followup.json` (never committed; see the rebuild in the next status entry) stages 13 additional observations. Two point proposals are ready for second review. Salem Bridge (9 October 2023) could add one reviewed site. Panathur (12 August 2024) is a repeat. Both points are on valid v0.3 cells. Salem has 4,095 of 4,096 valid cells in its 64-cell input and Panathur has 4,088. Horamavu ORR has historical geometry and awaits same-date corroboration. Le Meridien has a police advisory, but its centre is masked in v0.3 and remains context.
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

