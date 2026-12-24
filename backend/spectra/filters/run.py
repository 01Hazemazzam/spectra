import numpy as np
from numpy.typing import NDArray
from scipy import signal as ss

from ..core import ParameterError
from .design import DesignedFilter


def apply_filter(f: DesignedFilter, x: NDArray, zero_phase: bool = False) -> NDArray:
    """Causal filtering from a zero initial state, output as long as the input.

    `zero_phase` runs the filter forwards and backwards: no delay, but the magnitude response is
    applied twice and the result is not causal.
    """
    x = np.asarray(x)
    if zero_phase:
        if f.is_fir:
            y = ss.oaconvolve(x, np.convolve(f.taps, f.taps[::-1]))
            return y[f.taps.size - 1 : f.taps.size - 1 + x.size]
        if x.size < 32:
            raise ParameterError("Zero-phase filtering needs at least 32 samples.")
        return ss.sosfiltfilt(f.sos, x, padlen=min(x.size - 1, 6 * f.sos.shape[0] + 3))
    if f.is_fir:
        return ss.oaconvolve(x, f.taps)[: x.size]
    return ss.sosfilt(f.sos, x)
