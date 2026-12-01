# Can the 2021 OpenStreetMap drain layer be a model input?

**Limits set before measuring coverage.** This check uses no flood labels, sites or model scores. The earlier BBMP and background drain-overlap result was already known. It is not used to set or judge these limits.

Use all mapped rivers, streams, canals and drains in `runs/phase2/v0.3/drains_osm_snapshot.geojson` inside the project's wards. Each section is counted once, even where lines or wards overlap.

| Check | Limit to pass |
| --- | --- |
| Total length compared with the official BBMP primary and secondary drain total, if a primary source confirms that total | At least 80% |
| Lowest drain length per km² among the six test areas, compared with the city average | At least 50% |
| Wards (by number) with no mapped drain inside them or within 500 m | No more than 5% |

**All three must pass.** If the official total cannot be confirmed, the layer does not pass. Passing only means it can be tested in a later version. Total length does not show that the same drains were mapped, and OSM lines may include natural streams. Real drain length also varies between areas, so a failure means that coverage could not be shown to be even enough. It does not prove that the map is wrong. If it fails, keep the layer for reports only.
