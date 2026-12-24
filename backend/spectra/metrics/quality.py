import numpy as np
from numpy.typing import NDArray

from ..core import ParameterError, average_power, db


def evm(received: NDArray, reference: NDArray) -> float:
    """RMS error vector magnitude as a ratio (multiply by 100 for percent).

    With transmitted symbols as the reference this is data-aided EVM; with decided symbols it is
    decision-directed EVM, which reads too low once decisions are wrong.
    """
    power = average_power(reference)
    if power == 0:
        raise ParameterError("EVM needs a reference with power.")
    return float(np.sqrt(mse(received, reference) / power))


def evm_to_snr_db(value: float) -> float:
    return float(-db(value**2))


def mse(a: NDArray, b: NDArray) -> float:
    if a.shape != b.shape:
        raise ParameterError("The two signals have different lengths.")
    return average_power(a - b)


def sinr(received: NDArray, reference: NDArray) -> tuple[float, complex]:
    """(power ratio, complex gain). The gain is the least-squares fit; the rest is noise + ISI."""
    gain = np.vdot(reference, received) / np.vdot(reference, reference)
    residual = average_power(received - gain * reference)
    wanted = abs(gain) ** 2 * average_power(reference)
    return (float(wanted / residual) if residual > 0 else float("inf")), complex(gain)
