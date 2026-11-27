"""Terrain and D8 hydrology on a projected, square-cell elevation grid."""

import heapq

import numpy as np
from scipy.ndimage import convolve

NEIGHBOURS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def slope_degrees(elevation, cell):
    """Central differences. The outermost ring is NaN."""
    slope = np.full(elevation.shape, np.nan)
    dx = (elevation[1:-1, 2:] - elevation[1:-1, :-2]) / (2 * cell)
    dy = (elevation[2:, 1:-1] - elevation[:-2, 1:-1]) / (2 * cell)
    slope[1:-1, 1:-1] = np.degrees(np.arctan(np.hypot(dx, dy)))
    return slope


def topographic_position(elevation, cell, radius):
    """Elevation minus the mean of cells whose centres lie within the radius."""
    reach = int(radius // cell)
    y, x = np.mgrid[-reach:reach + 1, -reach:reach + 1] * cell
    kernel = (np.hypot(x, y) <= radius).astype("float64")
    return elevation - convolve(elevation, kernel / kernel.sum(), mode="nearest")


def route_d8(elevation):
    """Priority-flood fill with a minimal gradient, then D8 steepest descent.

    Every depression is filled, including real ones, and no culverts are burned in.
    Returns flat-index receivers (-1 drains off the domain) and an upstream-to-
    downstream cell order. The grid must be fully finite.
    """
    if not np.isfinite(elevation).all():
        raise ValueError("Routing requires finite elevation across the whole domain")
    height, width = elevation.shape
    filled = elevation.astype("float64").ravel().tolist()
    receivers = [-1] * (height * width)
    seen = bytearray(height * width)
    queue = []
    for index in range(height * width):
        row, column = divmod(index, width)
        if row in (0, height - 1) or column in (0, width - 1):
            seen[index] = 1
            queue.append((filled[index], index))
    heapq.heapify(queue)
    order = []
    while queue:
        level, index = heapq.heappop(queue)
        order.append(index)
        row, column = divmod(index, width)
        for dy, dx in NEIGHBOURS:
            r, c = row + dy, column + dx
            if not (0 <= r < height and 0 <= c < width) or seen[r * width + c]:
                continue
            neighbour = r * width + c
            seen[neighbour] = 1
            # The flooding parent guarantees a strictly downhill path out of every cell.
            filled[neighbour] = max(filled[neighbour], np.nextafter(level, np.inf))
            receivers[neighbour] = index
            heapq.heappush(queue, (filled[neighbour], neighbour))

    # Replace the flooding parent with the steepest downhill neighbour on the filled surface.
    surface = np.asarray(filled).reshape(height, width)
    padded = np.pad(surface, 1, constant_values=np.inf)
    drops = np.stack([
        (surface - padded[1 + dy:1 + dy + height, 1 + dx:1 + dx + width]) / np.hypot(dy, dx)
        for dy, dx in NEIGHBOURS
    ])
    best = drops.argmax(axis=0)
    offsets = np.array([dy * width + dx for dy, dx in NEIGHBOURS])
    steepest = np.arange(height * width).reshape(height, width) + offsets[best]
    receivers = np.asarray(receivers).reshape(height, width)
    interior = (slice(1, -1), slice(1, -1))
    receivers[interior] = steepest[interior]
    return receivers.ravel(), np.asarray(order[::-1])


def accumulate(receivers, order, shape):
    """Return upstream cell counts (including the cell) and edge-contributed flags."""
    height, width = shape
    counts = [1] * (height * width)
    edge = np.zeros(shape, dtype=bool)
    # Boundary cells never drain inward, so a catchment is cut off by the domain
    # when it reaches the first interior ring.
    edge[[0, 1, -2, -1], :] = True
    edge[:, [0, 1, -2, -1]] = True
    truncated = edge.ravel().tolist()
    targets = receivers.tolist()
    for index in order.tolist():
        target = targets[index]
        # Edge cells are outlets; flow along the artificial border is not accumulated.
        if target >= 0:
            counts[target] += counts[index]
            truncated[target] = truncated[target] or truncated[index]
    return (
        np.asarray(counts).reshape(shape),
        np.asarray(truncated).reshape(shape),
    )


def height_above_drainage(elevation, receivers, order, channels):
    """Height above the first downstream channel cell, on the unfilled surface.

    Cells that leave the domain before reaching a channel are NaN. Negative heights,
    which come from filled depressions, are clipped to zero.
    """
    heights = elevation.ravel().tolist()
    is_channel = channels.ravel().tolist()
    targets = receivers.tolist()
    base = [np.nan] * len(heights)
    for index in reversed(order.tolist()):
        if is_channel[index]:
            base[index] = heights[index]
        elif targets[index] >= 0:
            base[index] = base[targets[index]]
    return np.maximum(elevation - np.asarray(base).reshape(elevation.shape), 0)


def wetness_index(counts, slope_deg, cell, slope_floor):
    """ln(a / max(tan(slope), floor)), a = contributing area per unit contour width (m)."""
    specific_area = counts * cell * cell / cell
    return np.log(specific_area / np.maximum(np.tan(np.radians(slope_deg)), slope_floor))
