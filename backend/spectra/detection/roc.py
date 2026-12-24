import numpy as np
from numpy.typing import NDArray


def empirical_roc(
    noise_only: NDArray[np.float64], with_signal: NDArray[np.float64], points: int = 200
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    """(thresholds, P_fa, P_d) measured from detector outputs, log-spaced in P_fa."""
    h0, h1 = np.sort(noise_only), np.sort(with_signal)
    ranks = np.unique(np.round(np.geomspace(1, h0.size, points)).astype(int))
    thresholds = h0[h0.size - ranks]
    pfa = 1 - np.searchsorted(h0, thresholds, side="right") / h0.size
    pd = 1 - np.searchsorted(h1, thresholds, side="right") / h1.size
    return thresholds, pfa, pd
