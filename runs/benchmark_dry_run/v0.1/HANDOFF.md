# Exploratory benchmark dry run v0.1

**29 November 2026 · Exploratory · Not a benchmark**

This run checks that the benchmark path works end to end on real data, on the citywide v0.3 stack and the reviewed inventory: candidate domain, background sampling, spatial folds, then logistic regression, Random Forest and XGBoost. **The metrics measure nothing about model skill.** There are 6 reviewed positive sites, so each evaluation fold has 2 positives and 6 backgrounds.

## Path

1. **Candidate domain** `roads30m-validv03-wards-nowater-v0` (529,765 cells): cells with valid v0.3 predictors that are:
   - inside the GBA 2025 ward union
   - not mapped water (`water_distance` > 0)
   - within 30 m of a road in the dated OSM snapshot (2021-01-01)

   Road proximity stands in for observation opportunity, because underpass flooding is reported from roads. Reporting density is not modelled.
2. **Background candidates:** 3,000 cells drawn at random (seed 42), at most one per 30 m cell.
3. **Matching strata:**
   - built-up class: low, mid or high thirds of `built_up`
   - road class: major or minor
   - catchment: one placeholder value, because there is no validated catchment layer (the flow bands failed validation)
4. **Folds:** three outer folds of two reviewed sites each, ordered west to east, plus two inner folds inside each outer training set. Every occupied 2 km block goes to the fold of its nearest seed site.
5. **Sampling:** the existing `scripts.sample_backgrounds`, with three backgrounds per positive (the plan allows one to three) and the default 100 m exclusion. Output: `sampling_manifest.parquet` (24,048 rows, `data_status: real`, `benchmark_status: incomplete`).
6. **Models:** trained on the eligible training rows of each outer fold, with fold-local median imputation:
   - logistic regression on the declared subset `elevation`, `slope`, `built_up`, `water_distance`
   - Random Forest with 400 trees, on all nine features
   - XGBoost with 200 trees, depth 3, on all nine features

   Every model reloads with identical scores.

## What the run showed

| Check | Result |
| --- | --- |
| Sampler accepts real sites, folds and strata | Yes |
| Matched-stratum shortfalls | None |
| 200 m cross-partition embargo conflicts | None |
| 64-cell window overlaps between partitions | **1**, in `fold_1` / `inner_1`, between two background candidates (`bg-0571-0797`, `bg-0522-0774`) |
| Evaluation rows per outer fold | 2 positives, 6 backgrounds |
| Average precision | 0.20–0.37, against a base rate of 0.25 |
| ROC-AUC | 0.00–0.58 |

**The scores are at chance.** With 2 positives per fold, a single ranking swap moves ROC-AUC by 0.08–0.17. These numbers must not appear in any report as model performance.

## Before a real benchmark

1. **Reviewed sites:** many more are needed. The plan targets at least 100 development positives and about 20–30 per validation fold.
2. **Comparison cohort:** real dry comparisons, or a declared positive-versus-background design with documented observation opportunity.
3. **Catchments:** a validated catchment field, or a documented replacement stratum.
4. **Window overlaps:** a rule for window overlaps between background candidates, for example excluding candidates whose 64-cell windows overlap across partitions.
5. **Frozen inputs:** freeze the feature set, stack version and sampling manifest, then run the paired comparison in `implementation.md` s6–7.

## Files and reproduction

`runs/benchmark_dry_run/v0.1/`:
- `sampler_input.json`
- `sampling_manifest.parquet` and `sampling_report.json`
- `oof_predictions_exploratory.parquet`
- `dry_run_report.json`

Reproduce from the project root (reading the roads from the OSM snapshot takes a few minutes):

```console
python -m scripts.benchmark_dry_run --stack runs/phase2/v0.3
```
