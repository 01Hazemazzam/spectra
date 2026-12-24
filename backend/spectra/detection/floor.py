import numpy as np
from numpy.typing import NDArray
from scipy import ndimage, stats

from ..core import ParameterError


def adaptive_noise_floor(
    power: NDArray[np.float64], averages: float = 1.0, clip_pfa: float = 1e-3, iterations: int = 50
) -> tuple[float, NDArray[np.bool_]]:
    """(noise level, mask of cells judged to be noise only).

    Starts from the median, drops cells above the level that noise exceeds with `clip_pfa`,
    re-estimates the mean from what is left, and repeats until the set stops changing. The mean of
    the kept cells is corrected for the clipped tail, so the result is unbiased on pure noise.
    """
    if power.size < 8:
        raise ParameterError("A noise floor needs at least 8 cells.")
    cell = stats.gamma(averages, scale=1 / averages)
    limit = cell.isf(clip_pfa)
    # Mean of a cell given that it is below the limit.
    kept_mean = stats.gamma.cdf(limit, averages + 1, scale=1 / averages) / (1 - clip_pfa)
    level = float(np.median(power) / cell.median())
    keep = np.ones(power.size, dtype=bool)
    for _ in range(iterations):
        new = power <= limit * level
        if not new.any():
            break
        level = float(power[new].mean() / kept_mean)
        if np.array_equal(new, keep):
            break
        keep = new
    return level, keep


def local_noise_floor(
    power: NDArray[np.float64], width: int, averages: float = 1.0, wrap: bool = False
) -> NDArray[np.float64]:
    """Noise level against frequency for coloured noise: running median, corrected to the mean.

    Follows changes slower than `width` cells and ignores lines that fill less than half of it.
    """
    if width < 5:
        raise ParameterError("The running median needs at least 5 cells.")
    cell = stats.gamma(averages, scale=1 / averages)
    filtered = ndimage.median_filter(power, width | 1, mode="wrap" if wrap else "nearest")
    return filtered / cell.median()
