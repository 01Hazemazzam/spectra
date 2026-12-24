import numpy as np
from numpy.typing import NDArray

_HALF = 16
_PHASES = 1024
_BETA = 9.0


def _table() -> NDArray[np.float64]:
    """Kaiser-windowed sinc for _PHASES + 1 fractional positions; rows sum to 1."""
    frac = np.arange(_PHASES + 1)[:, None] / _PHASES
    t = np.arange(-_HALF + 1, _HALF + 1) - frac
    h = np.sinc(t) * np.i0(_BETA * np.sqrt(np.maximum(1 - (t / _HALF) ** 2, 0))) / np.i0(_BETA)
    return h / h.sum(axis=1, keepdims=True)


_SINC = _table()


def interpolate_at(x: NDArray, positions: NDArray[np.float64]) -> NDArray:
    """Band-limited interpolation of x at fractional sample positions; x is zero outside.

    Error below -80 dB for content under 0.35·fs.
    """
    padded = np.concatenate((np.zeros(_HALF, x.dtype), x, np.zeros(_HALF, x.dtype)))
    out = np.zeros(positions.size, dtype=x.dtype)
    inside = np.flatnonzero((positions > -_HALF) & (positions < x.size - 1 + _HALF))
    for start in range(0, inside.size, 100_000):
        index = inside[start : start + 100_000]
        whole = np.floor(positions[index]).astype(np.int64)
        phase = (positions[index] - whole) * _PHASES
        row = np.minimum(phase.astype(np.int64), _PHASES - 1)
        blend = (phase - row)[:, None]
        taps = _SINC[row] * (1 - blend) + _SINC[row + 1] * blend
        columns = whole[:, None] + np.arange(1, 2 * _HALF + 1)
        samples = padded[np.clip(columns, 0, padded.size - 1)]
        out[index] = np.einsum("ij,ij->i", samples, taps)
    return out
