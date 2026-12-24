import numpy as np
from numpy.typing import NDArray

from ..core import ParameterError

WINDOWS = ("rectangular", "hann", "hamming", "blackman", "kaiser")
_COSINE_SUM = {
    "hann": (0.5, 0.5),
    "hamming": (0.54, 0.46),
    "blackman": (0.42, 0.5, 0.08),
}


def get_window(
    name: str, length: int, *, periodic: bool = True, beta: float = 8.6
) -> NDArray[np.float64]:
    """Window samples. Periodic for spectra, symmetric for FIR design. `beta` is Kaiser only."""
    if length < 1:
        raise ParameterError("The window length must be at least 1.")
    if name not in WINDOWS:
        raise ParameterError(f"Unknown window '{name}'. Use one of: {', '.join(WINDOWS)}.")
    if name == "rectangular" or length == 1:
        return np.ones(length)
    m = length if periodic else length - 1
    n = np.arange(length)
    if name == "kaiser":
        if beta < 0:
            raise ParameterError("Kaiser beta cannot be negative.")
        return np.i0(beta * np.sqrt(np.maximum(1 - (2 * n / m - 1) ** 2, 0))) / np.i0(beta)
    return sum(
        (-1) ** k * a * np.cos(2 * np.pi * k * n / m) for k, a in enumerate(_COSINE_SUM[name])
    )


def enbw_bins(w: NDArray[np.float64]) -> float:
    """Equivalent noise bandwidth in units of fs/len(w)."""
    return float(w.size * np.sum(w**2) / np.sum(w) ** 2)
