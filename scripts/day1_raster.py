"""Reproject the public GLO-30 tile and sample the Day 1 pilot references."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.enums import MergeAlg
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject


ROOT = Path(__file__).resolve().parents[1]
CRS = "EPSG:32643"
SIZE = 32
CELL = 30
BANDS = ("surface_elevation_m", "surface_slope_deg")


def sample_wards(path, observations):
    """Use the same CRS84 point against each ward feature's polygon."""
    wards = json.loads(path.read_text(encoding="utf-8"))["features"]
    geometries = [ward["geometry"] for ward in wards]
    matches = {}
    for observation in observations:
        longitude = observation["longitude"]
        latitude = observation["latitude"]
        half_pixel = 0.00000005
        transform = from_origin(
            longitude - half_pixel, latitude + half_pixel, 2 * half_pixel, 2 * half_pixel
        )
        touching_count = rasterize(
            geometries,
            out_shape=(1, 1),
            transform=transform,
            dtype="uint16",
            merge_alg=MergeAlg.add,
        )
        if touching_count[0, 0] > 1:
            raise RuntimeError(f"Overlapping ward geometries at {observation['evidence_id']}")
        mask = rasterize(
            [(geometry, index) for index, geometry in enumerate(geometries, start=1)],
            out_shape=(1, 1),
            transform=transform,
            dtype="uint16",
        )
        match = int(mask[0, 0])
        properties = wards[match - 1]["properties"] if match else None
        fields = ("corporation_id", "Corporation", "ward_id", "ward_name")
        matches[observation["evidence_id"]] = (
            {field: properties[field] for field in fields} if properties else None
        )
    return len(wards), matches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dem", type=Path, required=True)
    parser.add_argument("--wards", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/day1")
    args = parser.parse_args()

    evidence = json.loads((ROOT / "data/interim/day1_evidence.json").read_text(encoding="utf-8"))
    observations = [record for record in evidence["observations"] if record["pilot_sample"]]
    project = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
    coordinates = [
        project.transform(record["longitude"], record["latitude"]) for record in observations
    ]
    west = (math.floor(coordinates[0][0] / CELL) - SIZE // 2) * CELL
    north = (math.floor(coordinates[0][1] / CELL) + SIZE // 2) * CELL
    transform = from_origin(west, north, CELL, CELL)
    halo_transform = from_origin(west - CELL, north + CELL, CELL, CELL)
    halo = np.full((SIZE + 2, SIZE + 2), np.nan, dtype="float32")

    with args.dem.open("rb") as source_file:
        dem_sha256 = hashlib.file_digest(source_file, "sha256").hexdigest()
    with rasterio.open(args.dem) as source:
        source_metadata = {
            "file": args.dem.name,
            "crs": str(source.crs),
            "shape": [source.height, source.width],
            "pixel_size_in_source_units": list(source.res),
            "sha256": dem_sha256,
        }
        reproject(
            rasterio.band(source, 1),
            halo,
            src_nodata=source.nodata,
            dst_transform=halo_transform,
            dst_crs=CRS,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )

    dx = (halo[1:-1, 2:] - halo[1:-1, :-2]) / (2 * CELL)
    dy = (halo[2:, 1:-1] - halo[:-2, 1:-1]) / (2 * CELL)
    elevation = halo[1:-1, 1:-1]
    slope = np.degrees(np.arctan(np.hypot(dx, dy))).astype("float32")
    values = np.stack((elevation, slope))
    if not np.isfinite(values).all():
        raise RuntimeError("The selected pilot has missing elevation or slope cells")

    args.output.mkdir(parents=True, exist_ok=True)
    raster_path = args.output / "ecospace_30m.tif"
    with rasterio.open(
        raster_path,
        "w",
        driver="GTiff",
        height=SIZE,
        width=SIZE,
        count=len(BANDS),
        dtype="float32",
        crs=CRS,
        transform=transform,
        nodata=-9999,
        compress="deflate",
    ) as destination:
        destination.write(values)
        destination.descriptions = BANDS
        destination.update_tags(
            data_status="real",
            release_status="provisional",
            source="Copernicus GLO-30 Public, 2021 release, AWS Open Data",
        )

    ward_count, wards = sample_wards(args.wards, observations)
    with args.wards.open("rb") as ward_file:
        ward_sha256 = hashlib.file_digest(ward_file, "sha256").hexdigest()

    samples = []
    with rasterio.open(raster_path) as raster:
        if raster.crs.to_epsg() != 32643 or raster.transform != transform:
            raise RuntimeError("Raster reprojection failed the grid check")
        for observation, (x, y) in zip(observations, coordinates, strict=True):
            row, column = raster.index(x, y)
            if not (0 <= row < SIZE and 0 <= column < SIZE):
                raise RuntimeError("An observation falls outside the pilot tile")
            sample = next(raster.sample([(x, y)]))
            if not np.array_equal(sample, values[:, row, column]):
                raise RuntimeError("Point sample and indexed cell disagree")
            center_x, center_y = raster.xy(row, column)
            samples.append(
                {
                    "evidence_id": observation["evidence_id"],
                    "site_id": observation["site_id"],
                    "longitude": observation["longitude"],
                    "latitude": observation["latitude"],
                    "easting_m": x,
                    "northing_m": y,
                    "row": row,
                    "column": column,
                    "cell_center_easting_m": center_x,
                    "cell_center_northing_m": center_y,
                    **dict(zip(BANDS, map(float, sample), strict=True)),
                    "ward": wards[observation["evidence_id"]],
                }
            )

    with raster_path.open("rb") as raster_file:
        raster_sha256 = hashlib.file_digest(raster_file, "sha256").hexdigest()
    result = {
        "data_status": "real",
        "release_status": "provisional",
        "benchmark_status": "incomplete",
        "source_dem": source_metadata,
        "grid": {
            "crs": CRS,
            "shape": [SIZE, SIZE],
            "cell_size_m": CELL,
            "crs_transform": list(transform)[:6],
            "bounds": [west, north - SIZE * CELL, west + SIZE * CELL, north],
            "band_order": BANDS,
            "nodata": -9999,
        },
        "raster_sha256": raster_sha256,
        "ward_source_sha256": ward_sha256,
        "ward_features_read": ward_count,
        "samples": samples,
    }
    (args.output / "pilot.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    points = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [sample["longitude"], sample["latitude"]],
                },
                "properties": {
                    key: sample[key]
                    for key in ("evidence_id", "site_id", "row", "column", *BANDS)
                },
            }
            for sample in samples
        ],
    }
    (args.output / "pilot_points.geojson").write_text(
        json.dumps(points, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
