"""Deterministic waveforms.

With ``iq=True`` every generator returns the analytic (complex baseband) version, whose real part
equals the real waveform. Periodic non-sinusoidal waveforms come in two forms:

* ``band_limited=True``: Fourier series, only harmonics strictly below fs/2, no aliasing;
* ``band_limited=False``: the ideal waveform sampled directly, which aliases.
"""

from collections.abc import Callable

import numpy as np
from numpy.typing import NDArray

from ..core import ParameterError

Array = NDArray[np.float64] | NDArray[np.complex128]
MAX_HARMONICS = 500


def _cycles(n: int, fs: float, f: float, phase: float) -> NDArray[np.float64]:
    return np.arange(n) * (f / fs) + phase / (2 * np.pi)


def cosine(
    n: int, fs: float, f: float, amplitude: float = 1.0, phase: float = 0.0, iq: bool = False
) -> Array:
    theta = 2 * np.pi * _cycles(n, fs, f, phase)
    return amplitude * (np.exp(1j * theta) if iq else np.cos(theta))


def sine(
    n: int, fs: float, f: float, amplitude: float = 1.0, phase: float = 0.0, iq: bool = False
) -> Array:
    return cosine(n, fs, f, amplitude, phase - np.pi / 2, iq)


def harmonics_below_nyquist(fs: float, f: float) -> int:
    """Largest k with k*f strictly below fs/2."""
    return max(int(np.ceil(fs / (2 * f) - 1e-9)) - 1, 0)


def _periodic(
    n: int,
    fs: float,
    f: float,
    amplitude: float,
    phase: float,
    iq: bool,
    band_limited: bool,
    coefficient: Callable[[NDArray[np.int64]], NDArray[np.float64]],
    ideal: Callable[[NDArray[np.float64]], NDArray[np.float64]],
) -> Array:
    if f <= 0:
        raise ParameterError("This waveform needs a frequency above zero.")
    cycles = _cycles(n, fs, f, phase)
    if not band_limited:
        if iq:
            raise ParameterError("I/Q output of this waveform is only defined when band-limited.")
        # Rounding keeps samples that fall exactly on an edge on the right side of it.
        return amplitude * ideal(np.mod(np.round(np.mod(cycles, 1.0), 12), 1.0))
    count = min(harmonics_below_nyquist(fs, f), MAX_HARMONICS)
    if count == 0:
        raise ParameterError("The frequency must be below half the sampling frequency.")
    b = coefficient(np.arange(1, count + 1))
    # Horner evaluation of sum b_k z^k with z = exp(j*theta); Im gives sum b_k sin(k*theta).
    z = np.exp(2j * np.pi * cycles)
    acc = np.full(n, b[-1], dtype=np.complex128)
    for bk in b[-2::-1]:
        acc *= z
        acc += bk
    acc *= z
    return amplitude * (-1j * acc if iq else acc.imag)


def square(
    n: int,
    fs: float,
    f: float,
    amplitude: float = 1.0,
    phase: float = 0.0,
    iq: bool = False,
    band_limited: bool = True,
) -> Array:
    return _periodic(
        n, fs, f, amplitude, phase, iq, band_limited,
        lambda k: np.where(k % 2 == 1, 4 / (np.pi * k), 0.0),
        lambda c: np.where(c < 0.5, 1.0, -1.0),
    )  # fmt: skip


def triangle(
    n: int,
    fs: float,
    f: float,
    amplitude: float = 1.0,
    phase: float = 0.0,
    iq: bool = False,
    band_limited: bool = True,
) -> Array:
    """Odd triangle: starts at 0 and rises, like a sine."""
    return _periodic(
        n, fs, f, amplitude, phase, iq, band_limited,
        lambda k: np.where(k % 2 == 1, 8 / (np.pi * k) ** 2 * (-1.0) ** ((k - 1) // 2), 0.0),
        lambda c: 1.0 - 4.0 * np.abs(np.mod(c + 0.25, 1.0) - 0.5),
    )  # fmt: skip


def sawtooth(
    n: int,
    fs: float,
    f: float,
    amplitude: float = 1.0,
    phase: float = 0.0,
    iq: bool = False,
    band_limited: bool = True,
) -> Array:
    """Rises from -1 to +1 over one period, then jumps back."""
    return _periodic(
        n, fs, f, amplitude, phase, iq, band_limited,
        lambda k: -2.0 / (np.pi * k),
        lambda c: 2.0 * c - 1.0,
    )  # fmt: skip


def chirp(
    n: int,
    fs: float,
    f0: float,
    f1: float,
    amplitude: float = 1.0,
    phase: float = 0.0,
    iq: bool = False,
) -> Array:
    """Linear sweep from f0 at the first sample to f1 at time n/fs."""
    t = np.arange(n) / fs
    duration = n / fs
    theta = 2 * np.pi * (f0 * t + (f1 - f0) * t**2 / (2 * duration)) + phase
    return amplitude * (np.exp(1j * theta) if iq else np.cos(theta))


def impulse(n: int, position: int = 0, amplitude: float = 1.0, iq: bool = False) -> Array:
    if not 0 <= position < n:
        raise ParameterError("The impulse lies outside the signal.")
    x = np.zeros(n, dtype=np.complex128 if iq else np.float64)
    x[position] = amplitude
    return x
