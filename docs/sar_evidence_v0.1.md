# Sentinel-1 event water evidence v0.1

**29 November 2026 · Weak labels only · Never reviewed sites, never predictors**

This is workstream E of the [cohort expansion plan](cohort_expansion_plan.md), following `implementation.md` s3.2. Each event scene is compared with the median of three earlier same-orbit dry references. The data is Sentinel-1A RTC gamma0 from Microsoft Planetary Computer (10 m, VV), summarised on the v0.3 30 m lattice.

| Event | Event scene | Dry references | Candidate new open water | Observable share |
| --- | --- | --- | ---: | ---: |
| Night of 4–5 Sep 2022 | 5 Sep 2022, 06:10 IST, relative orbit 165 | 7 Jul, 19 Jul and 12 Aug 2022 | 5,197 cells (4.7 km²) | 68% |
| 15 and 21–22 Oct 2024 | 24 Oct 2024, 06:10 IST, relative orbit 165 | 6, 18 and 30 Sep 2024 | 2,047 cells (1.8 km²) | 67% |

**Rules, fixed before any result was inspected:**
- **Candidate new open water:** event VV of -15 dB or lower, and a drop of at least 3 dB from the reference.
- **Permanent water:** reference VV of -15 dB or lower, or OSM water in v0.3.
- **Unknown visibility:** built-up fraction of 0.5 or more.
- **Minimum patch:** 3 cells.

## Finding: little value for urban flood labels

- **The verified September 2022 flooded complexes show no candidate open water.** These are Rainbow Drive, Sunny Brooks, DivyaSree 77 Place and Greenwood Regency, all confirmed by dated news. The pass came only hours after the storm. Their cells are dense built-up (unknown visibility), observable without change, or brightened.
- **Urban brightening is not flood-specific.** A rise of 3 dB or more appears across almost every built-up area, not just the flooded complexes (154,000 cells in 2022), so it is kept only as an ambiguous class.
- **The candidate open water** forms 337 small patches (median 7 cells). Only 14% lie within 300 m of mapped water, and a few sit at the Varthur lake fringe. They could be flooded open ground or false positives, and none has been reviewed.

At 30 m, radar cannot see street-level or complex-level flooding in Bengaluru's built-up areas. The plan anticipates this urban limitation. These layers therefore add no reviewed sites. They remain available as observation-coverage and weak-label layers for a declared experiment, and for a reviewer to check against news locations.

## Files and reproduction

`runs/sar_evidence/v0.1/`:
- `sar_evidence_20220905.tif` and `sar_evidence_20241024.tif`. Band 1 is the class: 0 observable, no change; 1 candidate new open water; 2 permanent water; 3 urban brightening; 4 unknown visibility. Band 2 is the share of 10 m cells with candidate water.
- `manifest.json`: scene IDs, timestamps and class counts.
- `review_mahadevapura_20220905.png`: review map.

Reproduce from the project root:

```console
python -m scripts.sar_flood_evidence
```

The scene clips are cached in `data/raw/sar/`. Access tokens are never written to disk.
