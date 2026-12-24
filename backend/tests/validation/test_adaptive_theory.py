import numpy as np
import pytest
from scipy import signal as ss

from spectra.adaptive import (
    AdaptiveConfig,
    adapt,
    adaptive_notch,
    blank_impulses,
    cancel_noise,
    enhance_lines,
    excise_narrowband,
    misalignment_db,
    smoothed_mse,
    wiener_fir,
    wiener_solution,
)
from spectra.channels import impulsive_noise, tone
from spectra.core import ParameterError, average_power, db
from spectra.modulation import get_constellation, random_bits, rrc_taps, shape_pulses
from spectra.signals import gaussian_noise, sine

pytestmark = pytest.mark.validation
H = np.array([0.8, -0.5, 0.3, 0.1])


def identification(n=20_000, noise=1e-2, iq=False, seed=0):
    u = gaussian_noise(n, 1.0, iq, seed)
    h = H * np.exp(1j * np.arange(4)) if iq else H
    d = np.convolve(u, h)[:n] + gaussian_noise(n, noise, iq, seed + 1)
    return u, d, h.conj()  # y = wᴴu, so the filter converges to the conjugate


@pytest.mark.parametrize("iq", [False, True])
@pytest.mark.parametrize(
    "cfg",
    [
        AdaptiveConfig(algorithm="lms", taps=6, mu=0.01),
        AdaptiveConfig(algorithm="nlms", taps=6, mu=0.05),
        AdaptiveConfig(algorithm="rls", taps=6, forgetting=0.999),
    ],
    ids=lambda c: c.algorithm,
)
def test_converges_to_the_wiener_solution(cfg, iq):
    u, d, w = identification(iq=iq)
    r = adapt(u, d, cfg)
    target = np.concatenate((w, np.zeros(2)))
    level = misalignment_db(r.history, target)
    assert level[0] > -10 and level[-20:].max() < -25
    w_ls, _, e_ls = wiener_fir(u, d, 6)
    assert misalignment_db(w_ls[None], target)[0] < -40
    # The least-squares filter is optimal for the record; adaptation can only do worse.
    assert average_power(e_ls) <= average_power(r.error)
    np.testing.assert_allclose(r.output + r.error, d, atol=1e-12)


def test_lms_misadjustment():
    """Excess MSE of LMS for white input: M = μ·L·P / (2 - μ·L·P) (small-step theory)."""
    mu, taps, noise = 0.02, 8, 0.04
    excess = []
    for seed in range(12):
        u, d, _ = identification(30_000, noise, seed=10 * seed)
        r = adapt(u, d, AdaptiveConfig(algorithm="lms", taps=taps, mu=mu))
        excess.append(average_power(r.error[5000:]) / noise - 1)
    theory = mu * taps / (2 - mu * taps)
    assert np.mean(excess) == pytest.approx(theory, abs=4 * np.std(excess) / np.sqrt(12) + 0.004)


def test_lms_time_constant():
    """The mean weight error of LMS decays as (1 - μ·P)^n for white input."""
    mu, runs = 0.01, 200
    n = 200
    first = [
        adapt(
            *identification(n, 1e-4, seed=2 * s)[:2],
            AdaptiveConfig(algorithm="lms", taps=4, mu=mu, snapshots=n),
        ).history
        for s in range(runs)
    ]
    measured = 1 - np.mean(first, axis=0)[:, 0] / H[0]
    expected = (1 - mu) ** np.arange(1, n + 1)
    assert np.abs(measured - expected).max() < 0.03


def test_rls_converges_faster_than_lms_on_coloured_input():
    n = 4000
    u = ss.lfilter([1], [1, -0.95], gaussian_noise(n, 1.0, seed=0))
    u = u / u.std()
    d = np.convolve(u, H)[:n] + gaussian_noise(n, 1e-3, seed=1)
    mse = {
        c.algorithm: average_power(adapt(u, d, c).error[200:600])
        for c in (
            AdaptiveConfig(algorithm="lms", taps=4, mu=0.02),
            AdaptiveConfig(algorithm="rls", taps=4),
        )
    }
    assert mse["rls"] < 0.2 * mse["lms"]


def test_wiener_solution_from_known_statistics():
    # AR(1) signal in white noise, two taps: solved by hand from R·w = p.
    a, noise = 0.8, 0.5
    w, mmse = wiener_solution(np.array([1 + noise, a]), np.array([1.0, a]), 1.0)
    det = (1 + noise) ** 2 - a**2
    expected = np.array([(1 + noise) - a * a, a * (1 + noise) - a]) / det
    np.testing.assert_allclose(w, expected)
    assert mmse == pytest.approx(1 - expected @ [1, a])


def test_reference_noise_cancellation():
    n, fs = 40_000, 8000.0
    wanted = sine(n, fs, 440, 0.5)
    reference = gaussian_noise(n, 1.0, seed=0)
    primary = wanted + np.convolve(reference, H)[:n]
    r = cancel_noise(primary, reference, AdaptiveConfig(taps=8, mu=0.005))
    before = average_power(primary - wanted)
    after = average_power(r.error[10_000:] - wanted[10_000:])
    assert db(before / after) > 20
    # A reference that does not contain the noise cannot help.
    useless = cancel_noise(primary, gaussian_noise(n, seed=9), AdaptiveConfig(taps=8, mu=0.005))
    assert average_power(useless.error[10_000:] - wanted[10_000:]) > 0.95 * before


def test_single_channel_line_enhancer():
    n = 40_000
    line, noise = sine(n, 1.0, 0.11), gaussian_noise(n, 1.0, seed=0)
    r = enhance_lines(line + noise, 1, AdaptiveConfig(taps=64, mu=0.01))
    error = average_power(r.narrowband[10_000:] - line[10_000:])
    assert error < 0.1 * average_power(noise)


@pytest.mark.parametrize("iq", [True, False])
def test_adaptive_notch_finds_and_follows_a_tone(iq):
    n, fs = 40_000, 1.0
    f = np.where(np.arange(n) < n // 2, 0.12, 0.13)
    phase = 2 * np.pi * np.cumsum(f)
    line = 2 * (np.exp(1j * phase) if iq else np.cos(phase))
    noise = gaussian_noise(n, 0.1, iq, seed=0)
    r = adaptive_notch(line + noise, fs, 0.10, 0.01, 0.01)
    assert r.frequency[15_000:20_000].mean() == pytest.approx(0.12, abs=2e-4)
    assert r.frequency[-5000:].mean() == pytest.approx(0.13, abs=2e-4)
    residual = average_power(r.output[-5000:])
    assert residual < 1.3 * 0.1


def test_unstable_step_sizes_are_refused():
    u, d, _ = identification(1000)
    with pytest.raises(ParameterError, match="diverge"):
        adapt(u, d, AdaptiveConfig(algorithm="lms", taps=16, mu=0.5))
    with pytest.raises(ValueError, match="unstable"):
        AdaptiveConfig(mu=2.0)


def test_learning_curve_is_causal():
    e = np.zeros(1000)
    e[500] = 10
    curve = smoothed_mse(e, 100)
    assert curve[:500].max() < 1e-12
    np.testing.assert_allclose(curve[500:600], 1.0)
    assert curve[601:].max() < 1e-12


def qpsk(symbols=4000, sps=4):
    c = get_constellation("qpsk")
    return shape_pulses(c.modulate(random_bits(2 * symbols, 0)), rrc_taps(0.35, sps, 16), sps)


def test_mitigation_improves_sir():
    x = qpsk()
    p = average_power(x)
    noise = gaussian_noise(x.size, p / 100, True, seed=1)

    line = tone(x.size, 1.0, 0.05, 10 * p, seed=2)
    y, cut = excise_narrowband(x + noise + line, 1.0)
    before, after = db(p / average_power(noise + line)), db(p / average_power(y - x))
    assert after - before > 18 and np.all(np.abs(cut - 0.05) < 0.02)

    hits, where = impulsive_noise(x.size, 0.005, 1000 * p, seed=3)
    y, blanked = blank_impulses(x + noise + hits)
    assert db(p / average_power(y - x)) - db(p / average_power(noise + hits)) > 20
    assert blanked[where].mean() > 0.95 and blanked[~where].mean() < 1e-3


def test_mitigation_leaves_a_clean_signal_almost_alone():
    x = qpsk() + gaussian_noise(16_000 + 64 - 3, 0.0025, True, seed=1)
    y, cut = excise_narrowband(x, 1.0)
    assert cut.size == 0 and db(average_power(y - x) / average_power(x)) < -60
    assert blank_impulses(x)[1].mean() < 1e-3
