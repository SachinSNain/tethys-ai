"""Smoke-test model interfaces on synthetic data before the benchmark is ready."""

import argparse
import io

import torch
from torch import nn
from torch.nn import functional as F


class FixtureTransformer(nn.Module):
    def __init__(self, features=4, width=16):
        super().__init__()
        self.weights = nn.Parameter(torch.randn(features, width) * 0.1)
        self.biases = nn.Parameter(torch.zeros(features, width))
        self.cls = nn.Parameter(torch.zeros(1, 1, width))
        layer = nn.TransformerEncoderLayer(width, nhead=4, dim_feedforward=32, batch_first=True)
        self.encoder = nn.TransformerEncoder(layer, num_layers=2)
        self.head = nn.Linear(width, 1)

    def forward(self, rows):
        feature_tokens = rows.unsqueeze(-1) * self.weights + self.biases
        tokens = torch.cat((self.cls.expand(rows.shape[0], -1, -1), feature_tokens), dim=1)
        return self.head(self.encoder(tokens)[:, 0]).squeeze(-1)


class FixtureHydroUNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = nn.Conv2d(4, 8, 3, padding=1)
        self.bridge = nn.Conv2d(8, 12, 3, padding=1)
        self.decoder = nn.Conv2d(21, 8, 3, padding=1)
        self.head = nn.Conv2d(8, 1, 1)

    def forward(self, patches):
        skip = F.relu(self.encoder(patches))
        bridge = F.relu(self.bridge(F.avg_pool2d(skip, kernel_size=2)))
        upsampled = F.interpolate(
            bridge, size=skip.shape[-2:], mode="bilinear", align_corners=False
        )
        prior = patches[:, -1:]
        return self.head(F.relu(self.decoder(torch.cat((upsampled, skip, prior), dim=1)))).squeeze(1)


def masked_bce(logits, targets):
    valid = targets != -1
    return F.binary_cross_entropy_with_logits(logits[valid], targets[valid])


def smoke_test(model_factory, inputs, targets, loss_function, device):
    model = model_factory().to(device)
    optimizer = torch.optim.AdamW(model.parameters())
    logits = model(inputs)
    assert logits.shape == targets.shape
    loss = loss_function(logits, targets)
    assert torch.isfinite(loss)
    loss.backward()
    assert all(
        parameter.grad is not None and torch.isfinite(parameter.grad).all()
        for parameter in model.parameters()
    )
    optimizer.step()

    checkpoint = io.BytesIO()
    torch.save(model.state_dict(), checkpoint)
    checkpoint.seek(0)
    restored = model_factory().to(device)
    restored.load_state_dict(torch.load(checkpoint, map_location=device, weights_only=True))
    model.eval()
    restored.eval()
    with torch.inference_mode():
        torch.testing.assert_close(model(inputs), restored(inputs))
    return logits.detach()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = parser.parse_args()
    if args.device == "cuda" and not torch.cuda.is_available():
        parser.error("CUDA is unavailable in this PyTorch environment")
    device = torch.device(args.device)
    torch.manual_seed(42)
    torch.set_num_threads(2)

    tabular = torch.randn(8, 4, device=device)
    labels = torch.tensor([0, 1, 0, 1, 1, 0, 1, 0], dtype=torch.float32, device=device)
    smoke_test(FixtureTransformer, tabular, labels, F.binary_cross_entropy_with_logits, device)

    patches = torch.randn(2, 4, 32, 32, device=device)
    masks = torch.full((2, 32, 32), -1.0, device=device)
    masks[0, 16, 16] = 0
    masks[1, 16, 16] = 1
    logits = smoke_test(FixtureHydroUNet, patches, masks, masked_bce, device)
    perturbed = logits.masked_fill(masks == -1, 100.0)
    torch.testing.assert_close(masked_bce(logits, masks), masked_bce(perturbed, masks))

    hardware = torch.cuda.get_device_name(device) if args.device == "cuda" else "CPU"
    print(f"Both fixture models passed forward, backward and reload on {hardware}.")
    print("Changing ignored U-Net logits left the masked loss unchanged.")


if __name__ == "__main__":
    main()
