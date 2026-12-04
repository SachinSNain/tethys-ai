# Combined real and synthetic training

**Development run only.** If any dataset is synthetic, the run is marked **HYBRID**. Its scores and map are **not project results** and do not replace v2.1.

## How it works

| Part | Data used |
| --- | --- |
| **Training** | Real v2.1 rows (170 listed and 510 background in total, before the area split and purge), plus the added rows. Synthetic rows can never outnumber the real v2.1 rows |
| **Inputs** | Nine real inputs, plus drain distance, two rainfall inputs and low-point depth. The last four are synthetic until replaced. Logistic regression still uses its four v2.1 inputs |
| **Testing** | **Only** the real v2.1 listed and background rows, with the same six areas and 1.2 km purge. Background flood status is still unknown |
| **14 reviewed sites** | **Never trained on or scored here.** They only affect which nearby training rows are removed |
| **May 2025** | Never used. Dates after 30 April 2025 are refused |

Synthetic rows within 300 m of a real BBMP point, v2.1 background or reviewed site are removed. Reviewer answers and approvals are never made up.

**Compared on the same real test rows:**
1. Saved v2.1 results: real rows and nine real inputs.
2. Real rows with all 13 inputs, for the three simpler models.
3. Combined rows with all 13 inputs, for all five models.

**Be careful with any gain.** The synthetic pattern was written after the v2.1 results were seen, and it favours low and built-up land. A gain may come from that assumption, not new evidence. At real places, synthetic inputs do not show real conditions. The test areas have also been seen before. **Do not use HYBRID scores to choose a real model, input or dataset.**

## Run it

You need the private v2.1 data and map files from [START_HERE_v3.md](START_HERE_v3.md), plus the synthetic data from the [practice run](synthetic_dry_run.md).

```console
python -m scripts.test_hybrid_run
python -m scripts.hybrid_run --check
python -m scripts.hybrid_run
```

`--check` does not train. Results go to `runs/hybrid_run/v0.1/`. Location reviewers must not open them.

## Replace synthetic data with real data

Replace one **whole dataset** at a time. Replace rain gauges and daily rain together. Never mix real and synthetic rows in one file.

1. Check the source, dates, meaning, locations and reuse terms. Use `data_expansion_rules.md` for flood-place lists. **Accept or reject it without looking at model scores.**
2. Put the file in `data/raw/hybrid/`, which Git ignores. Do not put real data in `data/synthetic/`.
3. Give every row `data_status` = `REAL` and its own `record_id` that does not start with `SYN-`. Add these columns. Point data also needs `latitude` and `longitude` in WGS 84:

| Dataset | Columns or properties | Allowed dates |
| --- | --- | --- |
| `inspections` (H3, H4) | `site_id`, `event_id`, `event_date`, `flooded` (1 = seen flooded, 0 = checked and not flooded) | 2022-2024 |
| `listed_places` (M8) | `list_name`, `published_date` | 2010 to 30 April 2025 |
| `rain_gauges` and `rain_daily` (M1) | Gauges: `gauge_id`. Daily: `gauge_id`, `date`, `rain_mm` | 2010-2021 |
| `low_points` (M3) | `depth_m`, `observed_date` | 2000-2021 |
| `drains` (H5) | GeoJSON lines. Properties: `data_status`, `status` (`existing` or `proposed`) and `observed_date` | Only existing drains seen by 31 December 2021 are used |

Use `YYYY-MM-DD` for all dates. Drains must also pass every check in `drain_input_gate.md`.

4. Copy `configs/hybrid_run.json` to keep the old version. In the active file, use a new `version` and `output`, then fill in the dataset's acceptance record:

```json
"inspections": {
  "id": "H3+H4",
  "source": "real",
  "file": "inspections.csv",
  "sha256": "the file's SHA-256",
  "accepted_on": "YYYY-MM-DD",
  "accepted_by": "the person who checked it",
  "evidence": "where the evidence is saved",
  "reuse_terms": "what we may do with it"
}
```

For drains, add `"full_drain_gate_passed": true` only after that check really passes.

5. Run the tests and `--check`. Commit the settings, then train again. **The code stops if the record is incomplete, the file has changed, a date is not allowed or the data is not marked REAL.** It cannot prove that a source is genuine.
6. Keep every old result, and report every version. Do not choose a version because it scores higher.

**When all six training datasets are real,** the code stops until a v3.0 rules commit is recorded. Write and save those rules first, including label meanings, background changes, rainfall units and the fair comparison with v2.1. This code's way of combining labels is only for development, so update it if the v3.0 rules differ. Then train new models **using only real data**. Never continue from a synthetic or HYBRID model.

A dataset that never arrives must be **left out** of the real version. Its synthetic replacement must not stay in.

Well, recharge-site, drain-condition and ward-register data (H7, H8, M7 and M6) are handled by the separate [real ward evidence intake](ward_evidence_intake.md). It stages private evidence for ward reporting. Rankings remain pending the full evidence and review required by the project plan.
