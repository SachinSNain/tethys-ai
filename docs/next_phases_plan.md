# TETHYS-AI next-phase work plan

**Started 29 November 2026 · Executed by the AI assistant · Follows `implementation.md` and the [end-to-end audit](end_to_end_audit.md)**

This plan covers work that can proceed without new human decisions, plus preparation for the items that need people. Each phase ends with checks, a short handoff note and one commit to `main`. The **Status** column is updated as work proceeds.

## Ground rules

- **Read-only inputs:**
  - The flood inventory (`data/interim/flood_inventory.json`) belongs to the inventory owner and is never edited. Geocode suggestions go to a separate file for human second review.
  - The delivered v0.2 stack, Landsat v0.1 products and ward v0.1 run stay unchanged. New work is written to new version folders.
- **Holdout:** the May 2025 holdout stays locked, and no May-dated evidence is used.
- **Frozen methods:** v0.3 reuses the v0.2 method and its preset validation rules unchanged. A band that fails a rule is left out, exactly as in v0.2.
- **Claims:** results from 6 reviewed sites are **exploratory**. No model metric is reported as performance. No accuracy is claimed without human labels.
- **Human-only work is not attempted:** the visual reviews, the 165 Landsat reference labels, the second review of geocodes, the RTX 4000 Ada run and the decision on the submission level.

## Phases

| # | Phase | What it delivers | Depends on | Status |
| --- | --- | --- | --- | --- |
| 1 | **Citywide predictor stack v0.3** | The v0.2 method on the full GBA ward extent (39.4 × 38.4 km, 1,312 × 1,280 cells): predictors, validity mask, manifest, gates and coverage for all 30 inventory observations. Reproduction command and QGIS checks. Agreement with v0.2 where the two overlap | Public inputs already used for v0.2 | Done: 1,312 × 1,280 cells, 99.8% valid, same nine bands; flow bands failed the frozen gates again; QGIS 115/115. [Notes](phase2_v03_handoff.md) |
| 2 | **Ward inputs on the v0.3 mask** | `runs/ward_analysis/v0.2` built with the existing ward builder on the citywide mask, so every ward gets predictor coverage. The app stays on v0.1 until the owner switches it | Phase 1 | Done: all 369 wards fully inside the extent, at least 94.4% valid coverage each. [Notes](phase2_v03_handoff.md#ward-inputs-on-the-citywide-mask) |
| 3 | **Ward historical change and RQ3 overlay preparation** | Area-weighted Landsat water and built-up change for each ward. Reviewed and provisional flood sites intersected with mapped former water (exact and within uncertainty) and with 25, 50 and 100 m buffers of dated OSM drains, with denominators. Labelled provisional until the reference labels exist | Landsat v0.1; inventory | Done: 0 of 6 reviewed sites overlap mapped former water or lie within 100 m of a mapped drain. [Notes](ward_change_v0.1.md) |
| 4 | **Exploratory real-data benchmark dry run** | A versioned candidate domain, real background candidates, spatial folds, a real sampling manifest through the existing sampler, and logistic regression, RF and XGBoost run end to end on real rows. Labelled exploratory: 6 positive sites cannot support any performance claim | Phase 1 | Done, exploratory: the path runs on real data; scores are at chance with 2 positives per fold. [Notes](benchmark_dry_run_v0.1.md) |
| 5 | **Groundwater regional evidence** | Evidence from the CGWB Bengaluru aquifer report already on disk: assessment units, categories and dates. Ward status becomes `regional_evidence` only where a unit can be mapped to wards; otherwise it stays `unknown`, with the reason recorded | Phase 2 | Done: all 369 wards `regional_evidence` (city GWRA 2024 unit, over-exploited); 149 wells, 2 years only. [Notes](groundwater_evidence_v0.1.md) |
| 6 | **Geocode candidates for pending observations** | Draft locations and uncertainty for observations waiting on geocodes, with sources, in a separate review file. The inventory is unchanged | none | Done as review aids: 174 BBMP flood-prone locations and a 20-observation worklist; no new geocodes drafted (needs source research and second review). [Notes](inventory_leads_v0.1.md) |
| 7 | **Integration and release hygiene** | A selective audit rerun, updated `implementation.md` status, handoff notes, and commits pushed to GitHub phase by phase | each phase | Done: audit extended to the new outputs; `implementation.md` updated; each phase pushed to GitHub |

## Still needs people

1. **Submission level:** decide between a full benchmark and the data-limited route (`implementation.md` s13).
2. **Human review:** the v0.2 and v0.3 water outlines, and blind labels for the 165 Landsat reference points.
3. **Geocode second review:** before any Phase 6 candidate enters the inventory.
4. **RTX 4000 Ada profiling:** commands are in `docs/phase2_gpu_report.md`.
5. **May 2025 holdout:** the steward provides the locked file after the model and reference raster are frozen.
