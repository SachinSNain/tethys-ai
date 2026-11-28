# Ward historical change and RQ3 overlay v0.1

**29 November 2026 · Provisional · Not accuracy assessed**

These tables carry the Landsat change maps (`runs/historical_change/v0.1`) to the 369 GBA 2025 wards and to the flood inventory. They follow `implementation.md` s9.5–9.6 and s10.1. They inherit the Landsat products' status: they describe **mapped dry-season open water and built-up cover** and have no accuracy assessment yet. "Former open water" means mapped loss of persistent open water. It can include weed-covered lakes, and it is not lake loss or encroachment.

## Ward table

`ward_change.csv` and `ward_change.parquet` hold one row per ward, joined on `ward_key`:
- **Coverage:** ward area, Landsat common valid area and its share of the ward.
- **Change classes:** area of each water change class and built-up change class.
- **Epoch areas:** persistent open water and persistent built-up in each period, with built-up as a share of valid land.
- **Former water:** mapped former open water, plus "possible former water" (intermittent in 1988–1992, absent in 2023–2025).

**Method:** areas use the exact fractional overlap of each 30 m Landsat cell with the ward polygon, computed from 10 × 10 subcells per cell. Ward geometries are the repaired polygons from the ward v0.1 run.

**Checks:**
- All 369 wards lie inside the Landsat grid and the common valid footprint.
- For fully covered wards, the area from cell fractions matches the polygon area within 0.11%.
- Water classes and built-up classes each sum to the ward's valid area.

## RQ3 overlay preparation

`site_overlay.csv` has one row per inventory site, and `overlay_summary.json` gives the counts with their denominators:
- **Exact:** the cell containing a reported point is former water, or the point lies within the drain buffer.
- **Possible:** any cell touched by the location-uncertainty circle is former water, or the circle reaches the buffer.

| Cohort | Sites | With valid change support (denominator) | Former open water, exact | Former open water, possible |
| --- | ---: | ---: | ---: | ---: |
| Reviewed positive sites | 6 | 6 | 0 | 0 |
| All inventory sites (includes unreviewed leads) | 23 | 12 | 0 | 0 |

- **Excluded sites:** 11 of the 23 have withheld or unresolved geocodes.
- **Possible former water:** one lead site's uncertainty circle touches "possible former water" (historical intermittent water).
- **Chance level:** mapped former open water covers 0.58% of the common valid footprint, so six random points would be expected to hit it about 0.03 times.

**Interpretation:** the six reviewed sites are all road or railway underpasses, so zero overlap is unsurprising. This cohort cannot answer RQ3 either way.

**Drain buffers:** the drain layer is the 628 surface drain, stream, canal and river lines in the dated OSM snapshot (2021-01-01), taken from the citywide v0.3 stack. OSM drain completeness is unverified, so this is a sensitivity layer (`implementation.md` s2), not the municipal network.

| Buffer | Share of the common valid footprint | Reviewed sites within, exact / possible (of 6) | All geocoded sites within, exact / possible (of 12) |
| --- | ---: | --- | --- |
| 25 m | 2.0% | 0 / 0 | 0 / 1 |
| 50 m | 4.0% | 0 / 0 | 0 / 2 |
| 100 m | 7.9% | 0 / 0 | 2 / 4 |

**Former water and drains together:** no site is both near mapped former water and near a drain. The both, one or neither counts by buffer are in `overlay_summary.json`. At the 100 m buffer's area share, about 0.5 of 6 randomly placed sites would be expected within 100 m.

## Still needed for RQ3

1. **Blind labels** for the 165 Landsat reference points, then accuracy, before any overlap rate is reported as a finding.
2. **More reviewed sites:** the plan's denominator is all unique eligible sites with valid change coverage, currently 6.
3. **Context comparison (s9.6):** compare against matched locations with similar catchment, built-up setting and reporting opportunity, or keep using the area fractions above.

## Reproduce

From the project root:

```console
python -m scripts.ward_change_summary --drains runs/phase2/v0.3/drains_osm_snapshot.geojson
```
