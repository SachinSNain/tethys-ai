"""Load the v0.2 stack through the shared adapters (imported, not modified).

Uses seeded random weights and a scaler fitted on the stack: an interface check only.
"""

import json

import numpy as np
import torch

from scripts.build_stack_v02 import OUTPUT
from scripts.build_predictor_tile import sha256
from scripts.inference_adapters import (
    anchored_windows, load_tile, read_window, score_spatial, score_tabular, tabular_rows,
)
from scripts.neural_models import FTTransformer, HydroUNet, NumericTransform


def main():
    torch.manual_seed(42)
    torch.set_num_threads(4)
    manifest = json.loads((OUTPUT / "feature_manifest.json").read_text(encoding="utf-8"))
    coverage = json.loads((OUTPUT / "coverage_report.json").read_text(encoding="utf-8"))
    tile = load_tile(OUTPUT)
    names = tile.feature_names
    rows, y, x = tabular_rows(tile, names)
    np.testing.assert_array_equal(rows.numpy(), tile.values[:, y, x].T)
    windows = {(w.row, w.column): w for w in anchored_windows(tile, 64)}
    required = sorted({(w["stack_row"], w["stack_column"])
                       for item in coverage["reviewed_observations"] for w in item["windows"]})
    for key in required:
        data, inside = read_window(tile, windows[key])
        assert inside.all(), f"Required window {key} would use padding"
        r, c = key
        np.testing.assert_array_equal(data, tile.values[:, r:r + 64, c:c + 64])

    transform = NumericTransform.fit(rows, names)
    priors = [names.index(n) for n in manifest["model_contract_impact"]["hydro_unet_priors_available"]]
    result = {
        "data_status": "real predictors, fixture weights and fixture scaler",
        "manifest_sha256": sha256(OUTPUT / "feature_manifest.json"),
        "adapter_sha256": sha256(OUTPUT.parents[2] / "scripts/inference_adapters.py"),
        "window_lattice_sha256": sha256(OUTPUT.parents[2] / "scripts/window_lattice.py"),
        "feature_names": names, "ft_input_shape": list(rows.shape),
        "required_windows_read_without_padding": len(required),
        "hydro_unet_prior_channels": {names[i]: i for i in priors},
    }
    ft = score_tabular(FTTransformer(len(names)), transform, tile)
    np.testing.assert_array_equal(np.isfinite(ft), tile.valid)
    if priors:
        unet = score_spatial(HydroUNet(len(names), priors), transform, tile, 64)
        np.testing.assert_array_equal(np.isfinite(unet), tile.valid)
        result["unet_scored_every_valid_cell_once"] = True
    (OUTPUT / "model_input_check.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
