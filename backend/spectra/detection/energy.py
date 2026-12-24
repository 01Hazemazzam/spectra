"""Energy detector (radiometer) with known noise power. Exact χ² theory, CONVENTIONS section 7."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import stats

from ..core import ParameterError


@dataclass(frozen=True, slots=True)
class EnergyDetector:
    samples: int
    noise_power: float
    iq: bool = True

    def __post_init__(self) -> None:
        if self.samples < 1 or self.noise_power <= 0:
            raise ParameterError("The detector needs samples and a positive noise power.")

    @property
    def dof(self) -> int:
        return self.samples * (2 if self.iq else 1)

    @property
    def _unit(self) -> float:
        """Noise variance of one real degree of freedom."""
        return self.noise_power / (2 if self.iq else 1)

    def statistic(self, x: NDArray) -> NDArray[np.float64]:
        """Energy of each complete block of `samples` samples."""
        blocks = x[: x.size // self.samples * self.samples].reshape(-1, self.samples)
        return np.sum(blocks.real**2 + blocks.imag**2, axis=1)

    def threshold(self, pfa: ArrayLike) -> NDArray[np.float64]:
        return self._unit * stats.chi2.isf(pfa, self.dof)

    def pfa(self, threshold: ArrayLike) -> NDArray[np.float64]:
        return stats.chi2.sf(np.asarray(threshold) / self._unit, self.dof)

    def pd(
        self, pfa: ArrayLike, snr: float, signal: Literal["constant", "gaussian"] = "constant"
    ) -> NDArray[np.float64]:
        """`snr` is a per-sample power ratio.

        constant: every block holds the same signal energy (tone, PSK).
        gaussian: the signal itself is white and Gaussian.
        """
        t = stats.chi2.isf(pfa, self.dof)
        if signal == "gaussian":
            return stats.chi2.sf(t / (1 + snr), self.dof)
        return stats.ncx2.sf(t, self.dof, self.dof * snr) if snr > 0 else np.asarray(pfa, float)


def energy_detect(
    x: NDArray, samples: int, noise_power: float, pfa: float
) -> tuple[NDArray[np.float64], float, NDArray[np.bool_]]:
    """(energy per block, threshold, decision per block)."""
    if not 0 < pfa < 1:
        raise ParameterError("The false-alarm probability must be between 0 and 1.")
    if x.size < samples:
        raise ParameterError("The signal is shorter than one detection block.")
    d = EnergyDetector(samples, noise_power, np.iscomplexobj(x))
    t = d.statistic(x)
    limit = float(d.threshold(pfa))
    return t, limit, t > limit
