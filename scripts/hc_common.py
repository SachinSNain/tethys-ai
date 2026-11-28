"""Shared rules for the Landsat historical change pipeline (configs/historical_change_v0.1.json)."""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs/historical_change_v0.1.json"
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
VERSION = CONFIG["version"]
OUTPUT = ROOT / "runs/historical_change" / VERSION.removeprefix("historical_change_")
RAW = ROOT / "data/raw/historical_change"
BANDS = ("blue", "green", "red", "nir", "swir1", "swir2")
# Planetary Computer asset keys in the order of BANDS.
ASSETS = ("blue", "green", "red", "nir08", "swir16", "swir22")
UNKNOWN = 255
ABSENT, INTERMITTENT, PERSISTENT = 0, 1, 2


@dataclass(frozen=True)
class Grid:
    west: float
    north: float
    width: int
    height: int
    cell: float = 30.0

    @property
    def bounds(self):
        return (self.west, self.north - self.height * self.cell,
                self.west + self.width * self.cell, self.north)

    @property
    def transform(self):
        from rasterio.transform import from_origin
        return from_origin(self.west, self.north, self.cell, self.cell)

    @property
    def key(self):
        return f"grid_{int(self.west)}_{int(self.north)}_{self.width}x{self.height}"


GRID = Grid(**{k: CONFIG["grid"][k] for k in ("west", "north", "width", "height", "cell")})


def sensor(platform):
    return "TM" if platform == "landsat-5" else "OLI"


def clear_mask(qa_pixel, qa_radsat, platform):
    """True where the observation passes the configured QA_PIXEL and QA_RADSAT rules."""
    bad = 0
    for bit in CONFIG["qa"]["qa_pixel_reject_bits"]:
        bad |= 1 << int(bit)
    sat = 0
    for bit in CONFIG["qa"]["qa_radsat_reject_bits"][sensor(platform)]:
        sat |= 1 << bit
    return ((qa_pixel.astype(np.uint32) & bad) == 0) & ((qa_radsat.astype(np.uint32) & sat) == 0)


def reflectance(dn):
    """Collection 2 surface reflectance. DN 0 (fill) and values above 1.0 become NaN; negatives stay."""
    value = dn.astype(np.float32) * np.float32(2.75e-5) - np.float32(0.2)
    value[(dn == 0) | (value > 1.0)] = np.nan
    return value


def harmonize(bands, platform, variant):
    """Map TM reflectance onto OLI with the configured coefficients; OLI is returned unchanged."""
    if sensor(platform) == "OLI" or variant == "none":
        return bands
    if variant != "roy2016_ols":
        raise ValueError(variant)
    table = CONFIG["harmonization"]["roy2016_ols"]
    return {name: np.float32(table["slope"][name]) * bands[name] + np.float32(table["intercept"][name])
            for name in bands}


def normalized_difference(a, b, counter=None):
    """(a - b) / (a + b) with an explicit denominator mask, so valid negative inputs survive.

    Values beyond [-1, 1] can only arise from a negative input; they are clipped and counted.
    """
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)
    denominator = a + b
    valid = np.isfinite(a) & np.isfinite(b) & (np.abs(denominator) >= 1e-4)
    out = np.full(np.broadcast(a, b).shape, np.nan, dtype=np.float32)
    np.divide(a - b, denominator, out=out, where=valid)
    beyond = valid & (np.abs(out) > 1)
    if counter is not None:
        counter["clipped"] = counter.get("clipped", 0) + int(beyond.sum())
        counter["zero_denominator"] = counter.get("zero_denominator", 0) + int(
            (np.isfinite(a) & np.isfinite(b) & ~valid).sum())
    np.clip(out, -1, 1, out=out)
    return out


def indices(bands, counter=None):
    return {
        "ndvi": normalized_difference(bands["nir"], bands["red"], counter),
        "ndbi": normalized_difference(bands["swir1"], bands["nir"], counter),
        "mndwi": normalized_difference(bands["green"], bands["swir1"], counter),
    }


def persistence(positive_years, valid_years):
    """Configured persistence rule: unknown, absent, intermittent or persistent."""
    k = np.asarray(positive_years)
    v = np.asarray(valid_years)
    out = np.full(k.shape, INTERMITTENT, dtype=np.uint8)
    out[k == 0] = ABSENT
    share = np.divide(k, v, out=np.zeros(k.shape, dtype=np.float64), where=v > 0)
    out[(k >= 2) & (share >= 0.6)] = PERSISTENT
    out[v < 2] = UNKNOWN
    return out


def sha256(path, chunk=1 << 20):
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(chunk), b""):
            digest.update(block)
    return digest.hexdigest()
