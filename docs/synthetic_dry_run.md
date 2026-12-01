# Synthetic practice run

**SYNTHETIC: this is a code test, not flood evidence.** It runs the pipeline on made-up data while the real data requests are sent.

> **Never use these scores, maps or rankings as project results.** The code creates the flood labels from a pattern we planted. A good score only means a model found that pattern. It says nothing about flooding in Bengaluru, and does not improve or replace v2.1.

## What is real and what is made up

| Real | Made up |
| --- | --- |
| The nine base map inputs, 30 m grid, wards, roads and ward populations | All flood labels, plus the Step 2 datasets below |

It does not read BBMP places, the 14 reviewed sites or May 2025 records. Synthetic places are put on the real map grid, so one could be near a real place by chance. **That does not mean anything happened there.**

| ID | Made-up dataset |
| --- | --- |
| H3, H4 | Sites checked in made-up events. A site is "flooded" if it flooded in any check, or "not flooded" if it never did |
| H5 | Randomly drawn drains, including planned and later drains that the code must remove |
| H7, H8 | Well depths, and possible recharge sites |
| M1, M3 | Rain gauges with daily rain, and low points |
| M6, M7 | A ward register with planted errors, and drain condition. The register is **not** an official boundary file |
| M8 | Place lists with repeats. They are only added to a separate training comparison |

**Not made:** reviewer answers for H1 or H6, approvals, or May 2025 records. Synthetic answers cannot replace any of them. The locked test file uses generic events and only tests the freeze-and-test code. **M2, M4 and M5 are not part of Step 2, so they are not included.**

## Run it

The base map and road files from [START_HERE_v3.md](START_HERE_v3.md) must be in place.

```console
python -m scripts.synthetic_dry_run generate
python -m scripts.synthetic_dry_run check
python -m scripts.test_synthetic_dry_run
python -m scripts.synthetic_dry_run train
python -m scripts.synthetic_dry_run products
python -m scripts.synthetic_dry_run final-test
```

| Stage | What it does |
| --- | --- |
| `generate` | Makes the files in `data/synthetic/v0.1/` using a fixed seed |
| `check` | Rejects planted errors, proposed or later drains, and repeated places. Holds wards that do not match |
| `train` | Trains and tests five models on separate areas, with a 1.2 km gap. It also shuffles the labels for the three simpler models to look for leaks, then makes a practice map |
| `products` | Makes practice results for groundwater, drains, recharge sites and wards. Missing required data gives `needs_data` or `needs_field_review`, never a better rank |
| `final-test` | Records hashes of the settings, code, data, map and results, then opens the synthetic holdout once |

Outputs are in `runs/synthetic_dry_run/v0.1/`. After the freeze, use a new version and new folders for any change. **The real app and v2.1 pipeline do not use these files.**

## Using real data later

1. **Do not put real data in `data/synthetic/`**, and do not just change its label.
2. Check each real file using `data_expansion_rules.md` and the plan in `datasets_availability.md`. This practice run checks basic errors. It **cannot** check real sources, dates, permissions or location accuracy.
3. Replace the made-up locations, columns and units with the real formats. Set the real limits before any model run. These practice settings are not evidence for the limits.
4. Save the v3.0 rules, then rerun everything on real data. **Do not reuse models trained on synthetic data.** Do not use practice scores to choose a real model, input or setting.
5. Do the human checks, then freeze the real pipeline. Only the steward may run the real May 2025 test.
