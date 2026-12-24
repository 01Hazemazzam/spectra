"""Ready comparisons to start from. They are ordinary plans: open one, change it, run it."""

from typing import Any

import numpy as np


def _range(first: float, last: float, step: float) -> list[float]:
    return np.round(np.arange(first, last + step / 2, step), 6).tolist()


def _ber(scheme: str, last: float, **more: Any) -> dict[str, Any]:
    return {"scheme": scheme, "ebn0_db": _range(0, last, 1), "seed": 1, **more}


TWO_PATHS = {"paths": [{"delay_s": 0}, {"delay_s": 1.2e-6, "power_db": -6, "phase_deg": 60}]}


def _link(scheme: str, last: float, channel: dict[str, Any], **receiver: Any) -> dict[str, Any]:
    return {
        "link": {
            "receiver": {"frame": {"scheme": scheme}, **receiver}, "channel": channel, "seed": 1,
        },
        "ebn0_db": _range(0, last, 2),
        "max_frames": 60,
    }  # fmt: skip


def _example(key: str, name: str, text: str, kind: str, cases: dict[str, dict]) -> dict[str, Any]:
    return {
        "id": key, "name": name, "text": text, "kind": kind,
        "cases": [{"label": label, "spec": spec} for label, spec in cases.items()],
    }  # fmt: skip


EXAMPLES: list[dict[str, Any]] = [
    _example(
        "modulations", "Four modulations in noise",
        "More bits per symbol need more energy per bit. BPSK and QPSK share one curve.",
        "ber",
        {"BPSK": _ber("bpsk", 9), "QPSK": _ber("qpsk", 9), "16-QAM": _ber("16qam", 13),
         "64-QAM": _ber("64qam", 17)},
    ),
    _example(
        "fading", "What fading costs",
        "With Rayleigh fading the error rate falls only tenfold per 10 dB.",
        "ber",
        {"No fading": _ber("qpsk", 9, mode="symbol"),
         "Rician, K = 6 dB": _ber("qpsk", 20, mode="symbol", fading="rician"),
         "Rayleigh": _ber("qpsk", 20, mode="symbol", fading="rayleigh")},
    ),
    _example(
        "fsk", "FSK with and without phase knowledge",
        "The non-coherent receiver is simpler and needs 1 to 2 dB more energy.",
        "ber",
        {"Coherent": _ber("2fsk", 12, fsk_coherent=True), "Non-coherent": _ber("2fsk", 13)},
    ),
    _example(
        "equalisers", "Equalisers on a two-path channel",
        "Complete receiver, 16-QAM. Without an equaliser the echo sets a floor that more energy "
        "cannot remove.",
        "link",
        {"No equaliser": _link("16qam", 20, TWO_PATHS, equalizer="none"),
         "Zero forcing": _link("16qam", 20, TWO_PATHS, equalizer="zf"),
         "MMSE": _link("16qam", 20, TWO_PATHS, equalizer="mmse")},
    ),
    _example(
        "phase", "Phase tracking with an unsteady oscillator",
        "Complete receiver, QPSK, 200 Hz phase noise. Without tracking the phase drifts away. "
        "Tracking on decisions can slip by a quarter turn, which pilots prevent.",
        "link",
        {"No tracking": _link("qpsk", 12, {"phase_noise_hz": 200}, phase="none"),
         "Pilots": _link("qpsk", 12, {"phase_noise_hz": 200}, phase="pilots"),
         "Decisions": _link("qpsk", 12, {"phase_noise_hz": 200}, phase="decisions")},
    ),
    _example(
        "energy", "Energy detection and observation time",
        "Watching longer finds the same weak signal more often at the same false-alarm rate.",
        "roc",
        {f"{n} samples": {"samples": n, "snr_db": -8, "seed": 1} for n in (50, 200, 800)},
    ),
    _example(
        "cfar", "Four CFAR detectors",
        "In plain noise cell averaging is best. The others pay a little for being robust.",
        "roc",
        {name: {"detector": f"cfar-{key}", "snr_db": 12, "train": 8, "seed": 1}
         for name, key in (("Cell averaging", "ca"), ("Greatest of", "go"),
                           ("Smallest of", "so"), ("Ordered statistic", "os"))},
    ),
    _example(
        "convergence", "Adaptive filters with coloured input",
        "Coloured input slows LMS and NLMS down. RLS settles as fast as before.",
        "convergence",
        {"White input": {"seed": 1}, "Coloured input": {"colour": 0.9, "seed": 1}},
    ),
    _example(
        "classifier", "Modulation classifier and signal length",
        "A random forest names nine modulations. Longer signals help most in strong noise.",
        "classifier",
        {f"{n} symbols": {"symbols": n, "seed": 1} for n in (256, 1024)},
    ),
]  # fmt: skip
