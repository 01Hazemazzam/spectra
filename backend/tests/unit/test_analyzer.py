import numpy as np
import pytest
from pydantic import ValidationError

from spectra.analyzer import AnalyzerSettings, measure
from spectra.core import average_power, db
from spectra.scene import Carrier, Scene, render
from spectra.signals import Component

NOISE = Component(kind="noise", power=1e-6)


def test_tones_continue_from_sweep_to_sweep():
    scene = Scene(components=[Component(frequency=123_456.7)])
    whole = render(scene, 3000).samples
    parts = np.concatenate([render(scene, 1000, i).samples for i in range(3)])
    np.testing.assert_allclose(parts, whole, atol=1e-9)


def test_noise_is_new_in_every_sweep_but_repeatable():
    scene = Scene(components=[NOISE], seed=4)
    a, b = render(scene, 100, 0).samples, render(scene, 100, 1).samples
    assert not np.array_equal(a, b)
    np.testing.assert_array_equal(b, render(scene, 100, 1).samples)


@pytest.mark.parametrize("scheme", ["qpsk", "64qam", "2ask", "2fsk"])
@pytest.mark.parametrize("iq", [True, False])
def test_carrier_power(scheme, iq):
    scene = Scene(iq=iq, carriers=[Carrier(scheme=scheme, frequency=2e5, power_db=-7, sps=16)])
    x = render(scene, 400_000).samples
    assert db(average_power(x)) == pytest.approx(-7, abs=0.1)


def test_burst_duty():
    c = Carrier(frequency=0, burst_period=1e-3, burst_duty=0.25)
    x = render(Scene(carriers=[c]), 100_000).samples
    assert np.mean(x != 0) == pytest.approx(0.25, abs=0.001)


@pytest.mark.parametrize("iq", [True, False])
@pytest.mark.parametrize("span", [None, 100e3, 2e3])
def test_readings_do_not_depend_on_the_span(iq, span):
    """Zooming in must keep levels and frequencies, and refine the resolution."""
    tone = Component(kind="cosine", frequency=200_300.0, amplitude=0.1)
    scene = Scene(iq=iq, components=[tone, NOISE])
    m = measure(scene, AnalyzerSettings(center=2e5 if span else None, span=span, averages=64))
    peak = m.peaks[0]
    level = -20 if iq else -23.01
    assert peak.frequency == pytest.approx(200_300, abs=m.spectrum.bin_width * 0.05)
    assert db(peak.power) == pytest.approx(level, abs=0.1)
    # One-sided spectra hold all noise in half the band.
    assert db(m.noise_psd) == pytest.approx(-120 if iq else -117, abs=0.5)
    if span == 2e3:
        assert m.spectrum.averages < 64  # as many as the sample limit allows
        assert m.spectrum.bin_width < 2 and m.freqs[0] >= 199e3 - 2 and m.freqs[-1] <= 201e3 + 2


def test_occupied_bandwidth_of_a_carrier():
    carrier = Carrier(frequency=1e5, sps=10, rolloff=0.25)
    m = measure(Scene(components=[NOISE], carriers=[carrier]), AnalyzerSettings(averages=200))
    width, low, high = m.occupied
    assert 100e3 < width < 125e3  # between the symbol rate and (1 + rolloff) times it
    assert (low + high) / 2 == pytest.approx(1e5, abs=1000)
    assert db(m.span_power) == pytest.approx(db(m.total_power), abs=0.1)


def test_ripple_on_a_carrier_is_one_peak():
    scene = Scene(
        components=[NOISE, Component(kind="cosine", frequency=3e5, amplitude=0.01)],
        carriers=[Carrier(frequency=-2e5, sps=8)],
    )

    def peaks(excursion):
        settings = AnalyzerSettings(peak_excursion_db=excursion, max_peaks=50)
        return [p.frequency for p in measure(scene, settings).peaks]

    def on_carrier(found):
        return sum(abs(f + 2e5) < 60e3 for f in found)

    assert on_carrier(peaks(0)) > 5  # ripple fills the list and hides the weaker tone
    assert on_carrier(peaks(9)) == 1
    assert min(abs(f - 3e5) for f in peaks(9)) < 50


def test_waterfall_rows():
    m = measure(Scene(components=[NOISE]), AnalyzerSettings(averages=32, waterfall_rows=8))
    assert m.waterfall.shape == (8, m.freqs.size)
    np.testing.assert_allclose(m.waterfall.mean(axis=0), m.spectrum.power[m.visible], rtol=1e-9)


def test_bad_scenes():
    with pytest.raises(ValidationError, match="at least one signal"):
        Scene()
    with pytest.raises(ValidationError, match="outside the band"):
        Scene(carriers=[Carrier(frequency=6e5)])
    with pytest.raises(ValueError, match="centre frequency"):
        measure(Scene(components=[NOISE]), AnalyzerSettings(center=2e6))


def test_slow_fsk_carrier_is_rendered():
    scene = Scene(components=[NOISE], carriers=[Carrier(scheme="2fsk", sps=1000)])
    m = measure(scene, AnalyzerSettings(fft_size=8192))
    assert float(m.span_power) == pytest.approx(1.0, rel=0.05)
