import numpy as np
from numpy.typing import NDArray

from ..core import make_rng

_SINUSOIDS = 64
_OVERSAMPLE = 128


def fading_gain(k_factor: float, shape, seed=None) -> NDArray[np.complex128]:
    """Independent Rayleigh (K = 0) or Rician gains, E|h|² = 1, random line-of-sight phase."""
    rng = make_rng(seed)
    scatter = (rng.standard_normal(shape) + 1j * rng.standard_normal(shape)) / np.sqrt(2)
    los = np.exp(2j * np.pi * rng.random(shape))
    return np.sqrt(k_factor / (k_factor + 1)) * los + scatter / np.sqrt(k_factor + 1)


def doppler_gains(
    n: int, fs: float, doppler_hz: float, k_factor: float = 0.0, seed=None
) -> NDArray[np.complex128]:
    """Time-varying gain, isotropic scattering: autocorrelation J0(2π·f_D·τ), E|h|² = 1.

    Sum of 64 sinusoids with random arrival angles. It is computed at 128 points per Doppler
    period and interpolated linearly (error about -70 dB). The line-of-sight part, if any, arrives
    at a random angle and so has its own Doppler shift.
    """
    rng = make_rng(seed)
    step = max(1, int(fs / (_OVERSAMPLE * doppler_hz)))
    t = np.arange(0, n + step, step) / fs
    angles = 2 * np.pi * rng.random(_SINUSOIDS)
    phases = 2 * np.pi * rng.random(_SINUSOIDS)
    h = np.zeros(t.size, complex)
    for a, p in zip(angles, phases, strict=True):
        h += np.exp(1j * (2 * np.pi * doppler_hz * np.cos(a) * t + p))
    h /= np.sqrt(_SINUSOIDS)
    if k_factor:
        a, p = 2 * np.pi * rng.random(2)
        los = np.exp(1j * (2 * np.pi * doppler_hz * np.cos(a) * t + p))
        h = np.sqrt(k_factor / (k_factor + 1)) * los + h / np.sqrt(k_factor + 1)
    if step == 1:
        return h[:n]
    where = np.arange(n) / step
    grid = np.arange(t.size)
    return np.interp(where, grid, h.real) + 1j * np.interp(where, grid, h.imag)
