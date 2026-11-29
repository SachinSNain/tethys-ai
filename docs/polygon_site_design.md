# Polygon flood sites: design and checks

**29 November 2026 · Implements `implementation.md` s3.3 for mapped outlines · Point rules unchanged**

Most dated 2022–2024 reports name a gated complex or layout, not a point within 50 m. `implementation.md` s3.3 allows these as polygon sites with capped interior cells. Until now the audit and sampler accepted points only. This note fixes the rules, and the code now applies them in [`scripts/site_geometry.py`](../scripts/site_geometry.py), [`scripts/audit_benchmark.py`](../scripts/audit_benchmark.py) and [`scripts/sample_backgrounds.py`](../scripts/sample_backgrounds.py).

**Polygon support adds no reviewed sites by itself.** Each outline still needs dated pluvial evidence, two agent reviews and a human sign-off. In Codex's review of the B file, the four candidate complexes remain context-only or excluded for evidence reasons (mechanism, single resident source, no stated flooding).

## Inventory schema

A polygon observation opts in with `"geometry_type": "polygon"`. Rows without it follow the point rules exactly as before.

| Field | Meaning |
| --- | --- |
| `polygon_lonlat` | GeoJSON Polygon in EPSG:4326, from an event-period source such as a dated OSM outline |
| `positional_uncertainty_m` | Edge uncertainty: how far the reported water may lie outside the outline, or the outline from the ground |
| `longitude`, `latitude` | Optional; the audit uses the outline's representative point |
| `location_source_id`, `location_source_version` | As for points |

The sampler takes the same outline projected to EPSG:32643 as `"polygon": [[x, y], ...]` with `uncertainty_m`.

## Rules

| Rule | Value | Why |
| --- | --- | --- |
| Area cap | 25 ha (250,000 m²) | A complex or layout, not a neighbourhood. Coarse neighbourhood reports stay context (s3.1) |
| Edge uncertainty cap | 50 m | The same limit as points |
| Support cells | Positive-area overlap with the outline grown by the edge uncertainty | The circle rule for points, generalised. Used for leakage checks and window ownership |
| Window ownership | Every 32- and 64-cell window owning any support cell | No part of the site's footprint can sit in another partition's input |
| Evaluation cells | Cell centres inside the outline (the representative-point cell if none) | The site score is the median valid score over these cells (s3.3) |
| Interior training cells | Centres inside the outline shrunk by the edge uncertainty, on even global rows and columns (60 m spacing), at most 16, thinned to every k-th cell in row-major order | Capped and spaced so one large site cannot dominate. The global sub-lattice makes the choice independent of the tile |
| Training weights | Equal, summing to 1 per site | Site-normalised weights (s3.3) |
| No interior | Empty after shrinking: the site supplies no training cells | Reported in the audit. It can still be evaluated |
| Distances | Edge to edge, minus both uncertainties | Embargo (200 m) and background exclusion (100 m) use the outline, not the centre |
| Blocks and folds | Block of the representative point. Every 2 km block the grown outline reaches must be unassigned or in the same fold | The sampler stops with a "crosses folds" error so the fold designer merges blocks or reserves the site (s5.1) |

## Provisional fold and mask checks

Run the audit with `--report-fold-groups --valid-context` and the aligned v0.3 mask to see the proposed spatial groups and coverage eligibility. Groups connect sites through shared 2 km blocks, positive support conflicts or overlapping 32- or 64-cell inputs. Keep every connected group in the same fold in both levels of evaluation. Use `--enforce-positive-fold-groups` on the sampler to reject an outer or inner fold design that separates conflicting positive supports. The sampler still checks polygon block assignments.

The coverage rule requires valid predictor data at a point centre, or at one or more evaluation cells of a polygon. Every full owning window for the selected patch size must have at least 98% valid cells, including the halo. Calculate eligibility from the predictor mask before fitting or scoring. The central-crop runner imputes missing context using the training transform and keeps masked cells out of the scores. Use the same site eligibility for the models being compared. The audit still reports full-window coverage as well. Review this proposal at benchmark freeze.

## Checks

- **Point regression:**
  - The new audit code on the pre-merge inventory reproduces the old audit output byte for byte.
  - The sampler fixture manifest and report are byte-identical, and the manifest hash matches the committed `runs/benchmark_fixture` hash.
  - `test_window_lattice` and `test_background_sampling` pass unchanged.
  - Polygon settings appear in a report only when a polygon site is present.
- **Known answers** in [`scripts/test_polygon_sites.py`](../scripts/test_polygon_sites.py), on a 300 m square on cell edges:

  | Check | Expected result |
  | --- | --- |
  | Support cells | 100, or 144 with a 30 m edge |
  | Evaluation cells | 100 |
  | Interior cells (30 m edge) | 16, on rows and columns 12–18 |
  | Interior cells (150 m edge) | none |
  | Same cells from a shifted tile | yes |
  | Edge separation from a point | 60 m |
  | Size and edge gates | enforced |
  | Background inside the edge exclusion | excluded |
  | Polygon crossing two folds | stops with "crosses folds" |
  | Oversized reviewed polygon | fails the audit |
  | Oversized context-only polygon | reported with its reason |

- **Additional fixtures** cover polygon-to-point and polygon-to-polygon distances just below, at and above 200 m. They also cover containment, holes in the cell sets, full-window overlap, invalid rings, mask coverage and the weight sum after changing the cell cap. A held-out polygon can move while training rows, weights and the fitted scaler remain identical. The opt-in evaluation background filter uses the same polygon distances and full windows as the split checks.

## The B-file outlines on the v0.3 grid

A 30 m edge uncertainty is assumed below. These outlines were run as context-only rows; the inventory is unchanged.

| Outline | Area | Support cells | Evaluation cells | Training cells | Blocks |
| --- | ---: | ---: | ---: | ---: | --- |
| DivyaSree 77 Place | 3.1 ha | 88 | 32 | 2 | 1 |
| Greenwood Regency | 4.7 ha | 136 | 50 | 1 | 1 |
| Rainbow Drive Layout | 15.5 ha | 291 | 171 | 14 | 2 |
| Sunny Brooks | 20.7 ha | 376 | 235 | 12 | 2 |

Rainbow Drive and Sunny Brooks lie within 200 m of each other, so a fold design must keep them together. All four fit under the caps.

## Reproduce

```console
python -m scripts.test_polygon_sites
python -m scripts.test_window_lattice
python -m scripts.test_background_sampling
```

Reproduce the saved opt-in dry-run sampling output from its original point input with a separate output directory.

```console
python -m scripts.sample_backgrounds --input runs/benchmark_dry_run/v0.1/sampler_input.json --output-dir temp_sampling --ratio 3 --separate-evaluation-backgrounds
```
