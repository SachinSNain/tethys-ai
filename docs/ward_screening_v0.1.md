# Ward screening v0.1: rules

**Rules committed before high-susceptibility population or screening results were calculated.** The v2.1 ward susceptibility table already existed.

This supports RQ4. It suggests where to look first. **It is not a flood forecast, a risk score, or a drain-cleaning or recharge ranking.**

## Measures
- **High-class share:** the share of a ward's scored cells in the v2.1 high class. This class is the top 10% of scored ward cells in the city, so it is relative.
- **Residents in high-class areas:** WorldPop 2025 residents, split by area overlap between each native population cell and the high-class map cells. This assumes people are spread evenly within each population cell. It estimates where people live, not how many people would be flooded.
- **Coverage:** a ward is eligible only if at least 70% of its area is in the map extent, at least 70% is scored, and it has population data.

## Screening order
Each eligible ward gets a percentile for both measures. The screening score is their equally weighted average. Larger wards can have more exposed residents, so the two measures are also shown separately.

**Sensitivity:** repeat with the high-class weight at 0.25, 0.375, 0.5, 0.625 and 0.75. Report each ward's best and worst rank, and whether it is always in the top quarter. This does not test whether these measures are the right ones.

## Groundwater and RQ4
A ward meets the project's dual-stress definition if its high-class share is in the top quarter of eligible wards and its groundwater unit is officially Critical or Over-exploited. **Every ward uses the same city-wide GWRA 2024 result.** Groundwater therefore cannot separate wards and is not in the screening score. The count must always be shown with the number of wards that have direct groundwater evidence, currently zero. It is not a count of wards with locally confirmed groundwater stress.

## Not ranked
- **Drain cleaning:** the plan also needs dated drain sections, repeat flooding and condition data. Every ward is marked `needs_drain_evidence`.
- **Recharge:** this needs suitable sites, aquifer evidence, runoff and water-quality checks. Every ward is marked `needs_site_evidence`.

## Checks
- The WorldPop file must match the hash recorded for the existing ward data.
- Recalculated ward populations must match the saved values to within 0.001 people.
- High-class residents cannot exceed the ward's population.
- Ward totals must match a separate calculation for all high-class areas in the wards combined.

```console
python -m scripts.test_ward_screening
python -m scripts.ward_screening --population data/raw/population/ind_pop_2025_CN_100m_R2025A_v1.tif
```

The susceptibility model is provisional until the location audit is complete. Location reviewers must not open the results before they finish.
