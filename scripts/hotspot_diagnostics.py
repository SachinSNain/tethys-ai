"""Check how the model inputs relate to each other: python -m scripts.hotspot_diagnostics

Uses predictor values only. It never uses labels or model scores. The checks describe overlapping
information and spatial similarity. They do not remove features or change any settings.
"""

import json

import numpy as np
from scipy.stats import spearmanr

from scripts.hotspot_benchmark import Scene
from scripts.protocol_v2 import CONFIG, OUTPUT, ROOT, load_config, sha256


def vif(X):
    """Variance inflation factor for each column. Constant or perfectly predicted columns return None."""
    out = []
    Z = (X - X.mean(axis=0)) / np.where(X.std(axis=0) > 0, X.std(axis=0), 1)
    for j in range(Z.shape[1]):
        others = np.column_stack([np.ones(len(Z)), np.delete(Z, j, axis=1)])
        fitted = others @ np.linalg.lstsq(others, Z[:, j], rcond=None)[0]
        total = ((Z[:, j] - Z[:, j].mean()) ** 2).sum()
        unexplained = ((Z[:, j] - fitted) ** 2).sum()
        out.append(None if total == 0 or unexplained / total < 1e-10 else float(total / unexplained))
    return out


def variogram(xy, values, bin_m, max_m):
    """Empirical semivariance by distance for a standardised feature."""
    z = (values - values.mean()) / values.std()
    i, j = np.triu_indices(len(z), 1)
    distance = np.hypot(*(xy[i] - xy[j]).T)
    half = 0.5 * (z[i] - z[j]) ** 2
    bins = []
    for start in range(0, max_m, bin_m):
        inside = (distance >= start) & (distance < start + bin_m)
        if inside.any():
            bins.append({"distance_m": float(distance[inside].mean()), "semivariance": float(half[inside].mean()),
                         "pairs": int(inside.sum())})
    return bins


def main():
    config = load_config()
    settings = config["diagnostics"]
    scene = Scene(config)
    focal = scene.focal(config["support"]["radius_m"])
    cells = np.column_stack(np.nonzero(scene.domain & np.isfinite(focal).all(axis=0)))
    rng = np.random.default_rng(config["seed"])
    cells = cells[rng.choice(len(cells), min(settings["variogram_cells"], len(cells)), replace=False)]
    X = focal[:, cells[:, 0], cells[:, 1]].T.astype(float)
    xy = scene.centre(cells[:, 0], cells[:, 1])
    correlation = spearmanr(X).statistic
    names = scene.names
    pairs = sorted(({"features": [names[a], names[b]], "spearman": round(float(correlation[a, b]), 3)}
                    for a in range(len(names)) for b in range(a)), key=lambda p: -abs(p["spearman"]))
    curves = {}
    for n, values in zip(names, X.T):
        bins = variogram(xy, values, settings["variogram_bin_m"], settings["variogram_max_m"])
        reached = [b["distance_m"] for b in bins if b["semivariance"] >= 0.95]
        curves[n] = {"bins": [{k: round(v, 3) if isinstance(v, float) else v for k, v in b.items()} for b in bins],
                     "first_distance_at_95_percent_of_variance_m": round(reached[0]) if reached else None}
    far = [n for n, c in curves.items() if (c["first_distance_at_95_percent_of_variance_m"] or np.inf) > config["folds"]["purge_chebyshev_m"]]
    report = {
        "protocol": config["version"], "uses_labels_or_scores": False,
        "sample": f"{len(cells)} random cells that could be used as background before distance limits, with {config['support']['radius_m']} m mean inputs",
        "vif": {n: None if v is None else round(v, 2) for n, v in zip(names, vif(X))},
        "strongest_correlations": pairs[:8], "variograms": curves,
        "purge_distance_m": config["folds"]["purge_chebyshev_m"],
        "features_still_similar_beyond_the_purge_distance": far,
        "how_to_read": ["A VIF above 5-10 suggests that a feature's information overlaps with the others. Their importance is shared, "
                        "so do not treat their exact order as certain.",
                        "The distance is the first bin whose semivariance reaches 95% of the sample variance. It is not a fitted "
                        "range. null means no bin reached it.",
                        "Inputs can stay similar beyond the purge distance. The areas are much larger than the purge distance, but places "
                        "near area borders can still be similar. The fixed wider-purge test checks this for the three tabular models."],
        "input_sha256": {"config": sha256(CONFIG), "predictors": sha256(ROOT / config["inputs"]["stack"] / "predictors_30m.tif")},
    }
    (OUTPUT / "diagnostics.json").write_text(json.dumps(report, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    print("VIF", report["vif"])
    print("strongest correlations", pairs[:5])
    print({n: c["first_distance_at_95_percent_of_variance_m"] for n, c in curves.items()})


if __name__ == "__main__":
    main()
