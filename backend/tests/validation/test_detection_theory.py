import numpy as np
import pytest
from stats_helpers import proportion_interval

from spectra.detection import (
    EnergyDetector,
    adaptive_noise_floor,
    cfar,
    cfar_factor,
    cfar_pfa,
    empirical_roc,
    energy_detect,
    local_noise_floor,
    occupancy,
)
from spectra.experiments import RocSpec, run_roc
from spectra.signals import gaussian_noise, sine
from spectra.spectrum import spectrogram, welch

pytestmark = pytest.mark.validation


@pytest.mark.parametrize(
    "spec",
    [
        RocSpec(samples=50, snr_db=-5, trials=40_000),
        RocSpec(samples=50, snr_db=-5, trials=40_000, signal="gaussian"),
        RocSpec(samples=1, snr_db=5, trials=40_000),
        *(
            RocSpec(detector=f"cfar-{m}", train=8, snr_db=12, trials=100_000)
            for m in ("ca", "go", "so", "os")
        ),
    ],
    ids=lambda s: f"{s.detector}-{s.signal}-{s.samples}",
)
def test_roc_matches_theory(spec):
    # 25 points × 2 rates share one interval test each: 99.99 % per point.
    for p in run_roc(spec):
        n = p.detections.total
        low, high = proportion_interval(p.pfa_nominal, n, 0.9999)
        assert low <= p.false_alarms.rate <= high
        low, high = proportion_interval(p.pd_theory, n, 0.9999)
        assert low <= p.detections.rate <= high


@pytest.mark.parametrize("iq", [True, False])
def test_energy_detector_false_alarm_rate(iq):
    x = gaussian_noise(2_000_000, 0.3, iq, seed=1)
    _, _, hits = energy_detect(x, 40, 0.3, 0.01)
    low, high = proportion_interval(0.01, hits.size)
    assert low <= hits.mean() <= high


def test_energy_detector_limits():
    d = EnergyDetector(10, 2.0)
    assert d.pfa(d.threshold(0.03)) == pytest.approx(0.03)
    assert d.pd(0.03, 0.0) == pytest.approx(0.03)


def test_cfar_factors_against_closed_forms():
    half = 8
    for pfa in (1e-2, 1e-6):
        a = cfar_factor(pfa, "ca", half)
        assert a == pytest.approx(2 * half * (pfa ** (-1 / (2 * half)) - 1), rel=1e-9)
        assert cfar_pfa(a, "ca", half) == pytest.approx(pfa, rel=1e-6)  # numeric integral
        # Ordered statistic, exponential cells: product formula (Rohling 1983).
        k, n = 12, 2 * half
        a = cfar_factor(pfa, "os", half)
        i = np.arange(k)
        assert np.prod((n - i) / (n - i + a)) == pytest.approx(pfa, rel=1e-6)
        # Smallest-of and greatest-of (Weiss 1982).
        from scipy.special import comb

        def smallest(t, m=half):
            j = np.arange(m)
            return 2 * np.sum(comb(m - 1 + j, j) * (2 + t) ** (-(m + j.astype(float))))

        a = cfar_factor(pfa, "so", half)
        assert smallest(a / half) == pytest.approx(pfa, rel=1e-6)
        a = cfar_factor(pfa, "go", half)
        assert 2 * (1 + a / half) ** -half - smallest(a / half) == pytest.approx(pfa, rel=1e-5)


@pytest.mark.parametrize("method", ["ca", "go", "so", "os"])
@pytest.mark.parametrize("averages", [1, 8])
def test_cfar_on_a_real_spectrum(method, averages):
    """Rectangular, non-overlapping periodograms of white noise have independent bins."""
    n, pfa, cells, hits = 4096, 1e-2, 0, 0
    for seed in range(60):
        x = gaussian_noise(n * averages, 7.0, True, seed)
        s = welch(x, 1.0, n, 0.0, window="rectangular")
        r = cfar(s.psd, pfa, 2, 12, method, averages, wrap=True)
        hits, cells = hits + r.detections.sum(), cells + n
    # Neighbouring decisions share reference cells; allow for a third of the cells independent.
    low, high = proportion_interval(pfa, cells // 3)
    assert low <= hits / cells <= high


def test_cfar_finds_tones_over_a_noise_step():
    x = np.random.default_rng(3).exponential(size=1000)
    x[500:] *= 100
    x[[200, 800]] = 60, 6000
    r = cfar(x, 1e-5, 2, 16, "go")
    assert set(np.flatnonzero(r.detections)) == {200, 800}
    assert np.isnan(r.threshold[:18]).all() and not np.isnan(r.threshold[18:-18]).any()


def test_adaptive_floor_is_unbiased_and_ignores_signals():
    n, levels = 4096, []
    for seed in range(50):
        p = np.random.default_rng(seed).exponential(2.0, n)
        p[1000:1800] += 500  # a signal in 20 % of the band
        levels.append(adaptive_noise_floor(p)[0])
    error = np.std(levels) / np.sqrt(len(levels))
    assert abs(np.mean(levels) - 2.0) < 3.5 * error + 0.002


def test_local_floor_follows_coloured_noise():
    f = np.linspace(0, 1, 4096)
    shape = 1 + 9 * f
    p = shape * np.random.default_rng(0).gamma(50, 1 / 50, f.size)
    p[2000:2005] *= 1000
    floor = local_noise_floor(p, 201, 50)
    inner = slice(100, -100)
    np.testing.assert_allclose(floor[inner] / shape[inner], 1, atol=0.12)


def test_occupancy_bands_and_duty():
    fs, n = 1e6, 400_000
    x = gaussian_noise(n, 1.0, True, seed=4)
    x += sine(n, fs, 200e3, 1.0, iq=True)
    burst = sine(n, fs, -300e3, 1.0, iq=True)
    burst[n // 4 :] = 0  # on for 25 % of the time
    o = occupancy(spectrogram(x + burst, fs, 512))
    assert len(o.bands) == 2
    low, high = o.bands
    assert low.low < -300e3 < low.high and high.low < 200e3 < high.high
    assert low.duty == pytest.approx(0.25, abs=0.01) and high.duty == pytest.approx(1, abs=0.01)
    assert o.noise_psd == pytest.approx(1 / fs, rel=0.01)


def test_empirical_roc_is_consistent():
    rng = np.random.default_rng(5)
    h0, h1 = rng.standard_normal(5000), rng.standard_normal(5000) + 1
    t, pfa, pd = empirical_roc(h0, h1)
    assert np.all(np.diff(pfa) >= 0) and np.all(np.diff(pd) >= 0) and np.all(pd >= pfa - 0.02)
    assert pfa[10] == pytest.approx(np.mean(h0 > t[10]))
