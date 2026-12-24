"""Display reduction and compact arrays. The only place where data is thinned out."""

import base64
from typing import Any

import numpy as np
from numpy.typing import NDArray


def pack(x: NDArray, dtype: str = "<f4") -> dict[str, Any]:
    """Little-endian base64. The interface turns it into a typed array without parsing numbers."""
    a = np.ascontiguousarray(x, dtype=dtype)
    return {"dtype": dtype[1:], "shape": a.shape, "data": base64.b64encode(a.tobytes()).decode()}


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


def max_columns(z: NDArray[np.float64], columns: int) -> NDArray[np.float64]:
    """Reduce the columns of a waterfall by the maximum of each group."""
    if z.shape[1] <= columns:
        return z
    edges = np.linspace(0, z.shape[1], columns + 1).astype(int)[:-1]
    return np.maximum.reduceat(z, edges, axis=1)
