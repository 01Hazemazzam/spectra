"""Simulated error rates against exact curves, judged by the binomial distribution."""

import numpy as np
import pytest
from scipy import special
from stats_helpers import proportion_interval

from spectra.experiments import BerSpec, run_ber
from spectra.metrics import (
    average_over_fading,
    ber_awgn,
    ber_fading,
    bits_per_symbol,
    error_rate_interval,
    ser_awgn,
)
from spectra.modulation import LINEAR_SCHEMES, SCHEMES

pytestmark = pytest.mark.validation


def q(x):
    return 0.5 * special.erfc(x / np.sqrt(2))


def test_textbook_formulas():
    db = np.array([0.0, 4.0, 9.6])
    g = 10 ** (db / 10)
    np.testing.assert_allclose(ber_awgn("bpsk", db), q(np.sqrt(2 * g)), rtol=1e-11)
    np.testing.assert_allclose(ber_awgn("qpsk", db), q(np.sqrt(2 * g)), rtol=1e-11)
    p = q(np.sqrt(2 * g))
    np.testing.assert_allclose(ser_awgn("qpsk", db), 2 * p - p**2, rtol=1e-11)
    # 16-QAM, Proakis: P(axis) = 3/2·Q(√(4/5·Eb/N0)); BER by Cho and Yoon (2002).
    a = np.sqrt(4 * g / 5)
    np.testing.assert_allclose(ser_awgn("16qam", db), 1 - (1 - 1.5 * q(a)) ** 2, rtol=1e-11)
    np.testing.assert_allclose(
        ber_awgn("16qam", db), (3 * q(a) + 2 * q(3 * a) - q(5 * a)) / 4, rtol=1e-11
    )
    np.testing.assert_allclose(ber_awgn("2ask", db), q(np.sqrt(g)), rtol=1e-11)
    np.testing.assert_allclose(ber_awgn("2fsk", db), 0.5 * np.exp(-g / 2), rtol=1e-11)
    np.testing.assert_allclose(ber_awgn("2fsk", db, coherent=True), q(np.sqrt(g)), rtol=1e-11)


@pytest.mark.parametrize("db", [0.0, 6.0, 12.0, 16.0])
def test_8psk_ser_matches_craigs_integral(db):
    esn0 = 3 * 10 ** (db / 10)
    t = np.linspace(1e-9, 7 * np.pi / 8, 200_001)
    craig = np.trapezoid(np.exp(-esn0 * np.sin(np.pi / 8) ** 2 / np.sin(t) ** 2), t) / np.pi
    assert ser_awgn("8psk", db)[0] == pytest.approx(craig, rel=1e-7)


def test_fading_average_matches_the_closed_form():
    db = np.array([0.0, 10.0, 30.0])
    numeric = average_over_fading(lambda x: ber_awgn("bpsk", x), db)
    np.testing.assert_allclose(numeric, ber_fading("bpsk", db), rtol=1e-6)
    strong_los = ber_fading("bpsk", [6.0], k_factor=1e5)
    np.testing.assert_allclose(strong_los, ber_awgn("bpsk", 6.0), rtol=1e-3)


def check(spec: BerSpec, spread: int = 1):
    """`spread` widens the interval where bits of one symbol are not independent."""
    for p in run_ber(spec):
        assert p.bits.errors >= 100, "not enough errors for a meaningful test"
        low, high = proportion_interval(p.ber_theory, p.bits.total // spread)
        assert low <= p.bits.rate <= high, (spec.scheme, p.ebn0_db, p.bits.rate, p.ber_theory)
        if p.ser_theory is not None:
            low, high = proportion_interval(p.ser_theory, p.symbols.total)
            assert low <= p.symbols.rate <= high


def fixed(scheme, points, **kwargs):
    """Fixed sample size: a stop-at-N-errors rule would bias the estimate."""
    bits = 600_000 // bits_per_symbol(scheme) * bits_per_symbol(scheme)
    return BerSpec(
        scheme=scheme, ebn0_db=points, min_errors=10**9, max_bits=bits, span=32, seed=2026, **kwargs
    )


@pytest.mark.parametrize("scheme", LINEAR_SCHEMES)
def test_awgn_waveform_ber(scheme):
    offset = {"bpsk": 0, "qpsk": 0, "8psk": 3, "16qam": 4, "64qam": 8, "2ask": 3, "4ask": 8}[scheme]
    check(fixed(scheme, [offset + 0.0, offset + 4.0, offset + 6.0]), bits_per_symbol(scheme))


@pytest.mark.parametrize("scheme", ["2fsk", "4fsk"])
@pytest.mark.parametrize(("coherent", "h"), [(False, 1.0), (True, 0.5), (True, 1.0)])
def test_awgn_fsk_ber(scheme, coherent, h):
    check(fixed(scheme, [3.0, 7.0], fsk_coherent=coherent, fsk_h=h), bits_per_symbol(scheme))


@pytest.mark.parametrize("sps", [2, 4, 16])
def test_oversampling_does_not_move_the_curve(sps):
    check(fixed("qpsk", [5.0], sps=sps))


@pytest.mark.parametrize("scheme", LINEAR_SCHEMES)
def test_rayleigh_ber(scheme):
    check(fixed(scheme, [5.0, 15.0], mode="symbol", fading="rayleigh"), bits_per_symbol(scheme))


def test_rician_ber():
    check(fixed("16qam", [8.0], mode="symbol", fading="rician", k_factor_db=6), 4)


@pytest.mark.parametrize("scheme", ["qpsk", "64qam"])
def test_data_aided_evm_is_one_over_root_esn0(scheme):
    p = run_ber(fixed(scheme, [12.0]))[0]
    esn0 = 10**1.2 * bits_per_symbol(scheme)
    n = p.symbols.total
    assert abs(p.evm**2 * esn0 - 1) < 3.3 / np.sqrt(n) + 2e-4  # truncated pulse adds a little


@pytest.mark.parametrize("scheme", SCHEMES)
def test_curves_fall_steadily(scheme):
    db = np.arange(-5, 16, 0.5)
    for curve in (ber_awgn(scheme, db), ser_awgn(scheme, db)):
        assert np.all(np.diff(curve) < 0) and np.all((curve > 0) & (curve < 1))


def test_clopper_pearson():
    assert error_rate_interval(0, 1000) == (0.0, pytest.approx(1 - 0.025 ** (1 / 1000)))
    low, high = error_rate_interval(10, 100)
    assert (low, high) == (pytest.approx(0.0490, abs=1e-4), pytest.approx(0.1762, abs=1e-4))


def test_intervals_allow_for_bits_that_fail_together():
    """Both bits of a QPSK symbol meet the same fade. The interval must cover that spread."""
    spec = fixed("qpsk", [9.0], mode="symbol", fading="rayleigh", chunk_symbols=2000)
    runs = [
        run_ber(spec.model_copy(update={"seed": s, "min_errors": 1, "max_bits": 4000}))[0]
        for s in range(3000)
    ]
    assert all(p.evm is None for p in runs)
    rates = np.array([p.bits.rate for p in runs])
    half = np.array([np.diff(p.bits.interval())[0] / 2 for p in runs])
    alone = [np.diff(error_rate_interval(p.bits.errors, p.bits.total))[0] / 2 for p in runs]
    wanted = 1.96 * rates.std()
    # Exact intervals are a little too wide, never too narrow. 3000 runs know the spread to 1.3 %.
    assert 0.98 * wanted < half.mean() < 1.08 * wanted
    assert np.mean(alone) < 0.985 * half.mean()
