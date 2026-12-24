"""White Gaussian noise and per-sample SNR (CONVENTIONS section 2)."""

import numpy as np
from numpy.typing import NDArray

from ..core import ParameterError, average_power, make_rng, undb


def gaussian_noise(
    n: int, power: float = 1.0, iq: bool = False, seed: int | np.random.Generator | None = None
) -> NDArray:
    """Zero-mean white noise. `power` is the total variance; I and Q each carry half of it."""
    if power < 0:
        raise ParameterError("Noise power cannot be negative.")
    rng = make_rng(seed)
    if iq:
        z = rng.standard_normal((n, 2)) * np.sqrt(power / 2)
        return z[:, 0] + 1j * z[:, 1]
    return rng.standard_normal(n) * np.sqrt(power)


def noise_power_for_snr(x: NDArray, snr_db: float) -> float:
    p = average_power(x)
    if p == 0:
        raise ParameterError("SNR is not defined for a signal with zero power.")
    return p / float(undb(snr_db))


def add_noise(
    x: NDArray, snr_db: float, seed: int | np.random.Generator | None = None
) -> tuple[NDArray, float]:
    """Add noise for a given per-sample SNR. Returns (noisy signal, noise power used)."""
    power = noise_power_for_snr(x, snr_db)
    return x + gaussian_noise(x.size, power, np.iscomplexobj(x), seed), power
