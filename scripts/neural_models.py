"""Neural model definitions and fold-local preprocessing for TETHYS-AI."""

from dataclasses import dataclass

import torch
from torch import nn
from torch.nn import functional as F


@dataclass(frozen=True)
class NumericTransform:
    feature_names: tuple[str, ...]
    medians: torch.Tensor
    scales: torch.Tensor

    @classmethod
    def fit(cls, training_rows, feature_names):
        feature_names = tuple(feature_names)
        if (
            training_rows.ndim != 2
            or training_rows.shape[1] != len(feature_names)
            or not feature_names
            or len(set(feature_names)) != len(feature_names)
        ):
            raise ValueError("Provide unique names matching the training columns")
        rows = training_rows.detach().float()
        rows = rows.masked_fill(~torch.isfinite(rows), torch.nan)
        if not torch.isfinite(rows).any(dim=0).all():
            raise ValueError("Every feature needs finite training data")
        quantiles = torch.nanquantile(rows, rows.new_tensor([0.25, 0.5, 0.75]), dim=0)
        low, medians, high = quantiles
        scales = high - low
        return cls(feature_names, medians, torch.where(scales > 0, scales, 1.0))

    def apply(self, rows, feature_names):
        if (
            rows.ndim == 0 or rows.shape[-1] != len(self.feature_names)
            or tuple(feature_names) != self.feature_names
        ):
            raise ValueError("Feature order does not match the fitted transform")
        medians = self.medians.to(rows.device)
        scales = self.scales.to(rows.device)
        return (torch.where(torch.isfinite(rows), rows, medians) - medians) / scales


class FTTransformer(nn.Module):
    """Compact FT-Transformer-inspired classifier for numeric pixel features."""

    def __init__(self, features, width=32, dropout=0.15):
        super().__init__()
        self.weights = nn.Parameter(torch.empty(features, width))
        self.biases = nn.Parameter(torch.zeros(features, width))
        self.cls = nn.Parameter(torch.empty(1, 1, width))
        nn.init.normal_(self.weights, std=width ** -0.5)
        nn.init.normal_(self.cls, std=width ** -0.5)
        layer = nn.TransformerEncoderLayer(
            width, nhead=4, dim_feedforward=2 * width, dropout=dropout,
            activation="gelu", batch_first=True, norm_first=True,
        )
        self.encoder = nn.TransformerEncoder(layer, num_layers=2, enable_nested_tensor=False)
        self.head = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, 1))

    def forward(self, rows):
        feature_tokens = rows.unsqueeze(-1) * self.weights + self.biases
        tokens = torch.cat((feature_tokens, self.cls.expand(rows.shape[0], -1, -1)), dim=1)
        return self.head(self.encoder(tokens)[:, -1]).squeeze(-1)


def conv_block(in_channels, out_channels):
    return nn.Sequential(
        nn.Conv2d(in_channels, out_channels, 3, padding=1),
        nn.GroupNorm(4, out_channels),
        nn.ReLU(),
        nn.Conv2d(out_channels, out_channels, 3, padding=1),
        nn.GroupNorm(4, out_channels),
        nn.ReLU(),
    )


class HydroUNet(nn.Module):
    """Two-scale U-Net that injects selected common hydrology channels in the decoder."""

    def __init__(self, features, prior_indices, width=32):
        super().__init__()
        self.prior_indices = tuple(prior_indices)
        if not self.prior_indices or len(set(self.prior_indices)) != len(self.prior_indices):
            raise ValueError("Provide distinct hydrology channel indices")
        if min(self.prior_indices) < 0 or max(self.prior_indices) >= features:
            raise ValueError("Hydrology channel index is out of bounds")
        prior_channels = len(self.prior_indices)
        self.first = conv_block(features, width)
        self.second = conv_block(width, width * 2)
        self.bridge = conv_block(width * 2, width * 4)
        self.coarse_decoder = conv_block(width * 6 + prior_channels, width * 2)
        self.fine_decoder = conv_block(width * 3 + prior_channels, width)
        self.head = nn.Conv2d(width, 1, 1)

    def forward(self, patches):
        priors = patches[:, self.prior_indices]
        fine = self.first(patches)
        coarse = self.second(F.max_pool2d(fine, 2))
        bridge = self.bridge(F.max_pool2d(coarse, 2))
        coarse_size = coarse.shape[-2:]
        decoded = self.coarse_decoder(torch.cat((
            F.interpolate(bridge, size=coarse_size, mode="bilinear", align_corners=False),
            coarse, F.adaptive_avg_pool2d(priors, coarse_size),
        ), dim=1))
        decoded = self.fine_decoder(torch.cat((
            F.interpolate(decoded, size=fine.shape[-2:], mode="bilinear", align_corners=False),
            fine, priors,
        ), dim=1))
        return self.head(decoded).squeeze(1)


def weighted_bce(logits, targets, weights=None):
    """Use labels 0/1, ignore target -1 and zero weights, and skip empty batches."""
    if logits.shape != targets.shape or (weights is not None and weights.shape != targets.shape):
        raise ValueError("Logits, labels and sample weights must have matching shapes")
    valid = targets != -1
    if weights is not None:
        valid &= weights != 0
    targets = targets[valid].float()
    if targets.numel() == 0:
        return None
    if not ((targets == 0) | (targets == 1)).all():
        raise ValueError("Supervised labels must be 0 or 1")
    losses = F.binary_cross_entropy_with_logits(logits[valid].float(), targets, reduction="none")
    if weights is None:
        return losses.mean()
    weights = weights[valid].float()
    if not (torch.isfinite(weights) & (weights > 0)).all():
        raise ValueError("Supervised sample weights must be finite and positive")
    return (losses * weights).sum() / weights.sum()
