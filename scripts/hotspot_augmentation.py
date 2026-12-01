"""Protocol v2.2 training-only augmentation test: python -m scripts.hotspot_augmentation

Rules: docs/protocol_v2_2_augmentation.md. It does not change v2.1 files. The output has model
scores but no BBMP names or coordinates, so location reviewers must not open it.
"""

import json

import numpy as np
import pandas as pd
from scipy.ndimage import distance_transform_edt
from sklearn.metrics import average_precision_score, roc_auc_score

from scripts.hotspot_benchmark import CELL, Scene, bootstrap, build_cohort, fit_tabular, sample_backgrounds, split
from scripts.protocol_v2 import OUTPUT, PRIVATE, ROOT, fold_of, load_config, purge, sha256

RULES = ROOT / "configs/protocol_v2_2_augmentation.json"


def exclusion_mask(scene, points):
    """Cells outside every v2.1 background exclusion distance (same rule as build_cohort)."""
    minimum, limits = scene.config["backgrounds"]["min_distance_m"], {}
    for x, y, listed in zip(points.x, points.y, points.listed_radius_m):
        limits.setdefault(max(minimum, 0 if np.isnan(listed) else float(listed)), []).append((x, y))
    limits.setdefault(float(minimum), []).extend(scene.verified.values())
    far = np.ones(scene.valid.shape, bool)
    for limit, centres in limits.items():
        marked = np.ones(scene.valid.shape, bool)
        for x, y in centres:
            marked[scene.cell(x, y)] = False
        far &= distance_transform_edt(marked) * CELL >= limit + CELL
    return far


def strata_of(scene, focal, cells):
    bg = scene.config["backgrounds"]
    built = np.nan_to_num(focal[scene.names.index("built_up")][cells[:, 0], cells[:, 1]])
    major = scene.major_road[cells[:, 0], cells[:, 1]] <= bg["major_road_within_m"]
    return np.digitize(built, bg["built_up_bin_edges"]) * 2 + major


def jitter(scene, focal, far, table, X, train, evaluation_xy, settings, distance, rng):
    """Move each training row once. Returns the new inputs, number unmoved and new positions."""
    out, xy, unmoved = X[train].copy(), table[["x", "y_m"]].to_numpy()[train].copy(), 0
    for k, i in enumerate(train):
        cells, background = np.array(table.cells.iloc[i]), table.y.iloc[i] == 0
        for _ in range(settings["attempts"]):
            r, angle = settings["max_offset_m"] * np.sqrt(rng.random()), 2 * np.pi * rng.random()
            move = np.array([r * np.cos(angle), r * np.sin(angle)])
            # Cell centres move by whole cells, so the actual shift is checked against the limit.
            step = np.round(np.array([-move[1], move[0]]) / CELL).astype(int)
            shift = np.array([step[1], -step[0]]) * CELL
            if np.hypot(*shift) > settings["max_offset_m"]:
                continue
            new = cells + step
            if (new < 0).any() or (new >= scene.valid.shape).any() or not scene.valid[new[:, 0], new[:, 1]].all():
                continue
            if background and not far[new[:, 0], new[:, 1]].all():
                continue
            position = xy[k] + shift
            if not purge([position], evaluation_xy, distance)[0]:
                continue
            values = np.nanmean(focal[:, new[:, 0], new[:, 1]], axis=1)
            if not np.isfinite(values).all():
                continue
            out[k], xy[k] = values, position
            break
        else:
            unmoved += 1
    return out, unmoved, xy


def extra_backgrounds(scene, focal, far, table, train, evaluation_xy, per_place, distance, rng):
    """Matched, training-only backgrounds, sampled by area with the v2.1 rules."""
    pool = np.column_stack(np.nonzero(scene.domain & far))
    xy = scene.centre(pool[:, 0], pool[:, 1])
    keep = purge(xy, evaluation_xy, distance)
    pool, xy = pool[keep], xy[keep]
    areas, strata = fold_of(xy, scene.folds), strata_of(scene, focal, pool)
    taken = table.loc[table.y == 0, ["x", "y_m"]].to_numpy().tolist()
    listed = table.iloc[train][table.y.to_numpy()[train] == 1]
    chosen, short = [], 0
    for area, group in listed.groupby("fold"):
        needed = {int(s): int(n) * per_place for s, n in group.stratum.value_counts().items()}
        inside = np.flatnonzero(areas == area)
        cells, missing = sample_backgrounds(pool[inside], xy[inside], strata[inside], needed, taken,
                                            scene.config["backgrounds"]["min_spacing_m"], rng)
        short += sum(missing.values())
        taken += scene.centre(cells[:, 0], cells[:, 1]).tolist()
        chosen.append(cells)
    cells = np.concatenate(chosen)
    return focal[:, cells[:, 0], cells[:, 1]].T.astype("float32"), short, scene.centre(cells[:, 0], cells[:, 1])


def decide(ap_gain, ap_low, auc_change, rule):
    return bool(ap_gain >= rule["min_ap_gain"] and ap_low > 0 and auc_change >= -rule["max_auc_loss"])


def area_means(y, score, folds):
    parts = [(y[folds == f], score[folds == f]) for f in np.unique(folds)]
    return (float(np.mean([average_precision_score(a, b) for a, b in parts])),
            float(np.mean([roc_auc_score(a, b) for a, b in parts])))


def main():
    rules, config = json.loads(RULES.read_text(encoding="utf-8")), load_config()
    if config["version"] != rules["base"]:
        raise SystemExit("Base protocol version differs from the rules")
    scene = Scene(config)
    points = pd.read_csv(PRIVATE / "points.csv")
    points = points[points.status == "used"].reset_index(drop=True)
    radius, distance = config["support"]["radius_m"], config["folds"]["purge_chebyshev_m"]
    table, X, _ = build_cohort(scene, points, radius)
    focal, far, names = scene.focal(radius), exclusion_mask(scene, points), scene.names
    for cells, role in zip(table.cells, table.role):
        if role == "background" and not (scene.domain & far)[cells[0]]:
            raise SystemExit("The rebuilt exclusion rule does not match v2.1")
    if list(table.row_id) != list(pd.read_csv(PRIVATE / "dataset.csv").row_id):
        raise SystemExit("The rebuilt rows do not match dataset.csv")

    y, folds, all_xy = table.y.to_numpy(), table.fold.to_numpy(), table[["x", "y_m"]].to_numpy()
    main_rows = table.role.isin(["listed", "background"]).to_numpy()
    variants, keys = list(rules["variants"]), {}
    total = {(m, v): np.zeros(len(table)) for m in rules["models"] for v in variants}
    per_repeat, counts = {k: [] for k in total}, {"jitter_rows": 0, "jitter_unmoved": 0, "extra_backgrounds": [], "extra_shortfall": 0}
    for repeat in range(rules["repeats"]):
        scores = {k: np.zeros(len(table)) for k in total}
        for fold in sorted(table.fold.unique()):
            train, evaluation = split(table, fold, config)
            test = evaluation[main_rows[evaluation]]
            rng = np.random.default_rng([config["seed"], 22, repeat, int(fold)])
            extra, short, extra_xy = extra_backgrounds(scene, focal, far, table, train, all_xy[evaluation],
                                                       rules["extra_backgrounds_per_listed_place"], distance, rng)
            if not purge(extra_xy, all_xy[evaluation], distance).all():
                raise RuntimeError("An extra background is too close to an evaluation row")
            counts["extra_backgrounds"].append(len(extra))
            counts["extra_shortfall"] += short
            listed, backgrounds = train[y[train] == 1], train[y[train] == 0]
            for member in range(rules["members"]):
                settings = {**config, "seed": config["seed"] + 1000 * repeat + member}
                moved, unmoved, moved_xy = jitter(scene, focal, far, table, X, train, all_xy[evaluation], rules["jitter"], distance, rng)
                if not purge(moved_xy, all_xy[evaluation], distance).all():
                    raise RuntimeError("A moved row is too close to an evaluation row")
                counts["jitter_rows"] += len(train)
                counts["jitter_unmoved"] += unmoved
                bag = np.concatenate([listed, rng.choice(backgrounds, len(listed), replace=False)])
                data = {"control": (X[train], y[train]),
                        "location_jitter": (moved, y[train]),
                        "more_backgrounds": (np.vstack([X[train], extra]), np.concatenate([y[train], np.zeros(len(extra), int)])),
                        "balanced_background_bagging": (X[bag], y[bag])}
                for model, variant in total:
                    A, b = data[variant]
                    scores[model, variant][test] += fit_tabular(model, A, b, names, settings)(X[test]) / rules["members"]
        for key, value in scores.items():
            total[key] += value / rules["repeats"]
            per_repeat[key].append(area_means(y[main_rows], value[main_rows], folds[main_rows]))
        print(f"repeat {repeat + 1} of {rules['repeats']} finished", flush=True)

    pred = table.loc[main_rows, ["y", "fold", "block_id"]].reset_index(drop=True)
    for (model, variant), value in total.items():
        keys[model, variant] = f"{model}:{variant}"
        pred[keys[model, variant]] = value[main_rows]
    draws = bootstrap(pred, list(keys.values()), rules["bootstrap_repeats"], config["seed"])
    tail = 100 * (1 - rules["decision"]["family_confidence"]) / rules["decision"]["comparisons"] / 2
    results = {}
    for (model, variant), key in keys.items():
        ap, auc = area_means(pred.y.to_numpy(), pred[key].to_numpy(), pred.fold.to_numpy())
        runs = np.array(per_repeat[model, variant])
        row = {"mean_ap": round(ap, 4), "mean_auc": round(auc, 4),
               "repeat_ap_min_max": [round(float(v), 4) for v in (runs[:, 0].min(), runs[:, 0].max())],
               "repeat_auc_min_max": [round(float(v), 4) for v in (runs[:, 1].min(), runs[:, 1].max())]}
        if variant != "control":
            base = keys[model, "control"]
            base_ap, base_auc = area_means(pred.y.to_numpy(), pred[base].to_numpy(), pred.fold.to_numpy())
            limits = lambda j: [float(v) for v in np.percentile(draws[key][:, j] - draws[base][:, j], [tail, 100 - tail])]
            ap_ci, auc_ci = limits(0), limits(1)
            row.update({"ap_gain": round(ap - base_ap, 4), "ap_gain_adjusted_interval": [round(v, 4) for v in ap_ci],
                        "auc_change": round(auc - base_auc, 4), "auc_change_adjusted_interval": [round(v, 4) for v in auc_ci],
                        "passes_rule": decide(ap - base_ap, ap_ci[0], auc - base_auc, rules["decision"])})
        results.setdefault(model, {})[variant] = row
    report = {"protocol": rules["version"], "status": rules["status"], "results": results,
              "passing": [k for (m, v), k in keys.items() if results[m][v].get("passes_rule")],
              "training_checks": {**counts, "extra_backgrounds": {"min": min(counts["extra_backgrounds"]), "max": max(counts["extra_backgrounds"])}},
              "note": "Exploratory: these areas had already been seen. Verified sites were not scored. v2.1 is unchanged.",
              "sha256": {"rules": sha256(RULES), "v2_1_config": sha256(ROOT / "configs/protocol_v2.json"),
                         "dataset": sha256(PRIVATE / "dataset.csv"), "v2_1_results": sha256(OUTPUT / "results.json"),
                         "code": sha256(ROOT / "scripts/hotspot_augmentation.py"), "benchmark_code": sha256(ROOT / "scripts/hotspot_benchmark.py")}}
    out = ROOT / rules["output"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
