# Inventory review aids v0.1

**29 November 2026 · For the inventory owner · The flood inventory is unchanged**

Two files support the next inventory review. Neither changes any observation's status, and neither is benchmark evidence.

## BBMP frequently flood-prone locations

`runs/inventory_leads/v0.1/bbmp_flood_prone_locations.csv` holds 174 locations from Annexure 15 of the CGWB Bengaluru aquifer report (PDF pages 219–225), credited there to BBMP.

- **Content:** each row has the report's ward number (older BBMP 198-ward scheme), ward name, zone and place description. All 174 rows and zones parsed.
- **Undated:** these are official hotspot leads, not dated events. Under `implementation.md` s3.1 they belong in the mapped inventory and the overlay analysis, and they can support a site's identity. They cannot create a development positive.
- **Not geocoded:** ward numbers use the old scheme, so they are not joined to GBA 2025 wards.

## Pending geocode worklist

`runs/inventory_leads/v0.1/pending_geocode_worklist.csv` lists the 20 observations still waiting:

| Status | Observations | Next step |
| --- | ---: | --- |
| `ambiguous_geocode` | 13 | Choose between mapped candidates, or find a report that locates the water |
| `pending_geocode_review` | 5 | Second review of the proposed point and its uncertainty |
| `pending_event_corroboration` | 2 | Find a second dated source |

**BBMP name matches:** 9 observations share a place-name word with at least one BBMP entry (column `bbmp_list_name_matches`). Some matches are useful, others are coincidental:

| Observation | BBMP entry | Value |
| --- | --- | --- |
| Geddalahalli railway underbridge (2022 and 2024) | #70, "Hennur main, Geddalahalli railway gate" | Supports the site's identity |
| Bellandur up-ramp | #30, "On the IRR near Dell company" (Bellandur) | Possible match |
| Khoday underpass | Commissariat Road and Yeshwanthpur entries | Shared words only; not a match |

Matching uses shared words of four letters or more, with common road words removed. It is a prompt for a reviewer, not a geocode.

## Reproduce

From the project root:

```console
python -m scripts.inventory_leads
```
