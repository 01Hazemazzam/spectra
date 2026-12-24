import numpy as np
import pytest
from scipy import special, stats
from stats_helpers import variance_interval

from spectra.channels import ChannelSpec, Path, apply_channel, doppler_gains, fading_gain
from spectra.core import average_power
from spectra.signals import cosine
from spectra.spectrum import welch

pytestmark = pytest.mark.validation


def test_rayleigh_and_rician_distributions():
    n = 50_000
    r = np.abs(fading_gain(0.0, n, seed=0))
    assert stats.kstest(r, stats.rayleigh(scale=np.sqrt(0.5)).cdf).pvalue > 0.001
    k = 4.0
    sigma = np.sqrt(1 / (2 * (k + 1)))
    r = np.abs(fading_gain(k, n, seed=1))
    rice = stats.rice(np.sqrt(k / (k + 1)) / sigma, scale=sigma)
    assert stats.kstest(r, rice.cdf).pvalue > 0.001


def test_doppler_autocorrelation_is_bessel():
    runs, lags = 3000, np.array([0, 20, 38, 60, 100])
    f_d, fs = 10.0, 1000.0
    products = np.array(
        [h[lags] * h[0].conj() for h in (doppler_gains(101, fs, f_d, seed=s) for s in range(runs))]
    )
    mean, error = products.mean(axis=0), products.std(axis=0) / np.sqrt(runs)
    theory = special.j0(2 * np.pi * f_d * lags / fs)
    assert np.all(np.abs(mean - theory) < 4 * error)


def test_average_received_power_is_the_transmitted_power():
    paths = [Path(), Path(delay_s=2e-6, power_db=-3), Path(delay_s=5e-6, power_db=-8)]
    x = np.zeros(8, complex)
    x[0] = 1  # paths do not overlap, so energies add
    energy = [
        np.sum(
            np.abs(
                apply_channel(x, 1e6, ChannelSpec(paths=paths, fading="rayleigh", seed=s)).samples
            )
            ** 2
        )
        for s in range(4000)
    ]
    assert abs(np.mean(energy) - 1) < 3.3 * np.std(energy) / np.sqrt(len(energy))


def test_noise_power_after_the_channel():
    x = cosine(100_000, 1.0, 0.1, iq=True)
    y = apply_channel(x, 1.0, ChannelSpec(snr_db=7)).samples
    low, high = variance_interval(10**-0.7, 200_000)
    assert low < average_power(y - x) < high


def test_phase_noise_makes_a_lorentzian_line():
    fs, width, n = 1e5, 200.0, 4_000_000
    y = apply_channel(np.ones(n, complex), fs, ChannelSpec(phase_noise_hz=width)).samples
    s = welch(y, fs, 8192)
    f = np.array([0, 100, 300, 1000, 3000])
    measured = np.interp(f, s.freqs, s.psd)
    lorentz = 2 / (np.pi * width) / (1 + (2 * f / width) ** 2)
    np.testing.assert_allclose(measured, lorentz, rtol=0.15)
