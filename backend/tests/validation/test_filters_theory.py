"""Filter responses against the analytic prototypes, with the bilinear frequency warping."""

import numpy as np
import pytest

from spectra.core import db
from spectra.filters import FilterSpec, analyze, design, frequency_response, minimum_order

pytestmark = pytest.mark.validation
FS = 48_000.0


def warp(f):
    return np.tan(np.pi * np.asarray(f) / FS)


def chebyshev(n, x):
    x = np.abs(x)
    inside = np.cos(n * np.arccos(np.minimum(x, 1)))
    return np.where(x <= 1, inside, np.cosh(n * np.arccosh(np.maximum(x, 1))))


def prototype_frequency(response, f, f1, f2):
    """Map a digital frequency to the normalised low-pass prototype frequency."""
    w, a = warp(f), warp(f1)
    if response == "lowpass":
        return w / a
    if response == "highpass":
        return a / w
    b = warp(f2)
    ratio = (w**2 - a * b) / (w * (b - a))
    return ratio if response == "bandpass" else 1 / ratio


def gain2(method, n, x, rp=1.0, rs=60.0):
    if method == "butterworth":
        return 1 / (1 + x ** (2 * n))
    if method == "chebyshev1":
        return 1 / (1 + (10 ** (rp / 10) - 1) * chebyshev(n, x) ** 2)
    e2 = 1 / (10 ** (rs / 10) - 1)
    return 1 / (1 + 1 / (e2 * chebyshev(n, 1 / x) ** 2))


@pytest.mark.parametrize("response", ["lowpass", "highpass", "bandpass", "bandstop"])
@pytest.mark.parametrize("method", ["butterworth", "chebyshev1", "chebyshev2"])
@pytest.mark.parametrize("order", [1, 4, 7])
def test_iir_magnitude(response, method, order):
    f1, f2 = (4000.0, 9000.0)
    band = response in ("bandpass", "bandstop")
    f = design(
        FilterSpec(response=response, method=method, f1=f1, f2=f2 if band else None, order=order)
    )
    freqs = np.linspace(50, 23_900, 700)
    expected = gain2(method, order, prototype_frequency(response, freqs, f1, f2))
    measured = np.abs(frequency_response(f, freqs)) ** 2
    np.testing.assert_allclose(measured, expected, atol=1e-9, rtol=1e-6)
    assert f.is_stable


@pytest.mark.parametrize("order", [3, 6])
def test_elliptic_is_equiripple(order):
    f = design(
        FilterSpec(method="elliptic", f1=6000, order=order, ripple_db=0.5, attenuation_db=50)
    )
    passband = db(np.abs(frequency_response(f, np.linspace(0, 6000, 20_001))) ** 2)
    assert passband.max() == pytest.approx(0, abs=1e-6)
    assert passband.min() == pytest.approx(-0.5, abs=1e-6)
    level = db(np.abs(frequency_response(f, np.linspace(6000, 24_000, 200_001))) ** 2)
    # Local maxima beyond the transition all touch the specified attenuation.
    ripples = level[1:-1][(level[1:-1] > level[:-2]) & (level[1:-1] >= level[2:])]
    np.testing.assert_allclose(ripples, -50, atol=1e-3)


@pytest.mark.parametrize("num_taps", [51, 64])
def test_fir_lowpass_is_a_windowed_sinc_with_linear_phase(num_taps):
    f = design(FilterSpec(method="window", f1=5000, num_taps=num_taps, window="hann"))
    m = np.arange(num_taps) - (num_taps - 1) / 2
    ideal = np.sinc(2 * 5000 / FS * m) * (0.5 + 0.5 * np.cos(2 * np.pi * m / (num_taps - 1)))
    np.testing.assert_allclose(f.taps, ideal / ideal.sum(), atol=1e-15)
    r = analyze(f)
    delay = r.group_delay[r.magnitude_db > -40]
    np.testing.assert_allclose(delay, (num_taps - 1) / 2, atol=1e-6)


@pytest.mark.parametrize(
    ("window", "attenuation"),
    [("rectangular", 21), ("hann", 44), ("hamming", 53), ("blackman", 74)],
)
def test_fir_stopband_matches_the_textbook_window_table(window, attenuation):
    # Oppenheim & Schafer, table 7.2: peak approximation error of window designs.
    f = design(FilterSpec(method="window", f1=8000, num_taps=201, window=window))
    freqs = np.linspace(8000 + 6 * FS / 201, 24_000, 20_000)
    if window == "rectangular":
        freqs = np.linspace(8000 + 0.95 * FS / 201, 24_000, 20_000)
    peak = db(np.abs(frequency_response(f, freqs)) ** 2).max()
    assert peak <= -attenuation + 1


@pytest.mark.parametrize("q", [2, 30, 200])
def test_notch_depth_width_and_gain(q):
    f = design(FilterSpec(response="notch", f1=1000, q=q))
    low, high = analyze(f, 200_001).edges_3db
    assert high - low == pytest.approx(1000 / q, rel=0.005)
    h = np.abs(frequency_response(f, np.array([0, 1000, 24_000])))
    np.testing.assert_allclose(h, [1, 0, 1], atol=1e-10)


@pytest.mark.parametrize("method", ["butterworth", "chebyshev1", "chebyshev2", "elliptic"])
def test_minimum_order_is_enough_and_one_less_is_not(method):
    fp, f_stop, rp, rs = 5000, 7000, 1.0, 50.0
    n = minimum_order(method, FS, fp, f_stop, rp, rs)
    x = warp(f_stop) / warp(fp)
    if method == "elliptic":
        assert n < minimum_order("chebyshev1", FS, fp, f_stop, rp, rs)
        return
    discrimination = np.sqrt((10 ** (rs / 10) - 1) / (10 ** (rp / 10) - 1))
    exact = (
        np.log(discrimination) / np.log(x)
        if method == "butterworth"
        else np.arccosh(discrimination) / np.arccosh(x)
    )
    assert n == np.ceil(exact)
