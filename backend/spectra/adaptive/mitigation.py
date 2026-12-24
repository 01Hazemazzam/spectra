"""Blind interference removal for wideband signals. Neither method knows the interference."""

import numpy as np
from numpy.typing import NDArray

from ..core import ParameterError
from ..detection.floor import local_noise_floor
from ..spectrum import istft, stft


def blank_impulses(x: NDArray, factor: float = 4.0) -> tuple[NDArray, NDArray[np.bool_]]:
    """Zero every sample whose magnitude exceeds `factor` times the robust RMS.

    The RMS comes from the median of |x|², which rare impulses do not move (for a Gaussian-like
    signal, median = ln 2 · mean for I/Q and 0.4549 · mean for real data).
    """
    if factor <= 1:
        raise ParameterError("The blanking factor must be above 1.")
    p = x.real**2 + x.imag**2
    mean = np.median(p) / (np.log(2) if np.iscomplexobj(x) else 0.45494)
    hit = p > factor**2 * mean
    return np.where(hit, 0, x), hit


def excise_narrowband(
    x: NDArray, fs: float, nperseg: int = 256, threshold_db: float = 8.0, width: int = 31
) -> tuple[NDArray, NDArray[np.float64]]:
    """Cut narrowband lines that stand out from the local spectrum. Returns (signal, cut freqs).

    Bins whose average power exceeds the running median of `width` bins by `threshold_db` are set
    to zero in every frame, with one bin more on each side. The wanted signal loses the same bins.
    """
    if x.size < 4 * nperseg:
        raise ParameterError("The signal is too short for this segment length.")
    # Zeros around the signal keep every real sample under several full-size windows. Without them
    # the overlap-add would divide by almost nothing at the ends.
    padded = np.pad(x, nperseg)
    freqs, _, s = stft(np.pad(padded, (0, nperseg)), fs, nperseg, 0.75, window="blackman")
    power = np.mean(np.abs(s) ** 2, axis=0)
    two_sided = np.iscomplexobj(x)
    floor = local_noise_floor(power, width, max(s.shape[0] / 2, 1), wrap=two_sided)
    cut = power > floor * 10 ** (threshold_db / 10)
    cut |= (
        np.roll(cut, 1) | np.roll(cut, -1) if two_sided else np.convolve(cut, [1, 1, 1], "same") > 0
    )
    s[:, cut] = 0
    y = istft(s, nperseg, 0.75, window="blackman", two_sided=two_sided)
    return y[nperseg : nperseg + x.size], freqs[cut]
