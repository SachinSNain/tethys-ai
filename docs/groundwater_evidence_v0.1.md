# Ward groundwater evidence v0.1

**29 November 2026 · Provisional · Source `cgwb_bengaluru_aquifer`**

Every one of the 369 GBA 2025 wards now has groundwater status **`regional_evidence`** instead of `unknown`. The evidence comes from the CGWB *Aquifer Management Plan of Bengaluru City, Karnataka* (NAQUIM 2.0, AAP 2023-24 and 2024-25, published 2025). No ward reaches `direct_observations`.

## Assessment unit

The report gives one city-wide result from the Karnataka Dynamic Ground Water Resources Assessment 2024 (GWRA 2024), for Bengaluru city (the BBMP area, about 711 km²):

| Measure | Value | PDF pages |
| --- | --- | --- |
| Stage of groundwater extraction | 242.08% | 11, 14, 130 |
| Category | Over-exploited | 11, 130 |
| Annual recharge | 91.89 MCM | 14, 130 |
| Annual extraction | 200.21 MCM | 14, 130 |

The ward polygons cover 716.4 km², 0.8% more than the unit's stated area. The unit boundary isn't published with the report, so fringe wards are assumed to lie inside it. Every ward row carries `groundwater_unit_id = cgwb_gwra2024_bengaluru_city`, so the shared regional evidence can be traced to one source (`implementation.md` s10.1).

## Wells

Annexures 4–6 list 149 wells with coordinates:
- 17 dug wells with May and November readings for 2023 and 2024
- 41 borewells or piezometers for 2023
- 91 borewells or piezometers for 2024 (the table has 92 rows; one row's coordinates did not parse)

Of these wells, 142 fall inside exactly one ward and 7 lie outside the ward layer. In all, 98 wards contain at least one well:

| Wells in ward | Wards |
| ---: | ---: |
| 0 | 271 |
| 1 | 65 |
| 2 | 24 |
| 3 | 7 |
| 4 | 2 |

The plan's screening minimum for ward-level direct observations is two wells and three comparable years. The tables cover two years, so the wells are recorded as supporting data with `insufficient_years`. Four coordinate pairs are shared by two differently named stations, and they are listed in the manifest.

## Not used

- **Named ward lists:** Table 10 (wards vulnerable to groundwater scarcity) and Annexure 16 (wards prioritised for recharge) use the older BBMP ward scheme. `implementation.md` s2 forbids joining wards by name, so they are cited but not joined.
- **Dual-stress count (RQ4):** this still needs ward susceptibility, which does not exist yet.

## Files

`runs/groundwater/v0.1/`:
- `ward_groundwater.csv` and `ward_groundwater.parquet`: one row per ward, joined on `ward_key`
- `wells_annex_4_6.csv`: the extracted wells
- `manifest.json`: checksums and page references

Reproduce from the project root:

```console
python -m scripts.groundwater_evidence
```

The ward app still reads its own ward table, so the app owner decides when to show this status.
