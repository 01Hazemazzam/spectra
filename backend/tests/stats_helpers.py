"""Acceptance intervals from the sampling distribution, instead of hand-picked tolerances."""

from scipy import stats

CONFIDENCE = 0.999


def variance_interval(sigma2: float, dof: int, confidence: float = CONFIDENCE):
    """Interval for a sample mean square with `dof` real degrees of freedom."""
    low, high = stats.chi2.interval(confidence, dof)
    return sigma2 * low / dof, sigma2 * high / dof


def proportion_interval(p: float, n: int, confidence: float = CONFIDENCE):
    """Interval for an observed error rate when the true rate is `p`."""
    low, high = stats.binom.interval(confidence, n, p)
    return low / n, high / n
