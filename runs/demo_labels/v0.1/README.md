# Demonstration label set v0.1 (course demonstration only)

**This folder is not the project's flood inventory.** It combines real and synthetic labels so the full modelling pipeline can be demonstrated at a realistic size. Every row in `demo_labels.csv`, `.parquet` and `.geojson` carries a `label_tier` field saying where it came from.

## The three tiers

| Tier | Count | What it is | How to treat it |
| --- | ---: | --- | --- |
| `verified` | 14 | The project's reviewed flood sites. Each is dated (2022–2024), located within 50 m using the map as it stood on the flood date, checked by two independent reviewers and signed off. Source: `data/interim/flood_inventory.json` | Real, dated observations. **Use these to test the models** |
| `official_list` | 388 | BBMP/KSRSAC flood-vulnerable (191), flood-prone (70) and low-lying (127) locations published on OpenCity (public domain) | Real but **undated**. Many name a whole layout or street, and the coordinates' accuracy is unknown. This is the kind of label most published Bengaluru studies use |
| `synthetic_derived` | 776 | **Synthetic.** Two points per official location, made by a fixed rule | Plausible ponding cells, **not observed floods**. Used only to add training volume |

**Synthetic rule:** within 150 m of each official point, take the two valid 30 m cells with the lowest 90 m topographic position index (the most locally sunken ground), at least 60 m apart. Each synthetic row records its parent official location (`parent_label_id`) and its distance from it (`offset_from_parent_m`).

## What the official lists show against the verified sites

- **Only 2 of the 388 official locations are within 100 m of a verified site, and 7 within 300 m.**
- The official lists mostly describe residential layouts and low-lying neighbourhoods. The verified sites are almost all road underpasses and railway underbridges.
- So the two sources capture largely different kinds of flooding. That is worth knowing before training on one and testing on the other.

## Rules for using this folder

1. Nothing here enters the benchmark inventory or the benchmark results.
2. In any table, map or slide, show the tier of the labels used. Mark synthetic labels as **SYNTHETIC**.
3. Report model results on the `verified` tier separately, and treat those as the honest figure.

## Reproduce

The three KML files must be downloaded by hand from [OpenCity](https://data.opencity.in/dataset/flooding-locations-in-bengaluru-urban), because the site blocks automated downloads. Save them as `data/raw/official_lists/flood_vulnerable.kml`, `flood_prone.kml` and `low_lying.kml`; their SHA-256 hashes are recorded in `summary.json`. Then run:

```console
python -m scripts.demo_labels
```
