"""Display reduction and compact arrays."""

import base64
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..core.thin import envelope


def pack(x: NDArray, dtype: str = "<f4") -> dict[str, Any]:
    """Little-endian base64. The interface turns it into a typed array without parsing numbers."""
    a = np.ascontiguousarray(x, dtype=dtype)
    return {"dtype": dtype[1:], "shape": a.shape, "data": base64.b64encode(a.tobytes()).decode()}


def max_columns(z: NDArray[np.float64], columns: int) -> NDArray[np.float64]:
    """Reduce the columns of a waterfall by the maximum of each group."""
    if z.shape[1] <= columns:
        return z
    edges = np.linspace(0, z.shape[1], columns + 1).astype(int)[:-1]
    return np.maximum.reduceat(z, edges, axis=1)


__all__ = ["envelope", "max_columns", "pack"]
