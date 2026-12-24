"""How an adaptive filter is wired up. The two families need different inputs:

* **reference-input**: `cancel_noise(primary, reference)`: a second sensor hears the noise;
* **single-channel**: `enhance_lines(x)` and `adaptive_notch(x)`: only one input exists, and the
  method relies on the interference being predictable (narrowband).
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ..core import ParameterError
from .algorithms import AdaptiveConfig, AdaptiveResult, adapt


def cancel_noise(primary: NDArray, reference: NDArray, cfg: AdaptiveConfig) -> AdaptiveResult:
    """Two-channel noise cancellation. `error` is the cleaned signal, `output` the noise estimate.

    It removes only what the reference shares with the primary. If the wanted signal leaks into
    the reference, it is cancelled too.
    """
    return adapt(reference, primary, cfg)


@dataclass(frozen=True, slots=True)
class LineEnhancerResult:
    narrowband: NDArray
    broadband: NDArray
    adaptation: AdaptiveResult


def enhance_lines(x: NDArray, delay: int, cfg: AdaptiveConfig) -> LineEnhancerResult:
    """Single-channel line enhancer: predict x from its own past, at least `delay` samples old.

    `delay` must exceed the correlation time of the broadband part and stay below that of the
    narrowband part. Then only the narrowband part can be predicted.
    """
    if not 1 <= delay < x.size:
        raise ParameterError("The delay must be at least 1 sample and shorter than the signal.")
    past = np.concatenate((np.zeros(delay, x.dtype), x[:-delay]))
    r = adapt(past, x, cfg)
    return LineEnhancerResult(r.output, r.error, r)


@dataclass(frozen=True, slots=True)
class NotchResult:
    output: NDArray
    removed: NDArray
    frequency: NDArray[np.float64]
    """Tracked notch frequency at every sample, Hz."""


def adaptive_notch(
    x: NDArray, fs: float, f_start: float, bandwidth: float, mu: float = 0.01
) -> NotchResult:
    """Single-channel notch that finds and follows one sinusoid.

    `bandwidth` is the notch width in Hz, set by the pole radius ρ ≈ 1 - π·bandwidth/fs. `mu` is
    the share of the measured frequency error corrected per sample.
    """
    rho = 1 - np.pi * bandwidth / fs
    if not 0.5 < rho < 1:
        raise ParameterError("The notch bandwidth must be positive and below 16 % of fs.")
    if not 0 < mu < 1:
        raise ParameterError("The step size must be between 0 and 1.")
    run = _notch_iq if np.iscomplexobj(x) else _notch_real
    y, omega = run(x, 2 * np.pi * f_start / fs, rho, mu)
    return NotchResult(y, x - y, omega * fs / (2 * np.pi))


def _notch_iq(x: NDArray, omega: float, rho: float, mu: float) -> tuple[NDArray, NDArray]:
    """One pole at ρ·e^{jω}, one zero at e^{jω}. The state turns by the true tone frequency each
    sample, so its phase step minus ω is the frequency error."""
    y, track = np.empty_like(x), np.empty(x.size)
    gain = (1 + rho) / 2  # unit gain far from the notch
    state = 0j
    for i in range(x.size):
        predicted = np.exp(1j * omega) * state
        new = x[i] + rho * predicted
        y[i] = gain * (new - predicted)
        if state != 0:
            omega += mu * np.angle(new * np.conj(predicted))
        state = new
        track[i] = omega
    return y, (track + np.pi) % (2 * np.pi) - np.pi


def _notch_real(x: NDArray, omega: float, rho: float, mu: float) -> tuple[NDArray, NDArray]:
    """Zeros at e^{±jω}, poles at ρ·e^{±jω}; ω follows from cos ω = <s1, s0+s2> / (2<s1, s1>)."""
    if not 0 < omega < np.pi:
        raise ParameterError("The start frequency must lie between 0 and half of fs.")
    y, track = np.empty_like(x), np.empty(x.size)
    c = np.cos(omega)
    s1 = s2 = 0.0
    top = bottom = 0.0
    # Unit gain at 0 Hz and fs/2 for a notch at fs/4; within 1 % elsewhere for narrow notches.
    gain = (1 + rho**2) / 2
    for i in range(x.size):
        s0 = x[i] + 2 * rho * c * s1 - rho**2 * s2
        y[i] = gain * (s0 - 2 * c * s1 + s2)
        top = rho * top + (s0 + s2) * s1
        bottom = rho * bottom + 2 * s1 * s1
        if bottom > 0:
            c += mu * (min(max(top / bottom, -1.0), 1.0) - c)
        s2, s1 = s1, s0
        track[i] = c
    return y, np.arccos(track)
