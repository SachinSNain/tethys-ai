"""SYNTHETIC practice run of the full pipeline: python -m scripts.synthetic_dry_run STAGE

Stages, in order: generate, check, train, products, final-test. Or use `all`.

This tests the code while we wait for real data. All flood labels and requested datasets are made
up. The nine base map inputs, wards, roads and ward populations are real. It never reads BBMP
places, the reviewed flood sites or May 2025 records, and it makes no reviewer answers. Scores
show only whether the code can find a pattern we planted. They are not project results.
Guide: docs/synthetic_dry_run.md
"""

import argparse
import hashlib
import json
import sys
import time

import numpy as np
import pandas as pd
import rasterio
import shapely
import torch
from pyproj import Transformer
from rasterio.features import rasterize
from scipy.ndimage import distance_transform_edt, gaussian_filter
from scipy.spatial import cKDTree
from scipy.special import expit
from shapely.geometry import shape
from sklearn.metrics import average_precision_score, roc_auc_score

from scripts import hotspot_benchmark as hb
from scripts.protocol_v2 import ROOT, block_of, fold_of, load_config, purge, sha256

RULES = ROOT / "configs/synthetic_dry_run.json"
CFG = json.loads(RULES.read_text(encoding="utf-8"))
DATA, OUT, STATUS = ROOT / CFG["data"], ROOT / CFG["output"], "SYNTHETIC"
CELL = hb.CELL
SYN = ["syn_drain_distance", "syn_rain_total", "syn_rain_p95", "syn_low_point_depth"]
TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
TO_GEO = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)
TABLES = {  # file -> (dataset ID, required columns, has coordinates)
    "inspections": ("H3+H4", ["site_id", "event_id", "flooded"], True),
    "listed_places": ("M8", ["list_name"], True),
    "rain_gauges": ("M1", ["gauge_id"], True),
    "rain_daily": ("M1", ["gauge_id", "synthetic_year", "synthetic_day", "rain_mm"], False),
    "low_points": ("M3", ["depth_m"], True),
    "wells": ("H7", ["well_id", "synthetic_year", "season", "depth_m"], True),
    "recharge_sites": ("H8", ["suitability", "runoff", "water_quality_ok", "contaminated", "land_access"], True),
    "drain_condition": ("M7", ["segment_id", "condition", "encroachment_record"], False),
    "ward_register": ("M6", ["ward_key", "area_km2"], False),
    "holdout_inspections": ("H2 stand-in", ["site_id", "event_id", "flooded"], True),
}
BANNER = {"data_status": STATUS, "version": CFG["version"], "warning": CFG["meaning"]}


def rng_for(*parts):
    """A separate, repeatable random stream for each dataset."""
    key = int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:8], "big")
    return np.random.default_rng([CFG["seed"], key])


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({**BANNER, **value}, indent=1, default=float) + "\n", encoding="utf-8")


def save_table(name, frame, folder=None):
    folder = folder or DATA
    folder.mkdir(parents=True, exist_ok=True)
    frame = frame.reset_index(drop=True)
    frame.insert(0, "record_id", [f"SYN-{name}-{i:06d}" for i in range(len(frame))])
    frame.insert(0, "dataset_id", TABLES[name][0])
    frame.insert(0, "data_status", STATUS)
    frame.to_csv(folder / f"SYNTHETIC_{name}.csv", index=False, lineterminator="\n")


def read_table(name, folder=None):
    """Read a practice table. Stop if any row is not marked SYNTHETIC."""
    frame = pd.read_csv((folder or DATA) / f"SYNTHETIC_{name}.csv")
    if not (frame.data_status == STATUS).all() or not frame.record_id.astype(str).str.startswith("SYN-").all():
        raise SystemExit(f"{name}: every row must be marked SYNTHETIC. Never put real data here")
    missing = set(TABLES[name][1]) - set(frame)
    if missing:
        raise SystemExit(f"{name}: missing columns {sorted(missing)}")
    return frame


class SynScene:
    """Real base map, wards and roads. Does not load real flood sites."""

    def __init__(self):
        self.config = load_config()
        self.names, self.cube, self.valid, self.profile = hb.load_stack(ROOT / self.config["inputs"]["stack"])
        self.names, self.t = list(self.names), self.profile["transform"]
        self.any_road, self.major_road = hb.road_distances(self.profile, self.valid.shape)
        features = json.loads((ROOT / self.config["inputs"]["wards"]).read_text(encoding="utf-8"))["features"]
        self.wards = [(f["properties"], shapely.make_valid(shapely.transform(
            shape(f["geometry"]), lambda c: np.column_stack(TO_UTM.transform(c[:, 0], c[:, 1]))))) for f in features]
        self.ward_ids = rasterize([(g, i + 1) for i, (_, g) in enumerate(self.wards)], out_shape=self.valid.shape,
                                  transform=self.t, dtype="int32")
        water = self.cube[self.names.index("water_distance")]
        self.inside = self.valid & (self.ward_ids > 0)
        self.domain = self.inside & (water > 0) & (self.any_road <= 30)
        self.folds = self.make_areas()

    def make_areas(self):
        """Six areas with cuts on 2 km edges. Uses only the ward extent, not any real places."""
        rows, cols = np.nonzero(self.inside)
        xy = self.centre(rows, cols)
        snap = lambda v: float(round(v / 2000) * 2000)
        x_cuts = [snap(np.quantile(xy[:, 0], q)) for q in (1 / 3, 2 / 3)]
        column = np.searchsorted(x_cuts, xy[:, 0], side="right")
        return {"x_cuts": x_cuts, "y_cuts": [[snap(np.median(xy[column == c, 1]))] for c in range(3)]}

    def cell(self, x, y):
        return int((self.t.f - y) // CELL), int((x - self.t.c) // CELL)

    def centre(self, rows, cols):
        return np.column_stack([self.t.c + (np.asarray(cols) + 0.5) * CELL, self.t.f - (np.asarray(rows) + 0.5) * CELL])

    def random_cells(self, mask, n, rng, spacing=0, avoid=()):
        cells, chosen, kept = np.column_stack(np.nonzero(mask)), [], [tuple(a) for a in avoid]
        order = rng.permutation(len(cells))
        if not spacing:
            return cells[order[:n]]
        grid = {}
        near = lambda p: [q for dx in (-1, 0, 1) for dy in (-1, 0, 1) for q in grid.get((int(p[0] // spacing) + dx, int(p[1] // spacing) + dy), ())]
        add = lambda p: grid.setdefault((int(p[0] // spacing), int(p[1] // spacing)), []).append(p)
        for p in kept:
            add(p)
        for i in order:
            p = tuple(self.centre([cells[i][0]], [cells[i][1]])[0])
            if all(np.hypot(p[0] - q[0], p[1] - q[1]) >= spacing for q in near(p)):
                chosen.append(cells[i])
                add(p)
                if len(chosen) == n:
                    return np.array(chosen)
        raise SystemExit("Not enough space for the requested synthetic sites")


def smooth_field(shape_, rng, sigma):
    field = gaussian_filter(rng.standard_normal(shape_), sigma)
    return (field - field.mean()) / field.std()


def standard(values, mask):
    mean, sd = np.nanmean(values[mask]), np.nanstd(values[mask])
    return np.nan_to_num((values - mean) / sd)


def coordinates(scene, cells):
    lon, lat = TO_GEO.transform(*scene.centre(cells[:, 0], cells[:, 1]).T)
    return {"longitude": np.round(lon, 6), "latitude": np.round(lat, 6)}


def project(frame):
    return np.column_stack(TO_UTM.transform(frame.longitude.to_numpy(), frame.latitude.to_numpy()))


# --- Make inputs from the synthetic data -------------------------------------------------------

def drain_lines(pre_cutoff_only=True):
    document = json.loads((DATA / "SYNTHETIC_drains.geojson").read_text(encoding="utf-8"))
    if document.get("data_status") != STATUS or any(f["properties"].get("data_status") != STATUS for f in document["features"]):
        raise SystemExit("drains: every feature must be marked SYNTHETIC")
    out = []
    for f in document["features"]:
        p = f["properties"]
        if not pre_cutoff_only or (p["status"] == "existing" and p["vintage"] == "before_cutoff"):
            out.append((p, shapely.transform(shape(f["geometry"]), lambda c: np.column_stack(TO_UTM.transform(c[:, 0], c[:, 1])))))
    return out, document["reference_total_km"]


def build_layers(scene, tables):
    """Turn the checked tables into four model inputs on the 30 m grid."""
    shape_ = scene.valid.shape
    lines, _ = drain_lines()
    burned = rasterize([(g, 1) for _, g in lines], out_shape=shape_, transform=scene.t, dtype="uint8", all_touched=True)
    layers = {"syn_drain_distance": distance_transform_edt(burned == 0) * CELL}

    daily, gauges = tables["rain_daily"].dropna(subset=["rain_mm"]), tables["rain_gauges"]
    yearly = daily.groupby(["gauge_id", "synthetic_year"]).rain_mm.agg(["mean", "count"])
    total = (yearly["mean"] * CFG["rain_days"]).groupby("gauge_id").mean()  # scaled up for missing days
    p95 = daily[daily.rain_mm > 0].groupby("gauge_id").rain_mm.quantile(0.95)
    gauges = gauges[gauges.gauge_id.isin(total.index)]
    rows, cols = np.nonzero(scene.valid)
    distance, index = cKDTree(project(gauges)).query(scene.centre(rows, cols), k=min(8, len(gauges)))
    weight = 1 / np.maximum(distance, 100) ** 2
    weight /= weight.sum(axis=1, keepdims=True)
    for name, series in (("syn_rain_total", total), ("syn_rain_p95", p95)):
        field = np.full(shape_, np.nan)
        field[rows, cols] = (series.reindex(gauges.gauge_id).to_numpy()[index] * weight).sum(axis=1)
        layers[name] = field

    depth = np.zeros(shape_)
    for (x, y), d in zip(project(tables["low_points"]), tables["low_points"].depth_m):
        r, c = scene.cell(x, y)
        depth[r, c] = max(depth[r, c], d)
    layers["syn_low_point_depth"] = gaussian_filter(depth, 2) * 25
    for name in layers:
        layers[name] = np.where(scene.valid, layers[name], np.nan).astype("float32")
    return layers


def add_layers(scene, layers):
    scene.names = [*scene.names, *SYN]
    scene.cube = np.concatenate([scene.cube, np.stack([layers[n] for n in SYN])])
    return hb.focal_mean(scene.cube, scene.valid, scene.config["support"]["radius_m"])


# --- 1. Generate -------------------------------------------------------------------------------

def add_bad_rows(frame, rng):
    """Add four known errors to test the checks: no location, (0, 0), an exact copy, and outside the wards."""
    bad = frame.sample(4, random_state=int(rng.integers(1e9))).copy().reset_index(drop=True)
    bad.loc[0, "latitude"] = np.nan
    bad.loc[1, ["latitude", "longitude"]] = 0.0
    bad.loc[3, ["latitude", "longitude"]] = [14.5, 76.0]
    return pd.concat([frame, bad], ignore_index=True)


def generate():
    if (OUT / "freeze.json").exists():
        raise SystemExit("This version is frozen. Use a new version and new data folder instead of replacing it")
    scene, injected = SynScene(), {}
    DATA.mkdir(parents=True, exist_ok=True)

    def points(name, frame):
        injected[name] = 4
        save_table(name, add_bad_rows(frame, rng_for("bad", name)))

    # H5: random wandering lines. They do not follow any real drain.
    rng, city, features, kept_km, total = rng_for("drains"), shapely.union_all([g for _, g in scene.wards]), [], 0.0, 0.0
    shapely.prepare(city)
    while total < CFG["drain_km"]:
        r, c = scene.random_cells(scene.inside, 1, rng)[0]
        p, heading, path = scene.centre([r], [c])[0], rng.uniform(0, 2 * np.pi), []
        for _ in range(int(rng.integers(6, 20))):
            if not shapely.contains_xy(city, *p):
                break
            path.append(p.copy())
            heading += rng.normal(0, 0.35)
            p = p + 150 * np.array([np.cos(heading), np.sin(heading)])
        if len(path) < 3:
            continue
        line, total = shapely.linestrings(path), total + 150 * (len(path) - 1) / 1000
        status = "existing" if rng.random() < 0.9 else "proposed"
        vintage = "before_cutoff" if rng.random() < 0.9 else "after_cutoff"
        if status == "existing" and vintage == "before_cutoff":
            kept_km += line.length / 1000
        geo = shapely.transform(line, lambda a: np.round(np.column_stack(TO_GEO.transform(a[:, 0], a[:, 1])), 6))
        features.append({"type": "Feature", "geometry": shapely.geometry.mapping(geo), "properties": {
            "data_status": STATUS, "segment_id": f"SYN-DRAIN-{len(features):04d}", "status": status, "vintage": vintage,
            "kind": "primary" if rng.random() < 0.3 else "secondary"}})
    (DATA / "SYNTHETIC_drains.geojson").write_text(json.dumps({
        "type": "FeatureCollection", **BANNER, "dataset_id": "H5", "reference_total_km": round(kept_km / 0.95, 2),
        "features": features}) + "\n", encoding="utf-8")

    # M7: condition of each drain. Some records are missing on purpose.
    rng = rng_for("condition")
    condition = np.round(rng.beta(2, 2, len(features)), 3)
    condition[rng.random(len(features)) < 0.1] = np.nan
    save_table("drain_condition", pd.DataFrame({"segment_id": [f["properties"]["segment_id"] for f in features], "condition": condition,
                                                "encroachment_record": rng.choice(["recorded", "not_recorded", "unknown"], len(features), p=[.15, .55, .3])}))

    # M1: rain gauges and daily rain. Years are numbered 1-5, not real years.
    rng = rng_for("rain")
    cells, true_rain = scene.random_cells(scene.inside, CFG["gauges"], rng, 2000), smooth_field(scene.valid.shape, rng, 120)
    ids = [f"SYN-GAUGE-{i:02d}" for i in range(len(cells))]
    points("rain_gauges", pd.DataFrame({"gauge_id": ids, **coordinates(scene, cells)}))
    records = []
    for gauge, (r, c) in zip(ids, cells):
        for year in range(1, CFG["rain_years"] + 1):
            wet = rng.random(CFG["rain_days"]) < 0.45
            rain = np.where(wet, rng.gamma(0.8, 14 * np.exp(0.2 * true_rain[r, c]), CFG["rain_days"]), 0).round(1)
            rain[rng.random(CFG["rain_days"]) < 0.03] = np.nan
            records.append(pd.DataFrame({"gauge_id": gauge, "synthetic_year": year, "synthetic_day": np.arange(1, CFG["rain_days"] + 1), "rain_mm": rain}))
    save_table("rain_daily", pd.concat(records))

    # M3: made-up low points near major roads.
    rng = rng_for("low points")
    cells = scene.random_cells(scene.domain & (scene.major_road <= 60), CFG["low_points"], rng, 300)
    points("low_points", pd.DataFrame({"depth_m": rng.uniform(0.5, 4, len(cells)).round(2), **coordinates(scene, cells)}))

    # H7: well depths. Some wards have too few wells on purpose.
    rng = rng_for("wells")
    cells, trend = scene.random_cells(scene.inside, CFG["wells"], rng), smooth_field(scene.valid.shape, rng, 80)
    records = []
    for i, (r, c) in enumerate(cells):
        base, where = rng.uniform(5, 40), coordinates(scene, np.array([[r, c]]))
        for year in range(1, CFG["well_years"] + 1):
            if rng.random() < 0.07:
                continue
            for season, shift in (("pre_monsoon", 1.5), ("post_monsoon", -1.5)):
                records.append({"well_id": f"SYN-WELL-{i:04d}", "synthetic_year": year, "season": season,
                                "depth_m": round(max(0.5, base + shift + (0.25 + 0.4 * trend[r, c]) * (year - 1) + rng.normal(0, 0.3)), 2),
                                "longitude": where["longitude"][0], "latitude": where["latitude"][0]})
    points("wells", pd.DataFrame(records))

    # H8: made-up recharge sites. Some need a field review or are contaminated.
    rng, n = rng_for("recharge"), CFG["recharge_sites"]
    cells = scene.random_cells(scene.inside, n, rng, 250)
    flag = lambda p: rng.choice(["yes", "no", "unknown"], n, p=p)
    points("recharge_sites", pd.DataFrame({"suitability": rng.uniform(0, 1, n).round(3), "runoff": rng.uniform(0, 1, n).round(3),
                                           "water_quality_ok": flag([.75, .1, .15]), "contaminated": flag([.08, .82, .1]),
                                           "land_access": flag([.7, .1, .2]), **coordinates(scene, cells)}))

    # M6: a made-up register to test matching. Two wards are removed and five areas are changed.
    rng = rng_for("wards")
    register = pd.DataFrame({"ward_key": [p["ward_key"] for p, _ in scene.wards], "area_km2": [round(g.area / 1e6, 5) for _, g in scene.wards]})
    odd = rng.choice(len(register), 7, replace=False)
    register.loc[odd[:5], "area_km2"] *= 1.2
    save_table("ward_register", register.drop(index=odd[5:]))

    # Labels come from a planted pattern. It uses the files above, as the pipeline does, plus unseen noise.
    tables = {name: clean(scene, name, read_table(name))[0] for name in ("rain_gauges", "rain_daily", "low_points")}
    layers, h = build_layers(scene, tables), CFG["hidden_pattern"]
    hidden = np.full(scene.valid.shape, h["intercept"])
    for name in ("tpi_300m", "built_up"):
        hidden += h[name] * standard(scene.cube[scene.names.index(name)], scene.inside)
    for name in ("syn_drain_distance", "syn_rain_total", "syn_low_point_depth"):
        hidden += h[name] * standard(np.log1p(layers[name]) if name == "syn_drain_distance" else layers[name], scene.inside)
    hidden += h["unseen_smooth_field"] * smooth_field(scene.valid.shape, rng_for("unseen"), 40)

    def inspect(cells, prefix, events, per_site, rng):
        effect, rows = dict(zip(events, rng.normal(0, 0.3, len(events)))), []
        for i, (r, c) in enumerate(cells):
            logit, where = hidden[r, c] + rng.normal(0, h["site_noise_sd"]), coordinates(scene, np.array([[r, c]]))
            for event in sorted(rng.choice(events, per_site, replace=False)):
                rows.append({"site_id": f"{prefix}-{i:04d}", "event_id": event, "flooded": int(rng.random() < expit(logit + effect[event])),
                             "longitude": where["longitude"][0], "latitude": where["latitude"][0]})
        return pd.DataFrame(rows)

    rng = rng_for("sites")
    cells = scene.random_cells(scene.domain, CFG["inspected_sites"] + CFG["holdout_sites"], rng, CFG["min_spacing_m"])
    development, holdout = np.split(cells, [CFG["inspected_sites"]])
    points("inspections", inspect(development, "SYN-SITE", [f"SYN-EVENT-{i}" for i in range(1, CFG["events"] + 1)], CFG["inspections_per_site"], rng))
    save_table("holdout_inspections", inspect(holdout, "SYN-HOLDOUT", ["SYN-HOLDOUT-EVENT"], 1, rng), DATA / "holdout_locked")

    # M8: made-up lists. Some entries repeat inspected sites, to test repeat removal.
    rng = rng_for("listed")
    pool = scene.random_cells(scene.domain, 4000, rng)
    score = hidden[pool[:, 0], pool[:, 1]]
    picked = pool[rng.choice(len(pool), CFG["listed_places"], replace=False, p=expit(score) / expit(score).sum())]
    picked = np.vstack([picked, development[rng.choice(len(development), 25, replace=False)]])
    points("listed_places", pd.DataFrame({"list_name": rng.choice(["SYN-LIST-A", "SYN-LIST-B"], len(picked)), **coordinates(scene, picked)}))

    files = sorted(p for p in DATA.rglob("SYNTHETIC_*") if p.is_file())
    save_json(DATA / "SYNTHETIC_manifest.json", {
        "datasets_made": ["H3", "H4", "H5", "H7", "H8", "M1", "M3", "M6", "M7", "M8"],
        "not_made": "H1 and H6 reviewer answers, approvals and real May 2025 records. The locked holdout is a generic stand-in for testing code",
        "injected_bad_rows": injected, "injected_ward_errors": 7,
        "sha256": {str(p.relative_to(DATA)): sha256(p) for p in files}, "rules_sha256": sha256(RULES), "code_sha256": sha256(__file__)})
    print(f"made {len(files)} SYNTHETIC files in {CFG['data']}")


# --- 2. Check the data -------------------------------------------------------------------------

def clean(scene, name, frame):
    """Return usable rows and the number rejected for each reason. Never repair or guess a value."""
    reasons, keep = {}, pd.Series(True, index=frame.index)

    def reject(reason, bad):
        nonlocal keep
        reasons[reason] = int((bad & keep).sum())
        keep &= ~bad

    if TABLES[name][2]:
        reject("missing_location", frame[["latitude", "longitude"]].isna().any(axis=1))
        xy = np.full((len(frame), 2), -1e9)
        ok = keep.to_numpy().copy()
        # Check broad limits first, because (0, 0) is far outside this UTM zone.
        ok &= frame.latitude.between(10, 16).to_numpy() & frame.longitude.between(74, 81).to_numpy()
        xy[ok] = project(frame[ok])
        inside = np.zeros(len(frame), bool)
        for i in np.flatnonzero(ok):
            r, c = scene.cell(*xy[i])
            inside[i] = 0 <= r < scene.valid.shape[0] and 0 <= c < scene.valid.shape[1] and scene.inside[r, c]
        reject("outside_wards_or_map", pd.Series(~inside, index=frame.index))
    content = [c for c in frame if c not in ("record_id", "dataset_id", "data_status")]
    reject("exact_repeat", frame.duplicated(content))
    return frame[keep].reset_index(drop=True), reasons


def check_wards(scene, register):
    """Compare our wards with the made-up register. Hold any ward that is missing or has a different area."""
    area = {p["ward_key"]: g.area / 1e6 for p, g in scene.wards}
    listed = register.set_index("ward_key").area_km2
    missing = sorted(set(area) - set(listed.index))
    different = sorted(k for k in area if k in listed.index and abs(listed[k] - area[k]) / area[k] > CFG["gates"]["ward_area_tolerance"])
    return missing, different


def check_manifest(include_holdout=False):
    manifest = json.loads((DATA / "SYNTHETIC_manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["sha256"].items():
        if ("holdout_locked" not in name or include_holdout) and sha256(DATA / name) != digest:
            raise SystemExit(f"{name} changed after it was generated")
    if manifest["rules_sha256"] != sha256(RULES):
        raise SystemExit("The settings changed after the data was generated. Use a new version")
    return manifest


def load_checked(scene):
    """Load and check every table except the locked holdout."""
    tables, rejected = {}, {}
    for name in TABLES:
        if name != "holdout_inspections":
            tables[name], rejected[name] = clean(scene, name, read_table(name))
    return tables, rejected


def check():
    manifest, scene = check_manifest(), SynScene()
    tables, rejected = load_checked(scene)
    for name, count in manifest["injected_bad_rows"].items():
        if sum(rejected[name].values()) != count:
            raise SystemExit(f"{name}: expected {count} rejected rows, found {rejected[name]}")
    missing, different = check_wards(scene, tables["ward_register"])
    if len(missing) + len(different) != manifest["injected_ward_errors"]:
        raise SystemExit("The ward check did not find every planted error")
    lines, reference = drain_lines()
    everything, _ = drain_lines(pre_cutoff_only=False)
    share = sum(g.length for _, g in lines) / 1000 / reference
    sites = tables["inspections"].groupby("site_id").flooded.max()
    table, repeats = site_table(scene, tables)
    result = {"rows_kept": {k: len(v) for k, v in tables.items()}, "rows_rejected": rejected,
              "all_planted_errors_found": True, "wards_held": {"missing_from_register": len(missing), "different_area": len(different)},
              "drains": {"lines_kept": len(lines), "proposed_or_after_cutoff_removed": len(everything) - len(lines),
                         "length_share_of_made_up_total": share, "passed": bool(share >= CFG["gates"]["drain_length_share"])},
              "sites": {"flooded_at_least_once": int(sites.sum()), "never_flooded_when_checked": int((1 - sites).sum())},
              "listed_places": {"added_for_training_only": int((table.role == "syn_listed").sum()), "removed_as_repeats": repeats}}
    if not result["drains"]["passed"]:
        raise SystemExit("The drain check failed")
    save_json(OUT / "checks.json", result)
    print(json.dumps(result, indent=1, default=float))


# --- 3. Train ----------------------------------------------------------------------------------

def site_table(scene, tables):
    """One row per inspected site, plus training-only listed places. Returns the table and repeat count."""
    sites = tables["inspections"].groupby("site_id").agg(y=("flooded", "max"), longitude=("longitude", "first"), latitude=("latitude", "first")).reset_index()
    xy = project(sites)
    # The benchmark code expects these role names. Here they mean checked flooded and checked not flooded.
    sites = pd.DataFrame({"row_id": sites.site_id, "role": np.where(sites.y == 1, "listed", "background"), "y": sites.y, "x": xy[:, 0], "y_m": xy[:, 1]})
    listed, kept, repeats = tables["listed_places"], [tuple(p) for p in xy], 0
    extra = []
    for record, p in zip(listed.record_id, project(listed)):
        if cKDTree(kept).query(p)[0] < 100:
            repeats += 1
            continue
        kept.append(tuple(p))
        extra.append({"row_id": record, "role": "syn_listed", "y": 1, "x": p[0], "y_m": p[1]})
    table = pd.concat([sites, pd.DataFrame(extra)], ignore_index=True)
    table["cells"] = [[scene.cell(x, y)] for x, y in zip(table.x, table.y_m)]
    table["fold"] = fold_of(table[["x", "y_m"]].to_numpy(), scene.folds)
    table["block_id"] = [block_of(x, y, 2000) for x, y in zip(table.x, table.y_m)]
    return table, repeats


def features_for(table, focal):
    rows = np.array([c[0] for c in table.cells])
    X = focal[:, rows[:, 0], rows[:, 1]].T.astype("float32")
    if not np.isfinite(X).all():
        raise SystemExit("A site has missing inputs")
    return X


def practice_config(scene):
    config = json.loads(json.dumps(scene.config))
    config["seed"] = CFG["seed"]
    config["models"]["hydro_unet"]["priors"] = CFG["unet_priors"]
    config["explanations"]["feature_groups"]["synthetic_drains"] = ["syn_drain_distance"]
    config["explanations"]["feature_groups"]["synthetic_rain"] = ["syn_rain_total", "syn_rain_p95"]
    config["explanations"]["feature_groups"]["synthetic_low_points"] = ["syn_low_point_depth"]
    return config


def train():
    if (OUT / "freeze.json").exists():
        raise SystemExit("This version is frozen. Use a new version to train again")
    if not (OUT / "checks.json").exists():
        raise SystemExit("Run the check stage first")
    check_manifest()
    start, scene = time.time(), SynScene()
    tables, _ = load_checked(scene)
    focal = add_layers(scene, build_layers(scene, tables))
    config = practice_config(scene)
    scene.config = config
    full, _ = site_table(scene, tables)
    table = full[full.role != "syn_listed"].reset_index(drop=True)
    X, models = features_for(table, focal), CFG["models"]
    torch.use_deterministic_algorithms(True)
    log = lambda text: print(f"[{time.time() - start:5.0f}s] {text}", flush=True)
    log(f"SYNTHETIC sites: {int(table.y.sum())} flooded, {int((1 - table.y).sum())} not flooded")

    patches = hb.Patches(scene, config["support"]["radius_m"])
    pred, decisions, sizes, importance, _, cams = hb.cross_validate(scene, table, X, models, config, patches, thresholds=True, explain=True, log=log)
    summary, draws = hb.summarise(pred, models, config, decisions)
    del patches
    chosen = hb.select(summary, config["selection"])
    grouped = pd.DataFrame(importance[chosen])
    ranking = grouped[grouped.kind == "group"].groupby("feature").ap_drop.mean().sort_values(ascending=False)
    trees = max(("random_forest", "xgboost"), key=lambda m: summary[m]["mean_average_precision"])
    paired = {f"{m}_minus_{trees}": {"ap_difference": summary[m]["mean_average_precision"] - summary[trees]["mean_average_precision"],
                                     "ap_difference_95ci": hb.interval(draws[m][:, 0] - draws[trees][:, 0])} for m in models if m != trees}

    # Shuffle labels within each area. Scores should be close to random; if not, data may be leaking.
    shuffled, rng = table.copy(), rng_for("shuffle")
    for f in shuffled.fold.unique():
        index = shuffled.index[shuffled.fold == f]
        shuffled.loc[index, "y"] = rng.permutation(shuffled.loc[index, "y"].to_numpy())
    shuffled["role"] = np.where(shuffled.y == 1, "listed", "background")
    shuffled_pred, *_ = hb.cross_validate(scene, shuffled, X, list(hb.TABULAR), config, log=lambda text: None)
    null, _ = hb.summarise(shuffled_pred, list(hb.TABULAR), config, intervals=False)
    null = {m: null[m]["mean_roc_auc"] for m in hb.TABULAR}
    low, high = CFG["gates"]["shuffled_auc_limits"]
    if not all(low <= v <= high for v in null.values()):
        raise SystemExit(f"Shuffled-label scores are not close to random. Look for a leak before going on: {null}")
    log(f"shuffled-label check passed: {null}")

    # Add listed places to training only. Score the same inspected sites, with the same purge.
    X_all, xy_all, y_all = features_for(full, focal), full[["x", "y_m"]].to_numpy(), full.y.to_numpy()
    is_site, added = (full.role != "syn_listed").to_numpy(), {}
    for m in ("random_forest", "xgboost"):
        scores = []
        for f in sorted(table.fold.unique()):
            test = np.flatnonzero(is_site & (full.fold == f).to_numpy())
            other = np.flatnonzero((full.fold != f).to_numpy())
            rows = other[purge(xy_all[other], xy_all[test], config["folds"]["purge_chebyshev_m"])]
            score = hb.fit_tabular(m, X_all[rows], y_all[rows], scene.names, config)(X_all[test])
            scores.append((average_precision_score(y_all[test], score), roc_auc_score(y_all[test], score)))
        ap, auc = np.mean(scores, axis=0)
        added[m] = {"ap": round(float(ap), 4), "auc": round(float(auc), 4), "ap_change": round(float(ap - summary[m]["mean_average_precision"]), 4)}

    # Train the chosen model on all inspected sites, then make a practice map.
    fit = hb.fit_ft if chosen == "ft_transformer" else lambda *a: hb.fit_tabular(chosen, *a)
    predict = fit(X, table.y.to_numpy(), scene.names, config)
    index, flat, score = np.flatnonzero(scene.inside.ravel()), focal.reshape(len(scene.names), -1), np.full(scene.valid.size, -9999, "float32")
    for s in range(0, len(index), 200000):
        i = index[s:s + 200000]
        score[i] = predict(flat[:, i].T)
    path = OUT / "SYNTHETIC_score.tif"
    base = {k: scene.profile[k] for k in ("crs", "transform", "width", "height")}
    with rasterio.open(path, "w", driver="GTiff", count=1, dtype="float32", nodata=-9999, compress="deflate", **base) as dst:
        dst.write(score.reshape(scene.valid.shape), 1)
        dst.update_tags(STATUS="SYNTHETIC PRACTICE RUN. NOT A FLOOD MAP", MODEL=chosen, VERSION=CFG["version"])
    cut = float(np.quantile(score[index], 0.9))
    out = pred[["row_id", "y", "fold", *models]].rename(columns={"y": "synthetic_flooded"})
    out.insert(0, "data_status", STATUS)
    out.round(6).to_csv(OUT / "SYNTHETIC_held_out_predictions.csv", index=False, lineterminator="\n")
    save_json(OUT / "training.json", {
        "labels": "Made-up inspected sites: 1 = flooded in at least one made-up event; 0 = never flooded when checked",
        "features": scene.names, "split_sizes": sizes, "models": summary, "paired_differences": paired,
        "shuffled_label_auc_expect_about_0.5": null, "listed_places_added_to_training_only": added,
        "selected_for_practice_map": chosen, "grouped_importance_ap_drop": ranking.round(5).to_dict(),
        "planted_pattern": {k: v for k, v in CFG["hidden_pattern"].items() if k != "note"},
        "grad_cam_rows": len(cams), "high_class_cutoff": cut, "map_sha256": sha256(path), "runtime_s": round(time.time() - start),
        "code_sha256": {"dry_run": sha256(__file__), "benchmark": sha256(hb.__file__)}})
    log(f"selected for the practice map: {chosen}")


# --- 4. Ward results and rankings --------------------------------------------------------------

def ward_groundwater(wells, ward_of):
    """Average change in well depth, matched by well and season. Wards with too few records are unknown."""
    wells = wells.assign(ward=ward_of(wells))
    out = {}
    for ward, group in wells.groupby("ward"):
        years = group.groupby("well_id").synthetic_year.nunique()
        good = years[years >= CFG["gates"]["min_well_years"]].index
        if len(good) < CFG["gates"]["min_wells_per_ward"]:
            continue
        changes = []
        for _, g in group[group.well_id.isin(good)].groupby(["well_id", "season"]):
            g = g.sort_values("synthetic_year")
            if g.synthetic_year.nunique() >= CFG["gates"]["min_well_years"]:
                changes.append(g.depth_m.iloc[-1] - g.depth_m.iloc[0])
        if changes:
            out[ward] = float(np.mean(changes))
    return out


def weighted(parts, weights):
    """Weighted score. If any part is missing, the score is missing, so gaps cannot raise a rank."""
    return float(sum(weights[k] * parts[k] for k in weights)) if all(np.isfinite(parts[k]) for k in weights) else np.nan


def products():
    training = json.loads((OUT / "training.json").read_text(encoding="utf-8"))
    path = OUT / "SYNTHETIC_score.tif"
    if sha256(path) != training["map_sha256"]:
        raise SystemExit("The practice map changed after training")
    check_manifest()
    scene = SynScene()
    tables, _ = load_checked(scene)
    with rasterio.open(path) as src:
        score = src.read(1)
    keys = np.array([""] + [p["ward_key"] for p, _ in scene.wards])
    ordered = np.sort(score[scene.inside])
    share_below = lambda v: np.searchsorted(ordered, v, side="right") / len(ordered)
    cells_of = lambda xy: np.array([scene.cell(x, y) for x, y in np.asarray(xy).reshape(-1, 2)])
    ward_of_xy = lambda xy: keys[scene.ward_ids[tuple(cells_of(xy).T)]]
    missing, different = check_wards(scene, tables["ward_register"])
    held = set(missing) | set(different)
    R, groundwater = CFG["ranking"], ward_groundwater(tables["wells"], lambda frame: ward_of_xy(project(frame)))

    wards = []
    for i, (p, g) in enumerate(scene.wards):
        cells = (scene.ward_ids == i + 1) & scene.inside
        n, people = int(cells.sum()), p["population_estimate_2025_on_valid_support"]
        wards.append({"ward_key": p["ward_key"], "high_class_share": float((score[cells] >= training["high_class_cutoff"]).mean()) if n else np.nan,
                      "people_per_km2": (people / (g.area / 1e6)) if people is not None else np.nan,
                      "groundwater_change_m": groundwater.get(p["ward_key"], np.nan), "register_match": p["ward_key"] not in held})
    wards = pd.DataFrame(wards).set_index("ward_key")
    density = wards.people_per_km2.rank(pct=True)
    ok = wards.register_match & wards.high_class_share.notna()
    limit = wards[ok].high_class_share.quantile(0.75)
    known = ok & wards.groundwater_change_m.notna()
    wards["dual_stress"] = ((wards.high_class_share >= limit) & (wards.groundwater_change_m >= CFG["gates"]["stress_deepening_m"])).where(known).astype("boolean")

    # Drain cleaning: score pieces of up to 200 m, then combine them by ward.
    condition = tables["drain_condition"].set_index("segment_id").condition
    seen = tables["inspections"]
    seen_xy = project(seen)
    tree, events, flooded = cKDTree(seen_xy), seen.event_id.to_numpy(), seen.flooded.to_numpy()
    segments = []
    for p, line in drain_lines()[0]:
        pieces = int(np.ceil(line.length / R["drain_segment_m"]))
        for j in range(pieces):
            middle = line.interpolate((j + 0.5) / pieces, normalized=True)
            r, c = scene.cell(middle.x, middle.y)
            if not scene.inside[r, c]:
                continue
            near = tree.query_ball_point([middle.x, middle.y], R["recurrence_radius_m"])
            checked = set(events[near])
            wet = {e for e, f in zip(events[near], flooded[near]) if f}
            ward = keys[scene.ward_ids[r, c]]
            parts = {"susceptibility": share_below(score[r, c]), "exposure": density.get(ward, np.nan), "condition": condition.get(p["segment_id"], np.nan),
                     "recurrence": len(wet) / len(checked) if len(checked) >= R["min_recurrence_events"] else np.nan}
            value = weighted(parts, R["drain_weights"])
            segments.append({"data_status": STATUS, "piece_id": f"{p['segment_id']}-{j:02d}", "ward_key": ward, "length_m": line.length / pieces, **parts,
                             "events_checked": len(checked), "score": value, "status": "scored" if np.isfinite(value) else "needs_data"})
    segments = pd.DataFrame(segments)
    drain_rank = {}
    for ward, g in segments.groupby("ward_key"):
        scored = g[g.score.notna()]
        if ward in held or scored.length_m.sum() < R["min_scored_length_share"] * g.length_m.sum():
            continue
        over = scored.length_m[scored.score >= R["drain_cutoff"]].sum() / scored.length_m.sum()
        drain_rank[ward] = 0.6 * np.average(scored.score, weights=scored.length_m) + 0.4 * over
    wards["drain_score"] = pd.Series(drain_rank, dtype=float)

    # Recharge: reject known problems, hold unknown values for field review, and rank the rest.
    change = pd.Series(groundwater)
    stress = change.rank(pct=True)
    sites, site_cells = tables["recharge_sites"].copy(), cells_of(project(tables["recharge_sites"]))
    sites["ward_key"] = keys[scene.ward_ids[tuple(site_cells.T)]]
    bad = (sites.contaminated == "yes") | (sites.water_quality_ok == "no") | (sites.land_access == "no")
    unknown = sites[["contaminated", "water_quality_ok", "land_access"]].eq("unknown").any(axis=1) | ~sites.ward_key.isin(stress.index)
    sites["status"] = np.where(bad, "excluded", np.where(unknown, "needs_field_review", "eligible"))
    benefit = share_below(score[tuple(site_cells.T)])
    sites["score"] = [weighted({"groundwater": stress.get(w, np.nan), "suitability": s, "runoff": q, "flood_benefit": b}, R["recharge_weights"]) if st == "eligible" else np.nan
                      for w, s, q, b, st in zip(sites.ward_key, sites.suitability, sites.runoff, benefit, sites.status)]
    recharge = sites[(sites.status == "eligible") & ~sites.ward_key.isin(held)].groupby("ward_key").score.median()
    wards["recharge_score"] = recharge
    for name in ("drain", "recharge"):
        wards[f"{name}_rank"] = wards[f"{name}_score"].rank(ascending=False, method="min").astype("Int64")
        wards[f"{name}_status"] = np.where(wards[f"{name}_score"].notna(), "ranked", "needs_data")
    wards = wards.reset_index()
    wards.insert(0, "data_status", STATUS)
    for name, frame in (("wards", wards), ("drain_pieces", segments), ("recharge_sites", sites)):
        frame.round(5).to_csv(OUT / f"SYNTHETIC_{name}_results.csv", index=False, lineterminator="\n")
    result = {"wards": len(wards), "wards_held_by_register_check": len(held),
              "groundwater": {"wards_with_enough_records": len(groundwater), "wards_unknown": len(wards) - len(groundwater)},
              "dual_stress": {"wards": int(wards.dual_stress.sum()), "out_of_wards_with_both_results": int(wards.dual_stress.notna().sum())},
              "drain_pieces": segments.status.value_counts().to_dict(), "wards_with_drain_rank": int(wards.drain_rank.notna().sum()),
              "recharge_sites": sites.status.value_counts().to_dict(), "wards_with_recharge_rank": int(wards.recharge_rank.notna().sum()),
              "encroachment_records": tables["drain_condition"].encroachment_record.value_counts().to_dict(),
              "note": "All rankings are SYNTHETIC. Never use them to choose real wards, drains or recharge sites"}
    save_json(OUT / "products.json", result)
    print(json.dumps(result, indent=1, default=float))


# --- 5. Freeze, then test once -----------------------------------------------------------------

def frozen_files():
    return {"rules": sha256(RULES), "map": sha256(OUT / "SYNTHETIC_score.tif"), "training": sha256(OUT / "training.json"),
            "products": sha256(OUT / "products.json"), "data_manifest": sha256(DATA / "SYNTHETIC_manifest.json"),
            "code": sha256(__file__), "benchmark_code": sha256(hb.__file__)}


def final_test():
    result_path, freeze_path = OUT / "final_test.json", OUT / "freeze.json"
    if result_path.exists():
        raise SystemExit("The one-time practice test has already been run")
    if freeze_path.exists():
        if json.loads(freeze_path.read_text(encoding="utf-8"))["sha256"] != frozen_files():
            raise SystemExit("Something changed after the freeze. The holdout stays locked")
    else:
        save_json(freeze_path, {"sha256": frozen_files(), "note": "Saved before opening the holdout"})
    check_manifest(include_holdout=True)
    scene = SynScene()
    holdout, rejected = clean(scene, "holdout_inspections", read_table("holdout_inspections", DATA / "holdout_locked"))
    tables, _ = load_checked(scene)
    table, _ = site_table(scene, tables)
    training = table[table.role != "syn_listed"]
    with rasterio.open(OUT / "SYNTHETIC_score.tif") as src:
        score_map = src.read(1)
    xy, y = project(holdout), holdout.flooded.to_numpy()
    score = np.array([score_map[scene.cell(*p)] for p in xy])
    distance = cKDTree(training[["x", "y_m"]].to_numpy()).query(xy)[0]

    def measure(mask):
        out = {"sites": int(mask.sum()), "flooded": int(y[mask].sum())}
        if 0 < y[mask].sum() < mask.sum():
            out.update(average_precision=round(float(average_precision_score(y[mask], score[mask])), 4), roc_auc=round(float(roc_auc_score(y[mask], score[mask])), 4))
        else:
            out["note"] = "Not scored: needs both flooded and not-flooded sites"
        return out

    result = {"all_sites": measure(np.ones(len(y), bool)), "rejected_rows": rejected,
              "by_distance_from_training_site": {"under_300m": measure(distance < 300), "300m_to_1200m": measure((distance >= 300) & (distance < 1200)),
                                                 "1200m_or_more": measure(distance >= 1200)},
              "note": "Generic SYNTHETIC stand-in. It is not the May 2025 test and does not replace it"}
    save_json(result_path, result)
    print(json.dumps(result, indent=1, default=float))


STAGES = {"generate": generate, "check": check, "train": train, "products": products, "final-test": final_test}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("stage", choices=[*STAGES, "all"])
    stage = parser.parse_args().stage
    print("*** SYNTHETIC PRACTICE RUN. NOT REAL FLOOD RESULTS ***", file=sys.stderr)
    for name in STAGES if stage == "all" else [stage]:
        print(f"\n== {name}", flush=True)
        STAGES[name]()


if __name__ == "__main__":
    main()
