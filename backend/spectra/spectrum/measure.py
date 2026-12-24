"""Measurements on a `Spectrum`: peaks, noise floor, bandwidth, band power."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from numpy.typing import NDArray
from scipy import signal as ss
from scipy import stats

from ..core import ParameterError, db
from ..core.types import DB_FLOOR
from .estimate import Spectrum
from .windows import get_window


@dataclass(frozen=True, slots=True)
class Peak:
    frequency: float
    power: float
    """Interpolated tone power, unit²."""
    snr_db: float
    """Peak bin over the noise in one bin."""
    index: int


def noise_floor(s: Spectrum, quantile: float = 0.5) -> float:
    """White-noise PSD level from a quantile of the bins, unit²/Hz.

    A quantile ignores narrow signals as long as they fill less than 1 - quantile of the band. It
    is divided by the same quantile of the χ² distribution a noise bin follows, so it is unbiased.
    """
    if not 0 < quantile < 1:
        raise ParameterError("The quantile must be between 0 and 1.")
    if s.detector != "mean":
        raise ParameterError("The noise floor estimate needs the 'mean' detector.")
    dof = 2 * s.effective_averages
    return float(np.quantile(s.psd, quantile) / (stats.chi2.ppf(quantile, dof) / dof))


def _leakage(s: Spectrum, offsets: NDArray[np.float64]) -> NDArray[np.float64]:
    """Upper envelope of the window's power response at the given offsets in Hz, peak = 1."""
    w = get_window(s.window, s.segment_length, beta=s.beta)
    pad = 16 * s.segment_length
    response = np.abs(np.fft.rfft(w, pad)) ** 2 / np.sum(w) ** 2
    # The largest value within ±1 DFT bin (16 fine bins) removes the zeros between side lobes.
    envelope = np.lib.stride_tricks.sliding_window_view(np.pad(response, 16, "edge"), 33).max(-1)
    wrapped = np.abs((offsets + s.fs / 2) % s.fs - s.fs / 2)
    return np.interp(wrapped, np.arange(response.size) * s.fs / pad, envelope)


@lru_cache(maxsize=64)
def _interpolation_table(window: str, beta: float, length: int, bins_per_fft_bin: float):
    """Raw estimate and level loss for true offsets, computed from the window's own main lobe.

    Two raw estimates are used:

    * parabola through three dB values. It is biased, because a main lobe is not a parabola;
    * amplitude ratio of the larger neighbour to the peak, when the neighbours sit near the zeros
      of the window (rectangular without padding). There the dB values are only noise.

    Either way the table maps the raw estimate back to the true offset, which removes the bias.
    """
    w = get_window(window, length, beta=beta)
    n = np.arange(length) / length

    def response_db(offset: NDArray[np.float64]) -> NDArray[np.float64]:
        spectrum = np.exp(-2j * np.pi * np.outer(offset * bins_per_fft_bin, n)) @ w
        return db(np.abs(spectrum) ** 2 / np.sum(w) ** 2)

    use_ratio = bool(response_db(np.array([1.0]))[0] < -20)
    true = np.linspace(0.0 if use_ratio else -0.5, 0.5, 201)
    a, b, c = response_db(-1 - true), response_db(-true), response_db(1 - true)
    raw = 10 ** ((c - b) / 20) if use_ratio else 0.5 * (a - c) / (a - 2 * b + c)
    return use_ratio, raw, true, b


def _interpolate(s: Spectrum, a: float, b: float, c: float) -> tuple[float, float]:
    """(offset in FFT bins, tone level in dB) from the bin levels left, at and right of a peak."""
    if a - 2 * b + c >= 0:
        return 0.0, b
    # The shape of a window hardly depends on its length, so a short copy is enough.
    use_ratio, raw, true, loss = _interpolation_table(
        s.window, s.beta, min(s.segment_length, 2048), s.segment_length / s.nfft
    )
    if use_ratio:
        delta = float(np.interp(10 ** ((max(a, c) - b) / 20), raw, true))
        top = b - float(np.interp(delta, true, loss))
        return (delta if c > a else -delta), top
    delta = float(np.interp(0.5 * (a - c) / (a - 2 * b + c), raw, true))
    return delta, b - float(np.interp(delta, true, loss))


def find_peaks(
    s: Spectrum, threshold_db: float = 12.0, max_peaks: int = 10, excursion_db: float = 0.0
) -> list[Peak]:
    """Strongest tones at least `threshold_db` above the noise floor, strongest first.

    Maxima that the side lobes of a stronger peak can explain are rejected (3 dB margin).
    `excursion_db`: the level must fall by this much on both sides before a higher point follows.
    It keeps the ripple on top of a modulated carrier from counting as many peaks.
    """
    floor = noise_floor(s) * s.enbw_hz
    level = db(s.power)
    padded = np.concatenate(([DB_FLOOR], level, [DB_FLOOR]))
    limit = db(floor) + threshold_db
    candidates = ss.find_peaks(padded, height=float(limit), prominence=excursion_db)[0] - 1
    order = candidates[np.argsort(level[candidates])[::-1]]
    found: list[Peak] = []
    for i in order:
        if len(found) >= max_peaks:
            break
        if found:
            offsets = s.freqs[i] - np.array([p.frequency for p in found])
            explained = np.sum(np.array([p.power for p in found]) * _leakage(s, offsets))
            if s.power[i] < 2 * explained:
                continue
        delta, top = 0.0, level[i]
        if 0 < i < level.size - 1:
            delta, top = _interpolate(s, level[i - 1], level[i], level[i + 1])
        found.append(
            Peak(
                frequency=float(s.freqs[i] + delta * s.bin_width),
                power=float(10 ** (top / 10)),
                snr_db=float(level[i] - db(floor)),
                index=int(i),
            )
        )
    return found


def band_power(s: Spectrum, f_low: float, f_high: float) -> float:
    """Integral of the PSD from f_low to f_high; bins on the border count in proportion."""
    if f_high <= f_low:
        raise ParameterError("The upper frequency must be above the lower one.")
    half = s.bin_width / 2
    left = np.maximum(s.freqs - half, f_low)
    right = np.minimum(s.freqs + half, f_high)
    return float(np.sum(s.psd * np.maximum(right - left, 0)))


def occupied_bandwidth(
    s: Spectrum, fraction: float = 0.99, noise_psd: float = 0.0
) -> tuple[float, float, float]:
    """(width, lower edge, upper edge) of the band holding `fraction` of the power.

    `noise_psd` is subtracted first; without it, wideband noise widens the result.
    """
    if not 0 < fraction < 1:
        raise ParameterError("The power fraction must be between 0 and 1.")
    p = np.maximum(s.psd - noise_psd, 0.0)
    total = p.sum()
    if total <= 0:
        raise ParameterError("There is no signal power above the noise floor.")
    edges = np.concatenate((s.freqs - s.bin_width / 2, [s.freqs[-1] + s.bin_width / 2]))
    cumulative = np.concatenate(([0.0], np.cumsum(p) / total))
    tail = (1 - fraction) / 2
    low, high = np.interp([tail, 1 - tail], cumulative, edges)
    return float(high - low), float(low), float(high)


def x_db_bandwidth(s: Spectrum, x_db: float = 3.0) -> tuple[float, float, float]:
    """(width, lower, upper) where the PSD first falls `x_db` below its maximum on each side."""
    if x_db <= 0:
        raise ParameterError("The level drop must be positive.")
    level = db(s.psd)
    top = int(np.argmax(level))
    limit = level[top] - x_db

    def crossing(step: int) -> float:
        i = top
        while 0 <= i + step < level.size and level[i + step] > limit:
            i += step
        j = i + step
        if not 0 <= j < level.size:
            return float(s.freqs[i])
        t = (level[i] - limit) / (level[i] - level[j])
        return float(s.freqs[i] + step * t * s.bin_width)

    low, high = crossing(-1), crossing(1)
    return high - low, low, high
