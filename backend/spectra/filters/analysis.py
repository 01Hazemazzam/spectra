from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from ..core import db
from .design import DesignedFilter
from .run import apply_filter


@dataclass(frozen=True, slots=True)
class FilterResponse:
    freqs: NDArray[np.float64]
    magnitude_db: NDArray[np.float64]
    phase: NDArray[np.float64]
    """Unwrapped, radians."""
    group_delay: NDArray[np.float64]
    """Samples; NaN where the response is zero and the delay is not defined."""
    impulse: NDArray[np.float64]
    step: NDArray[np.float64]
    zeros: NDArray[np.complex128]
    poles: NDArray[np.complex128]
    edges_3db: list[float]


def _polynomials(f: DesignedFilter) -> list[tuple[NDArray, int]]:
    """Factors of H(z) as (coefficients, +1 numerator / -1 denominator)."""
    if f.is_fir:
        return [(f.taps, 1)]
    return [(s[:3], 1) for s in f.sos] + [(s[3:], -1) for s in f.sos]


def _evaluate(c: NDArray, z_inv: NDArray) -> NDArray:
    return np.polynomial.polynomial.polyval(z_inv, c)


def frequency_response(f: DesignedFilter, freqs: NDArray[np.float64]) -> NDArray[np.complex128]:
    z_inv = np.exp(-2j * np.pi * np.asarray(freqs) / f.spec.fs)
    h = np.ones(z_inv.shape, dtype=complex)
    for c, sign in _polynomials(f):
        h = h * _evaluate(c, z_inv) if sign > 0 else h / _evaluate(c, z_inv)
    return h


def _group_delay(f: DesignedFilter, freqs: NDArray[np.float64]) -> NDArray[np.float64]:
    """Exact: -dφ/dω = Re{Σ n·c[n]·z⁻ⁿ / Σ c[n]·z⁻ⁿ}, added over the factors."""
    z_inv = np.exp(-2j * np.pi * freqs / f.spec.fs)
    total = np.zeros(freqs.size)
    defined = np.ones(freqs.size, dtype=bool)
    for c, sign in _polynomials(f):
        value = _evaluate(c, z_inv)
        ok = np.abs(value) > 1e-9 * np.sum(np.abs(c))
        defined &= ok
        ratio = np.divide(_evaluate(c * np.arange(c.size), z_inv), value, where=ok, out=value * 0)
        total += sign * ratio.real
    total[~defined] = np.nan
    return total


def _response_length(f: DesignedFilter, limit: int = 20_000) -> int:
    """Samples until the slowest pole has decayed by 80 dB."""
    if f.is_fir:
        return f.taps.size
    r = f.max_pole_radius
    return int(np.clip(np.log(1e-4) / np.log(r) if r > 0 else 0, 32, limit))


def _edges(freqs: NDArray, level_db: NDArray) -> list[float]:
    """Frequencies where the response crosses 3.01 dB below its maximum."""
    d = level_db - level_db.max() - db(0.5)
    i = np.flatnonzero(np.sign(d[1:]) != np.sign(d[:-1]))
    return [float(freqs[k] + (freqs[k + 1] - freqs[k]) * d[k] / (d[k] - d[k + 1])) for k in i]


def analyze(f: DesignedFilter, points: int = 4096) -> FilterResponse:
    freqs = np.linspace(0, f.spec.fs / 2, points)
    h = frequency_response(f, freqs)
    magnitude_db = db(np.abs(h) ** 2)
    n = _response_length(f)
    unit = np.zeros(n)
    unit[0] = 1.0
    return FilterResponse(
        freqs=freqs,
        magnitude_db=magnitude_db,
        phase=np.unwrap(np.angle(h)),
        group_delay=_group_delay(f, freqs),
        impulse=apply_filter(f, unit),
        step=apply_filter(f, np.ones(n)),
        zeros=f.zeros,
        poles=f.poles,
        edges_3db=_edges(freqs, magnitude_db),
    )
