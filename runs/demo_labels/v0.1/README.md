# Demonstration label set v0.1 (course demonstration only)

**This folder is not the project's flood inventory.** It combines real and synthetic labels so the full modelling pipeline can be demonstrated at a realistic size. Every row in `demo_labels.csv`, `.parquet` and `.geojson` carries a `label_tier` field saying where it came from.

## The three tiers

| Tier | Count | What it is | How to treat it |
| --- | ---: | --- | --- |
| `verified` | 14 | Dated (2022–2024) flood-report sites from `data/interim/flood_inventory.json`. The records list a 50 m limit, but Marathahalli's location is unclear. Review independence is not confirmed for every site, and some evidence is uncertain ([known limits](../../../docs/course_submission_scope.md)). `verified` is the saved field name, not a claim that every site was independently verified | Dated reports with known limits. Keep them separate from training labels and treat them as a small check |
| `official_list` | 388 | BBMP/KSRSAC flood-vulnerable (191), flood-prone (70) and low-lying (127) locations published on OpenCity (public domain) | Real but **undated**. Many name a whole layout or street, and the coordinates' accuracy is unknown. This is the kind of label most published Bengaluru studies use |
| `synthetic_derived` | 776 | **Synthetic.** Two points per official location, made by a fixed rule | Plausible ponding cells, **not observed floods**. Used only to add training volume |

**Synthetic rule:** within 150 m of each official point, take the two valid 30 m cells with the lowest 90 m topographic position index (the most locally sunken ground), at least 60 m apart. Each synthetic row records its parent official location (`parent_label_id`) and its distance from it (`offset_from_parent_m`).

## What the official lists show against the verified sites

- **Only 2 of the 388 official locations are within 100 m of a verified site, and 7 within 300 m.**
- The official lists mostly describe residential layouts and low-lying neighbourhoods. The verified sites are almost all road underpasses and railway underbridges.
- The two sources have little overlap. We have not tested whether they show different kinds of flooding.
- **Possible holdout information:** project notes date the flood-prone and low-lying uploads to July 2025. The flood-vulnerable list's version date is not confirmed. Do not use models trained on these labels for the May 2025 test.

## Rules for using this folder

1. Nothing here enters the benchmark inventory or the benchmark results.
2. In any table, map or slide, show the tier of the labels used. Mark synthetic labels as **SYNTHETIC**.
3. Keep results on the `verified` tier separate and state the limits above. They do not show citywide accuracy.
4. This is an old experiment. **Do not use its synthetic labels or model results in the final submission.**

## Reproduce

The three KML files must be downloaded by hand from [OpenCity](https://data.opencity.in/dataset/flooding-locations-in-bengaluru-urban), because the site blocks automated downloads. Save them as `data/raw/official_lists/flood_vulnerable.kml`, `flood_prone.kml` and `low_lying.kml`; their SHA-256 hashes are recorded in `summary.json`. Then run:

```console
python -m scripts.demo_labels
```
