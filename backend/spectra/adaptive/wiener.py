import numpy as np
from numpy.typing import NDArray
from scipy import linalg

from ..core import ParameterError


def wiener_solution(r: NDArray, p: NDArray, desired_power: float) -> tuple[NDArray, float]:
    """(weights, minimum MSE) from r[k] = E{u[n]u*[n-k]} and p[k] = E{u[n-k]d*[n]}."""
    w = linalg.solve_toeplitz((np.conj(r), r), p)
    return w, float(desired_power - np.vdot(p, w).real)


def wiener_fir(u: NDArray, d: NDArray, taps: int) -> tuple[NDArray, NDArray, NDArray]:
    """(weights, output, error) of the least-squares FIR filter for the whole record.

    This is the block (non-adaptive) Wiener filter with sample statistics: no FIR filter of this
    length has a smaller error energy on this record.
    """
    if u.shape != d.shape:
        raise ParameterError("Input and desired signal have different lengths.")
    if taps < 1 or u.size < 2 * taps:
        raise ParameterError("The Wiener filter needs at least twice as many samples as taps.")
    padded = np.concatenate((np.zeros(taps - 1, u.dtype), u))
    rows = np.lib.stride_tricks.sliding_window_view(padded, taps)[:, ::-1]
    r = rows.T @ rows.conj()
    p = rows.T @ d.conj()
    w = linalg.lstsq(r, p)[0]
    y = rows @ w.conj()
    return w, y, d - y
