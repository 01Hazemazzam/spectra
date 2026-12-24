import numpy as np
import pytest
from scipy import stats
from stats_helpers import variance_interval

from spectra.core import average_power, undb
from spectra.signals import SignalSpec, add_noise, gaussian_noise, generate, sine

pytestmark = pytest.mark.validation
N = 200_000


@pytest.mark.parametrize("power", [0.01, 1.0, 25.0])
def test_real_awgn_variance(power):
    low, high = variance_interval(power, N)
    assert low < average_power(gaussian_noise(N, power, seed=1)) < high


@pytest.mark.parametrize("power", [0.01, 1.0, 25.0])
def test_complex_awgn_splits_its_power_between_i_and_q(power):
    z = gaussian_noise(N, power, iq=True, seed=2)
    low, high = variance_interval(power, 2 * N)
    assert low < average_power(z) < high
    low, high = variance_interval(power / 2, N)
    assert low < average_power(z.real) < high
    assert low < average_power(z.imag) < high
    # Independent I and Q: the correlation coefficient has a standard deviation of 1/sqrt(N).
    assert abs(np.corrcoef(z.real, z.imag)[0, 1]) < 3.3 / np.sqrt(N)


def test_noise_is_gaussian_and_white():
    x = gaussian_noise(N, seed=3)
    assert stats.kstest(x, "norm").pvalue > 0.001
    r = np.array([np.mean(x[k:] * x[: N - k]) for k in range(1, 21)])
    assert N * np.sum(r**2) < stats.chi2.ppf(0.999, 20)  # Box-Pierce


@pytest.mark.parametrize("iq", [False, True])
@pytest.mark.parametrize("snr_db", [-10.0, 0.0, 20.0])
def test_achieved_snr(iq, snr_db):
    x = sine(N, 1000, 123.4, 3.0, iq=iq)
    y, noise_power = add_noise(x, snr_db, seed=4)
    assert average_power(x) / noise_power == pytest.approx(undb(snr_db))
    low, high = variance_interval(noise_power, N * (2 if iq else 1))
    assert low < average_power(y - x) < high


def test_spec_reports_the_noise_power_it_used():
    s = generate(SignalSpec(fs=1000, num_samples=N, components=[{"frequency": 100}], snr_db=6))
    assert s.meta["noise_power"] == pytest.approx(0.5 / undb(6.0))
