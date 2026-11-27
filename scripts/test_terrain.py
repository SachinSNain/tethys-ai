"""Known-answer checks for the terrain functions. Run: python -m scripts.test_terrain"""

import numpy as np

from scripts.terrain import (
    accumulate, height_above_drainage, route_d8, slope_degrees, topographic_position,
)


def main():
    y, x = np.mgrid[0:21, 0:21]
    plane = 100 + 3.0 * x
    np.testing.assert_allclose(slope_degrees(plane, 30)[1:-1, 1:-1], np.degrees(np.arctan(0.1)))
    np.testing.assert_allclose(topographic_position(plane, 30, 90)[4:-4, 4:-4], 0, atol=1e-9)

    # A V-shaped valley falling southwards: the centre column collects the flow.
    valley = 100 + 2.0 * np.abs(x - 10) - 0.5 * y
    receivers, order = route_d8(valley)
    counts, truncated = accumulate(receivers, order, valley.shape)
    assert counts[-2, 10] == counts[1:-1, 10].max() and counts[-2, 10] > 100
    assert truncated[-2, 10]
    hand = height_above_drainage(valley, receivers, order, counts >= 20)
    assert hand[15, 10] == 0 and hand[15, 14] > 0

    # An interior pit must still drain to the boundary without cycles.
    pit = valley.copy()
    pit[8:11, 3:6] -= 20
    receivers, order = route_d8(pit)
    position = np.empty(order.size, dtype=int)
    position[order] = np.arange(order.size)
    draining = receivers >= 0
    assert (position[receivers[draining]] > position[draining]).all()
    for start in range(pit.size):
        index, steps = start, 0
        while receivers[index] >= 0:
            index, steps = receivers[index], steps + 1
            assert steps <= pit.size
        row, column = divmod(int(index), 21)
        assert row in (0, 20) or column in (0, 20)
    print("Terrain checks passed.")


if __name__ == "__main__":
    main()
