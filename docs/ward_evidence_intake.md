# Real ward evidence intake

This local workflow stages evidence from H7, H8, M7 and M6 for ward reporting. It uses the real v0.3 ward IDs and keeps the staged report private and provisional. The dashboard and PDFs still read the saved ward runs. The intake has no training or ranking step.

## Prepare an accepted version

1. A person checks the source, dates, coverage, units, join keys and reuse terms. Keep their approval and the original source files in private storage. Exclude all material from the locked test.
2. Put the normalised inputs and `acceptance.json` in a new Git-ignored folder at `data/raw/ward_reporting/<version>/`. Record acceptance and the SHA-256 of each normalised file. You can include any accepted subset.
3. Check and stage the version from the repository root.

```console
python -m scripts.ward_evidence <version> --check
python -m scripts.ward_evidence <version>
python -m scripts.test_ward_evidence
```

The second command creates `ward_evidence.json` in the same private folder. Use a new version for corrections. The command refuses to overwrite a staged report. The test command uses isolated code fixtures.

The acceptance JSON contains `version` (integer `1`) and `datasets` (object keyed by `H7`, `H8`, `M7` or `M6`). Each dataset record requires these fields.

| Field | Value |
| --- | --- |
| `file` | The dataset's fixed filename below |
| `source` | `real` |
| `sha256` | Lowercase SHA-256 of the input bytes |
| `accepted_on` | Date of acceptance in `YYYY-MM-DD` |
| `accepted_by`, `evidence`, `reuse_terms`, `coverage_description` | Reviewer, private evidence reference, allowed uses and known coverage limits |
| `excludes_locked_flood_data` | `true`, after the reviewer confirms it |

## Input schemas and checks

Every CSV row includes `data_status` (`REAL`), `ward_key` (`corporation_id:ward_id`) and `observed_date` (`YYYY-MM-DD`). Use UTF-8 with a header. Dates must be no later than acceptance. Keep points in 2D WGS84 longitude and latitude.

| Dataset | Extra fields and gate |
| --- | --- |
| **H7** `groundwater.csv` | `well_id`, `longitude`, `latitude`, `well_type`, `season` and `depth_m_below_ground`. Use consistent well locations and types. `season` is `dry`, `pre_monsoon`, `monsoon` or `post_monsoon`. At least two wells at different locations need three common observation years in the same season and well type for `direct_observations`. The report leaves ward groundwater stress unknown. |
| **H8** `recharge.csv` | `site_id`, `longitude`, `latitude`, `land_access`, `aquifer`, `soil`, `runoff`, `water_quality`, `contamination`, `qualified_review`. Use `pass`, `fail` or `unknown` for each check. A passing candidate requires every check to pass in the latest review. |
| **M7** `drain_condition.csv` | `segment_id`, `asset_type` (`existing_stormwater_drain`), `condition_assessment` (`clear`, `partly_blocked`, `blocked`, `damaged` or `unknown`). Use source-confirmed segments with stable ward assignments. Split cross-ward assets with traceable segment IDs during preparation. The report counts a segment once using its latest assessment. |
| **M6** `wards.geojson` | WGS84 GeoJSON FeatureCollection of valid Polygon or MultiPolygon geometries. Each feature has `ward_key`, `official_name`, `effective_date` and `data_status` (`REAL`). The current v0.3 key set must match. Each polygon must overlap its corresponding reference ward. Positive overlaps beyond small geometry precision slivers fail. The report records intersection over union for manual comparison. A change to the ward cohort requires a separately reviewed crosswalk and new ward outputs. |

The command checks hashes, dates, schema, source declarations, stable IDs and point-to-ward assignments. The reviewer establishes actual provenance, permissions and comparability. Only coverage and evidence states go into the staged report. A zero count covers the supplied records and can reflect a coverage gap. Missing H8 or M7 data produce null counts.

| When evidence is incomplete | Reporting fallback |
| --- | --- |
| H7 lacks qualifying observations | Keep the city-wide GWRA result and identify insufficient local coverage. |
| H8 only covers some sites or checks | Keep `needs_site_evidence`. Candidate counts are for follow-up. |
| M7 lacks the network, recurrence, exposure or scoring evidence needed by the plan | Keep `needs_drain_evidence`. Condition counts are for follow-up. |
| M6 is missing | Use the provisional GBA 2025 mirror for the joins. |

Publish a new ward run only after review and reconciliation against the earlier ward outputs. Any change to boundaries requires rerunning the affected ward joins, including coverage and population. Follow the [ward screening rules](ward_screening_v0.1.md) and [implementation plan](../implementation.md) for later intervention analysis. No accepted replacement file was present for this implementation, so there is no new ward evidence result.
