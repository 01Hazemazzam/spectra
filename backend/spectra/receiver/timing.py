import numpy as np
from numpy.typing import NDArray


def oerder_meyr(x: NDArray[np.complex128], sps: int) -> float:
    """Blind feed-forward timing: the sample offset (0 … sps) of the symbol instants.

    |x|² of a pulse-shaped signal has a spectral line at the symbol rate, and the phase of the line
    is the timing phase. Needs sps >= 3 and some excess bandwidth.
    """
    n = np.arange(x.size)
    line = np.sum((x.real**2 + x.imag**2) * np.exp(-2j * np.pi * n / sps))
    return float((-np.angle(line) / (2 * np.pi) * sps) % sps)
