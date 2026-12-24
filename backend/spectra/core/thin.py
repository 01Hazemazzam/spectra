"""Fewer points for a picture, without losing a peak. Never used in a calculation."""

import numpy as np
from numpy.typing import NDArray


def envelope(
    x: NDArray[np.float64], y: NDArray[np.float64], max_points: int
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Keep the smallest and the largest value of every group, in order. No peak can disappear."""
    if y.size <= max_points:
        return x, y
    groups = max_points // 2
    edges = np.linspace(0, y.size, groups + 1).astype(int)
    size = int(np.diff(edges).max())
    index = np.minimum(edges[:-1, None] + np.arange(size), edges[1:, None] - 1)
    values = y[index]
    rows = np.arange(groups)
    pair = np.sort(
        np.stack((index[rows, values.argmin(axis=1)], index[rows, values.argmax(axis=1)])), axis=0
    )
    keep = np.unique(pair.T.ravel())
    return x[keep], y[keep]
