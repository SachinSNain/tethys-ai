"""Train on real and SYNTHETIC data together: python -m scripts.hybrid_run [--check]

Development run only. Guide: docs/hybrid_run.md

Training uses real v2.1 rows plus the added rows. Testing uses ONLY v2.1's real listed and background
rows, with the same areas and purge. Reviewed flood sites are never trained on or scored here. They
only affect which nearby training rows are removed. May 2025 records are never used.

To replace a dataset, edit its entry in configs/hybrid_run.json. Any run that uses synthetic data is
marked HYBRID. It is not a project result.
"""

import argparse
import json
import time

import numpy as np
import pandas as pd
import rasterio
import shapely
import torch
from rasterio.features import rasterize
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree
from shapely.geometry import shape

from scripts import hotspot_benchmark as hb
from scripts import synthetic_dry_run as syn
from scripts.protocol_v2 import OUTPUT as V21, PRIVATE, ROOT, load_config, purge, sha256

RULES = ROOT / "configs/hybrid_run.json"
LAST_DATE = "2025-04-30"  # anything later is refused because May 2025 is locked
COLUMNS = {  # extra columns for real files
    "inspections": ["site_id", "event_id", "event_date", "flooded"],
    "listed_places": ["list_name", "published_date"],
    "rain_gauges": ["gauge_id"],
    "rain_daily": ["gauge_id", "date", "rain_mm"],
    "low_points": ["depth_m", "observed_date"],
}
DATE_RANGE = {"inspections": ("event_date", "2022-01-01", "2024-12-31"), "listed_places": ("published_date", "2010-01-01", LAST_DATE),
              "rain_daily": ("date", "2010-01-01", "2021-12-31"), "low_points": ("observed_date", "2000-01-01", "2021-12-31")}


def load_rules(path=RULES):
    rules = json.loads(path.read_text(encoding="utf-8"))
    for name, item in rules["datasets"].items():
        if item["source"] not in ("synthetic", "real"):
            raise SystemExit(f"{name}: source must be synthetic or real")
    if rules["datasets"]["rain_gauges"]["source"] != rules["datasets"]["rain_daily"]["source"]:
        raise SystemExit("Replace rain_gauges and rain_daily together, because their gauge IDs must match")
    if run_status(rules) != "HYBRID" and not rules["v3_rules_commit"]:
        raise SystemExit("All added datasets are real. Save the v3.0 rules first, then add their commit ID as v3_rules_commit")
    return rules


def run_status(rules):
    return "HYBRID" if any(d["source"] == "synthetic" for d in rules["datasets"].values()) else "REAL_PROVISIONAL"


def accepted_file(name, item, rules):
    """Return a real file only if its acceptance record is complete and its hash matches."""
    missing = [k for k in ("file", "sha256", "accepted_on", "accepted_by", "evidence", "reuse_terms") if not item.get(k)]
    if missing:
        raise SystemExit(f"{name}: complete the acceptance record first. Missing: {', '.join(missing)}")
    folder = (ROOT / rules["real_data_folder"]).resolve()
    path = (folder / item["file"]).resolve()
    if folder not in path.parents or not path.exists():
        raise SystemExit(f"{name}: put the real file in {rules['real_data_folder']}/")
    if sha256(path) != item["sha256"]:
        raise SystemExit(f"{name}: the file does not match the accepted version")
    return path


def check_dates(name, frame):
    """Refuse dates outside the allowed range. Error messages never show file contents."""
    if name not in DATE_RANGE:
        return
    column, first, last = DATE_RANGE[name]
    text = frame[column].astype(str)
    if not text.str.fullmatch(r"\d{4}-\d{2}-\d{2}").all():
        raise SystemExit(f"{name}: every {column} must use YYYY-MM-DD")
    dates = pd.to_datetime(text, errors="coerce")
    if dates.isna().any() or (dates < first).any() or (dates > last).any():
        raise SystemExit(f"{name}: dates must be real and between {first} and {last}. The file was not used")


def read_real(name, item, rules):
    frame = pd.read_csv(accepted_file(name, item, rules))
    needed = {"data_status", "record_id", *COLUMNS[name], *(["latitude", "longitude"] if syn.TABLES[name][2] else [])}
    if needed - set(frame):
        raise SystemExit(f"{name}: missing columns {sorted(needed - set(frame))}")
    if not (frame.data_status == "REAL").all() or frame.record_id.astype(str).str.startswith("SYN-").any():
        raise SystemExit(f"{name}: a real file must contain only real records")
    check_dates(name, frame)
    if name == "inspections" and not frame.flooded.isin([0, 1]).all():
        raise SystemExit("inspections: flooded must be 1 (seen flooded) or 0 (checked and not flooded)")
    if name == "rain_daily":  # use the column names expected by the shared rainfall code
        when = pd.to_datetime(frame.date)
        frame = frame.assign(synthetic_year=when.dt.year, synthetic_day=when.dt.dayofyear)
    frame["dataset_id"] = item["id"]
    return frame


def real_drain_distance(scene, item, rules):
    document = json.loads(accepted_file("drains", item, rules).read_text(encoding="utf-8"))
    lines = []
    for f in document["features"]:
        p = f["properties"]
        if p.get("data_status") != "REAL" or p.get("status") not in ("existing", "proposed") or not p.get("observed_date"):
            raise SystemExit("drains: each line needs data_status REAL, status and observed_date")
        if p["status"] == "existing" and str(p["observed_date"]) <= "2021-12-31":
            line = shapely.transform(shape(f["geometry"]), lambda c: np.column_stack(syn.TO_UTM.transform(c[:, 0], c[:, 1])))
            lines.append(line)
    city = shapely.union_all([g for _, g in scene.wards])
    kept = shapely.intersection(shapely.union_all(lines), city).length / 1000 if lines else 0.0
    if kept < 0.8 * 842:  # preset limit in docs/drain_input_gate.md
        raise SystemExit("drains: existing pre-2022 drains cover less than 80% of the official 842 km. Run the full drain check")
    if not item.get("full_drain_gate_passed"):
        raise SystemExit("drains: run all the checks in docs/drain_input_gate.md, then record full_drain_gate_passed as true")
    burned = rasterize([(g, 1) for g in lines], out_shape=scene.valid.shape, transform=scene.t, dtype="uint8", all_touched=True)
    return np.where(scene.valid, distance_transform_edt(burned == 0) * hb.CELL, np.nan).astype("float32")


def load_data(scene, rules):
    tables, rejected = {}, {}
    syn.check_manifest()
    for name, item in rules["datasets"].items():
        if name == "drains":
            continue
        frame = syn.read_table(name) if item["source"] == "synthetic" else read_real(name, item, rules)
        tables[name], rejected[name] = syn.clean(scene, name, frame)
    layers = syn.build_layers(scene, tables)  # uses synthetic drains, which are replaced below if needed
    if rules["datasets"]["drains"]["source"] == "real":
        layers["syn_drain_distance"] = real_drain_distance(scene, rules["datasets"]["drains"], rules)
    return tables, layers, rejected


def added_rows(scene, tables, rules, real_places):
    """Rows to add to training, marked by source. Removes any too close to a real place."""
    table, repeats = syn.site_table(scene, tables)
    source = np.where(table.role == "syn_listed", rules["datasets"]["listed_places"]["source"], rules["datasets"]["inspections"]["source"])
    near = cKDTree(real_places).query(table[["x", "y_m"]].to_numpy())[0] < rules["training_rules"]["min_distance_from_real_places_m"]
    table = table.assign(origin=[f"added_{s}" for s in source], role="added")[~near].reset_index(drop=True)
    return table, {"near_real_places_removed": int(near.sum()), "repeats_removed": repeats}


def pick_added(added, start, xy, avoid_xy, real_rows, rules, distance, rng, fold=None):
    """Row numbers of added rows that are far enough away. Synthetic rows cannot outnumber real v2.1 rows."""
    keep = purge(xy[start:], avoid_xy, distance)
    if fold is not None:
        keep &= added.fold.to_numpy() != fold
    index = np.flatnonzero(keep)
    made_up = index[added.origin.to_numpy()[index] == "added_synthetic"]
    limit = int(real_rows * rules["training_rules"]["max_synthetic_rows_per_real_row"])
    if len(made_up) > limit:
        made_up = np.sort(rng.choice(made_up, limit, replace=False))
    return start + np.concatenate([made_up, index[added.origin.to_numpy()[index] == "added_real"]]).astype(int)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="Check the data and training rows, but do not train")
    check_only = parser.parse_args().check
    rules, start_time = load_rules(), time.time()
    status, out = run_status(rules), ROOT / rules["output"]
    if not check_only and (out / "results.json").exists():
        raise SystemExit("Results already exist. Use a new version and output folder, and keep the old results")
    log = lambda text: print(f"[{time.time() - start_time:5.0f}s] {text}", flush=True)
    log(f"*** {status} DEVELOPMENT RUN. NOT A PROJECT RESULT ***")
    torch.use_deterministic_algorithms(True)

    config = load_config()
    scene = hb.Scene(config)
    wards = rasterize([(g, 1) for _, g in scene.wards], out_shape=scene.valid.shape, transform=scene.t, dtype="uint8") == 1
    scene.inside = scene.valid & wards
    points = pd.read_csv(PRIVATE / "points.csv")
    points = points[points.status == "used"].reset_index(drop=True)
    real, X9, _ = hb.build_cohort(scene, points, config["support"]["radius_m"])
    saved = pd.read_csv(V21 / "held_out_predictions.csv")
    if list(saved.row_id) != list(real.row_id):
        raise SystemExit("The rebuilt v2.1 rows do not match the saved predictions")

    tables, layers, rejected = load_data(scene, rules)
    real_places = np.vstack([points[["x", "y"]].to_numpy(), real.loc[real.role.isin(["listed", "background", "verified"]), ["x", "y_m"]].to_numpy()])
    added, removed = added_rows(scene, tables, rules, real_places)
    focal = syn.add_layers(scene, layers)
    rows_of = lambda t: np.stack([np.nanmean(np.stack([focal[:, r, c] for r, c in cells]), axis=0) for cells in t.cells]).astype("float32")
    X_real, X_added = rows_of(real), rows_of(added)
    if not np.allclose(X_real[:, :len(X9[0])], X9, equal_nan=True, atol=1e-4) or not np.isfinite(X_added).all():
        raise SystemExit("The combined inputs failed their checks")
    table = pd.concat([real.assign(origin="real"), added], ignore_index=True)
    X, n, xy = np.vstack([X_real, X_added]), len(real), table[["x", "y_m"]].to_numpy()
    distance, seed = config["folds"]["purge_chebyshev_m"], config["seed"]
    plan = {}
    for fold in sorted(real.fold.unique()):
        train, evaluation = hb.split(real, fold, config)
        test = evaluation[real.role.iloc[evaluation].isin(["listed", "background"]).to_numpy()]
        extra = pick_added(added, n, xy, xy[evaluation], len(train), rules, distance, np.random.default_rng([seed, 77, int(fold)]), fold)
        both = np.concatenate([train, extra])
        assert purge(xy[both], xy[evaluation], distance).all(), "a training row is too close to an evaluation row"
        assert not table.role.iloc[both].str.startswith("verified").any(), "a reviewed site is in training"
        assert (table.origin.iloc[test] == "real").all() and not set(both) & set(test), "the test rows are wrong"
        plan[fold] = (train, both, test)
    sizes = {}
    for f, (train, both, test) in plan.items():
        counts = table.iloc[both].groupby(["origin", "y"]).size()
        sizes[int(f)] = {"train": {f"{origin}_label_{y}": int(v) for (origin, y), v in counts.items()}, "real_test_rows": len(test)}
    report = {"data_status": status, "version": rules["version"], "warning": rules["meaning"] if status == "HYBRID" else "Provisional",
              "sources": {k: v["source"] for k, v in rules["datasets"].items()}, "added_rows_available": added.origin.value_counts().to_dict(),
              **removed, "rows_rejected_by_checks": {k: int(sum(v.values())) for k, v in rejected.items()}, "training_and_test_rows_by_area": sizes}
    if check_only:
        print(json.dumps(report, indent=1))
        print("Data check passed. No model was trained.")
        return

    models = list(config["models"])
    patches = hb.Patches(scene, config["support"]["radius_m"])
    pred = real[["row_id", "role", "y", "fold", "block_id"]].copy()
    for m in models:
        pred[f"real_only:{m}"] = saved[m].to_numpy()  # saved v2.1 held-out scores
        pred[f"combined:{m}"] = np.nan
    for m in hb.TABULAR:
        pred[f"real_rows_with_added_inputs:{m}"] = np.nan
    for fold, (train, both, test) in plan.items():
        for m in models:
            scores, _ = hb.fit_predict(m, scene, table, X, both, test, patches, config)
            pred.loc[test, f"combined:{m}"] = scores
        for m in hb.TABULAR:
            scores, _ = hb.fit_predict(m, scene, table, X, train, test, patches, config)
            pred.loc[test, f"real_rows_with_added_inputs:{m}"] = scores
        log(f"area {fold} finished")
    del patches

    columns = [c for c in pred if ":" in c]
    summary, draws = hb.summarise(pred, columns, config)
    old = json.loads((V21 / "results.json").read_text(encoding="utf-8"))["model_comparison"]
    for m in models:
        if abs(summary[f"real_only:{m}"]["mean_average_precision"] - old[m]["mean_average_precision"]) > 1e-3:
            raise SystemExit(f"The saved v2.1 {m} scores could not be matched")
    keys = ("mean_average_precision", "average_precision_95ci", "mean_roc_auc", "roc_auc_95ci")
    results = {}
    for c in columns:
        setup, m = c.split(":")
        results.setdefault(setup, {})[m] = {k: summary[c][k] for k in keys}
    change = {}
    for c in columns:
        setup, m = c.split(":")
        if setup != "real_only":
            base = f"real_only:{m}"
            change.setdefault(setup, {})[m] = {
                "ap_change": round(summary[c]["mean_average_precision"] - summary[base]["mean_average_precision"], 4),
                "ap_change_95ci": hb.interval(draws[c][:, 0] - draws[base][:, 0]),
                "auc_change": round(summary[c]["mean_roc_auc"] - summary[base]["mean_roc_auc"], 4),
                "auc_change_95ci": hb.interval(draws[c][:, 1] - draws[base][:, 1])}

    # Fit the chosen model on all allowed rows and make the development map.
    chosen = hb.select({m: summary[f"combined:{m}"] for m in models}, config["selection"])
    verified = xy[:n][(real.role == "verified").to_numpy()]
    base_rows = np.flatnonzero(real.role.isin(["listed", "background"]).to_numpy())
    base_rows = base_rows[purge(xy[base_rows], verified, distance)]
    final = np.concatenate([base_rows, pick_added(added, n, xy, verified, len(base_rows), rules, distance, np.random.default_rng([seed, 78]))])
    fit = hb.fit_ft if chosen == "ft_transformer" else lambda *a: hb.fit_tabular(chosen, *a)
    predict = fit(X[final], table.y.to_numpy()[final], scene.names, config)
    index, flat, score = np.flatnonzero(scene.inside.ravel()), focal.reshape(len(scene.names), -1), np.full(scene.valid.size, -9999, "float32")
    for s in range(0, len(index), 200000):
        i = index[s:s + 200000]
        score[i] = predict(flat[:, i].T)
    out.mkdir(parents=True, exist_ok=True)
    map_path = out / f"{status}_score.tif"
    profile = {k: scene.profile[k] for k in ("crs", "transform", "width", "height")}
    with rasterio.open(map_path, "w", driver="GTiff", count=1, dtype="float32", nodata=-9999, compress="deflate", **profile) as dst:
        dst.write(score.reshape(scene.valid.shape), 1)
        dst.update_tags(STATUS=f"{status} DEVELOPMENT RUN. NOT A FLOOD MAP", MODEL=chosen, VERSION=rules["version"])

    report.update({
        "test_rows": "Only real v2.1 listed and background rows. Background flood status is unknown. Reviewed sites were not scored",
        "setups": {"real_only": "Saved v2.1 predictions: real rows and nine real inputs",
                   "real_rows_with_added_inputs": "Real rows and 13 inputs. Four inputs come from the added datasets. Simpler models only",
                   "combined": "Real and added rows, with 13 inputs. Logistic regression still uses its four v2.1 inputs"},
        "results": results, "change_from_real_only": change, "selected_for_development_map": chosen,
        "final_fit_rows": table.origin.iloc[final].value_counts().to_dict(),
        "limits": ["The synthetic pattern was written after v2.1 results were seen. It favours low and built-up land, so any gain may come from "
                   "that assumption, not from new evidence.",
                   "Four inputs have synthetic values at real places unless their source says real.",
                   "These test areas had already been seen. Any gain is exploratory.",
                   "Do not use these scores or this map as project results. Do not choose a real model, input or dataset from them."],
        "runtime_s": round(time.time() - start_time), "sha256": {
            "rules": sha256(RULES), "code": sha256(__file__), "synthetic_code": sha256(syn.__file__), "benchmark_code": sha256(hb.__file__),
            "v2_1_predictions": sha256(V21 / "held_out_predictions.csv"), "real_dataset_private": sha256(PRIVATE / "dataset.csv"),
            "synthetic_manifest": sha256(syn.DATA / "SYNTHETIC_manifest.json"), "map": sha256(map_path)}})
    (out / "results.json").write_text(json.dumps(report, indent=1, default=float) + "\n", encoding="utf-8")
    log(f"finished. Development map model: {chosen}")
    print(json.dumps({"results": results, "change_from_real_only": change}, indent=1))


if __name__ == "__main__":
    main()
