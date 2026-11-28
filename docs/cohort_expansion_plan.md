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
- **Codex second review of B complete.** [`claude_B_2026-11-29_reviewed.json`](../data/evidence/candidates/claude_B_2026-11-29_reviewed.json) records decisions for all 33 rows. Spice Garden remains on hold because the advisory gives no flood extent. The review flags duplicate context entries and records requiring source or schema corrections. B contributes zero proposed benchmark points at this review. C and E are awaiting delivery.
- Out-of-window holdout search results were discarded.

### 29 November 2026 · Claude Code: B, C and E ready for Codex's second review

| File | Workstream | Records | Proposed for review | Notes |
| --- | --- | ---: | ---: | --- |
| `data/evidence/candidates/claude_B_2026-11-29.json` | B · September 2022 news | 34 (14 places plus 20 area-list mentions) | 1 (`pending_geocode_review`) | 4 polygon-site candidates, 3 ambiguous geocodes, 3 excluded (lake overflow, or no flood word) |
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
