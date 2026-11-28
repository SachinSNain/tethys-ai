# Phase 2 GPU report

**27 November 2026 · Fixture data · Provisional**

## RTX 4000 Ada: not run

No runtime or peak VRAM has been measured on the RTX 4000 Ada, because that workstation was not available for this work. This item stays open.

## Reference only: RTX A500 Laptop GPU (4 GB)

These are the earlier saved fixture profiles, not new runs. They do not predict Ada runtime. Setup: PyTorch 2.9.1+cu128, FP16 training, FP32 inference, 12 synthetic features, 64 training and 16 validation samples, one epoch, seed 42, batch 64 (Transformer) and 8 (U-Net).

| Patch | Model | Train s | Validation s | Tile inference s (cells) | Peak allocated / reserved MiB |
| --- | --- | ---: | ---: | ---: | ---: |
| 64 | FT-Transformer | 1.71 | 0.23 | 0.66 (16,384) | 23.1 / 48 |
| 64 | Hydro U-Net | 1.71 | 0.15 | 0.27 (16,384) | 116.1 / 134 |
| 32 | FT-Transformer | 1.32 | 0.15 | 0.27 (4,096) | 23.1 / 46 |
| 32 | Hydro U-Net | 1.24 | 0.22 | 0.28 (4,096) | 46.3 / 68 |

Checkpoint reload passed in all four. VRAM figures are PyTorch's allocator peaks across training, validation and tile inference, so total device use is higher. Single timings this short can include start-up cost. The patch setting does not change the Transformer's per-pixel input, only the number of fixture cells it scores.

Source files: `runs/model_profiles/neural_cuda.json` and `neural_cuda_32.json`.

## To finish on the Ada

From the project root, with the same PyTorch build and one GPU job at a time:

```console
python -m scripts.profile_neural_models --manifest runs/phase2/v0.2/feature_manifest.json --device cuda --amp --patch-size 64 --output runs/model_profiles/ada_v02_64.json
python -m scripts.profile_neural_models --manifest runs/phase2/v0.2/feature_manifest.json --device cuda --amp --patch-size 32 --output runs/model_profiles/ada_v02_32.json
```

Confirm that `device` in each output names the RTX 4000 Ada, then record the timings, both VRAM peaks and `train_loader_seconds`. These fixture runs verify the environment. The plan still requires timing representative training, validation and tiled inference once reviewed splits exist.
