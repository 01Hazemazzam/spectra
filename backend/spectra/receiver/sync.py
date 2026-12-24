"""Burst detection, frequency estimation and phase tracking."""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import signal as ss

from ..modulation import Constellation
from .frame import PREAMBLE, SHORT_LENGTH, SHORT_REPEATS, FrameConfig


@dataclass(frozen=True, slots=True)
class BurstDetection:
    metric: float
    """0 … 1; close to (SNR/(1+SNR))² in the signal bandwidth."""
    start: int
    cfo: float
    """Cycles per sample."""


def _moving_sum(x: NDArray, n: int) -> NDArray:
    c = np.concatenate((np.zeros(1, x.dtype), np.cumsum(x)))
    return c[n:] - c[:-n]


def detect_burst(x: NDArray[np.complex128], cfg: FrameConfig) -> BurstDetection:
    """Find the repeating part by correlating the signal with itself one period later.

    Works with unknown timing, phase and channel. The offset is unambiguous within
    ±symbol rate / 32.
    """
    lag = SHORT_LENGTH * cfg.sps
    window = (SHORT_REPEATS - 1) * lag
    # Remove noise outside the signal band (plus the largest offset) first.
    edge = (1 + cfg.rolloff) / cfg.sps + 2 / (SHORT_LENGTH * cfg.sps)
    if edge < 0.95:
        x = ss.oaconvolve(x, ss.firwin(8 * cfg.sps + 1, edge), mode="same")
    if x.size < window + lag + 1:
        return BurstDetection(0.0, 0, 0.0)
    p = _moving_sum(x[lag:] * x[:-lag].conj(), window)
    e = _moving_sum(x.real**2 + x.imag**2, window)
    energy = e[: p.size] * e[lag : lag + p.size]
    # Silence before a burst has almost no energy; do not divide by it.
    metric = np.abs(p) ** 2 / np.maximum(energy, 1e-4 * energy.max() + 1e-300)
    i = int(np.argmax(metric))
    return BurstDetection(float(metric[i]), i, float(np.angle(p[i]) / (2 * np.pi * lag)))


def find_start(y: NDArray[np.complex128], expected: int, cfg: FrameConfig) -> tuple[float, float]:
    """(position of the first preamble symbol in samples, normalised correlation 0 … 1).

    Correlates the matched-filter output with the long training part near the expected place.
    """
    known = PREAMBLE[SHORT_LENGTH * SHORT_REPEATS :]
    offset = SHORT_LENGTH * SHORT_REPEATS * cfg.sps
    reach = 2 * SHORT_LENGTH * cfg.sps
    first = max(expected + offset - reach, 0)
    candidates = np.arange(first, expected + offset + reach)
    index = candidates[:, None] + np.arange(known.size) * cfg.sps
    windows = np.where(index < y.size, y[np.minimum(index, y.size - 1)], 0)
    c = np.abs(windows @ known.conj()) ** 2
    energy = np.sum(np.abs(windows) ** 2, axis=1) * known.size
    i = int(np.argmax(c))
    shift = 0.0
    if 0 < i < c.size - 1:
        a, b, d = c[i - 1], c[i], c[i + 1]
        if a - 2 * b + d < 0:
            shift = 0.5 * (a - d) / (a - 2 * b + d)
    return candidates[i] - offset + shift, float(c[i] / max(energy[i], 1e-300))


def training_matrix(taps: int, precursors: int) -> tuple[NDArray[np.complex128], NDArray[np.int64]]:
    """(A, rows): received symbol rows[i] = Σ_l A[i, l]·h[l], with h[precursors] on time."""
    post = taps - 1 - precursors
    rows = np.arange(post, PREAMBLE.size - precursors)
    return PREAMBLE[rows[:, None] - (np.arange(taps) - precursors)], rows


def fine_cfo(z: NDArray[np.complex128], taps: int, precursors: int, search: float = 3e-3) -> float:
    """Maximum-likelihood residual offset in cycles per symbol, jointly with an unknown channel.

    For each trial offset the preamble is de-rotated and projected onto everything a channel with
    `taps` taps could produce. The right offset captures the most energy.
    """
    a, rows = training_matrix(taps, precursors)
    q, _ = np.linalg.qr(a)
    received = z[rows]

    def captured(f: NDArray[np.float64]) -> NDArray[np.float64]:
        rotated = received * np.exp(-2j * np.pi * f[:, None] * rows)
        return np.sum(np.abs(rotated @ q.conj()) ** 2, axis=1)

    width, centre = search, 0.0
    for _ in range(4):
        grid = centre + np.linspace(-width, width, 25)
        value = captured(grid)
        i = int(np.clip(np.argmax(value), 1, grid.size - 2))
        a0, b0, c0 = value[i - 1 : i + 2]
        curvature = a0 - 2 * b0 + c0
        step = grid[1] - grid[0]
        centre = grid[i] + (0.5 * (a0 - c0) / curvature * step if curvature < 0 else 0.0)
        width = 2 * step
    return float(centre)


def track_phase_pilots(
    z: NDArray[np.complex128], positions: NDArray[np.int64], pilots: NDArray, average: int = 5
) -> NDArray[np.float64]:
    """Phase over the section from known pilots: running mean, unwrapped, linear in between."""
    r = z[positions] * pilots.conj()
    size = min(average, r.size)
    kernel = np.ones(size)
    smooth = np.convolve(r, kernel, "same")
    # The mean position matters at the ends, where the window is cut short.
    where = np.convolve(positions, kernel, "same") / np.convolve(np.ones(r.size), kernel, "same")
    phase = np.unwrap(np.angle(smooth))
    n = np.arange(z.size)
    out = np.interp(n, where, phase)
    if r.size >= 2 * size:
        # Continue the slope of the end segments instead of holding the last value.
        for part, i, j in ((n < where[0], 0, size), (n > where[-1], -1, -1 - size)):
            slope = (phase[j] - phase[i]) / (where[j] - where[i])
            out[part] = phase[i] + slope * (n[part] - where[i])
    return out


def track_phase_decisions(
    z: NDArray[np.complex128], c: Constellation, known: NDArray[np.complex128], bandwidth: float
) -> NDArray[np.float64]:
    """Decision-directed second-order PLL. `known` holds pilots, NaN elsewhere."""
    zeta = np.sqrt(0.5)
    theta = bandwidth / (zeta + 1 / (4 * zeta))
    kp, ki = 2 * zeta * theta, theta**2
    phase, rate = 0.0, 0.0
    out = np.empty(z.size)
    use_known = ~np.isnan(known.real)
    points = c.points
    for k in range(z.size):
        out[k] = phase
        r = z[k] * np.exp(-1j * phase)
        s = known[k] if use_known[k] else points[np.argmin(np.abs(points - r))]
        error = (r * np.conj(s)).imag  # Es = 1, so the slope is 1 on average
        rate += ki * error
        phase += rate + kp * error
    return out
