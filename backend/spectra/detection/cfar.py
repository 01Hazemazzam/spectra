"""One-dimensional CFAR over power cells.

Model behind the threshold factor: cells are independent and each is the mean of K exponential
powers (K averaged periodograms), i.e. Gamma(K)/K times the noise level. The reference estimate Z is

* CA: mean of all N reference cells;   * OS: k-th smallest reference cell;
* GO / SO: larger / smaller of the means of the two halves.

P_fa(α) = P(cell > α·Z) = ∫ F_Z(v/α)·f_cell(v) dv, solved for α numerically.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy import optimize, special, stats

from ..core import ParameterError

CfarMethod = Literal["ca", "go", "so", "os"]


@dataclass(frozen=True, slots=True)
class CfarResult:
    threshold: NDArray[np.float64]
    """NaN where a cell has too few reference cells to be tested."""
    detections: NDArray[np.bool_]
    reference: NDArray[np.float64]
    factor: float
    nominal_pfa: bool
    """True when the cells are known to break the independence assumption."""


def _reference_cdf(z: NDArray, method: CfarMethod, half: int, k: float, rank: int) -> NDArray:
    if method == "ca":
        return special.gammainc(2 * half * k, 2 * half * k * z)
    if method == "os":
        return special.betainc(rank, 2 * half - rank + 1, special.gammainc(k, k * z))
    g = special.gammainc(half * k, half * k * z)
    return g**2 if method == "go" else g * (2 - g)


def cfar_pfa(
    factor: float, method: CfarMethod, half: int, averages: float = 1.0, rank: int | None = None
) -> float:
    """False-alarm probability for `half` reference cells on each side."""
    rank = rank or default_rank(half)
    # Integrate over the cell value v = αz. In log v the integrand is smooth, so the trapezoid rule
    # converges fast.
    u = np.linspace(-46, 6.7, 8001)
    v = np.exp(u)
    pdf = stats.gamma.pdf(v, averages, scale=1 / averages)
    return float(
        np.trapezoid(_reference_cdf(v / factor, method, half, averages, rank) * pdf * v, u)
    )


def default_rank(half: int) -> int:
    """Order statistic at 3/4 of the reference cells (Rohling's recommendation)."""
    return max(1, round(1.5 * half))


@lru_cache(maxsize=512)
def cfar_factor(
    pfa: float, method: CfarMethod, half: int, averages: float = 1.0, rank: int | None = None
) -> float:
    if not 0 < pfa < 1:
        raise ParameterError("The false-alarm probability must be between 0 and 1.")
    if method == "ca":
        return float(stats.f.isf(pfa, 2 * averages, 4 * half * averages))
    return float(
        np.exp(
            optimize.brentq(
                lambda a: np.log(
                    max(cfar_pfa(np.exp(a), method, half, averages, rank), 1e-300) / pfa
                ),
                -10, 25, xtol=1e-10,
            )
        )
    )  # fmt: skip


def cfar_pd_swerling1(
    pfa: float, snr: float, method: CfarMethod, half: int, rank: int | None = None
) -> float:
    """Detection probability of a fluctuating (Swerling 1) target in one single-look cell."""
    return cfar_pfa(cfar_factor(pfa, method, half, 1.0, rank) / (1 + snr), method, half, 1.0, rank)


def cfar(
    power: NDArray[np.float64],
    pfa: float = 1e-3,
    guard: int = 2,
    train: int = 16,
    method: CfarMethod = "ca",
    averages: float = 1.0,
    rank: int | None = None,
    wrap: bool = False,
    correlated: bool = False,
) -> CfarResult:
    """`guard` and `train` count cells per side. `wrap`: the cells are circular (I/Q spectra)."""
    n = power.size
    if train < 1 or guard < 0:
        raise ParameterError("CFAR needs at least one training cell per side.")
    if rank is not None and not 1 <= rank <= 2 * train:
        raise ParameterError(f"The OS rank must be between 1 and {2 * train}.")
    reach = guard + train
    if n < 2 * reach + 1:
        raise ParameterError(f"CFAR with this window needs at least {2 * reach + 1} cells.")
    padded = (
        np.pad(power, reach, mode="wrap")
        if wrap
        else np.pad(power.astype(float), reach, constant_values=np.nan)
    )
    windows = np.lib.stride_tricks.sliding_window_view(padded, 2 * reach + 1)
    left, right = windows[:, :train], windows[:, -train:]
    if method == "ca":
        z = (left.mean(axis=1) + right.mean(axis=1)) / 2
    elif method in ("go", "so"):
        pick = np.maximum if method == "go" else np.minimum
        z = pick(left.mean(axis=1), right.mean(axis=1))
    elif method == "os":
        k = rank or default_rank(train)
        cells = np.concatenate((left, right), axis=1)
        incomplete = np.isnan(cells).any(axis=1)
        z = np.partition(cells, k - 1, axis=1)[:, k - 1]
        z[incomplete] = np.nan
    else:
        raise ParameterError(f"Unknown CFAR method '{method}'.")
    factor = cfar_factor(pfa, method, train, averages, rank)
    threshold = factor * z
    with np.errstate(invalid="ignore"):
        return CfarResult(threshold, power > threshold, z, factor, correlated)
