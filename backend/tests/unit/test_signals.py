import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from spectra.core import average_power
from spectra.signals import (
    SignalSpec,
    chirp,
    cosine,
    generate,
    impulse,
    sawtooth,
    sine,
    square,
    triangle,
)
from spectra.signals.generators import harmonics_below_nyquist

FS = 48_000.0


def test_sine_and_cosine_values():
    np.testing.assert_allclose(sine(4, 4, 1), [0, 1, 0, -1], atol=1e-15)
    np.testing.assert_allclose(cosine(4, 4, 1, amplitude=2), [2, 0, -2, 0], atol=1e-15)
    np.testing.assert_allclose(sine(4, 4, 1, phase=np.pi / 2), [1, 0, -1, 0], atol=1e-15)


@given(f=st.integers(1, 200), a=st.floats(0.01, 100), phase=st.floats(-10, 10), iq=st.booleans())
def test_tone_power_over_whole_periods(f, a, phase, iq):
    # 1000 samples at fs = 1000 Hz hold exactly f periods, so the mean square is exact.
    p = average_power(sine(1000, 1000, f, a, phase, iq))
    assert p == pytest.approx(a**2 if iq else a**2 / 2, rel=1e-9)


@pytest.mark.parametrize("wave", [sine, cosine, square, triangle, sawtooth])
def test_real_part_of_iq_is_the_real_waveform(wave):
    args = (500, FS, 1234.5, 0.7, 0.4)
    np.testing.assert_allclose(wave(*args, iq=True).real, wave(*args), atol=1e-12)


@pytest.mark.parametrize(
    ("wave", "expected"),
    [
        (square, [1, 1, 1, 1, -1, -1, -1, -1]),
        (triangle, [0, 0.5, 1, 0.5, 0, -0.5, -1, -0.5]),
        (sawtooth, [-1, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75]),
    ],
)
def test_ideal_waveforms(wave, expected):
    np.testing.assert_allclose(wave(8, 8, 1, band_limited=False), expected, atol=1e-12)


@pytest.mark.parametrize(("wave", "power"), [(square, 1.0), (triangle, 1 / 3), (sawtooth, 1 / 3)])
def test_band_limited_power_approaches_the_ideal(wave, power):
    # 499 harmonics: the missing tail of the Fourier series holds less than 0.1 % of the power.
    x = wave(100_000, 100_000, 100)
    assert average_power(x) == pytest.approx(power, rel=1.3e-3)
    assert average_power(x) < power


def test_band_limited_square_has_only_odd_harmonics_with_exact_levels():
    n = 4800
    spectrum = 2 * np.abs(np.fft.rfft(square(n, FS, 1000))) / n
    k = np.arange(1, 24)
    expected = np.where(k % 2 == 1, 4 / (np.pi * k), 0)
    np.testing.assert_allclose(spectrum[100 * k], expected, atol=1e-12)
    spectrum[100 * k] = 0
    assert spectrum.max() < 1e-12  # nothing aliased anywhere else


def test_harmonic_at_exactly_nyquist_is_excluded():
    assert harmonics_below_nyquist(48_000, 1000) == 23
    assert harmonics_below_nyquist(48_000, 1001) == 23
    assert harmonics_below_nyquist(48_000, 999) == 24


def test_chirp_instantaneous_frequency():
    n, f0, f1 = 48_000, 1000.0, 9000.0
    x = chirp(n, FS, f0, f1, iq=True)
    f = np.angle(x[1:] * x[:-1].conj()) * FS / (2 * np.pi)
    midpoints = (np.arange(n - 1) + 0.5) / n
    np.testing.assert_allclose(f, f0 + (f1 - f0) * midpoints, atol=1e-6)


def test_impulse():
    x = impulse(10, 3, 2.5)
    assert x[3] == 2.5 and np.count_nonzero(x) == 1


def test_composite_is_the_sum_of_its_parts():
    parts = [
        {"kind": "sine", "frequency": 1000, "amplitude": 0.5, "phase_deg": 30},
        {"kind": "square", "frequency": 440},
        {"kind": "impulse", "delay": 0.01, "amplitude": 3},
    ]
    whole = generate(SignalSpec(num_samples=1000, components=parts)).samples
    split = sum(generate(SignalSpec(num_samples=1000, components=[p])).samples for p in parts)
    np.testing.assert_allclose(whole, split, atol=1e-12)


def test_duration_and_sample_count():
    tone = [{"frequency": 100}]
    assert len(generate(SignalSpec(fs=1000, duration=0.5, components=tone))) == 500
    assert len(generate(SignalSpec(fs=1000, duration=0.5, num_samples=500, components=tone))) == 500
    with pytest.raises(ValidationError, match="disagree"):
        SignalSpec(fs=1000, duration=0.5, num_samples=501, components=tone)
    with pytest.raises(ValidationError, match="duration or a number"):
        SignalSpec(fs=1000, components=tone)


def test_aliasing_is_refused_unless_allowed():
    spec = {"fs": 1000, "num_samples": 1000, "components": [{"frequency": 700}]}
    with pytest.raises(ValidationError, match="alias"):
        SignalSpec(**spec)
    x = generate(SignalSpec(**spec, allow_aliasing=True)).samples
    np.testing.assert_allclose(x, -sine(1000, 1000, 300), atol=1e-10)


def test_negative_frequency_needs_iq():
    spec = {"num_samples": 100, "components": [{"frequency": -100}]}
    with pytest.raises(ValidationError, match="I/Q"):
        SignalSpec(**spec)
    assert generate(SignalSpec(**spec, iq=True)).is_complex


def test_harmonic_cap_is_reported():
    s = generate(
        SignalSpec(fs=1e6, num_samples=1000, components=[{"kind": "square", "frequency": 10}])
    )
    assert "first 500 of 49999 harmonics" in s.meta["warnings"][0]


def test_same_seed_same_bytes():
    spec = SignalSpec(num_samples=5000, components=[{"frequency": 1000}], snr_db=10, seed=42)
    a, b = generate(spec).samples, generate(spec).samples
    assert a.tobytes() == b.tobytes()
    other = generate(spec.model_copy(update={"seed": 43})).samples
    assert not np.array_equal(a, other)


def test_spec_survives_json():
    spec = SignalSpec(num_samples=64, components=[{"frequency": 1000}], snr_db=3, seed=5)
    again = SignalSpec.model_validate_json(spec.model_dump_json())
    assert generate(again).samples.tobytes() == generate(spec).samples.tobytes()
