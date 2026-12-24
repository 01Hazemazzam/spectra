import numpy as np
from numpy.typing import NDArray
from scipy import fft as sfft

from ..core import ParameterError, make_rng


def tone(n: int, fs: float, f: float, power: float, iq: bool = True, seed=None) -> NDArray:
    """Continuous-wave interferer with a random phase."""
    phase = 2 * np.pi * (f / fs * np.arange(n) + make_rng(seed).random())
    return np.sqrt(power) * np.exp(1j * phase) if iq else np.sqrt(2 * power) * np.cos(phase)


def band_noise(
    n: int, fs: float, f: float, bandwidth: float, power: float, iq: bool = True, seed=None
) -> NDArray:
    """Gaussian noise that fills f ± bandwidth/2 and nothing else (shaped in the DFT domain)."""
    if bandwidth <= 0:
        raise ParameterError("The interference bandwidth must be positive.")
    rng = make_rng(seed)
    size = sfft.next_fast_len(n)
    grid = np.abs(np.fft.fftfreq(size, 1 / fs))
    if iq:
        offset = (np.fft.fftfreq(size, 1 / fs) - f + fs / 2) % fs - fs / 2
        mask = np.abs(offset) <= bandwidth / 2
    else:
        mask = np.abs(grid - f) <= bandwidth / 2
    if not mask.any():
        raise ParameterError(
            "The interference band is narrower than one frequency bin; use a tone."
        )
    white = rng.standard_normal(size) + (1j * rng.standard_normal(size) if iq else 0)
    y = sfft.ifft(sfft.fft(white) * mask)[:n]
    # Expected power of `white` per bin is known, so the expected output power is exact.
    y = y * np.sqrt(power / (mask.mean() * (2 if iq else 1)))
    return y if iq else y.real


def impulsive_noise(
    n: int, probability: float, power: float, iq: bool = True, seed=None
) -> tuple[NDArray, NDArray[np.bool_]]:
    """Bernoulli-Gaussian noise: each sample is hit with `probability`; a hit has mean `power`."""
    if not 0 <= probability <= 1:
        raise ParameterError("The impulse probability must be between 0 and 1.")
    rng = make_rng(seed)
    hit = rng.random(n) < probability
    y = np.zeros(n, complex if iq else float)
    count = int(hit.sum())
    if iq:
        z = rng.standard_normal((count, 2)) * np.sqrt(power / 2)
        y[hit] = z[:, 0] + 1j * z[:, 1]
    else:
        y[hit] = rng.standard_normal(count) * np.sqrt(power)
    return y, hit
