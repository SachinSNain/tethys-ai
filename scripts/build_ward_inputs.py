"""Build provisional ward geometry, predictor coverage, and residential population summaries."""

import argparse
from collections import defaultdict
from hashlib import file_digest
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from pyproj import Transformer
import rasterio
from rasterio.features import shapes
from rasterio.windows import Window, from_bounds
import shapely
from shapely.geometry import Point, box, mapping, shape

from scripts.audit_benchmark import BENCHMARK_CONFIDENCE, REVIEWED_STATUS, check_point, validate_observations


EQUAL_AREA = "EPSG:6933"
WARD_SOURCE = "gba_wards_2025"
POPULATION_SOURCE = "worldpop_india_2025"
POPULATION_URL = (
    "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/IND/v1/"
    "100m/constrained/ind_pop_2025_CN_100m_R2025A_v1.tif"
)


def digest(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def projector(source, target):
    return Transformer.from_crs(source, target, always_xy=True).transform


def project(geometry, transform):
    return shapely.transform(geometry, transform, interleaved=False)


def polygons(geometry):
    if geometry.geom_type in {"Polygon", "MultiPolygon"}:
        return geometry
    return shapely.union_all([polygons(part) for part in shapely.get_parts(geometry)
                              if part.geom_type in {"Polygon", "MultiPolygon", "GeometryCollection"}])


def read_wards(path):
    document = json.loads(path.read_bytes())
    if document.get("crs") or document["type"] != "FeatureCollection":
        raise ValueError("Expected ward boundaries as WGS 84 GeoJSON")
    wards = {}
    for feature in document["features"]:
        props = feature["properties"]
        corporation, identifier = str(props["corporation_id"]), str(props["ward_id"])
        key = f"{corporation}:{identifier}"
        if key in wards:
            raise ValueError(f"Duplicate ward key {key}")
        geometry = shape(feature["geometry"])
        repaired = not geometry.is_valid
        if repaired:
            geometry = polygons(shapely.make_valid(geometry))
        if geometry.geom_type not in {"Polygon", "MultiPolygon"} or geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"Invalid polygon after repair for ward {key}")
        wards[key] = (geometry, {
            "ward_key": key, "corporation_id": corporation, "corporation": props["Corporation"],
            "ward_id": identifier, "ward_name_source": props["ward_name"],
            "boundary_source_id": WARD_SOURCE, "boundary_vintage": "GBA 2025 mirror",
            "geometry_repaired": repaired,
        })
    if not wards:
        raise ValueError("No wards supplied")
    return dict(sorted(wards.items(), key=lambda item: tuple(map(int, item[0].split(":")))))


def read_valid_footprint(path):
    with rasterio.open(path) as raster:
        if raster.count != 1 or raster.crs is None:
            raise ValueError("Predictor validity needs one georeferenced mask band")
        t = raster.transform
        if not (t.a > 0 > t.e) or t.b or t.d:
            raise ValueError("Predictor validity needs a north-up grid")
        data = raster.read(1, masked=True)
        if not np.isin(data.compressed(), (0, 1)).all():
            raise ValueError("Predictor validity mask must have values 0 or 1")
        valid = (data == 1).filled(False)
        footprint = shapely.union_all([
            shape(item) for item, _ in shapes(valid.astype("uint8"), mask=valid, transform=raster.transform)
        ])
        area = projector(raster.crs, EQUAL_AREA)
        # Preserve the curvature of long grid edges in the common area CRS.
        step = min(t.a, -t.e)
        extent = project(shapely.segmentize(box(*raster.bounds), step), area)
        footprint = project(shapely.segmentize(footprint, step), area)
        return extent, footprint.intersection(extent), int(valid.sum())


def inventory_join(path, wards):
    rows = json.loads(path.read_bytes())["observations"]
    validate_observations(rows)
    keys = tuple(wards)
    transform = projector("EPSG:4326", "EPSG:32643")
    geometry = [project(wards[key][0], transform) for key in keys]
    index = shapely.STRtree(geometry)
    sites = defaultdict(dict)
    for row in rows:
        if row["benchmark_status"] == REVIEWED_STATUS:
            if row["confidence"] not in BENCHMARK_CONFIDENCE or not check_point(row):
                raise ValueError(f"Reviewed observation fails evidence gate: {row['evidence_id']}")
            sites[row["site_id"]][row["evidence_id"]] = row

    distinct, events = defaultdict(set), defaultdict(set)
    assignments = []
    for site_id, observations in sorted(sites.items()):
        candidates = set()
        has_boundary_or_gap = False
        for row in observations.values():
            point = Point(*transform(row["longitude"], row["latitude"]))
            radius = row["positional_uncertainty_m"]
            bounds = box(point.x - radius, point.y - radius, point.x + radius, point.y + radius) if radius else point
            matches = [i for i in index.query(bounds) if geometry[i].distance(point) <= radius]
            candidates.update(keys[i] for i in matches)
            has_boundary_or_gap |= (
                len(matches) != 1 or not geometry[matches[0]].covers(point)
                or geometry[matches[0]].boundary.distance(point) < radius
            )
        assigned = next(iter(candidates)) if len(candidates) == 1 and not has_boundary_or_gap else None
        event_ids = sorted({row["event_id"] for row in observations.values()})
        if assigned:
            distinct[assigned].add(site_id)
            events[assigned].update((site_id, event) for event in event_ids)
        assignments.append({
            "site_id": site_id, "ward_key": assigned, "candidate_ward_keys": sorted(candidates),
            "evidence_ids": sorted(observations), "event_ids": event_ids,
            "observation_dates_ist": sorted({row["event_date_ist"] for row in observations.values()}),
            "status": "assigned" if assigned else "boundary_or_gap" if candidates else "outside_ward_layer",
        })
    return distinct, events, assignments


def population_for_geometry(raster, native, area, to_area):
    """Allocate source counts by equal-area intersection on the native cell grid."""
    ext = from_bounds(*native.bounds, raster.transform)
    c0, r0 = max(0, int(np.floor(ext.col_off))), max(0, int(np.floor(ext.row_off)))
    c1 = min(raster.width, int(np.ceil(ext.col_off + ext.width)))
    r1 = min(raster.height, int(np.ceil(ext.row_off + ext.height)))
    if r1 <= r0 or c1 <= c0:
        return None, 0.0

    w = Window(c0, r0, c1 - c0, r1 - r0)
    values = raster.read(1, window=w, masked=True)
    local = raster.window_transform(w)
    columns = local.c + local.a * np.arange(values.shape[1] + 1)
    rows = local.f + local.e * np.arange(values.shape[0] + 1)
    # Cylindrical equal-area maps longitude and latitude independently.
    xs, _ = to_area(columns, np.zeros(columns.size))
    _, ys = to_area(np.zeros(rows.size), rows)
    cells = shapely.box(xs[:-1][None, :], ys[1:][:, None], xs[1:][None, :], ys[:-1][:, None])
    shapely.prepare(area)
    direct = shapely.covers(area, cells)
    edge = shapely.intersects(area, cells) & ~direct
    intersection = np.where(direct, shapely.area(cells), 0.0)
    if edge.any():
        intersection[edge] = shapely.area(shapely.intersection(area, cells[edge]))
    in_scope = intersection > 0
    valid = in_scope & ~np.ma.getmaskarray(values) & np.isfinite(values.data) & (values.data >= 0)
    if not valid.any():
        return None, 0.0
    count = np.sum(values.data[valid] * intersection[valid] / shapely.area(cells[valid]), dtype="float64")
    return float(count), float(intersection[valid].sum())


def build(args):
    wards = read_wards(args.wards)
    tile, valid, valid_cells = read_valid_footprint(args.predictor_mask)
    distinct, events, assignments = inventory_join(args.inventory, wards)
    to_area = projector("EPSG:4326", EQUAL_AREA)
    to_native = projector(EQUAL_AREA, "EPSG:4326")
    ward_areas = {key: project(item[0], to_area) for key, item in wards.items()}
    area_union = shapely.union_all(list(ward_areas.values()))
    allocated, within_valid, rows, features = 0.0, 0.0, [], []
    with rasterio.open(args.population) as raster:
        t = raster.transform
        if raster.count != 1 or not raster.crs or raster.crs.to_epsg() != 4326 or not (t.a > 0 > t.e) or t.b or t.d:
            raise ValueError("Expected north-up native EPSG:4326 WorldPop counts")
        population_grid = {
            "crs": raster.crs.to_string(), "shape": [raster.height, raster.width],
            "transform": list(t)[:6], "nodata": raster.nodata,
        }
        for key, (geometry, metadata) in wards.items():
            area = ward_areas[key]
            total_area = area.area
            in_stack = area.intersection(tile).area
            valid_part = area.intersection(valid)
            has_predictors = valid_part.area
            estimated, pop_area = population_for_geometry(raster, geometry, area, to_area)
            population_inside = 0.0 if has_predictors == 0 and estimated is not None else None
            population_inside_area = 0.0
            if has_predictors:
                population_inside, population_inside_area = population_for_geometry(
                    raster, project(valid_part, to_native), valid_part, to_area
                )
            if population_inside is not None:
                within_valid += population_inside
            if estimated is not None:
                allocated += estimated
            row = {
                **metadata, "ward_area_km2": total_area / 1e6,
                "predictor_extent_km2": in_stack / 1e6, "predictor_valid_km2": has_predictors / 1e6,
                "predictor_extent_fraction_of_ward": min(1.0, in_stack / total_area),
                "predictor_valid_fraction_of_ward": min(1.0, has_predictors / total_area),
                "predictor_valid_fraction_of_extent": min(1.0, has_predictors / in_stack) if in_stack else None,
                "known_reviewed_flood_sites": len(distinct[key]),
                "known_reviewed_site_events": len(events[key]),
                "population_estimate_2025_on_valid_support": estimated,
                "population_estimate_2025_inside_valid_predictor_area": population_inside,
                "population_source_id": POPULATION_SOURCE,
                "population_valid_fraction_of_ward": min(1.0, pop_area / total_area),
                "population_data_fraction_of_valid_predictor_area": (
                    min(1.0, population_inside_area / has_predictors) if has_predictors else None
                ),
                "groundwater_status": "unknown",
            }
            rows.append(row)
            features.append({"type": "Feature", "geometry": mapping(geometry), "properties": row})
        union_count, _ = population_for_geometry(raster, project(area_union, to_native), area_union, to_area)
        valid_union = area_union.intersection(valid)
        union_inside, _ = population_for_geometry(
            raster, project(valid_union, to_native), valid_union, to_area
        ) if valid_union.area else (0.0, 0.0)

    for name, total, independent in (("full ward", allocated, union_count),
                                     ("valid predictor area", within_valid, union_inside)):
        if independent is None or not np.isclose(total, independent, rtol=1e-6, atol=1e-4):
            raise ValueError(f"Population allocations do not reconcile for {name}: {total} / {independent}")
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=True)
    status = {
        "data_status": "real", "release_status": "provisional", "benchmark_status": "incomplete",
        "version": getattr(args, "version", "ward-inputs-v0.1"), "predictor_mask_role": "Provisional predictor presence",
        "population_source": {"id": POPULATION_SOURCE, "year": 2025, "release": "R2025A v1",
                              "source_url": POPULATION_URL, "doi": "10.5258/SOTON/WP00839",
                              "licence": "CC BY 4.0", "native_grid": population_grid},
        "population_allocation": "Uniform within native count cells, allocated by EPSG:6933 area overlap",
        "wards": len(rows), "ward_geometries_repaired": sum(row["geometry_repaired"] for row in rows),
        "wards_intersecting_predictor_extent": sum(row["predictor_extent_km2"] > 0 for row in rows),
        "wards_fully_inside_predictor_extent": sum(row["predictor_extent_fraction_of_ward"] >= 1 - 1e-8 for row in rows),
        "predictor_valid_cells": valid_cells,
        "population_estimate_allocated_to_wards": allocated, "population_estimate_on_boundary_union": union_count,
        "population_reconciliation_difference": allocated - union_count, "reviewed_site_assignments": assignments,
        "population_estimate_in_valid_predictor_area": within_valid,
        "population_estimate_on_valid_predictor_and_ward_union": union_inside,
        "input_sha256": {key: digest(getattr(args, key)) for key in ("wards", "population", "predictor_mask", "inventory")},
        "limitations": [
            "Ward boundaries and names come from the provisional mirror. Use corporation ID and ward ID for joins.",
            "Population is a modelled residential baseline. Susceptibility exposure, observed flood coverage and intervention ranks are pending.",
            "Flood site and event counts cover reviewed point evidence only. Zero denotes no assigned record in that cohort.",
        ],
    }
    with TemporaryDirectory(dir=output) as temp:
        staging = Path(temp)
        table = pa.Table.from_pylist(rows).replace_schema_metadata({
            key: status[key] for key in ("data_status", "release_status", "benchmark_status", "version")
        })
        pq.write_table(table, staging / "ward_inputs.parquet")
        (staging / "ward_inputs.geojson").write_text(
            json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        names = ("ward_inputs.parquet", "ward_inputs.geojson")
        status["output_sha256"] = {name: digest(staging / name) for name in names}
        (staging / "manifest.json").write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        for name in (*names, "manifest.json"):
            (staging / name).replace(output / name)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("wards", "population", "predictor-mask", "inventory", "output-dir"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--version", default="ward-inputs-v0.1",
                        help="Label written to the manifest and Parquet metadata")
    args = parser.parse_args()
    report = build(args)
    print(f"{report['wards']} wards written to {args.output_dir}")


if __name__ == "__main__":
    main()
