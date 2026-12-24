"""A report must describe the settings that were used, and nothing else."""

from spectra.experiments import BerSpec
from spectra.experiments.roc import RocSpec
from spectra.reporting.text import assumptions, method, without_effect


def ber(**more):
    return BerSpec(ebn0_db=[1.0], **more).model_dump()


def test_fsk_is_not_described_as_a_shaped_pulse():
    blind, known = ber(scheme="2fsk"), ber(scheme="2fsk", fsk_coherent=True)
    text = " ".join(method("ber", [blind]))
    assert "tones" in text and "root raised cosine" not in text
    assert "not the carrier phase" in " ".join(assumptions("ber", [blind]))
    both = " ".join(assumptions("ber", [blind, known]))
    assert "non-coherent receiver does not use the phase" in both and "Gray" not in both


def test_only_the_channel_that_was_simulated():
    assert not any("fading" in t for t in assumptions("ber", [ber()]))
    faded = ber(mode="symbol", fading="rayleigh")
    assert any("fading" in t for t in assumptions("ber", [ber(), faded]))
    assert "matched filter" not in " ".join(method("ber", [faded]))


def test_only_the_detector_that_was_used():
    energy, cfar = (RocSpec(detector=d).model_dump() for d in ("energy", "cfar-ca"))
    assert not any("CFAR" in t for t in assumptions("roc", [energy]))
    assert not any("energy detector" in t for t in assumptions("roc", [cfar]))
    assert len(assumptions("roc", [energy, cfar])) == 5


def test_settings_without_effect_exist():
    for kind, spec in (
        ("ber", ber()),
        ("ber", ber(scheme="4fsk")),
        ("ber", ber(mode="symbol", fading="rician")),
        ("roc", RocSpec().model_dump()),
        ("roc", RocSpec(detector="cfar-os").model_dump()),
    ):
        assert without_effect(kind, spec) < set(spec)
