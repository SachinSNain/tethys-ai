"""Expand the frozen v0.2 benchmark using historically listed Bengaluru sites with government coordinates."""

import csv
import json
import re
from collections import Counter, defaultdict
from shutil import copyfile
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree

from scripts import hotspot_benchmark as modeling
from scripts.merge_kabir_2015_2021 import OUT as BASE
from scripts.protocol_v2 import PRIVATE, ROOT, block_of, fold_of, load_config, sha256, verified_sites


OUT = BASE.with_name("v0.3")
LIST_SOURCE = "https://www.thenewsminute.com/karnataka/bengaluru-will-see-moderate-rainfall-year-flooding-still-possibility-87527"
EARLIER_LIST = "https://bangaloremirror.indiatimes.com/bangalore/civic/174-flood-prone-areas-in-bengaluru/articleshow/53863457.cms"
SURVEY_SOURCE = "https://data.opencity.in/dataset/1d0768dd-c964-48fc-bee0-087ec40ce926/resource/1665169a-9630-4184-a905-1b7726dae9cf/download/4d59fb2c-7658-4e82-af2c-85a969a118d6.pdf#page=190"
COORDINATE_SOURCE = "https://kgis.ksrsac.in/kgismaps2/rest/services/BBMP/BBMP_FloodLayers/MapServer/1"
KABIR = ROOT / "data-kabir/raw/bengaluru_collection"
LINKS = KABIR / "geolocated_depth_sites.csv"
SURVEY_TABLE = ROOT / "data-kabir/evidence/bbmp_survey/depth_sites.csv"
PINS = KABIR / "low_lying.geojson"
ARCHIVED = ROOT / "runs/benchmark_2015_2021/v0.2/results.json"
POINTS = PRIVATE / "points.csv"
INVENTORY = ROOT / "data/interim/flood_inventory.json"
MIN_SEPARATION_M = 300
PUBLICATION_DATE = "2018-08-30"


def normalized(name):
    text = name.casefold().replace("nagara", "nagar").replace("under bridge", "underbridge").replace("under pass", "underpass")
    return re.sub(r"[^a-z0-9]", "", text)


def source_records(name_file):
    history = json.loads(name_file.read_text(encoding="utf-8"))
    if len(history) != 168 or any(not name.strip() for name in history):
        raise ValueError("The expected 168 source-list entries are required.")
    ids = Counter(normalized(name) for name in history)
    links = defaultdict(list)
    for row in pd.read_csv(LINKS).itertuples(index=False):
        links[normalized(row.kgis_name)].append(row)
    pins = json.loads(PINS.read_text(encoding="utf-8"))["features"]
    by_id = {p["properties"]["OBJECTID"]: p for p in pins}
    survey = pd.read_csv(SURVEY_TABLE).set_index("area_id", verify_integrity=True)
    for name in dict.fromkeys(history):
        key = normalized(name)
        record = {"published_name": name, "published_date": PUBLICATION_DATE, "source_url": LIST_SOURCE,
                  "source_name_occurrences": ids[key], "status": "unmatched_to_unique_mapped_survey_site"}
        options = links[key]
        if len(options) == 1:
            link = options[0]
            point = by_id[link.kgis_objectid]
            coordinates = point["geometry"]["coordinates"]
            if (point["geometry"]["type"] != "Point" or normalized(point["properties"]["Name"]) != key
                    or not np.allclose(coordinates, [link.longitude, link.latitude], rtol=0, atol=1e-7)
                    or link.area_id not in survey.index
                    or survey.loc[link.area_id, "survey_location"] != link.survey_location
                    or not np.isfinite(survey.loc[link.area_id, "reported_stagnation_depth_m"])
                    or link.match_score < .92):
                raise ValueError(f"Mapped survey record failed source verification for {name}")
            record.update(status="mapped_candidate", survey_id=link.area_id, mapped_name=link.kgis_name,
                          kgis_objectid=int(link.kgis_objectid), longitude=coordinates[0], latitude=coordinates[1],
                          coordinate_source=COORDINATE_SOURCE, survey_source=SURVEY_SOURCE)
        yield record


def spatial_screen(records, mask, transform, crs, base_rows, old_points):
    project = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    retained_xy = old_points[["x", "y"]].to_numpy()
    radii = np.maximum(old_points.listed_radius_m.fillna(0).to_numpy(), MIN_SEPARATION_M)
    backgrounds = cKDTree(base_rows.loc[base_rows.role.eq("background"), ["x", "y_m"]].to_numpy())
    verified = np.array(list(verified_sites(INVENTORY).values()))
    verified_tree = cKDTree(verified)
    accepted = []
    for item in records:
        if item["status"] != "mapped_candidate":
            continue
        xy = np.array(project.transform(item["longitude"], item["latitude"]))
        col, row = map(int, np.floor(~transform * xy))
        distances = np.linalg.norm(retained_xy - xy, axis=1)
        bg_distance = backgrounds.query(xy)[0]
        verified_distance = verified_tree.query(xy)[0]
        item.update(row=row, column=col, easting_m=float(xy[0]), northing_m=float(xy[1]),
                    existing_site_distance_m=round(float(distances.min()), 1),
                    existing_background_distance_m=round(float(bg_distance), 1),
                    reserved_site_distance_m=round(float(verified_distance), 1))
        if not (0 <= row < mask.shape[0] and 0 <= col < mask.shape[1] and mask[row, col]):
            item["status"] = "outside_valid_study_grid"
        elif np.any(distances < radii):
            item["status"] = "overlaps_existing_listed_site_buffer"
        elif bg_distance < MIN_SEPARATION_M:
            item["status"] = "conflicts_with_frozen_background"
        elif verified_distance < MIN_SEPARATION_M:
            item["status"] = "overlaps_reserved_site"
        elif any(np.hypot(xy[0] - a["easting_m"], xy[1] - a["northing_m"]) < MIN_SEPARATION_M for a in accepted):
            item["status"] = "overlaps_accepted_new_site"
        else:
            item["status"] = "added_listed_site"
            accepted.append(item)
    return accepted, verified


def expansion_rows(accepted, verified, base, points, cube, mask, affine, names, folds):
    config = load_config()
    bg = config["backgrounds"]
    support = config["support"]["radius_m"]
    pixels = modeling.focal_mean(cube, mask, support)
    built = pixels[names.index("built_up")]
    water = cube[names.index("worldcover_water_distance")]
    original_background = base.loc[base.role.eq("background"), ["x", "y_m"]].to_numpy()
    exclusions = defaultdict(list)
    for record in points.itertuples(index=False):
        radius = max(MIN_SEPARATION_M, record.listed_radius_m if np.isfinite(record.listed_radius_m) else 0)
        exclusions[radius].append((record.x, record.y))
    exclusions[MIN_SEPARATION_M].extend(verified)
    exclusions[MIN_SEPARATION_M].extend((item["easting_m"], item["northing_m"]) for item in accepted)
    pool_mask = mask & (water > 0)
    for distance, xy in exclusions.items():
        occupied = np.ones(mask.shape, dtype=bool)
        for x, y in xy:
            c, r = map(int, np.floor(~affine * (x, y)))
            if 0 <= r < mask.shape[0] and 0 <= c < mask.shape[1]:
                occupied[r, c] = False
        if not occupied.all():
            pool_mask &= distance_transform_edt(occupied, sampling=30) >= distance + 30
    cells = np.column_stack(np.nonzero(pool_mask))
    centres = np.column_stack([affine.c + (cells[:, 1] + .5) * 30, affine.f - (cells[:, 0] + .5) * 30])
    far = cKDTree(original_background).query(centres)[0] >= bg["min_spacing_m"]
    cells, centres = cells[far], centres[far]
    pool_fold = fold_of(centres, folds)
    pool_bin = np.digitize(built[cells[:, 0], cells[:, 1]], bg["built_up_bin_edges"])
    rng = np.random.default_rng(config["seed"])
    selected = []
    result = []
    for item in accepted:
        r, c = item["row"], item["column"]
        x, y = item["easting_m"], item["northing_m"]
        fold = int(fold_of([(x, y)], folds)[0])
        built_bin = int(np.digitize(built[r, c], bg["built_up_bin_edges"]))
        site_id = f"KSNDMC2018-{item['survey_id']}"
        item.update(row_id=site_id, fold=fold, built_up_bin=built_bin)
        result.append((site_id, "listed", x, y, fold, built_bin, r, c, "KSNDMC flood-prone list published 2018", site_id))
        same = (pool_fold == fold) & (pool_bin == built_bin)
        chosen, short = modeling.sample_backgrounds(cells[same], centres[same], pool_bin[same],
            {built_bin: bg["per_positive"]}, selected, bg["min_spacing_m"], rng)
        if short:
            raise ValueError(f"Insufficient matched expansion backgrounds in fold {fold}: {short}")
        for row, col in chosen:
            cx, cy = affine * (int(col) + .5, int(row) + .5)
            selected.append((cx, cy))
            result.append((f"BG-{row}-{col}", "background", cx, cy, fold, built_bin, row, col,
                           "Matched background; flood status unknown", site_id))
    rows = []
    for row_id, role, x, y, fold, built_bin, r, c, label_source, group in result:
        values = pixels[:, r, c]
        if not np.isfinite(values).all():
            raise ValueError(f"Incomplete expansion feature row {row_id}")
        rows.append({"row_id": row_id, "role": role, "y": int(role == "listed"), "x": x, "y_m": y,
                     "fold": fold, "stratum": built_bin * 2, "block_id": block_of(x, y, folds["block_m"]),
                     **dict(zip(names, values, strict=True)), "label_source": label_source,
                     "cohort_partition": "expansion", "expansion_group_id": group})
    return pd.DataFrame(rows)


def main():
    import argparse
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("source_names", type=lambda name: ROOT / name)
    args = args.parse_args()
    if OUT.exists():
        raise FileExistsError(f"{OUT} already exists.")
    manifest = json.loads((BASE / "feature_manifest.json").read_text(encoding="utf-8"))
    archived = json.loads(ARCHIVED.read_text(encoding="utf-8"))
    for name, digest in manifest["files"].items():
        if sha256(BASE / name) != digest:
            raise ValueError(f"Frozen input changed: {name}")
    if sha256(BASE / "dataset.csv") != archived["reproduction"]["dataset_sha256"]:
        raise ValueError("The source dataset differs from the evaluated benchmark.")
    frozen = pd.read_csv(BASE / "dataset.csv")
    points = pd.read_csv(POINTS)
    points = points.loc[points.status.eq("used")]
    names, cube, mask, profile = modeling.load_stack(BASE)
    history = list(source_records(args.source_names))
    accepted, reserved = spatial_screen(history, mask, profile["transform"], profile["crs"], frozen, points)
    if not accepted:
        raise ValueError("No geographically distinct candidates can be added to the frozen cohort.")
    folds = archived["sampling"]["fold_geometry"]
    additional = expansion_rows(accepted, reserved, frozen, points, cube, mask, profile["transform"], names, folds)
    base = frozen.assign(label_source=np.where(frozen.role.eq("listed"), "BBMP vulnerable places 2020–21",
                                               "Matched background; flood status unknown"),
                         cohort_partition="frozen_v0.2", expansion_group_id="")
    full = pd.concat([base, additional], ignore_index=True)
    if full.row_id.duplicated().any() or len(full) != len(base) + len(accepted) * 4:
        raise ValueError("Final site or background counts are inconsistent.")
    counts = Counter(r["status"] for r in history)
    with TemporaryDirectory(dir=OUT.parent, prefix="expansion_") as directory:
        staging = OUT.__class__(directory) / OUT.name
        staging.mkdir()
        full.to_csv(staging / "dataset.csv", index=False, lineterminator="\n")
        pd.DataFrame(history).to_csv(staging / "site_review.csv", index=False, lineterminator="\n")
        pd.DataFrame(accepted).to_csv(staging / "added_listed_sites.csv", index=False, lineterminator="\n")
        copyfile(args.source_names, staging / "ksndmc_2018_published_names.json")
        for name in ("predictors_30m.tif", "valid_mask_30m.tif"):
            copyfile(BASE / name, staging / name)
        staged = pd.read_csv(staging / "dataset.csv")
        pd.testing.assert_frame_equal(staged.iloc[:len(frozen)][frozen.columns], frozen, check_exact=True)
        metadata = {
            "version": "benchmark-2015-2021-v0.3", "status": "Prepared expansion; model training pending",
            "period": manifest["period"], "grid": manifest["grid"], "feature_names": names,
            "observed_feature_names": manifest["observed_feature_names"],
            "scenario_feature_names": manifest["scenario_feature_names"],
            "source_entries": 168, "unique_list_names": len({normalized(r["published_name"]) for r in history}),
            "audit_counts": dict(counts), "rows": {role: int(n) for role, n in full.role.value_counts().items()},
            "added_rows": {role: int(n) for role, n in additional.role.value_counts().items()},
            "minimum_site_separation_m": MIN_SEPARATION_M, "grid_support_m": 100,
            "label_meaning": "Original BBMP-listed and historical KSNDMC-listed places are vulnerability designations; backgrounds have unknown flood status.",
            "comparison_rule": "Expansion rows are eligible training only for a paired v0.2 comparison. Hold out exactly the frozen v0.2 rows in each area, and apply the 1.2 km purge to all training rows.",
            "source_urls": {"historical_list": LIST_SOURCE, "earlier_list": EARLIER_LIST,
                            "geometry": COORDINATE_SOURCE, "survey": SURVEY_SOURCE},
            "source_sha256": {str(p.relative_to(ROOT)): sha256(p) for p in (BASE / "feature_manifest.json", LINKS, SURVEY_TABLE, PINS, POINTS)},
            "files": {path.name: sha256(path) for path in staging.iterdir()},
        }
        (staging / "feature_manifest.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        staging.rename(OUT)
    print(json.dumps({"source_entries": 168, "unique_list_names": metadata["unique_list_names"],
                      "audit": dict(counts), "total": len(full), "added_rows": metadata["added_rows"],
                      "added_sites": [r["published_name"] for r in accepted]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
