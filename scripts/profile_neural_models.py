"""Profile TETHYS-AI neural models on deterministic synthetic sites and raster windows."""

import argparse
import io
import json
import platform
from pathlib import Path
from time import perf_counter

import torch
from torch.nn import functional as F
from torch.utils.data import DataLoader, TensorDataset

from scripts.neural_models import FTTransformer, HydroUNet, NumericTransform, weighted_bce


FEATURES = (
    "elevation", "slope", "tpi_90m", "tpi_300m", "twi", "log_flow",
    "hand", "ndvi", "ndbi", "mndwi", "built_up", "water_distance",
)
PRIORS = tuple(FEATURES.index(name) for name in ("hand", "twi", "water_distance"))


def feature_contract(manifest):
    names = tuple(manifest["feature_names"])
    if len(names) < 2 or len(names) != len(set(names)):
        raise ValueError("Expected at least two unique feature names")
    impact = manifest.get("model_contract_impact", {})
    priors = impact.get("hydro_unet_priors_available", [FEATURES[i] for i in PRIORS if FEATURES[i] in names])
    if len(priors) != len(set(priors)) or not set(priors) <= set(names):
        raise ValueError("Manifest hydrology priors must be unique members of the feature list")
    return names, tuple(names.index(name) for name in priors)


def fixtures(samples, patch_size, names=FEATURES):
    # Keep the legacy synthetic target and use available columns for other contracts.
    a, b, c = (names.index(name) if name in names else index % len(names)
               for index, name in enumerate(("twi", "hand", "built_up")))
    pixels = torch.randn(samples, len(names))
    labels = (pixels[:, a] - pixels[:, b] + pixels[:, c] > 0).float()
    pixels[::13, 1] = torch.nan
    patches = torch.randn(samples, len(names), patch_size, patch_size)
    wet = (patches[:, a] - patches[:, b] + patches[:, c] > 0).float()
    sparse = torch.full_like(wet, -1)
    centre = patch_size // 2
    sparse[:, centre - 1:centre + 2, centre - 1:centre + 2] = (
        wet[:, centre - 1:centre + 2, centre - 1:centre + 2]
    )
    return TensorDataset(pixels, labels), TensorDataset(patches, sparse)


def synchronize(device):
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def train_epoch(model, optimizer, scaler, loader, preprocess, device, amp):
    model.train()
    losses = []
    checked_gradients = False
    load_seconds = 0.0
    start = ready = perf_counter()
    for inputs, labels in loader:
        load_seconds += perf_counter() - ready
        inputs, labels = preprocess(inputs.to(device)), labels.to(device)
        optimizer.zero_grad(set_to_none=True)
        with torch.autocast(device.type, enabled=amp, dtype=torch.float16):
            loss = weighted_bce(model(inputs), labels)
        if loss is not None:
            scaler.scale(loss).backward()
            if not checked_gradients:
                scaler.unscale_(optimizer)
                if not all(p.grad is not None and torch.isfinite(p.grad).all()
                           for p in model.parameters()):
                    raise RuntimeError("Initial gradients are missing or non-finite")
                checked_gradients = True
            scaler.step(optimizer)
            scaler.update()
            losses.append((loss.detach(), (labels != -1).sum()))
        ready = perf_counter()
    synchronize(device)
    return mean_loss(losses), perf_counter() - start, load_seconds


def mean_loss(losses):
    if not losses:
        raise RuntimeError("No supervised batches")
    values, counts = zip(*losses)
    weights = torch.stack(counts)
    mean = (torch.stack(values).dot(weights.float()) / weights.sum()).item()
    if not torch.isfinite(torch.tensor(mean)):
        raise RuntimeError("Observed a non-finite loss")
    return mean


@torch.inference_mode()
def validate(model, loader, preprocess, device):
    model.eval()
    losses = []
    start = perf_counter()
    for inputs, labels in loader:
        inputs, labels = preprocess(inputs.to(device)), labels.to(device)
        loss = weighted_bce(model(inputs), labels)
        if loss is not None:
            losses.append((loss, (labels != -1).sum()))
    synchronize(device)
    return mean_loss(losses), perf_counter() - start


@torch.inference_mode()
def profile_tile(model, name, transform, patch_size, device):
    """Score a fixture tile using each model's expected input shape."""
    names = transform.feature_names
    tile = torch.randn(2 * patch_size, 2 * patch_size, len(names), device=device)
    synchronize(device)
    start = perf_counter()
    if name == "ft_transformer":
        rows = tile.reshape(-1, tile.shape[-1])
        scores = torch.cat([
            model(transform.apply(chunk, names)).sigmoid()
            for chunk in rows.split(256)
        ]).reshape(tile.shape[:2])
    else:
        core = patch_size // 2
        halo = (patch_size - core) // 2
        feature_tile = transform.apply(tile, names).permute(2, 0, 1)
        padded = F.pad(feature_tile.unsqueeze(0), (halo, halo, halo, halo), mode="replicate")
        scores = tile.new_empty(tile.shape[:2])
        for y in range(0, tile.shape[0], core):
            for x in range(0, tile.shape[1], core):
                window = padded[:, :, y:y + patch_size, x:x + patch_size]
                logits = model(window)[0]
                scores[y:y + core, x:x + core] = logits[halo:halo + core, halo:halo + core].sigmoid()
    synchronize(device)
    elapsed = perf_counter() - start
    if scores.shape != tile.shape[:2] or not torch.isfinite(scores).all():
        raise RuntimeError("Expected one finite score per fixture cell")
    return elapsed, scores.numel()


def verify_reload(factory, model, transform, sample, name, device):
    checkpoint = io.BytesIO()
    torch.save({
        "state_dict": model.state_dict(), "feature_names": transform.feature_names,
        "medians": transform.medians, "scales": transform.scales,
    }, checkpoint)
    checkpoint.seek(0)
    saved = torch.load(checkpoint, map_location="cpu", weights_only=True)
    restored_transform = NumericTransform(saved["feature_names"], saved["medians"], saved["scales"])
    restored = factory().to(device).eval()
    restored.load_state_dict(saved["state_dict"])
    with torch.inference_mode():
        expected = model(transform_batch(sample, transform, name))
        actual = restored(transform_batch(sample, restored_transform, name))
        torch.testing.assert_close(actual, expected)


def transform_batch(inputs, transform, name):
    if name == "ft_transformer":
        return transform.apply(inputs, transform.feature_names)
    return transform.apply(inputs.movedim(1, -1), transform.feature_names).movedim(-1, 1)


def verify_mask():
    logits = torch.tensor([0.5, float("nan"), -0.8, float("nan")], requires_grad=True)
    labels = torch.tensor([1.0, -1.0, 0.0, 1.0])
    weights = torch.tensor([2.0, 1.0, 1.0, 0.0])
    loss = weighted_bce(logits, labels, weights)
    expected = (2 * F.softplus(-logits[0]) + F.softplus(logits[2])) / 3
    torch.testing.assert_close(loss, expected)
    loss.backward()
    torch.testing.assert_close(logits.grad[[1, 3]], torch.zeros(2))
    if weighted_bce(logits, torch.full_like(labels, -1)) is not None:
        raise RuntimeError("Empty U-Net batches must be skipped")


def profile(name, factory, training, validation, batch_size, patch_size, device, amp, feature_names=FEATURES):
    train_loader = DataLoader(training, batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(validation, batch_size=batch_size)
    train_inputs = training.tensors[0]
    train_rows = train_inputs if name == "ft_transformer" else (
        train_inputs.movedim(1, -1).reshape(-1, len(feature_names))
    )
    transform = NumericTransform.fit(train_rows, feature_names)
    if device.type == "cuda":
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats(device)
    model = factory().to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-4, weight_decay=1e-4)
    scaler = torch.amp.GradScaler(device.type, enabled=amp)

    def preprocess(inputs):
        return transform_batch(inputs, transform, name)

    train_loss, train_seconds, load_seconds = train_epoch(
        model, optimizer, scaler, train_loader, preprocess, device, amp
    )
    val_loss, val_seconds = validate(model, val_loader, preprocess, device)
    tile_seconds, tile_cells = profile_tile(model, name, transform, patch_size, device)
    if device.type == "cuda":
        peak_allocated = torch.cuda.max_memory_allocated(device)
        peak_reserved = torch.cuda.max_memory_reserved(device)
    else:
        peak_allocated = peak_reserved = None
    verify_reload(factory, model, transform, validation.tensors[0][:2].to(device), name, device)
    return {
        "parameters": sum(p.numel() for p in model.parameters()),
        "batch_size": batch_size, "training_samples": len(training),
        "validation_samples": len(validation), "train_bce": train_loss,
        "validation_bce": val_loss, "train_seconds": train_seconds,
        "train_loader_seconds": load_seconds, "validation_seconds": val_seconds,
        "tile_cells": tile_cells, "tile_inference_seconds": tile_seconds,
        "peak_vram_allocated_bytes": peak_allocated,
        "peak_vram_reserved_bytes": peak_reserved,
        "checkpoint_reload_verified": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--amp", action="store_true", help="Train in CUDA FP16 with gradient scaling")
    parser.add_argument("--patch-size", type=int, choices=(32, 64), default=64)
    parser.add_argument("--transformer-batch", type=int, default=64)
    parser.add_argument("--unet-batch", type=int, default=8)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--manifest", type=Path, help="Use the predictor manifest's ordered feature contract")
    args = parser.parse_args()
    if args.device == "cuda" and not torch.cuda.is_available():
        parser.error("CUDA is unavailable in this PyTorch environment")
    if args.amp and args.device != "cuda":
        parser.error("--amp requires --device cuda")
    if min(args.transformer_batch, args.unet_batch) < 1:
        parser.error("Batch sizes must be positive")
    device = torch.device(args.device)
    names, priors = FEATURES, PRIORS
    if args.manifest:
        try:
            names, priors = feature_contract(json.loads(args.manifest.read_bytes()))
        except (OSError, KeyError, TypeError, ValueError) as error:
            parser.error(str(error))
    torch.manual_seed(42)
    torch.set_num_threads(2)
    verify_mask()
    train_tab, train_patches = fixtures(64, args.patch_size, names)
    val_tab, val_patches = fixtures(16, args.patch_size, names)
    with torch.no_grad():
        transform = NumericTransform.fit(train_tab.tensors[0], names)
        missing_rows = torch.full((1, len(names)), torch.nan)
        torch.testing.assert_close(transform.apply(missing_rows, names), torch.zeros_like(missing_rows))

    report = {
        "data_status": "fixture", "release_status": "provisional",
        "benchmark_status": "unavailable", "seed": 42,
        "python": platform.python_version(), "pytorch": torch.__version__,
        "cuda_runtime": torch.version.cuda,
        "device": torch.cuda.get_device_name(device) if args.device == "cuda" else "CPU",
        "training_precision": "fp16_amp" if args.amp else "fp32",
        "inference_precision": "fp32", "patch_size": args.patch_size,
        "feature_names": names, "hydrology_prior_channels": {names[i]: i for i in priors},
        "ignored_pixels_verified": True,
        "models": {
            "ft_transformer": profile(
                "ft_transformer", lambda: FTTransformer(len(names)),
                train_tab, val_tab, args.transformer_batch, args.patch_size, device, args.amp, names,
            ),
        },
    }
    if priors:
        report["models"]["hydro_unet"] = profile(
            "hydro_unet", lambda: HydroUNet(len(names), priors),
            train_patches, val_patches, args.unet_batch, args.patch_size, device, args.amp, names,
        )
    else:
        report["hydro_unet_status"] = "unavailable_without_manifest_priors"
    formatted = json.dumps(report, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(formatted + "\n", encoding="utf-8")
    print(formatted)


if __name__ == "__main__":
    main()
