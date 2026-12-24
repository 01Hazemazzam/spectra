import numpy as np
import pytest
from scipy import stats

from spectra.core import undb
from spectra.signals import gaussian_noise, sine
from spectra.spectrum import WINDOWS, find_peaks, noise_floor, periodogram, welch

pytestmark = pytest.mark.validation


@pytest.mark.parametrize("window", WINDOWS)
@pytest.mark.parametrize("iq", [False, True])
def test_white_noise_psd_level(window, iq):
    """PSD of white noise is σ²/fs two-sided and 2σ²/fs one-sided, whatever the window."""
    fs, sigma2, seg, k = 8000.0, 3.0, 256, 2000
    x = gaussian_noise(seg * k, sigma2, iq, seed=11)
    s = welch(x, fs, seg, 0.0, window=window)
    level = sigma2 / fs * (1 if iq else 2)
    inner = s.psd[2:-2]
    # Neighbouring bins are correlated by the window: at most ENBW-many bins share one value.
    dof = 2 * k * inner.size / 3
    low, high = stats.chi2.interval(0.999, dof)
    assert level * low / dof < inner.mean() < level * high / dof


@pytest.mark.parametrize("overlap", [0.0, 0.5, 0.75])
def test_effective_averages_predict_the_variance(overlap):
    seg, blocks = 128, 400
    values, effective = [], None
    for seed in range(blocks):
        s = welch(gaussian_noise(seg * 16, 1.0, True, seed), 1.0, seg, overlap)
        values.append(s.psd[::4])  # Hann: bins four apart are independent
        effective = s.effective_averages
    values = np.array(values)
    measured = values.mean() ** 2 / values.var()
    # Relative standard error of a variance estimate from n values is about sqrt(2/n)·(1+3/K).
    assert measured == pytest.approx(effective, rel=4 * np.sqrt(2 / values.size) * 1.3)


@pytest.mark.parametrize("averages", [1, 8, 100])
def test_noise_floor_is_unbiased_with_a_strong_tone_present(averages):
    fs, seg = 1000.0, 1024
    floors = []
    for seed in range(40):
        n = seg * averages
        x = gaussian_noise(n, 2.0, True, seed) + sine(n, fs, 101.3, 30.0, iq=True)
        floors.append(noise_floor(welch(x, fs, seg, 0.0, window="blackman")))
    error = np.std(floors) / np.sqrt(len(floors))
    # The tone's skirt fills about 1 % of the bins, which moves the median by less than 2 %.
    assert abs(np.mean(floors) - 2.0 / fs) < 3.5 * error + 0.02 * 2.0 / fs


@pytest.mark.parametrize("snr_db", [-15.0, 0.0])
def test_fft_frequency_accuracy_in_noise(snr_db):
    """RMS frequency error of the interpolated peak stays close to the Cramér-Rao bound."""
    fs, n, runs = 1000.0, 4096, 300
    rng = np.random.default_rng(12)
    errors = []
    for seed in range(runs):
        f = 200 + rng.random()
        x = sine(n, fs, f, iq=True, phase=rng.random() * 6) + gaussian_noise(
            n, 1 / undb(snr_db), True, seed
        )
        s = periodogram(x, fs, 4 * n, "hann")
        errors.append(find_peaks(s, 6, 1)[0].frequency - f)
    crb = fs * np.sqrt(6 / (4 * np.pi**2 * undb(snr_db) * n * (n**2 - 1)))
    rmse = np.sqrt(np.mean(np.square(errors)))
    assert 0.9 * crb < rmse < 1.6 * crb
