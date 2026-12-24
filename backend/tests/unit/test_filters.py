import numpy as np
import pytest
from pydantic import ValidationError

from spectra.core import ParameterError
from spectra.filters import FilterSpec, analyze, apply_filter, design, frequency_response
from spectra.signals import gaussian_noise, sine

FS = 48_000.0
ALL = [
    FilterSpec(f1=4000),
    FilterSpec(method="elliptic", response="bandpass", f1=4000, f2=6000, order=5),
    FilterSpec(method="window", f1=4000),
    FilterSpec(method="window", response="bandstop", f1=4000, f2=9000, window="kaiser"),
    FilterSpec(response="notch", f1=1000, q=5),
    FilterSpec(method="window", response="notch", f1=5000, q=2, num_taps=301),
]


@pytest.mark.parametrize("spec", ALL)
def test_impulse_response_transforms_to_the_frequency_response(spec):
    f = design(spec)
    r = analyze(f)
    n = np.arange(r.impulse.size)
    freqs = np.array([100.0, 3000.0, 5000.0, 12_000.0])
    direct = np.exp(-2j * np.pi * np.outer(freqs / FS, n)) @ r.impulse
    np.testing.assert_allclose(direct, frequency_response(f, freqs), atol=2e-3)
    np.testing.assert_allclose(r.step, np.cumsum(r.impulse), atol=1e-9)


@pytest.mark.parametrize("spec", ALL)
def test_group_delay_is_minus_the_phase_slope(spec):
    f = design(spec)
    freqs = np.array([700.0, 4500.0, 11_000.0])
    d = 0.01
    slope = np.angle(frequency_response(f, freqs + d) / frequency_response(f, freqs - d))
    expected = -slope / (2 * np.pi * 2 * d / FS)
    r = analyze(f, 240_001)
    np.testing.assert_allclose(
        np.interp(freqs, r.freqs, r.group_delay), expected, rtol=1e-3, atol=1e-3
    )


@pytest.mark.parametrize("spec", ALL)
def test_poles_and_zeros_rebuild_the_response(spec):
    f = design(spec)
    freqs = np.array([700.0, 4500.0, 11_000.0])
    z = np.exp(2j * np.pi * freqs / FS)
    h = f.gain * np.prod(z[:, None] - f.zeros, axis=1) / np.prod(z[:, None] - f.poles, axis=1)
    np.testing.assert_allclose(np.abs(h), np.abs(frequency_response(f, freqs)), rtol=1e-6)


def test_group_delay_has_a_gap_at_a_transmission_zero():
    r = analyze(design(FilterSpec(response="notch", f1=12_000, q=5)), 4097)
    assert np.isnan(r.group_delay[2048]) and np.isfinite(r.group_delay[[0, 2000, 4096]]).all()


@pytest.mark.parametrize("spec", ALL)
def test_steady_state_gain_of_a_filtered_tone(spec):
    f = design(spec)
    y = apply_filter(f, sine(48_000, FS, 4500))[24_000:]
    gain = np.abs(frequency_response(f, np.array([4500.0])))[0]
    assert np.sqrt(2 * np.mean(y**2)) == pytest.approx(gain, rel=1e-6, abs=1e-6)


@pytest.mark.parametrize("spec", [ALL[0], ALL[2]])
def test_zero_phase_applies_the_magnitude_twice_without_delay(spec):
    f = design(spec)
    x = sine(9600, FS, 3000)
    y = apply_filter(f, x, zero_phase=True)[2000:-2000]
    gain = np.abs(frequency_response(f, np.array([3000.0])))[0] ** 2
    np.testing.assert_allclose(y, gain * x[2000:-2000], atol=1e-6)


def test_complex_input_filters_i_and_q_separately():
    f, z = design(ALL[0]), gaussian_noise(1000, iq=True, seed=0)
    y = apply_filter(f, z)
    np.testing.assert_allclose(
        y, apply_filter(f, z.real) + 1j * apply_filter(f, z.imag), atol=1e-12
    )


def test_bad_designs_are_explained():
    with pytest.raises(ValidationError, match="odd length"):
        FilterSpec(method="window", response="highpass", f1=1000, num_taps=100)
    with pytest.raises(ValidationError, match="half of fs"):
        FilterSpec(f1=24_000)
    with pytest.raises(ValidationError, match="band edges"):
        FilterSpec(response="bandpass", f1=5000, f2=4000)
    with pytest.raises(ParameterError, match="accurately"):
        design(FilterSpec(f1=1e-4, order=8))
