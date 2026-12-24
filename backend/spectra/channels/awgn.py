import numpy as np
from numpy.typing import NDArray

from ..core import make_rng
from ..signals import gaussian_noise


def awgn(x: NDArray[np.complex128], n0: float, seed=None) -> NDArray[np.complex128]:
    """Complex white noise with total variance n0 per sample (n0/2 in I and in Q)."""
    return x + gaussian_noise(x.size, n0, True, make_rng(seed))
