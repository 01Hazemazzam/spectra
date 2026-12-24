"""Reference error rates. All curves here are exact for ideal synchronisation (CONVENTIONS §5)."""

from collections.abc import Callable

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import special, stats

from ..core import ParameterError, undb
from ..modulation import get_constellation
from ..modulation.constellation import gray

Curve = Callable[[NDArray[np.float64]], NDArray[np.float64]]


def bits_per_symbol(scheme: str) -> int:
    if scheme in ("2fsk", "4fsk"):
        return int(np.log2(int(scheme[0])))
    return get_constellation(scheme).bits_per_symbol


def _q(x: NDArray[np.float64]) -> NDArray[np.float64]:
    return special.ndtr(-x)


def _pam(levels: NDArray[np.float64], esn0: NDArray[np.float64]) -> tuple[NDArray, NDArray]:
    """(symbol, bit) error rate on one axis. Row k holds level k, with Gray label k^(k>>1).

    Noise variance per axis is N0/2 with Es = 1. Sums over every pair (sent, decided).
    """
    m = levels.size
    sigma = np.sqrt(1 / (2 * esn0))[:, None]
    edges = (levels[1:] + levels[:-1]) / 2
    labels = gray(np.arange(m))
    distance = np.bitwise_count(labels[:, None] ^ labels)
    ser, ber = np.zeros(esn0.size), np.zeros(esn0.size)
    for k in range(m):
        # Tail probabilities measured from the sent level keep full precision at high SNR.
        up = _q((edges - levels[k]) / sigma)  # beyond edge j, upwards
        down = _q((levels[k] - edges) / sigma)  # beyond edge j, downwards
        for j in range(m):
            if j == k:
                continue
            if j > k:
                p = up[:, j - 1] - (up[:, j] if j < m - 1 else 0)
            else:
                p = down[:, j] - (down[:, j - 1] if j > 0 else 0)
            ser += p / m
            ber += p * distance[k, j] / (m * np.log2(m))
    return ser, ber


_NODES, _WEIGHTS = np.polynomial.legendre.leggauss(120)


def _psk8(esn0: NDArray[np.float64]) -> tuple[NDArray, NDArray]:
    """8PSK from the exact density of the received phase, integrated over each decision sector."""
    root = np.sqrt(esn0)[:, None]

    def density(phi: NDArray[np.float64]) -> NDArray[np.float64]:
        c = np.cos(phi)
        forward = np.exp(-esn0[:, None] * np.sin(phi) ** 2) * special.ndtr(np.sqrt(2) * root * c)
        # Behind the sent phase the two terms nearly cancel; erfcx keeps the difference accurate.
        behind = np.exp(-esn0[:, None]) * special.erfcx(root * np.abs(c)) / 2
        tail = np.where(c > 0, forward, behind)
        return np.exp(-esn0[:, None]) / (2 * np.pi) + root / np.sqrt(np.pi) * c * tail

    labels = gray(np.arange(8))
    ser, ber = np.zeros(esn0.size), np.zeros(esn0.size)
    for k in range(1, 5):
        low, high = (2 * k - 1) * np.pi / 8, min((2 * k + 1) * np.pi / 8, np.pi)
        phi = (high + low) / 2 + (high - low) / 2 * _NODES
        both_sides = 2 * (density(phi) @ _WEIGHTS) * (high - low) / 2
        ser += both_sides
        # Mean number of wrong bits when the decision is k sectors off.
        ber += both_sides * np.mean(np.bitwise_count(labels ^ np.roll(labels, -k))) / 3
    return ser, ber


def _fsk(m: int, esn0: NDArray[np.float64], coherent: bool) -> tuple[NDArray, NDArray]:
    if coherent and m == 2:
        ser = _q(np.sqrt(esn0))
    elif coherent:
        # 1 - P(correct) = ∫ φ(x) (1 - Φ(x + √(2γ))^(M-1)) dx
        x = np.linspace(-12, 12, 4001)
        shifted = x + np.sqrt(2 * esn0)[:, None]
        miss = -np.expm1((m - 1) * special.log_ndtr(shifted))
        ser = np.trapezoid(stats.norm.pdf(x) * miss, x, axis=1)
    else:
        n = np.arange(1, m)[:, None]
        ser = np.sum(
            (-1.0) ** (n + 1) * special.comb(m - 1, n) / (n + 1) * np.exp(-n / (n + 1) * esn0),
            axis=0,
        )
    return ser, ser * m / (2 * (m - 1))


def _awgn(scheme: str, ebn0_db: ArrayLike, coherent: bool) -> tuple[NDArray, NDArray]:
    ebn0 = undb(np.atleast_1d(ebn0_db))
    esn0 = ebn0 * bits_per_symbol(scheme)
    if scheme.endswith("fsk"):
        return _fsk(int(scheme[0]), esn0, coherent)
    if scheme == "8psk":
        return _psk8(esn0)
    c = get_constellation(scheme)
    if scheme.endswith("ask"):
        return _pam(c.scale * np.arange(c.order), esn0)
    axis = c.scale * (2 * np.arange(c.axis_levels) - c.axis_levels + 1)
    ser, ber = _pam(axis, esn0)
    return (ser if scheme == "bpsk" else ser * (2 - ser)), ber


def ser_awgn(scheme: str, ebn0_db: ArrayLike, coherent: bool = False) -> NDArray[np.float64]:
    """Symbol error rate. `coherent` matters for FSK only; the linear schemes are coherent."""
    return _awgn(scheme, ebn0_db, coherent)[0]


def ber_awgn(scheme: str, ebn0_db: ArrayLike, coherent: bool = False) -> NDArray[np.float64]:
    return _awgn(scheme, ebn0_db, coherent)[1]


def average_over_fading(
    curve: Curve, ebn0_db: ArrayLike, k_factor: float = 0.0
) -> NDArray[np.float64]:
    """E[curve(|h|²·EbN0)] for a flat Rayleigh (K = 0) or Rician channel with E|h|² = 1."""
    if k_factor < 0:
        raise ParameterError("The Rician K factor cannot be negative.")
    # |h|²·2(K+1) follows a non-central χ² with 2 degrees of freedom and non-centrality 2K.
    # In log(gain) the integrand is smooth, so the trapezoid rule converges very fast.
    u = np.linspace(np.log(1e-12), np.log(60.0), 6001)
    gain = np.exp(u)
    scale = 2 * (k_factor + 1)
    weight = (
        stats.ncx2.pdf(gain * scale, 2, 2 * k_factor)
        if k_factor
        else (stats.chi2.pdf(gain * scale, 2))
    )
    out = [
        np.trapezoid(curve(value + 10 * np.log10(gain)) * weight * scale * gain, u)
        for value in np.atleast_1d(ebn0_db)
    ]
    return np.array(out)


def ber_fading(
    scheme: str, ebn0_db: ArrayLike, k_factor: float = 0.0, coherent: bool = False
) -> NDArray[np.float64]:
    """Flat fading, ideal channel knowledge at the receiver."""
    if k_factor == 0 and scheme in ("bpsk", "qpsk"):
        g = undb(np.atleast_1d(ebn0_db))
        # ½(1 - √(g/(1+g))) rewritten to avoid cancellation at high SNR.
        return 0.5 / ((1 + g) * (1 + np.sqrt(g / (1 + g))))
    return average_over_fading(lambda x: ber_awgn(scheme, x, coherent), ebn0_db, k_factor)
