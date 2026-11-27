# Phase 2 predictor tile handoff

**27 November 2026 · Provisional · Benchmark cohort still under review**

One 12-band, 30 m predictor tile over Bellandur and Mahadevapura, with its valid-pixel mask and ordered feature manifest. It is ready for interface work and GIS review. It is not a frozen feature stack. **`water_distance` failed the first visual check and should not be used for modelling until its water source is replaced.** No flood labels or May 2025 outcomes were used to build it. The model checks used seeded random weights and a scaler fitted on this tile, so they say nothing about skill.

## Files

| File | Contents |
| --- | --- |
| `predictors_30m.tif` | 12 Float32 bands, NoData -9999, cloud-optimized GeoTIFF |
| `valid_mask_30m.tif` | 1 = all predictors present (27,880 of 27,889 pixels). Predictor validity only |
| `feature_manifest.json` | Band order, units, definitions, dates, resampling, checksums, Sentinel-2 scene list |
| `grid.json` | EPSG:32643, 167 × 167, transform `[30, 0, 788280, 0, -30, 1433430]` |
| `qa_30m.tif` | Mean clear Sentinel-2 observations, cut-off catchment flag, local channel flag |
| `phase2_tile_check.qgz`, `pilot_points.geojson` | QGIS 3.44 project with relative paths |

Band order: `elevation, slope, tpi_90m, tpi_300m, twi, log_flow, hand, ndvi, ndbi, mndwi, built_up, water_distance`.

## Substitutes and omissions

Earth Engine was not used. All inputs are public downloads, listed in `configs/sources.csv`.

| Item | What this tile uses |
| --- | --- |
| Terrain | Copernicus GLO-30 Public 2021 (surface model, acquired 2010–2015 per mission documentation) |
| `ndvi`, `ndbi`, `mndwi` | 54 Sentinel-2 L2A scenes, January–March 2019–2021, 2019-01-04 to 2021-03-29. SCL classes 4–6, at least 5 clear observations, 10 m median. No cloud-edge dilation. The 9 NoData pixels fail the clear-data rule |
| `built_up` | ESA WorldCover 2021 built class fraction, in place of Dynamic World |
| `hand`, `twi`, `log_flow` | Local priority-flood and D8 routing with a 15 km halo, in place of MERIT or QGIS/GRASS routing. Channel threshold 0.25 km², slope floor 0.001 |
| `water_distance` | JRC surface water 1984–2021, occurrence ≥ 50%. No drains |
| Not included | Former-water predictor (freeze decision open), drain distance or density, rainfall climatology |

The Sentinel-2 catalogue marks reprocessed scenes `boa_offset_applied` while still listing a -0.1 offset. Sampled pixels had near-infrared values down to 1, which indicates the offset is already removed, so only the 0.0001 scale is applied.

## Verification

| Check | Result |
| --- | --- |
| QGIS 3.44.15, headless | 100/100 passed: checksums, CRS, extent, transform, 30 m pixels, band order, date tags no later than 2021-12-31, Float32, NoData value and counts, statistics excluding NoData, mask agreement, two point lookups, project save |
| QGIS visual check, first pass | Overlays rendered in QGIS over current OpenStreetMap and inspected by the AI assistant that built the tile. Alignment looks consistent. `water_distance` water cells and local channels have problems, described below. **Human review pending** |
| Pilot comparison | At both Ecospace points, elevation differs by under 0.001 m and slope by under 0.0003° |
| Feature order | Both model paths match the tile. Reordered names are rejected. U-Net hydrology channels are `hand` (6), `twi` (4), `water_distance` (11), zero-based |
| U-Net windows, 32 and 64 cells | Anchored to the grid lattice. Every cell has one owning window. A re-cropped tile gave identical scores for shared interior windows |
| NoData | In an in-memory copy with an injected hole, neither model scored invalid pixels |
| Terrain functions | Known-answer checks pass (`scripts/test_terrain.py`) |

The QGIS date check confirms that the dates stored in the file match the manifest and fall before the cutoff. The scene-level evidence is the scene list in the manifest.

## Visual check, first pass

Images are `qgis_visual_*.png`, in `reports/` in the package. The basemap is current OpenStreetMap, so differences can reflect changes after 2021. This was a visual comparison without measured offsets.

| Layer | What the overlay shows |
| --- | --- |
| Alignment | Built-up gaps and MNDWI water fall within or along mapped lake and land features, with no obvious shift. Both pilot points sit on Outer Ring Road by Ecospace |
| Water used by `water_distance` | **Fails.** It covers only a central part of mapped Bellandur Lake and a small pond east of Ecospace, plus a few cells at Kaikondrahalli. Saul Kere, Doddakannelli and several other mapped water bodies have no water cells |
| MNDWI > 0 | Picks up parts of more lakes, including Kaikondrahalli, Saul Kere and Doddakannelli, but not their full mapped extents. Not a replacement for lake outlines |
| Local channels | **Needs work.** Straight parallel lines cross Bellandur Lake. A channel also runs along Outer Ring Road near the pilot points, which needs checking against mapped drains because the elevation model includes structures |
| `built_up` | Broadly follows developed blocks and leaves Bellandur Lake clear. Some mapped developments show gaps |

## Review before the feature freeze

0. **Water source.** Replace the occurrence threshold with dated pre-2022 lake outlines, for example a historical OpenStreetMap extract as of 31 December 2021, then rebuild and rerun every check. A historical Overpass query was tried during this build and did not return results (out of memory, then HTTP 502). Distances in the current band are likely too large near the missed lakes.
1. **Flat-water routing.** Filling the large western lake produces straight, artificial flow lines. `log_flow` and `twi` there are unreliable, and `hand` and downstream flow need review. Compare with GRASS or SAGA routing and mapped drains.
2. **Water threshold.** Maximum occurrence on the tile is 67%, so a 75% threshold finds no water. Moving from 50% to 25% changes water cells from 772 to 1,737 and median distance from 960 m to 713 m. Compare with dated lake outlines.
3. **Split windows differ from inference windows.** `scripts/audit_benchmark.py` centres windows on each point. For both Ecospace points, neither the 32- nor the 64-cell centred window matches the owning inference window. Fold checks should take their windows from `anchored_windows` in `scripts/inference_adapters.py`, including context.
4. **Profiler tiling.** `profile_tile` starts at the tile corner. It is fine for fixture timing, but map scoring should use `score_spatial`.
5. **Tile edges.** Context outside the tile is replicate padding (33 of 42 windows at 64 cells). Held-out and map scoring should use a predictor margin of at least 48 cells for 64-cell windows around the area to be scored, so that every owning window has real data.
6. **Hydrology outside QGIS.** The plan names QGIS/GRASS or SAGA for DEM processing. This tile's routing is custom Python.

## Reproduce

From the project root, with Python 3.12, `requirements.txt` and PyTorch installed, and the N12 E077 DEM tile at the path in the pilot notes:

```console
python -m scripts.fetch_phase2_inputs
python -m scripts.build_predictor_tile
python -m scripts.test_terrain
python -m scripts.check_model_inputs
"C:\Program Files\QGIS 3.44.15\bin\python-qgis-ltr.bat" scripts\qgis_verify_tile.py
"C:\Program Files\QGIS 3.44.15in\python-qgis-ltr.bat" scripts\qgis_visual_check.py
```

Rerun a failed fetch to retry network reads. Finished scenes are cached. The scene list is saved on the first run, so keep `s2_scenes.json` (or the manifest's scene list) to reproduce the same composite. The packaged QGIS project holds the tile layers only.

## Attribution

Copernicus DEM GLO-30 Public (© DLR e.V. 2010–2014 and © Airbus Defence and Space GmbH 2014–2018, provided under Copernicus by the European Union and ESA). Contains modified Copernicus Sentinel data 2019–2021. © ESA WorldCover project 2021 (CC BY 4.0). JRC Global Surface Water (Pekel et al., 2016). Pilot points and the visual-check basemap © OpenStreetMap contributors (ODbL).
