"""Build the Landsat historical water and built-up change products.

python -m scripts.build_historical_change

Reads the pinned scenes and references from scripts.fetch_historical_change and writes
runs/historical_change/v0.1/. Rules come from configs/historical_change_v0.1.json.
These are reporting layers. They must not be used as susceptibility predictors.
"""

import csv
import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import shapes
from scipy import ndimage
from sklearn.ensemble import RandomForestClassifier

from scripts.hc_common import (
    ABSENT, BANDS, CONFIG, CONFIG_PATH, GRID, INTERMITTENT, OUTPUT, PERSISTENT, RAW, ROOT, UNKNOWN,
    VERSION, clear_mask, harmonize, indices, persistence, reflectance, sensor, sha256,
)
from scripts.fetch_historical_change import ASSETS

NODATA = -9999.0
CELL_KM2 = GRID.cell * GRID.cell / 1e6
EPOCHS = {"historical": "1988_1992", "recent": "2023_2025"}
FEATURES = CONFIG["built"]["features"]
WATER_CHANGE = {int(k): v for k, v in CONFIG["change_classes"]["water_change"].items()}
BUILT_CHANGE = {int(k): v for k, v in CONFIG["change_classes"]["built_change"].items()}
STATE = {ABSENT: "absent", INTERMITTENT: "intermittent", PERSISTENT: "persistent", UNKNOWN: "unknown"}
PROTECTED = ["runs/phase2/v0.2/predictors_30m.tif", "runs/phase2/v0.2/valid_mask_30m.tif",
             "runs/phase2/v0.2/feature_manifest.json"]


def log(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


# ---------------------------------------------------------------- composites

def load_scene(directory, scene):
    with np.load(directory / f"{scene['id']}.npz") as data:
        clear = clear_mask(data["qa_pixel"], data["qa_radsat"], scene["platform"])
        bands = {}
        for name, asset in zip(BANDS, ASSETS):
            value = reflectance(data[asset])
            value[~clear] = np.nan
            bands[name] = value
    usable = np.logical_and.reduce([np.isfinite(v) for v in bands.values()])
    for value in bands.values():
        value[~usable] = np.nan
    return bands, usable


def composites(scenes, directory):
    """Per-year and per-epoch medians (unharmonized), clear counts and a scene table."""
    years, epoch_stack, counts, table = {}, {}, {}, []
    for epoch in EPOCHS:
        epoch_scenes = [s for s in scenes if s["epoch"] == epoch]
        counts[epoch] = np.zeros((GRID.height, GRID.width), np.uint8)
        epoch_stack[epoch] = {b: [] for b in BANDS}
        for year in sorted({s["year"] for s in epoch_scenes}):
            stack = {b: [] for b in BANDS}
            for scene in [s for s in epoch_scenes if s["year"] == year]:
                bands, usable = load_scene(directory, scene)
                counts[epoch] += usable
                table.append({"scene_id": scene["id"], "epoch": epoch, "year": year,
                              "date": scene["datetime"][:10], "platform": scene["platform"],
                              "sensor": sensor(scene["platform"]),
                              "scene_cloud_cover_pct": scene["scene_cloud_cover"],
                              "clear_fraction_of_grid": round(float(usable.mean()), 4)})
                for b in BANDS:
                    stack[b].append(bands[b])
                    epoch_stack[epoch][b].append(bands[b])
            with np.errstate(all="ignore"), _quiet():
                years[(epoch, year)] = {b: np.nanmedian(np.stack(stack[b]), axis=0) for b in BANDS}
            years[(epoch, year)]["platform"] = "landsat-5" if epoch == "historical" else "landsat-8"
            log("composite", epoch, year, len(stack["red"]), "scenes")
        with _quiet():
            epoch_stack[epoch] = {b: np.nanmedian(np.stack(v), axis=0) for b, v in epoch_stack[epoch].items()}
    return years, epoch_stack, counts, table


class _quiet:
    def __enter__(self):
        import warnings
        self._w = warnings.catch_warnings()
        self._w.__enter__()
        warnings.simplefilter("ignore", RuntimeWarning)

    def __exit__(self, *exc):
        self._w.__exit__(*exc)


def year_features(years, variant, counter):
    """Harmonized bands plus indices for each year composite; validity per year."""
    out = {}
    for key, composite in years.items():
        bands = harmonize({b: composite[b] for b in BANDS}, composite["platform"], variant)
        features = dict(bands) | indices(bands, counter)
        valid = np.logical_and.reduce([np.isfinite(features[f]) for f in FEATURES])
        out[key] = (features, valid)
    return out


# ---------------------------------------------------------------- helpers

def block_ids():
    size = int(CONFIG["blocks"]["size_m"] // GRID.cell)
    rows, cols = np.indices((GRID.height, GRID.width))
    ids = (rows // size) * 1000 + cols // size
    unique = np.unique(ids)
    rng = np.random.default_rng(CONFIG["blocks"]["seed"])
    held = rng.choice(unique, int(round(len(unique) * CONFIG["blocks"]["held_out_fraction"])), replace=False)
    return np.isin(ids, held)


def sample(mask, n, rng):
    cells = np.flatnonzero(mask)
    if len(cells) > n:
        cells = rng.choice(cells, n, replace=False)
    return np.sort(cells)


def remove_small(persistent, minimum):
    if minimum <= 1:
        return persistent.copy()
    labels, count = ndimage.label(persistent, structure=np.ones((3, 3)))
    sizes = np.bincount(labels.ravel())
    keep = sizes >= minimum
    keep[0] = False
    return keep[labels]


def classify_epochs(per_year, valid_counts, positive_fn, epoch):
    keys = [k for k in per_year if k[0] == epoch]
    k = np.zeros((GRID.height, GRID.width), np.uint8)
    v = np.zeros_like(k)
    for key in keys:
        features, valid = per_year[key]
        k += valid & positive_fn(key, features)
        v += valid
    state = persistence(k, v)
    state[valid_counts[epoch] < 3] = UNKNOWN
    return state, k, v


def balanced_accuracy(truth, predicted):
    truth = np.asarray(truth, bool)
    predicted = np.asarray(predicted, bool)
    tpr = (predicted & truth).sum() / max(truth.sum(), 1)
    tnr = (~predicted & ~truth).sum() / max((~truth).sum(), 1)
    return float((tpr + tnr) / 2), float(tpr), float(tnr)


# ---------------------------------------------------------------- water

def fit_water(per_year, refs, held, rng):
    wc = refs
    water = (wc["worldcover_2021_class_80"] >= 0.999) & ~held
    land = (sum(wc[f"worldcover_2021_class_{c}"] for c in (10, 20, 30, 40, 50, 60)) >= 0.999) & ~held
    water_cells = sample(water, 3000, rng)
    land_cells = sample(land, 6000, rng)
    rows = []
    for key, (features, valid) in per_year.items():
        if key[0] != "recent":
            continue
        for cells, label in ((water_cells, 1), (land_cells, 0)):
            ok = valid.ravel()[cells]
            rows.append(np.column_stack([features["mndwi"].ravel()[cells][ok], features["ndvi"].ravel()[cells][ok],
                                         np.full(ok.sum(), label)]))
    rows = np.vstack(rows)
    grid = np.round(np.arange(-0.30, 0.6001, 0.01), 2)
    scores = [balanced_accuracy(rows[:, 2] == 1, (rows[:, 0] > t) & (rows[:, 0] > rows[:, 1]))[0] for t in grid]
    best = float(grid[int(np.argmax(scores))])
    return best, {"threshold": best, "balanced_accuracy_fit": max(scores), "rows": int(len(rows)),
                  "water_cells": int(len(water_cells)), "non_water_cells": int(len(land_cells)),
                  "scan": {f"{t:.2f}": round(s, 4) for t, s in zip(grid, scores)}}, \
        np.concatenate([water_cells, land_cells])


def water_held_out(per_year, refs, held, threshold, rng):
    water = (refs["worldcover_2021_class_80"] >= 0.999) & held
    land = (sum(refs[f"worldcover_2021_class_{c}"] for c in (10, 20, 30, 40, 50, 60)) >= 0.999) & held
    cells = {1: sample(water, 3000, rng), 0: sample(land, 6000, rng)}
    truth, predicted, kind, dark = [], [], [], []
    dominant = np.argmax(np.stack([refs[f"worldcover_2021_class_{c}"] for c in (10, 20, 30, 40, 50, 60)]), axis=0)
    for key, (features, valid) in per_year.items():
        if key[0] != "recent":
            continue
        brightness = np.mean([features[b] for b in BANDS], axis=0)
        for label, idx in cells.items():
            ok = valid.ravel()[idx]
            m = features["mndwi"].ravel()[idx][ok]
            n = features["ndvi"].ravel()[idx][ok]
            truth.append(np.full(ok.sum(), label))
            predicted.append((m > threshold) & (m > n))
            kind.append(np.where(label == 1, -1, dominant.ravel()[idx][ok]))
            dark.append(brightness.ravel()[idx][ok])
    truth, predicted, kind, dark = map(np.concatenate, (truth, predicted, kind, dark))
    ba, tpr, tnr = balanced_accuracy(truth == 1, predicted)
    names = ("tree", "shrub", "grass", "crop", "built", "bare")
    land_rows = truth == 0
    cutoff = np.quantile(dark[land_rows], 0.1)
    false_water = {names[i]: round(float(predicted[land_rows & (kind == i)].mean()), 4)
                   for i in range(6) if (land_rows & (kind == i)).any()}
    false_water["darkest_10pct_land"] = round(float(predicted[land_rows & (dark <= cutoff)].mean()), 4)
    return {"balanced_accuracy": round(ba, 4), "water_detected": round(tpr, 4), "land_kept": round(tnr, 4),
            "rows": int(len(truth)), "false_water_rate_by_worldcover_class": false_water,
            "note": "Agreement with WorldCover 2021 in held-out blocks; not accuracy."}


def choose_variant(epoch_display, refs):
    stable = (refs["jrc_occurrence"] >= 80) & (refs["jrc_occurrence"] <= 100) & (refs["jrc_transitions"] == 1)
    stable = ndimage.binary_erosion(stable, structure=np.ones((3, 3)), iterations=1)
    result = {"pseudo_invariant_cells": int(stable.sum())}
    recent = harmonize(epoch_display["recent"], "landsat-8", "none")
    recent_m = indices(recent)["mndwi"][stable]
    result["recent_median_mndwi"] = float(np.nanmedian(recent_m))
    for variant in ("none", "roy2016_ols"):
        hist = harmonize(epoch_display["historical"], "landsat-5", variant)
        result[f"historical_median_mndwi_{variant}"] = float(np.nanmedian(indices(hist)["mndwi"][stable]))
    diff = {v: abs(result[f"historical_median_mndwi_{v}"] - result["recent_median_mndwi"])
            for v in ("none", "roy2016_ols")}
    result["absolute_difference"] = {k: round(v, 4) for k, v in diff.items()}
    if result["pseudo_invariant_cells"] < 100:
        result["chosen"] = CONFIG["harmonization"]["primary"]
        result["fallback"] = "fewer than 100 pseudo-invariant cells"
    else:
        result["chosen"] = "none" if diff["none"] < diff["roy2016_ols"] else "roy2016_ols"
    return result["chosen"], result, stable


def water_maps(per_year, counts, threshold, refs, held):
    positive = lambda key, f: (f["mndwi"] > threshold) & (f["mndwi"] > f["ndvi"])
    raw = {e: classify_epochs(per_year, counts, positive, e) for e in EPOCHS}
    truth = refs["worldcover_2021_class_80"] >= 0.5
    state = raw["recent"][0]
    known = (state != UNKNOWN) & ~held
    scores = {}
    for minimum in CONFIG["water"]["min_patch_cells_candidates"]:
        mapped = remove_small(state == PERSISTENT, minimum) & known
        tp = (mapped & truth & known).sum()
        f1 = 2 * tp / max(mapped.sum() + (truth & known).sum(), 1)
        scores[minimum] = round(float(f1), 4)
    minimum = min(k for k, v in scores.items() if v == max(scores.values()))
    out = {}
    for epoch, (state, k, v) in raw.items():
        state = state.copy()
        persistent = state == PERSISTENT
        state[persistent & ~remove_small(persistent, minimum)] = ABSENT
        out[epoch] = (state, k, v)
    return out, {"min_patch_cells": minimum, "f1_by_candidate": scores}


# ---------------------------------------------------------------- built-up

def built_fit_cells(refs, held, valid, rng, use_held):
    blocks = held if use_held else ~held
    jrc_water = (refs["jrc_occurrence"] > 0) & (refs["jrc_occurrence"] <= 100)
    no_settlement = ndimage.maximum_filter(refs["wsf_settled_by_2015"], size=3) <= 1e-6
    wc_land = sum(refs[f"worldcover_2021_class_{c}"] for c in (10, 20, 30, 40, 60))
    io_land = sum(refs[f"io_lulc_2023_class_{c}"] for c in (2, 5, 8, 11))
    rules = {
        "historical": {1: (refs["wsf_settled_by_1990"] >= 0.9) & ~jrc_water,
                       0: no_settlement & ~jrc_water},
        "recent": {1: (refs["worldcover_2021_class_50"] >= 0.9) & (refs["io_lulc_2023_class_7"] >= 0.9),
                   0: (wc_land >= 0.9) & (io_land >= 0.9)},
    }
    limit = CONFIG["built"]["max_fit_cells_per_class_per_epoch"]
    return {(epoch, label): sample(mask & blocks & valid[epoch], limit, rng)
            for epoch, classes in rules.items() for label, mask in classes.items()}


def built_rows(per_year, cells):
    X, y, epochs = [], [], []
    for (epoch, label), idx in cells.items():
        for key, (features, valid) in per_year.items():
            if key[0] != epoch:
                continue
            ok = valid.ravel()[idx]
            X.append(np.column_stack([features[f].ravel()[idx][ok] for f in FEATURES]))
            y.append(np.full(ok.sum(), label))
            epochs.append(np.full(ok.sum(), epoch))
    return np.vstack(X), np.concatenate(y), np.concatenate(epochs)


def train_built(per_year, fit_cells, held_cells):
    X, y, _ = built_rows(per_year, fit_cells)
    params = CONFIG["built"]["classifier"]
    model = RandomForestClassifier(n_estimators=params["n_estimators"], min_samples_leaf=params["min_samples_leaf"],
                                   max_features=params["max_features"], class_weight=params["class_weight"],
                                   random_state=params["random_state"], n_jobs=-1)
    model.fit(X, y)
    Xh, yh, eh = built_rows(per_year, held_cells)
    predicted = model.predict_proba(Xh)[:, 1] >= CONFIG["built"]["probability_cutoff"]
    held = {}
    for epoch in EPOCHS:
        m = eh == epoch
        ba, tpr, tnr = balanced_accuracy(yh[m] == 1, predicted[m])
        held[epoch] = {"balanced_accuracy": round(ba, 4), "built_detected": round(tpr, 4),
                       "non_built_kept": round(tnr, 4), "rows": int(m.sum())}
    counts = {f"{e}_{'built' if l else 'non_built'}": int(len(c)) for (e, l), c in fit_cells.items()}
    adequate = (min(counts.values()) >= 300
                and all(h["balanced_accuracy"] >= 0.80 for h in held.values()))
    importance = dict(zip(FEATURES, np.round(model.feature_importances_, 4).tolist()))
    return model, {"fit_cells": counts, "fit_rows": int(len(y)), "held_out_agreement": held,
                   "adequate": adequate, "feature_importance": importance,
                   "note": "Held-out agreement is with the fit products in held-out blocks, not accuracy."}


def built_maps(model, per_year, counts):
    probability = {}
    for key, (features, valid) in per_year.items():
        p = np.full((GRID.height, GRID.width), np.nan, np.float32)
        idx = np.flatnonzero(valid)
        X = np.column_stack([features[f].ravel()[idx] for f in FEATURES])
        values = np.empty(len(idx), np.float32)
        for start in range(0, len(idx), 400_000):
            values[start:start + 400_000] = model.predict_proba(X[start:start + 400_000])[:, 1]
        p.ravel()[idx] = values
        probability[key] = p
        log("built probability", *key)
    cutoff = CONFIG["built"]["probability_cutoff"]
    positive = lambda key, f: np.nan_to_num(probability[key], nan=0) >= cutoff
    out = {}
    for epoch in EPOCHS:
        state, k, v = classify_epochs(per_year, counts, positive, epoch)
        with _quiet():
            mean = np.nanmean(np.stack([probability[key] for key in probability if key[0] == epoch]), axis=0)
        out[epoch] = (state, k, v, mean)
    return out


# ---------------------------------------------------------------- change and summaries

def change_layers(water, built, common):
    wh, wr = water["historical"][0], water["recent"][0]
    bh, br = built["historical"][0], built["recent"][0]
    wc = np.full(wh.shape, UNKNOWN, np.uint8)
    wc[(wh == ABSENT) & (wr == ABSENT)] = 6
    wc[(wh == INTERMITTENT) | (wr == INTERMITTENT)] = 5
    wc[(wh == PERSISTENT) & (wr == PERSISTENT)] = 1
    wc[(wh == ABSENT) & (wr == PERSISTENT)] = 2
    loss = (wh == PERSISTENT) & (wr == ABSENT)
    wc[loss & (br == PERSISTENT)] = 3
    wc[loss & (br != PERSISTENT)] = 4
    wc[~common] = UNKNOWN
    bc = np.full(wh.shape, UNKNOWN, np.uint8)
    bc[(bh == ABSENT) & (br == ABSENT)] = 4
    bc[(bh == PERSISTENT) & (br == ABSENT)] = 3
    bc[(bh == ABSENT) & (br == PERSISTENT)] = 2
    bc[(bh == PERSISTENT) & (br == PERSISTENT)] = 1
    bc[(bh == INTERMITTENT) | (br == INTERMITTENT)] = 5
    bc[(wh == PERSISTENT) | (wr == PERSISTENT)] = 6
    bc[~common] = UNKNOWN
    return wc, bc


def area_rows(layer, classes, name, footprint):
    rows = []
    total = int(footprint.sum())
    for code, label in classes.items():
        n = int(((layer == code) & footprint).sum()) if code != UNKNOWN else int((layer == UNKNOWN).sum())
        rows.append({"layer": name, "class_code": code, "class": label, "cells": n,
                     "area_km2": round(n * CELL_KM2, 3),
                     "share_of_footprint": round(n / total, 5) if code != UNKNOWN and total else None})
    return rows


def crosstab(name, mine, other, mask):
    mine, other = mine & mask, other & mask
    both = int((mine & other).sum())
    return {"check": name, "mapped_cells": int(mine.sum()), "product_cells": int(other.sum()),
            "both_cells": both,
            "share_of_mapped_confirmed_by_product": round(both / max(int(mine.sum()), 1), 4),
            "share_of_product_found_in_map": round(both / max(int(other.sum()), 1), 4),
            "cells_compared": int(mask.sum())}


def block_correlation(mine, product, mask, size=33):
    h, w = (GRID.height // size) * size, (GRID.width // size) * size
    def frac(a):
        return a[:h, :w].reshape(h // size, size, w // size, size).mean(axis=(1, 3))
    known = frac(mask.astype(float))
    ok = known >= 0.9
    a = frac((mine & mask).astype(float))[ok] / known[ok]
    b = frac(np.where(mask, product, 0))[ok] / known[ok]
    return round(float(np.corrcoef(a, b)[0, 1]), 4), int(ok.sum())


def cross_checks(water, built, wchange, common, refs, pseudo):
    t = refs["jrc_transitions"].astype(np.int16)
    jrc_known = (t != 255) & ~pseudo & common
    early_permanent = np.isin(t, (1, 3, 8))
    late_permanent = np.isin(t, (1, 2, 7))
    rows = [
        crosstab("historical persistent water vs JRC first-year permanent water",
                 water["historical"][0] == PERSISTENT, early_permanent, jrc_known),
        crosstab("recent persistent water vs JRC 2021 permanent water",
                 water["recent"][0] == PERSISTENT, late_permanent, jrc_known),
        # Added after the first build: JRC 'permanent' means water all year, which few lakes here are.
        crosstab("historical persistent water vs JRC first-year water, any {1, 3, 4, 6, 7, 8}",
                 water["historical"][0] == PERSISTENT, np.isin(t, (1, 3, 4, 6, 7, 8)), jrc_known),
        crosstab("recent persistent water vs JRC 2021 water, any {1, 2, 4, 5, 7, 8}",
                 water["recent"][0] == PERSISTENT, np.isin(t, (1, 2, 4, 5, 7, 8)), jrc_known),
        crosstab("recent persistent water vs Impact Observatory 2023 water >= 0.5",
                 water["recent"][0] == PERSISTENT, refs["io_lulc_2023_class_1"] >= 0.5, common),
        crosstab("mapped water loss (classes 3, 4) vs JRC lost water {3, 6}",
                 np.isin(wchange, (3, 4)), np.isin(t, (3, 6)), jrc_known),
        crosstab("mapped stable water (class 1) vs JRC permanent {1}", wchange == 1, t == 1, jrc_known),
        crosstab("mapped water gain (class 2) vs JRC new water {2, 5}", wchange == 2, np.isin(t, (2, 5)), jrc_known),
    ]
    for epoch, product, key in (("historical", "GHSL 1990 built fraction", "ghsl_built_fraction_1990"),
                                ("recent", "WSF 2019 settlement fraction", "wsf2019_settlement")):
        mine = built[epoch][0] == PERSISTENT
        frac = refs[key]
        valid = built[epoch][0] != UNKNOWN
        high = crosstab(f"{epoch} persistent built-up vs {product} >= 0.5", mine, frac >= 0.5, valid)
        low = valid & (frac <= 0.05)
        high["mapped_built_share_where_product_below_0.05"] = round(float(mine[low].mean()), 4)
        high["one_km_block_correlation"], high["blocks"] = block_correlation(mine, frac, valid)
        rows.append(high)
    return rows


def write_cog(path, arrays, dtype, nodata, tags, descriptions):
    from rasterio.io import MemoryFile
    from rasterio.shutil import copy as copy_raster
    profile = {"driver": "GTiff", "height": GRID.height, "width": GRID.width, "count": len(arrays),
               "dtype": dtype, "crs": "EPSG:32643", "transform": GRID.transform, "nodata": nodata}
    with MemoryFile() as memory:
        with memory.open(**profile) as out:
            for i, (array, description) in enumerate(zip(arrays, descriptions), 1):
                out.write(array.astype(dtype), i)
                out.set_band_description(i, description)
            out.update_tags(**{k: (json.dumps(v) if not isinstance(v, str) else v) for k, v in tags.items()})
        with memory.open() as dataset:
            copy_raster(dataset, path, driver="COG", compress="deflate")


def vector_features(mask, properties):
    to_wgs = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)
    import shapely
    from shapely.geometry import shape, mapping
    out = []
    for geometry, value in shapes(mask.astype(np.uint8), mask=mask, connectivity=8, transform=GRID.transform):
        polygon = shape(geometry)
        out.append({"type": "Feature", "properties": properties | {"area_ha": round(polygon.area / 1e4, 3)},
                    "geometry": mapping(polygon)})
    return {"type": "FeatureCollection", "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32643"}},
            "features": out}


# ---------------------------------------------------------------- reference sample and chips

def reference_sample(wchange, bchange, common, fit_cells):
    plan = CONFIG["reference_sample"]
    stratum = np.full(wchange.shape, "", dtype=object)
    names = {1: "stable water", 2: "water gain", 3: "water loss, built-up now", 4: "water loss, other now",
             5: "intermittent or uncertain water"}
    for code, label in names.items():
        stratum[wchange == code] = label
    built_names = {1: "stable built-up", 2: "new built-up", 3: "built-up to non-built", 4: "stable non-built",
                   5: "intermittent or uncertain built-up"}
    rest = wchange == 6
    for code, label in built_names.items():
        stratum[rest & (bchange == code)] = label
    stratum[~common] = ""
    used = np.zeros(wchange.shape, bool)
    used.ravel()[fit_cells] = True
    distance = ndimage.distance_transform_edt(~used) * GRID.cell
    eligible = distance >= plan["min_distance_to_fit_cell_m"]
    rng = np.random.default_rng(plan["seed"])
    to_wgs = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)
    points, areas = [], []
    chosen_xy = []
    for label, target in plan["target_per_stratum"].items():
        in_stratum = stratum == label
        candidates = np.flatnonzero(in_stratum & eligible)
        rng.shuffle(candidates)
        picked = 0
        for cell in candidates:
            if picked >= target:
                break
            r, c = divmod(int(cell), GRID.width)
            x, y = GRID.west + (c + 0.5) * GRID.cell, GRID.north - (r + 0.5) * GRID.cell
            if any((x - a) ** 2 + (y - b) ** 2 < plan["min_spacing_m"] ** 2 for a, b in chosen_xy):
                continue
            chosen_xy.append((x, y))
            lon, lat = to_wgs.transform(x, y)
            points.append({"point_id": f"R{len(points) + 1:03d}", "row": r, "col": c, "x": x, "y": y,
                           "lon": round(lon, 6), "lat": round(lat, 6), "stratum": label,
                           "water_change": int(wchange[r, c]), "built_change": int(bchange[r, c])})
            picked += 1
        areas.append({"stratum": label, "cells_in_footprint": int(in_stratum.sum()),
                      "area_km2": round(int(in_stratum.sum()) * CELL_KM2, 3),
                      "eligible_cells": int((in_stratum & eligible).sum()), "target": target, "drawn": picked})
    # Shuffle the presentation order so reviewers cannot infer the stratum from the ID.
    order = rng.permutation(len(points))
    points = [points[i] | {"point_id": f"R{n + 1:03d}"} for n, i in enumerate(order)]
    return points, areas


def stretch(rgb, low=0.02, high=0.35):
    return (np.clip((np.nan_to_num(rgb, nan=0) - low) / (high - low), 0, 1) * 255).astype(np.uint8)


def chips(points, display, directory):
    from PIL import Image, ImageDraw
    directory.mkdir(parents=True, exist_ok=True)
    half, scale = 25, 4
    panels = {}
    for epoch in EPOCHS:
        d = display[epoch]
        panels[epoch] = {"false_colour": np.dstack([d["swir1"], d["nir"], d["red"]]),
                         "true_colour": np.dstack([d["red"], d["green"], d["blue"]])}
    for point in points:
        r, c = point["row"], point["col"]
        tiles = []
        for epoch in EPOCHS:
            for kind in ("false_colour", "true_colour"):
                image = np.zeros((2 * half + 1, 2 * half + 1, 3), np.float32)
                r0, r1, c0, c1 = max(r - half, 0), min(r + half + 1, GRID.height), max(c - half, 0), min(c + half + 1, GRID.width)
                image[r0 - (r - half):r1 - (r - half), c0 - (c - half):c1 - (c - half)] = panels[epoch][kind][r0:r1, c0:c1]
                high = 0.35 if kind == "false_colour" else 0.20
                tile = Image.fromarray(stretch(image, high=high)).resize(((2 * half + 1) * scale,) * 2, Image.NEAREST)
                draw = ImageDraw.Draw(tile)
                m = half * scale
                draw.rectangle([m - 2, m - 2, m + scale + 1, m + scale + 1], outline=(255, 255, 0))
                draw.rectangle([0, 0, tile.width, 14], fill=(255, 255, 255))
                draw.text((3, 1), f"{EPOCHS[epoch].replace('_', '-')} {kind.replace('_', ' ')}", fill=(0, 0, 0))
                tiles.append(tile)
        sheet = Image.new("RGB", (tiles[0].width * 4 + 15, tiles[0].height + 18), "white")
        for i, tile in enumerate(tiles):
            sheet.paste(tile, (i * (tile.width + 5), 18))
        ImageDraw.Draw(sheet).text((3, 3), f"{point['point_id']}  {point['lat']:.5f}, {point['lon']:.5f}  "
                                            "(1.53 km windows; yellow square = 30 m reference cell)", fill=(0, 0, 0))
        sheet.save(directory / f"{point['point_id']}.png")


# ---------------------------------------------------------------- main

def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        fields = list(dict.fromkeys(k for row in rows for k in row))
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    started = datetime.now(timezone.utc)
    protected = {p: sha256(ROOT / p) for p in PROTECTED if (ROOT / p).exists()}
    source = RAW / GRID.key
    pinned = json.loads((source / "scenes.json").read_text(encoding="utf-8"))
    scenes = pinned["scenes"]
    refs_npz = source / "references" / "references.npz"
    refs = dict(np.load(refs_npz))
    staging = OUTPUT.with_name(OUTPUT.name + "_staging")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)

    years, display_raw, counts, scene_table = composites(scenes, source / "landsat")
    rng = np.random.default_rng(42)
    held = block_ids()
    variant, variant_report, pseudo = choose_variant(display_raw, refs)
    log("water index harmonization:", variant, variant_report["absolute_difference"])

    counters = {}
    water_features = year_features(years, variant, counters)
    threshold, water_fit, water_fit_cells = fit_water(water_features, refs, held, rng)
    water_fit["held_out"] = water_held_out(water_features, refs, held, threshold, np.random.default_rng(7))
    water, patch = water_maps(water_features, counts, threshold, refs, held)
    water_fit.update(patch)
    log("water threshold", threshold, "min patch", patch["min_patch_cells"], water_fit["held_out"]["balanced_accuracy"])

    primary = CONFIG["harmonization"]["primary"]
    built_features = water_features if variant == primary else year_features(years, primary, counters)
    valid_epoch = {e: water[e][0] != UNKNOWN for e in EPOCHS}
    fit_cells = built_fit_cells(refs, held, valid_epoch, np.random.default_rng(42), use_held=False)
    held_cells = built_fit_cells(refs, held, valid_epoch, np.random.default_rng(43), use_held=True)
    model, built_fit = train_built(built_features, fit_cells, held_cells)
    log("built-up held-out agreement", built_fit["held_out_agreement"], "adequate", built_fit["adequate"])
    built = built_maps(model, built_features, counts)

    common = valid_epoch["historical"] & valid_epoch["recent"]
    wchange, bchange = change_layers(water, built, common)

    # Sensitivities: the other water-index variant and an unharmonized built-up classifier.
    other = "none" if variant == "roy2016_ols" else "roy2016_ols"
    water_other, _ = water_maps(year_features(years, other, {}), counts, threshold, refs, held)
    sensitivity = []
    for epoch in EPOCHS:
        for label, state in ((f"water, {variant} (primary)", water[epoch][0]),
                             (f"water, {other}", water_other[epoch][0])):
            sensitivity.append({"epoch": epoch, "layer": label,
                                "persistent_km2_common_footprint": round(int(((state == PERSISTENT) & common).sum()) * CELL_KM2, 3)})
    if primary != "none":
        raw_features = year_features(years, "none", {})
        raw_model, raw_fit = train_built(raw_features, fit_cells, held_cells)
        raw_built = built_maps(raw_model, raw_features, counts)
        for epoch in EPOCHS:
            for label, state in ((f"built-up, {primary} (primary)", built[epoch][0]),
                                 ("built-up, none", raw_built[epoch][0])):
                sensitivity.append({"epoch": epoch, "layer": label,
                                    "persistent_km2_common_footprint": round(int(((state == PERSISTENT) & common).sum()) * CELL_KM2, 3)})
        built_fit["unharmonized_sensitivity_held_out"] = raw_fit["held_out_agreement"]

    # Tables.
    write_csv(staging / "scenes.csv", scene_table)
    coverage = []
    for epoch in EPOCHS:
        v = water[epoch][2]
        coverage.append({"epoch": epoch, "scenes": sum(1 for s in scenes if s["epoch"] == epoch),
                         "years": len({s["year"] for s in scenes if s["epoch"] == epoch}),
                         "valid_cells": int(valid_epoch[epoch].sum()),
                         "valid_share_of_grid": round(float(valid_epoch[epoch].mean()), 5),
                         "median_clear_observations": float(np.median(counts[epoch])),
                         "median_valid_years": float(np.median(v)),
                         "cells_below_3_clear_observations": int((counts[epoch] < 3).sum())})
    coverage.append({"epoch": "common valid footprint", "scenes": len(scenes), "years": None,
                     "valid_cells": int(common.sum()), "valid_share_of_grid": round(float(common.mean()), 5),
                     "median_clear_observations": None, "median_valid_years": None,
                     "cells_below_3_clear_observations": None})
    write_csv(staging / "coverage.csv", coverage)
    state_classes = {ABSENT: "absent", INTERMITTENT: "intermittent", PERSISTENT: "persistent", UNKNOWN: "unknown"}
    areas = []
    for epoch, tag in EPOCHS.items():
        areas += area_rows(water[epoch][0], state_classes, f"water_{tag}", common)
        areas += area_rows(built[epoch][0], state_classes, f"built_{tag}", common)
    areas += area_rows(wchange, WATER_CHANGE, "water_change", common)
    areas += area_rows(bchange, BUILT_CHANGE, "built_change", common)
    write_csv(staging / "area_summary.csv", areas)
    write_csv(staging / "sensitivity.csv", sensitivity)
    checks = cross_checks(water, built, wchange, common, refs, pseudo)
    write_csv(staging / "cross_checks.csv", [{k: v for k, v in row.items()} for row in checks])

    # Rasters.
    tags = {"version": VERSION, "status": "provisional", "use": "historical reporting only; not a susceptibility predictor",
            "config_sha256": sha256(CONFIG_PATH)}
    state_tag = {"0": "absent", "1": "intermittent", "2": "persistent", "255": "unknown"}
    for epoch, tag in EPOCHS.items():
        display = harmonize(display_raw[epoch], "landsat-5" if epoch == "historical" else "landsat-8", primary)
        write_cog(staging / f"composite_{tag}.tif",
                  [np.where(np.isfinite(display[b]), display[b], NODATA) for b in BANDS], "float32", NODATA,
                  tags | {"harmonization": primary, "units": "surface reflectance",
                          "period": f"January-March {tag.replace('_', '-')}"}, list(BANDS))
        state, k, v = water[epoch]
        write_cog(staging / f"water_{tag}.tif", [state, np.where(state == UNKNOWN, UNKNOWN, k), v], "uint8", UNKNOWN,
                  tags | {"classes": state_tag, "threshold_mndwi": threshold, "water_index_harmonization": variant},
                  ["water_state", "water_years", "valid_years"])
        state, k, v, mean = built[epoch]
        prob = np.where(np.isfinite(mean) & (state != UNKNOWN), np.round(mean * 100), UNKNOWN)
        write_cog(staging / f"built_{tag}.tif", [state, np.where(state == UNKNOWN, UNKNOWN, k), v, prob], "uint8",
                  UNKNOWN, tags | {"classes": state_tag, "status_detail": "classifier" if built_fit["adequate"] else "spectral proxy"},
                  ["built_state", "built_years", "valid_years", "mean_built_probability_pct"])
        write_cog(staging / f"observations_{tag}.tif", [counts[epoch], v], "uint8", None, tags,
                  ["clear_observations", "valid_years"])
    write_cog(staging / "water_change.tif", [wchange], "uint8", UNKNOWN, tags | {"classes": WATER_CHANGE}, ["water_change"])
    write_cog(staging / "built_change.tif", [bchange], "uint8", UNKNOWN, tags | {"classes": BUILT_CHANGE}, ["built_change"])
    write_cog(staging / "common_valid_footprint.tif", [common.astype(np.uint8)], "uint8", None,
              tags | {"classes": {"1": "valid in both epochs", "0": "not valid in both"}}, ["common_valid"])

    # Vectors (GeoJSON in EPSG:32643; the QGIS step packages them into a GeoPackage).
    vectors = staging / "vectors"
    vectors.mkdir()
    for epoch, tag in EPOCHS.items():
        (vectors / f"water_{tag}.geojson").write_text(json.dumps(vector_features(
            water[epoch][0] == PERSISTENT, {"layer": f"persistent open water {tag}"})), encoding="utf-8")
    former = vector_features(np.isin(wchange, (3, 4)), {"layer": "former open water (mapped loss)"})
    possible = vector_features((water["historical"][0] == INTERMITTENT) & (water["recent"][0] == ABSENT) & common,
                               {"layer": "possible former water (historical intermittent)"})
    former["features"] += possible["features"]
    (vectors / "former_water.geojson").write_text(json.dumps(former), encoding="utf-8")

    # Reference sample: blind sheet, separate key, stratum areas and chips.
    all_fit = np.unique(np.concatenate([water_fit_cells] + list(fit_cells.values())))
    points, strata = reference_sample(wchange, bchange, common, all_fit)
    review = staging / "reference_review"
    review.mkdir()
    blank = {"historical_water": "", "historical_built": "", "recent_water": "", "recent_built": "",
             "confidence_1to3": "", "imagery_used": "", "reviewer": "", "review_date": "", "notes": ""}
    write_csv(review / "review_sheet_blind.csv",
              [{k: p[k] for k in ("point_id", "lat", "lon", "x", "y")} | {"chip": f"chips/{p['point_id']}.png"} | blank
               for p in sorted(points, key=lambda p: p["point_id"])])
    write_csv(review / "reference_key_do_not_share_with_reviewers.csv",
              sorted(points, key=lambda p: p["point_id"]))
    write_csv(review / "stratum_areas.csv", strata)
    (vectors / "reference_points_blind.geojson").write_text(json.dumps({
        "type": "FeatureCollection", "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32643"}},
        "features": [{"type": "Feature", "properties": {"point_id": p["point_id"]},
                      "geometry": {"type": "Point", "coordinates": [p["x"], p["y"]]}} for p in points]}), encoding="utf-8")
    display_primary = {e: harmonize(display_raw[e], "landsat-5" if e == "historical" else "landsat-8", primary)
                       for e in EPOCHS}
    chips(points, display_primary, review / "chips")
    log("reference points", len(points))

    # Grid, manifest and guard on the predictor stack.
    grid = {"crs": "EPSG:32643", "transform": [GRID.cell, 0, GRID.west, 0, -GRID.cell, GRID.north],
            "width": GRID.width, "height": GRID.height, "bounds": list(GRID.bounds), "pixel_convention": "area",
            "lattice": "native Landsat Collection 2 (edges at 15 m modulo 30 m); offset 15 m from the predictor lattice"}
    (staging / "grid.json").write_text(json.dumps(grid, indent=1), encoding="utf-8")
    after = {p: sha256(ROOT / p) for p in PROTECTED if (ROOT / p).exists()}
    if after != protected:
        raise SystemExit("A protected predictor file changed during the build")
    manifest = {
        "version": VERSION, "status": "provisional", "built": started.isoformat(timespec="seconds"),
        "use": "historical reporting layers (implementation.md section 9). Not susceptibility predictors.",
        "config": {"path": "configs/historical_change_v0.1.json", "sha256": sha256(CONFIG_PATH)},
        "code": {p: sha256(ROOT / p) for p in ("scripts/hc_common.py", "scripts/fetch_historical_change.py",
                                               "scripts/build_historical_change.py")},
        "scenes_searched": pinned["searched"], "scene_count": {e: sum(s["epoch"] == e for s in scenes) for e in EPOCHS},
        "inputs": {"scenes_json": sha256(source / "scenes.json"), "references_npz": sha256(refs_npz),
                   "landsat_npz": {s["id"]: sha256(source / "landsat" / f"{s['id']}.npz") for s in scenes},
                   "reference_downloads": json.loads((source / "references.json").read_text(encoding="utf-8"))},
        "harmonization": {"built_features": primary, "water_index": variant, "water_index_rule": variant_report},
        "index_counters": counters,
        "water_fit": water_fit, "built_fit": built_fit,
        "coverage": coverage, "predictor_stack_unchanged": after,
        "python": sys.version.split()[0],
        "outputs": {},
    }
    for path in sorted(staging.rglob("*")):
        if path.is_file() and path.suffix in (".tif", ".csv", ".geojson", ".json"):
            manifest["outputs"][str(path.relative_to(staging)).replace("\\", "/")] = sha256(path)
    (staging / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    staging.replace(OUTPUT)
    log("written", OUTPUT)


if __name__ == "__main__":
    main()
