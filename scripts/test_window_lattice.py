"""Known-answer checks for U-Net fold footprints and validity across tile seams."""

from contextlib import ExitStack

import numpy as np
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from scripts.audit_benchmark import mask_coverage, passes_valid_context
from scripts.benchmark_splits import fold_groups
from scripts.window_lattice import WindowLattice


def test_uncertainty_footprints():
    grid = WindowLattice(0, 0, 30)
    shifted_grid = WindowLattice(510, -510, 30)
    x, y = 958, -959
    expected = {
        (-480, -1440, 1440, 480), (480, -1440, 2400, 480),
        (-480, -2400, 1440, -480), (480, -2400, 2400, -480),
    }
    for tile_grid in (grid, shifted_grid):
        cells = tile_grid.uncertainty_cells(x, y, 5)
        assert len(cells) == 4
        windows = {tile_grid.owning_window(*cell, 64).bounds(tile_grid) for cell in cells}
        assert windows == expected
        assert tile_grid.uncertainty_cells(x, y, 0) == (tile_grid.pixel(x, y),)

    # The circle is tangent to the neighbouring cell, so no area overlaps it.
    assert grid.uncertainty_cells(955, -945, 5) == ((31, 31),)


def test_mask_union():
    with ExitStack() as stack:
        masks = []
        for west, values in [(0, [[1, 1], [1, 0]]), (30, [[1, 1], [0, 1]])]:
            memory = stack.enter_context(MemoryFile())
            profile = dict(driver="GTiff", width=2, height=2, count=1, dtype="uint8",
                           transform=from_origin(west, 60, 30, 30), crs="EPSG:32643")
            with memory.open(**profile) as writer:
                writer.write(np.asarray(values, dtype="uint8"), 1)
            masks.append(stack.enter_context(memory.open()))

        bounds = (0, 0, 120, 60)
        assert mask_coverage(masks, bounds, 30) == {"valid_pixels": 5, "total_pixels": 8}
        assert mask_coverage(masks[:1], bounds, 30) == {"valid_pixels": 3, "total_pixels": 8}
        assert mask_coverage(masks, (30, 0, 60, 30), 30) == {"valid_pixels": 0, "total_pixels": 1}


def test_valid_context_and_groups():
    good = {"predictor_validity": {"valid_pixels": 1004, "total_pixels": 1024}}
    bad = {"predictor_validity": {"valid_pixels": 1003, "total_pixels": 1024}}
    assert passes_valid_context([good])
    assert not passes_valid_context([good, bad])
    assert not passes_valid_context([])
    assert fold_groups(["a", "b", "c", "d", "e"], [("b", "c"), ("e", "c")]) == [
        ("a",), ("b", "c", "e"), ("d",)
    ]


if __name__ == "__main__":
    test_uncertainty_footprints()
    test_mask_union()
    test_valid_context_and_groups()
    print("Window lattice and predictor mask checks passed.")
