"""Root raised cosine pulses, matched filtering and eye diagrams."""

import numpy as np
from numpy.typing import NDArray
from scipy import signal as ss

from ..core import ParameterError


def rrc_taps(beta: float, sps: int, span: int) -> NDArray[np.float64]:
    """Unit-energy root raised cosine, `span` symbols long, span*sps + 1 samples."""
    if not 0 <= beta <= 1:
        raise ParameterError("The roll-off must be between 0 and 1.")
    if sps < 2:
        raise ParameterError("Pulse shaping needs at least 2 samples per symbol.")
    if span < 2 or span * sps % 2:
        raise ParameterError("The pulse span must be at least 2 symbols and span·sps must be even.")
    t = (np.arange(span * sps + 1) - span * sps / 2) / sps
    h = np.empty(t.size)
    centre = np.abs(t) < 1e-9
    edge = np.abs(np.abs(4 * beta * t) - 1) < 1e-9
    other = ~(centre | edge)
    x = t[other]
    h[other] = (np.sin(np.pi * x * (1 - beta)) + 4 * beta * x * np.cos(np.pi * x * (1 + beta))) / (
        np.pi * x * (1 - (4 * beta * x) ** 2)
    )
    h[centre] = 1 - beta + 4 * beta / np.pi
    if edge.any():
        a = np.pi / (4 * beta)
        h[edge] = beta / np.sqrt(2) * ((1 + 2 / np.pi) * np.sin(a) + (1 - 2 / np.pi) * np.cos(a))
    return h / np.sqrt(np.sum(h**2))


def shape_pulses(symbols: NDArray, taps: NDArray[np.float64], sps: int) -> NDArray:
    """Symbol k peaks at sample k*sps + (len(taps)-1)/2. The tail is kept."""
    return ss.upfirdn(taps, symbols, sps)


def matched_filter(x: NDArray, taps: NDArray[np.float64]) -> NDArray:
    """Full convolution with the time-reversed pulse.

    After `shape_pulses` with the same taps, symbol k peaks at sample k*sps + len(taps) - 1.
    """
    return ss.oaconvolve(x, taps[::-1])


def eye_traces(
    x: NDArray, sps: int, first: int, symbols: int = 2, max_traces: int = 300
) -> tuple[NDArray[np.float64], NDArray]:
    """(time in symbols, traces as rows). `first` is the index of any symbol instant.

    Time 0 is a symbol instant; each trace covers `symbols` symbols centred on it.
    """
    half = symbols * sps // 2
    centres = np.arange(first % sps, x.size - half, sps)
    centres = centres[centres >= half]
    if centres.size == 0:
        raise ParameterError("The signal is too short for an eye diagram.")
    if centres.size > max_traces:
        centres = centres[np.linspace(0, centres.size - 1, max_traces).astype(int)]
    offsets = np.arange(-half, half + 1)
    return offsets / sps, x[centres[:, None] + offsets]
