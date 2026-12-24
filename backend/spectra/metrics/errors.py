from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import stats

from ..core import ParameterError


def error_rate_interval(
    errors: float, total: float, confidence: float = 0.95
) -> tuple[float, float]:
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
    groups: int = 0
    """Number of equal groups, such as frames, whose errors may come together. 0: every error is
    independent of the others."""
    squares: int = 0
    """Sum over the groups of errors²."""

    @property
    def rate(self) -> float:
        return self.errors / self.total if self.total else float("nan")

    def interval(self, confidence: float = 0.95) -> tuple[float, float]:
        """95 % by default. With groups, the trials count only as much as independent trials of the
        same variance would (Korn and Graubard, 1998)."""
        share = self._independent_trials(confidence) / self.total if self.groups else 1.0
        return error_rate_interval(self.errors * share, self.total * share, confidence)

    def _independent_trials(self, confidence: float) -> float:
        p, g = self.rate, self.groups
        if p in (0.0, 1.0):
            return self.total  # nothing seen that could tell how errors come together
        if g == 1:
            return 1.0
        variance = max(self.squares - self.errors**2 / g, 0.0) * g / (g - 1) / self.total**2
        if variance == 0:
            return self.total
        t = stats.t.ppf((1 + confidence) / 2, [self.total - 1, g - 1])
        return min(p * (1 - p) / variance * float(t[0] / t[1]) ** 2, self.total)

    def as_group(self) -> "ErrorCount":
        """This count as one group, for example one frame."""
        return ErrorCount(self.errors, self.total, 1, self.errors**2)

    def __add__(self, other: "ErrorCount") -> "ErrorCount":
        return ErrorCount(
            self.errors + other.errors, self.total + other.total,
            self.groups + other.groups, self.squares + other.squares,
        )  # fmt: skip


def _compare(sent: NDArray, received: NDArray) -> ErrorCount:
    if sent.shape != received.shape:
        raise ParameterError(f"Cannot compare {sent.size} sent with {received.size} received.")
    return ErrorCount(int(np.count_nonzero(sent != received)), int(sent.size))


def count_bit_errors(sent: NDArray[np.uint8], received: NDArray[np.uint8]) -> ErrorCount:
    return _compare(sent, received)


def count_symbol_errors(sent: NDArray[np.int64], received: NDArray[np.int64]) -> ErrorCount:
    return _compare(sent, received)
