import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from spectra.core import ParameterError, average_power, db
from spectra.signals import chirp, cosine, gaussian_noise, sine
from spectra.spectrum import (
    WINDOWS,
    band_power,
    enbw_bins,
    fft,
    find_peaks,
    get_window,
    ifft,
    istft,
    occupied_bandwidth,
    periodogram,
    spectrogram,
    stft,
    welch,
    x_db_bandwidth,
    zoom_band,
)


def test_fft_matches_the_definition():
    x = gaussian_noise(37, iq=True, seed=0)
    n = np.arange(37)
    direct = np.exp(-2j * np.pi * np.outer(n, n) / 37) @ x
    np.testing.assert_allclose(fft(x), direct, atol=1e-12)
    np.testing.assert_allclose(ifft(fft(x)), x, atol=1e-14)


@pytest.mark.parametrize(
    ("name", "enbw"),
    # Closed form for cosine sums: 1 + sum(a_k²)/(2·a_0²).
    [
        ("rectangular", 1.0),
        ("hann", 1.5),
        ("hamming", 1 + 0.46**2 / (2 * 0.54**2)),
        ("blackman", 1 + (0.5**2 + 0.08**2) / (2 * 0.42**2)),
    ],
)
def test_window_enbw(name, enbw):
    assert enbw_bins(get_window(name, 1024)) == pytest.approx(enbw, rel=1e-12)


def test_kaiser_limits():
    np.testing.assert_allclose(get_window("kaiser", 64, beta=0), 1.0)
    w = get_window("kaiser", 65, periodic=False, beta=8)
    np.testing.assert_allclose(w, w[::-1], atol=1e-14)
    assert w[32] == pytest.approx(1.0)


@settings(deadline=None, max_examples=60)
@given(
    n=st.integers(16, 600),
    iq=st.booleans(),
    pad=st.integers(0, 50),
    window=st.sampled_from(WINDOWS),
)
def test_parseval_for_every_length_and_window(n, iq, pad, window):
    # Integral of the PSD = window-weighted mean power. Fails if DC/Nyquist handling is wrong.
    x = gaussian_noise(n, iq=iq, seed=n)
    w = get_window(window, n)
    s = periodogram(x, 10.0, n + pad, window)
    expected = np.sum(np.abs(x * w) ** 2) / np.sum(w**2)
    assert np.sum(s.psd) * s.bin_width == pytest.approx(expected, rel=1e-10)


@pytest.mark.parametrize("window", WINDOWS)
@pytest.mark.parametrize("iq", [False, True])
def test_tone_power_is_read_at_the_peak(window, iq):
    s = periodogram(sine(1000, 1000, 100, 3.0, iq=iq), 1000, window=window)
    assert s.power.max() == pytest.approx(9.0 if iq else 4.5, rel=1e-6)
    assert s.freqs[np.argmax(s.power)] == pytest.approx(100)


@pytest.mark.parametrize("n", [1000, 1001])
def test_dc_and_nyquist_are_not_doubled(n):
    assert periodogram(np.full(n, 2.0), 1.0).power[0] == pytest.approx(4.0)
    if n % 2 == 0:
        alternating = 2.0 * (-1.0) ** np.arange(n)
        assert periodogram(alternating, 1.0).power[-1] == pytest.approx(4.0)


def test_complex_axis_and_negative_frequency():
    s = periodogram(cosine(1000, 1000, -200, iq=True), 1000)
    assert s.two_sided and s.freqs[0] == -500 and s.freqs[-1] == 499
    assert s.freqs[np.argmax(s.power)] == -200


@pytest.mark.parametrize("two_sided", [True, False])
@pytest.mark.parametrize(
    ("window", "overlap"), [("hann", 0.5), ("hamming", 0.75), ("blackman", 0.6)]
)
def test_istft_inverts_stft(two_sided, window, overlap):
    x = gaussian_noise(5000, iq=two_sided, seed=5)
    _, _, s = stft(x, 1.0, 256, overlap, 300, window)
    y = istft(s, 256, overlap, 300, window, two_sided=two_sided)
    np.testing.assert_allclose(y[1:-1], x[1 : y.size - 1], atol=1e-9)


def test_spectrogram_follows_a_chirp():
    fs, n = 10_000, 50_000
    g = spectrogram(chirp(n, fs, 500, 4500), fs, 256)
    ridge = g.freqs[np.argmax(g.psd, axis=1)]
    np.testing.assert_allclose(ridge, 500 + 4000 * g.times / (n / fs), atol=fs / 256)
    assert g.times[0] == pytest.approx(128 / fs)


def test_spectrogram_average_is_welch():
    x = gaussian_noise(20_000, seed=6)
    np.testing.assert_allclose(spectrogram(x, 1.0, 256).psd.mean(0), welch(x, 1.0, 256).psd)


def test_detectors_are_ordered():
    x = gaussian_noise(20_000, seed=7)
    low, mid, mean, high = (
        welch(x, 1.0, 256, detector=d).psd for d in ("min", "median", "mean", "max")
    )
    assert np.all(low <= mid) and np.all(mid <= high) and np.all(mean <= high)


@pytest.mark.parametrize("window", WINDOWS)
@pytest.mark.parametrize("pad", [1, 4])
def test_peak_between_bins(window, pad):
    # Limit set by the mirror image of a real tone 400 bins away, not by the interpolation.
    # Exception: a rectangular window without padding has zeros one bin from the peak. For a tone
    # exactly on a bin the two neighbours then hold only noise, and noise steers the estimate.
    limit = 0.03 if (window, pad) == ("rectangular", 1) else 0.005
    fs = n = 1024
    for offset in np.linspace(0, 1, 11):
        x = sine(n, fs, 200 + offset, 2.0) + gaussian_noise(n, 1e-10, seed=8)
        peak = find_peaks(periodogram(x, fs, pad * n, window), 20, 1)[0]
        assert abs(peak.frequency - 200 - offset) < limit
        assert abs(db(peak.power) - db(2.0)) < 0.02


def test_side_lobes_are_not_reported_as_peaks():
    fs = n = 4096
    noise = gaussian_noise(n, 1e-8, seed=9)
    x = sine(n, fs, 500.4) + 0.01 * sine(n, fs, 900.3) + noise
    for window in WINDOWS:
        peaks = find_peaks(periodogram(x, fs, window=window), 20, 20)
        assert sorted(round(p.frequency) for p in peaks) == [500, 900], window


def test_band_power_and_occupied_bandwidth():
    # Flat band of known width: 99 % of the power sits in 99 % of the width.
    fs, n = 1000.0, 10_000
    k = np.fft.fftfreq(n, 1 / fs)
    rng = np.random.default_rng(10)
    x = np.fft.ifft(np.where(np.abs(k) <= 100, np.exp(2j * np.pi * rng.random(n)), 0)) * n**0.5
    s = periodogram(x, fs)
    assert band_power(s, -500, 500) == pytest.approx(average_power(x), rel=1e-3)
    assert band_power(s, 0, 50) == pytest.approx(average_power(x) / 4, rel=2e-3)
    width, low, high = occupied_bandwidth(s, 0.99)
    assert width == pytest.approx(0.99 * 200.1, abs=0.1)
    assert low == pytest.approx(-high, abs=0.1)


def test_x_db_bandwidth_of_a_hann_line():
    s = periodogram(sine(1000, 1000, 250), 1000, 32_000, "hann")
    assert x_db_bandwidth(s, 3.0)[0] == pytest.approx(1.4382, abs=0.01)  # Harris 1978: 1.44 bins


@pytest.mark.parametrize("iq", [False, True])
def test_zoom_separates_close_tones_and_keeps_levels(iq):
    fs, n = 1e6, 1_000_000
    x = cosine(n, fs, 200_000, 1.0, iq=iq) + cosine(n, fs, 200_050, 0.5, iq=iq)
    x = x + cosine(n, fs, 230_000, 10.0, iq=iq)  # strong neighbour outside the span
    y, fs_out = zoom_band(x, fs, 200_000, 2000)
    assert fs_out < 3000
    s = periodogram(y, fs_out, window="blackman")
    scale = 1.0 if iq else 0.5
    inside = np.abs(s.freqs) <= 1000
    first, second = s.power[inside].max(), band_power(s, 40, 60)
    assert db(first) == pytest.approx(db(scale), abs=0.2)
    assert db(second) == pytest.approx(db(0.25 * scale), abs=0.1)
    leftover = inside & (np.abs(s.freqs) > 10) & (np.abs(s.freqs - 50) > 10)
    assert db(s.power[leftover]).max() < -50


def test_bad_requests():
    x = np.zeros(100)
    for kwargs in ({"nperseg": 200}, {"nperseg": 64, "overlap": 1.0}, {"nperseg": 64, "nfft": 32}):
        with pytest.raises(ParameterError):
            welch(x, 1.0, **kwargs)
    with pytest.raises(ParameterError):
        get_window("triangle", 10)
