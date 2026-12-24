from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import stats

from ..core import ParameterError


def error_rate_interval(errors: int, total: int, confidence: float = 0.95) -> tuple[float, float]:
    """Clopper-Pearson interval. With zero errors the lower end is 0 and the upper end is real."""
    if total <= 0:
        raise ParameterError("An error rate needs at least one trial.")
    a = 1 - confidence
    low = 0.0 if errors == 0 else float(stats.beta.ppf(a / 2, errors, total - errors + 1))
    if errors == total:
        return low, 1.0
    return low, float(stats.beta.ppf(1 - a / 2, errors + 1, total - errors))


@dataclass(frozen=True, slots=True)
class ErrorCount:
    errors: int
    total: int

    @property
    def rate(self) -> float:
        return self.errors / self.total if self.total else float("nan")

    def interval(self, confidence: float = 0.95) -> tuple[float, float]:
        return error_rate_interval(self.errors, self.total, confidence)

    def __add__(self, other: "ErrorCount") -> "ErrorCount":
        return ErrorCount(self.errors + other.errors, self.total + other.total)


def _compare(sent: NDArray, received: NDArray) -> ErrorCount:
    if sent.shape != received.shape:
        raise ParameterError(f"Cannot compare {sent.size} sent with {received.size} received.")
    return ErrorCount(int(np.count_nonzero(sent != received)), int(sent.size))


def count_bit_errors(sent: NDArray[np.uint8], received: NDArray[np.uint8]) -> ErrorCount:
    return _compare(sent, received)


def count_symbol_errors(sent: NDArray[np.int64], received: NDArray[np.int64]) -> ErrorCount:
    return _compare(sent, received)
