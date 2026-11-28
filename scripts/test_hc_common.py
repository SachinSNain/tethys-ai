"""Checks for the historical change rules: python -m scripts.test_hc_common"""

import numpy as np

from scripts.hc_common import (
    ABSENT, GRID, INTERMITTENT, PERSISTENT, UNKNOWN, clear_mask, harmonize, normalized_difference,
    persistence, reflectance,
)


def test_negative_input_survives():
    # Dark water: green slightly positive, SWIR slightly negative. Must stay valid (clipped to 1).
    counter = {}
    value = normalized_difference(np.array([0.05]), np.array([-0.01]), counter)
    assert np.isfinite(value[0]) and value[0] == 1.0, value
    assert counter == {"clipped": 1, "zero_denominator": 0}, counter
    # With one negative input the ratio always leaves [-1, 1]; it is kept at the bound.
    value = normalized_difference(np.array([-0.01, 0.30]), np.array([0.09, -0.02]))
    assert value.tolist() == [-1.0, 1.0], value
    # Ordinary positive inputs are not altered.
    value = normalized_difference(np.array([0.30]), np.array([0.10]))
    assert np.isclose(value[0], 0.5)


def test_zero_denominator_masked():
    counter = {}
    value = normalized_difference(np.array([0.01, 0.0]), np.array([-0.01, 0.0]), counter)
    assert np.isnan(value).all(), value
    assert counter["zero_denominator"] == 2


def test_reflectance_scaling():
    dn = np.array([0, 7273, 1, 43636, 50000], dtype=np.uint16)
    value = reflectance(dn)
    assert np.isnan(value[0]) and np.isnan(value[4])
    assert abs(value[1]) < 1e-4 and value[2] < -0.19 and abs(value[3] - 1.0) < 1e-3


def test_qa_bits():
    qa = np.array([0b1000000, 0b1, 0b10, 0b1000, 0b10000, 0b100, 1 << 7], dtype=np.uint16)
    sat = np.zeros_like(qa)
    assert clear_mask(qa, sat, "landsat-8").tolist() == [True, False, False, False, False, False, True]
    # Saturation in TM band 6 (thermal, bit 5) is ignored; band 7 (bit 6) is rejected.
    qa = np.zeros(3, dtype=np.uint16)
    sat = np.array([1 << 5, 1 << 6, 1 << 11], dtype=np.uint16)
    assert clear_mask(qa, sat, "landsat-5").tolist() == [True, False, True]
    assert clear_mask(qa, sat, "landsat-9").tolist() == [False, False, False]


def test_harmonize():
    bands = {"green": np.array([0.05], np.float32), "swir1": np.array([0.01], np.float32)}
    assert harmonize(bands, "landsat-8", "roy2016_ols") is bands
    out = harmonize(bands, "landsat-5", "roy2016_ols")
    assert np.isclose(out["green"][0], 0.8483 * 0.05 + 0.0088)
    assert harmonize(bands, "landsat-5", "none") is bands


def test_persistence():
    k = np.array([0, 1, 2, 2, 3, 1, 0])
    v = np.array([5, 5, 3, 4, 5, 1, 1])
    assert persistence(k, v).tolist() == [ABSENT, INTERMITTENT, PERSISTENT, INTERMITTENT,
                                          PERSISTENT, UNKNOWN, UNKNOWN]


def test_grid_on_landsat_lattice():
    assert GRID.west % 30 == 15 and GRID.north % 30 == 15


if __name__ == "__main__":
    for name, function in list(globals().items()):
        if name.startswith("test_"):
            function()
            print("passed", name)
