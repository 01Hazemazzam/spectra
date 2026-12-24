import numpy as np
import pytest

from spectra.metrics import ErrorCount, error_rate_interval

BITS = 1000


def frames(errors) -> ErrorCount:
    return sum((ErrorCount(int(e), BITS).as_group() for e in errors[1:]),
               ErrorCount(int(errors[0]), BITS).as_group())  # fmt: skip


def coverage(draw, p: float, count: int = 20, runs: int = 1500) -> tuple[float, float]:
    """How often the interval holds the true rate, with and without knowledge of the frames."""
    rng = np.random.default_rng(5)
    hits = np.zeros(2)
    for _ in range(runs):
        c = frames(draw(rng, count))
        for i, (low, high) in enumerate((c.interval(), error_rate_interval(c.errors, c.total))):
            hits[i] += low <= p <= high
    return tuple(hits / runs)


def test_interval_holds_the_rate_when_errors_come_together():
    # Every frame has its own error probability: Beta(2, 38), mean 0.05
    grouped, plain = coverage(lambda rng, n: rng.binomial(BITS, rng.beta(2, 38, n)), 0.05)
    assert plain < 0.5  # what the study showed before
    assert grouped > 0.91


def test_interval_keeps_its_level_for_independent_errors():
    grouped, _ = coverage(lambda rng, n: rng.binomial(BITS, 0.01, n), 0.01)
    assert grouped > 0.945


def test_edge_cases():
    assert frames([0, 0, 0]).interval() == error_rate_interval(0, 3 * BITS)
    assert frames([BITS, BITS]).interval()[1] == 1.0
    assert frames([3, 3, 3]).interval() == error_rate_interval(9, 3 * BITS)
    low, high = frames([50]).interval()  # one frame says almost nothing
    assert low < 0.001 and high > 0.9
    c = frames([2, 5]) + frames([1])
    assert (c.errors, c.total, c.groups, c.squares) == (8, 3 * BITS, 3, 30)
    assert ErrorCount(4, 100).interval() == pytest.approx(error_rate_interval(4, 100))
