from typing import Any

import numpy as np

from ..core import db
from ..experiments.link import LinkSpec, run_link
from ..metrics import ber_awgn
from .views import Lines, Points, psd_lines, time_lines


def run(spec: LinkSpec) -> dict[str, Any]:
    r = run_link(spec)
    rx, fs, sps = r.received, spec.fs, spec.frame.sps
    unit = np.sqrt(sps)
    views: dict[str, Any] = {
        "waveform": time_lines({"Received": r.channel.samples * unit}, fs),
        "spectrum": psd_lines(
            {"Sent": r.sent.samples * unit, "Received": r.channel.samples * unit}, fs, 2048
        ),
    }
    readings: dict[str, Any] = {
        "detected": rx.detected,
        "detection_metric": rx.detection_metric,
        "ber": r.bits,
        "ber_interval": r.bits.interval(),
        "ser": r.symbols,
        "ber_awgn_theory": None
        if spec.ebn0_db is None
        else float(ber_awgn(spec.frame.scheme, [spec.ebn0_db])[0]),
        "cfo_true": spec.channel.cfo_hz,
        "fs": fs,
    }
    if rx.detected:
        ideal = spec.frame.constellation.points
        k = np.arange(rx.symbols_equalized.size)
        f = np.linspace(-0.5, 0.5, 401)
        h, g = rx.channel.taps, rx.equalizer.taps
        channel = np.exp(-2j * np.pi * f[:, None] * np.arange(h.size)) @ h
        equalizer = np.exp(-2j * np.pi * f[:, None] * np.arange(g.size)) @ g
        views |= {
            "timed": Points({"After timing": rx.symbols_timed, "Ideal": ideal}),
            "carrier": Points({"After carrier recovery": rx.symbols_carrier, "Ideal": ideal}),
            "equalized": Points({"After equaliser": rx.symbols_equalized, "Ideal": ideal}),
            "final": Points({"Decision input": rx.symbols, "Ideal": ideal}),
            "timing": Lines(
                k, {"Timing": rx.instants - rx.instants[0] - k * sps}, "Symbol", "",
                "Drift of the sampling instant", "samples",
            ),
            "phase": Lines(
                k, {"Phase": np.rad2deg(rx.phase)}, "Symbol", "", "Tracked phase", "°"
            ),
            "taps": Lines(
                np.arange(h.size) - rx.channel.precursors, {"Channel estimate": np.abs(h)},
                "Delay", "symbols", "Magnitude", shape="stem",
            ),
            "responses": Lines(
                f * spec.symbol_rate,
                {
                    "Channel estimate": db(np.abs(channel) ** 2),
                    "Equaliser": db(np.abs(equalizer) ** 2),
                    "Together": db(np.abs(channel * equalizer) ** 2),
                },
                "Frequency", "Hz", "Gain", "dB",
            ),
        }  # fmt: skip
        readings |= {
            "start_sample": rx.start_sample,
            "sync_quality": rx.sync_quality,
            "cfo_coarse": rx.cfo_coarse,
            "cfo_fine": rx.cfo_fine,
            "cfo": rx.cfo,
            "evm": r.evm,
            "evm_decisions": rx.evm_decisions,
            "sinr_db": float(db(r.sinr)),
            "sinr_predicted_db": float(db(rx.equalizer.sinr)),
            "noise_estimate_db": float(db(rx.channel.noise_power)),
        }
    return views | {"readings": readings}
