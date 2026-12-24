import numpy as np
import pytest

from spectra.channels import (
    ChannelSpec,
    Interferer,
    Path,
    apply_channel,
    band_noise,
    impulsive_noise,
    interpolate_at,
)
from spectra.core import ParameterError, average_power, db
from spectra.signals import cosine, gaussian_noise
from spectra.spectrum import band_power, welch

FS = 1e6
N = 20_000
X = band_noise(N, FS, 0, 400e3, 1.0, seed=0)


def run(**kwargs):
    return apply_channel(X, FS, ChannelSpec(**kwargs))


def test_default_channel_is_transparent():
    np.testing.assert_array_equal(run().samples, X)


def test_static_multipath_is_a_normalised_fir():
    paths = [
        Path(),
        Path(delay_s=3e-6, power_db=-6, phase_deg=90),
        Path(delay_s=7e-6, power_db=-10),
    ]
    out = run(paths=paths)
    a = np.sqrt(np.array([1, 10**-0.6, 0.1]) / (1 + 10**-0.6 + 0.1))
    h = np.zeros(8, complex)
    h[[0, 3, 7]] = a * np.array([1, 1j, 1])
    np.testing.assert_allclose(out.samples, np.convolve(X, h), atol=1e-12)
    assert np.sum(np.abs(out.path_gains) ** 2) == pytest.approx(1)


@pytest.mark.parametrize("delay", [0.25, 0.5, 3.7])
def test_fractional_delays_match_a_phase_ramp(delay):
    n = np.arange(200, 1800)
    x = cosine(2000, 1.0, 0.31, iq=True)
    expected = np.exp(2j * np.pi * 0.31 * (n - delay))
    np.testing.assert_allclose(interpolate_at(x, n - delay), expected, atol=1e-4)
    timing = apply_channel(x, 1.0, ChannelSpec(timing_offset=delay)).samples[n]
    np.testing.assert_allclose(timing, expected, atol=1e-4)
    path = apply_channel(x, 1.0, ChannelSpec(paths=[Path(delay_s=delay)])).samples[n]
    np.testing.assert_allclose(path, expected, atol=1e-4)


def test_clock_error_shifts_a_tone():
    y = apply_channel(cosine(100_000, 1.0, 0.1, iq=True), 1.0, ChannelSpec(clock_ppm=200)).samples
    f = np.angle(np.vdot(y[1000:90_000], y[1001:90_001])) / (2 * np.pi)
    assert f == pytest.approx(0.1 * (1 + 200e-6), rel=1e-6)


def test_cfo_and_phase():
    out = run(cfo_hz=1234, phase_deg=30)
    expected = X * np.exp(1j * (2 * np.pi * 1234 / FS * np.arange(N) + np.pi / 6))
    np.testing.assert_allclose(out.samples, expected, atol=1e-9)


def test_interference_levels_and_band():
    out = run(interferers=[Interferer(kind="tone", frequency=-3e5, sir_db=10)])
    assert db(average_power(X) / average_power(out.samples - X)) == pytest.approx(10, abs=1e-6)
    out = run(interferers=[Interferer(kind="band", frequency=3e5, bandwidth=1e5, sir_db=3)])
    s = welch(out.samples - X, FS, 1000)
    assert band_power(s, 2.45e5, 3.55e5) / band_power(s, -5e5, 5e5) > 0.99
    assert out.interference_power == pytest.approx(average_power(X) / 10**0.3)


def test_impulsive_noise_hits_the_requested_share():
    y, hit = impulsive_noise(200_000, 0.01, 50.0, seed=1)
    assert np.count_nonzero(y) == hit.sum()
    assert abs(hit.mean() - 0.01) < 3.3 * np.sqrt(0.01 * 0.99 / 200_000)


def test_effects_have_independent_random_streams():
    base = run(snr_db=10, seed=5).samples - X
    with_tone = run(snr_db=10, seed=5, interferers=[Interferer(sir_db=0)])
    without = run(seed=5, interferers=[Interferer(sir_db=0)])
    np.testing.assert_allclose(with_tone.samples - without.samples, base, atol=1e-12)


def test_real_signals_allow_additive_effects_only():
    x = gaussian_noise(1000, seed=0)
    assert not np.iscomplexobj(apply_channel(x, FS, ChannelSpec(snr_db=3)).samples)
    with pytest.raises(ParameterError, match="I/Q"):
        apply_channel(x, FS, ChannelSpec(cfo_hz=10))
    with pytest.raises(ParameterError, match="outside"):
        run(interferers=[Interferer(frequency=6e5)])
