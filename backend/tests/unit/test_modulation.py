import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from spectra.core import ParameterError, average_power
from spectra.modulation import (
    LINEAR_SCHEMES,
    FskConfig,
    bits_to_labels,
    eye_traces,
    fsk_demodulate,
    fsk_modulate,
    get_constellation,
    labels_to_bits,
    matched_filter,
    random_bits,
    rrc_taps,
    shape_pulses,
)


def test_bits_are_msb_first():
    np.testing.assert_array_equal(bits_to_labels(np.array([1, 0, 0, 1, 1, 0]), 3), [4, 6])
    np.testing.assert_array_equal(labels_to_bits(np.array([4, 6]), 3), [1, 0, 0, 1, 1, 0])
    with pytest.raises(ParameterError):
        bits_to_labels(np.zeros(5, np.uint8), 2)


@pytest.mark.parametrize("name", LINEAR_SCHEMES)
def test_unit_energy_and_distinct_points(name):
    c = get_constellation(name)
    assert np.mean(np.abs(c.points) ** 2) == pytest.approx(1)
    assert np.unique(np.round(c.points, 9)).size == c.order == 2**c.bits_per_symbol


@pytest.mark.parametrize("name", LINEAR_SCHEMES)
def test_nearest_neighbours_differ_in_one_bit(name):
    p = get_constellation(name).points
    d = np.abs(p[:, None] - p)
    np.fill_diagonal(d, np.inf)
    a, b = np.nonzero(d < d.min() * 1.001)
    assert np.all(np.bitwise_count(a ^ b) == 1)


def test_documented_bit_maps():
    def symbol(name, bits):
        return get_constellation(name).modulate(np.array(bits, np.uint8))[0]

    assert symbol("bpsk", [0]) == 1 and symbol("bpsk", [1]) == -1
    assert symbol("qpsk", [0, 1]) == pytest.approx((1 - 1j) / np.sqrt(2))
    assert symbol("16qam", [0, 0, 1, 0]) == pytest.approx((3 - 3j) / np.sqrt(10))
    assert symbol("16qam", [0, 1, 1, 1]) == pytest.approx((1 - 1j) / np.sqrt(10))
    assert symbol("8psk", [0, 1, 1]) == pytest.approx(1j)
    assert symbol("2ask", [0]) == 0 and symbol("2ask", [1]) == pytest.approx(np.sqrt(2))


@pytest.mark.parametrize("name", LINEAR_SCHEMES)
def test_decisions_are_the_nearest_point(name):
    c = get_constellation(name)
    rng = np.random.default_rng(0)
    z = 1.5 * (rng.standard_normal(5000) + 1j * rng.standard_normal(5000))
    brute = np.argmin(np.abs(z[:, None] - c.points), axis=1)
    np.testing.assert_array_equal(c.decide(z), brute)


@settings(deadline=None, max_examples=40)
@given(
    name=st.sampled_from(LINEAR_SCHEMES),
    n=st.integers(1, 200),
    sps=st.sampled_from([2, 4, 5, 8]),
    beta=st.sampled_from([0.2, 0.25, 0.35, 0.5, 1.0]),
    seed=st.integers(0, 1000),
)
def test_round_trip_through_pulse_shaping(name, n, sps, beta, seed):
    c = get_constellation(name)
    bits = random_bits(n * c.bits_per_symbol, seed)
    taps = rrc_taps(beta, sps, 32)
    y = matched_filter(shape_pulses(c.modulate(bits), taps, sps), taps)
    symbols = y[taps.size - 1 :: sps][:n]
    np.testing.assert_array_equal(c.demodulate(symbols), bits)
    assert np.sqrt(average_power(symbols - c.modulate(bits))) < 0.02  # truncated pulse only


def worst_isi(h, sps):
    rc = np.convolve(h, h)[(h.size - 1) % sps :: sps]
    rc[rc.size // 2] -= 1
    return np.abs(rc).max()


@pytest.mark.parametrize(("beta", "sps"), [(0.25, 4), (0.5, 8), (1.0, 4), (0.0, 8), (0.35, 5)])
def test_rrc_is_finite_symmetric_and_nyquist(beta, sps):
    h = rrc_taps(beta, sps, 64)
    assert np.isfinite(h).all() and np.sum(h**2) == pytest.approx(1)
    np.testing.assert_allclose(h, h[::-1], atol=1e-14)
    if beta:
        assert worst_isi(h, sps) < 2e-3
    else:  # a sinc decays only like 1/t, so what is left must shrink about like 1/span
        assert worst_isi(rrc_taps(0, sps, 256), sps) < worst_isi(h, sps) / 3


def test_rrc_singular_points_are_limits():
    # β = 0.25 puts the singular point exactly on t = T; compare with the values on both sides.
    def h(t, b):
        return (np.sin(np.pi * t * (1 - b)) + 4 * b * t * np.cos(np.pi * t * (1 + b))) / (
            np.pi * t * (1 - (4 * b * t) ** 2)
        )

    taps = rrc_taps(0.25, 8, 8)
    centre = taps[32]
    beside = (h(1 + 1e-4, 0.25) + h(1 - 1e-4, 0.25)) / 2
    assert taps[40] / centre == pytest.approx(beside / h(1e-6, 0.25), rel=1e-6)


@pytest.mark.parametrize("order", [2, 4])
@pytest.mark.parametrize(("coherent", "h"), [(False, 1.0), (False, 1), (True, 0.5), (True, 1.0)])
def test_fsk_round_trip_energy_and_orthogonality(order, coherent, h):
    cfg = FskConfig(order=order, sps=8, h=h, coherent=coherent)
    labels = np.random.default_rng(0).integers(0, order, 500)
    x = fsk_modulate(labels, cfg)
    np.testing.assert_array_equal(fsk_demodulate(x, cfg), labels)
    assert np.sum(np.abs(x) ** 2) == pytest.approx(500)
    tones = np.exp(2j * np.pi * np.outer(cfg.tones, np.arange(8) + 0.5)) / np.sqrt(8)
    gram = tones @ tones.conj().T
    np.testing.assert_allclose(gram.real if coherent else gram, np.eye(order), atol=1e-12)


def test_continuous_phase_fsk_has_no_jumps():
    cfg = FskConfig(order=4, sps=16, h=1)
    x = fsk_modulate(np.random.default_rng(1).integers(0, 4, 300), cfg)
    steps = np.abs(np.angle(x[1:] * x[:-1].conj())) / (2 * np.pi)
    assert steps.max() <= np.abs(cfg.tones).max() + 1e-12


def test_fsk_rejects_overlapping_tones():
    with pytest.raises(ValueError, match="integer h"):
        FskConfig(h=0.5)
    with pytest.raises(ValueError, match="do not fit"):
        FskConfig(order=4, sps=4)


def test_eye_is_open_at_the_symbol_instant():
    c, taps = get_constellation("qpsk"), rrc_taps(0.35, 16, 16)
    y = matched_filter(shape_pulses(c.modulate(random_bits(2000, 0)), taps, 16), taps)
    t, traces = eye_traces(y, 16, taps.size - 1, 2, 200)
    assert t[0] == -1 and t[-1] == 1 and traces.shape == (200, 33)
    inner = traces[20:-20]
    np.testing.assert_allclose(np.abs(inner[:, 16].real), 1 / np.sqrt(2), atol=0.02)
    assert np.abs(inner[:, 24].real).min() < 0.3  # closed half a symbol away
