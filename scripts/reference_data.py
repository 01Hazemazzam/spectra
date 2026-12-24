"""Write the reference data sets for MATLAB: uv run python scripts/reference_data.py

Each folder in research/reference_data holds a config.json with every parameter and CSV files with
17 significant digits, so that reading them back gives the same double-precision numbers.
"""

import json
import sys
from pathlib import Path
from typing import Any

import spectra
from spectra.adaptive import AdaptiveConfig, adapt
from spectra.channels import awgn, fading_gain
from spectra.core import make_rng, undb
from spectra.detection import EnergyDetector, cfar
from spectra.filters import FilterSpec, apply_filter, design
from spectra.filters.analysis import frequency_response
from spectra.metrics import ber_awgn, count_bit_errors
from spectra.modulation import get_constellation, random_bits, rrc_taps
from spectra.receiver.equalizer import ChannelEstimate, design_equalizer
from spectra.signals import SignalSpec, generate
from spectra.spectrum import welch

import numpy as np  # isort: skip  (spectra sets the thread limits first)

FOLDER = Path(__file__).parents[1] / "research" / "reference_data"
Files = dict[str, dict[str, np.ndarray]]


def _iq(x: np.ndarray, name: str = "") -> dict[str, np.ndarray]:
    return {f"{name}I": x.real, f"{name}Q": x.imag}


def spectrum() -> tuple[dict[str, Any], Files]:
    spec = SignalSpec(
        fs=48_000, num_samples=8192, snr_db=20, seed=11,
        components=[{"frequency": 5000}, {"frequency": 12_345.6, "amplitude": 0.05}],
    )  # fmt: skip
    x = generate(spec).samples
    s = welch(x, spec.fs, 1024, 0.5, 2048, "hann")
    config = {"fs": spec.fs, "segment": 1024, "overlap": 0.5, "nfft": 2048, "window": "hann",
              "averages": s.averages, "enbw_hz": s.enbw_hz}  # fmt: skip
    return config, {
        "signal": {"x": x},
        "spectrum": {"frequency": s.freqs, "power": s.power, "psd": s.psd},
    }


def filters() -> tuple[dict[str, Any], Files]:
    fs, f1 = 48_000.0, 6000.0
    iir = design(FilterSpec(fs=fs, method="butterworth", order=6, f1=f1))
    fir = design(FilterSpec(fs=fs, method="window", num_taps=101, window="hamming", f1=f1))
    x = make_rng(12).standard_normal(2000)
    f = np.linspace(0, fs / 2, 500, endpoint=False)
    config = {"fs": fs, "cutoff": f1, "butterworth_order": 6, "fir_taps": 101,
              "fir_window": "hamming"}  # fmt: skip
    return config, {
        "signal": {"x": x, "butterworth": apply_filter(iir, x), "fir": apply_filter(fir, x)},
        "response": {
            "frequency": f,
            **_iq(frequency_response(iir, f), "butterworth_"),
            **_iq(frequency_response(fir, f), "fir_"),
        },
        "fir": {"h": fir.taps},
    }


def modulation() -> tuple[dict[str, Any], Files]:
    c, ebn0_db = get_constellation("16qam"), 8.0
    n0 = 1 / float(undb(ebn0_db)) / c.bits_per_symbol
    bits = random_bits(20_000, 13)
    sent = c.modulate(bits)
    received = awgn(sent, n0, 14)
    decided = c.demodulate(received)
    ebn0 = np.arange(0, 15.0)
    config = {"scheme": "16qam", "ebn0_db": ebn0_db, "n0": n0,
              "bit_errors": count_bit_errors(bits, decided).errors,
              "rolloff": 0.25, "samples_per_symbol": 8, "span_symbols": 16}  # fmt: skip
    return config, {
        "bits": {"sent": bits, "decided": decided},
        "symbols": {**_iq(sent, "sent_"), **_iq(received, "received_")},
        "pulse": {"h": rrc_taps(0.25, 8, 16)},
        "theory": {
            "ebn0_db": ebn0,
            **{s: ber_awgn(s, ebn0) for s in ("bpsk", "qpsk", "16qam", "64qam")},
            "2fsk_noncoherent": ber_awgn("2fsk", ebn0),
        },
    }


def detection() -> tuple[dict[str, Any], Files]:
    samples, blocks, pfa, noise = 50, 200, 0.01, 0.5
    rng = make_rng(15)
    x = awgn(np.zeros(samples * blocks, complex), noise, rng)
    x[samples * 100 :] += np.sqrt(noise * undb(-3.0)) * np.exp(0.6j * np.arange(samples * 100))
    d = EnergyDetector(samples, noise)
    power = rng.exponential(1.0, 400)
    power[[60, 200, 205, 330]] += [30, 100, 40, 12]
    c = cfar(power, 1e-3, guard=2, train=8, method="ca")
    config = {"samples_per_block": samples, "pfa": pfa, "noise_power": noise,
              "threshold": float(d.threshold(pfa)), "snr_db": -3.0,
              "pd_theory": float(d.pd(pfa, float(undb(-3.0)))),
              "cfar_pfa": 1e-3, "cfar_guard": 2, "cfar_train": 8, "cfar_factor": c.factor,
              "cfar_detections": (np.flatnonzero(c.detections) + 1).tolist()}  # fmt: skip
    return config, {
        "samples": _iq(x),
        "energy": {"energy": d.statistic(x)},
        "cfar": {"power": power, "threshold": c.threshold},
    }


def adaptive() -> tuple[dict[str, Any], Files]:
    n, taps, rng = 2000, 8, make_rng(16)
    white = awgn(np.zeros(n, complex), 1.0, rng)
    u = white + 0.6 * np.concatenate(([0], white[:-1]))
    system = fading_gain(0.0, taps, rng) / np.sqrt(taps)
    d = awgn(np.convolve(u, system.conj())[:n], 1e-3, rng)
    runs = {
        "lms": AdaptiveConfig(algorithm="lms", taps=taps, mu=0.02),
        "nlms": AdaptiveConfig(algorithm="nlms", taps=taps, mu=0.5),
        "rls": AdaptiveConfig(algorithm="rls", taps=taps, forgetting=0.995, delta=0.01),
    }
    results = {k: adapt(u, d, c) for k, c in runs.items()}
    config = {"taps": taps, "input_power": float(np.mean(np.abs(u) ** 2)), "lms_mu": 0.02,
              "nlms_mu": 0.5, "rls_forgetting": 0.995, "rls_delta": 0.01}  # fmt: skip
    return config, {
        "signals": {**_iq(u, "u_"), **_iq(d, "d_")},
        "errors": {
            k: v for name, r in results.items() for k, v in _iq(r.error, f"{name}_").items()
        },
        "weights": {
            k: v for name, r in results.items() for k, v in _iq(r.weights, f"{name}_").items()
        },
    }


def equalizer() -> tuple[dict[str, Any], Files]:
    h = np.array([0.1, 0.9, 0.4j, -0.2])
    h = h / np.linalg.norm(h)
    noise = float(undb(-15.0))
    channel = ChannelEstimate(h, 1, noise)
    designs = {k: design_equalizer(channel, k, 21) for k in ("zf", "mmse")}
    config = {"taps": 21, "noise_power": noise, "precursors": 1,
              **{f"{k}_{q}": getattr(e, q) for k, e in designs.items() for q in ("delay", "sinr")},
              }  # fmt: skip
    return config, {
        "channel": _iq(h),
        "equalizer": {k: v for n, e in designs.items() for k, v in _iq(e.taps, f"{n}_").items()},
    }


DATASETS = {
    "spectrum": spectrum, "filters": filters, "modulation": modulation, "detection": detection,
    "adaptive": adaptive, "equalizer": equalizer,
}  # fmt: skip


def text(columns: dict[str, np.ndarray]) -> str:
    integers = {k: np.issubdtype(np.asarray(v).dtype, np.integer) for k, v in columns.items()}
    rows = zip(*columns.values(), strict=True)
    lines = [
        ",".join(str(int(v)) if whole else ("NaN" if np.isnan(v) else format(v, ".17g"))
                 for v, whole in zip(row, integers.values(), strict=True))
        for row in rows
    ]  # fmt: skip
    return "\n".join([",".join(columns), *lines]) + "\n"


def main(folder: Path) -> None:
    for name, make in DATASETS.items():
        config, files = make()
        target = folder / name
        target.mkdir(parents=True, exist_ok=True)
        config = {"made_with": f"SPECTRA {spectra.__version__}", **config}
        (target / "config.json").write_text(
            json.dumps(config, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        for file, columns in files.items():
            (target / f"{file}.csv").write_text(text(columns), encoding="utf-8", newline="\n")
        print(name, ", ".join(f"{f}.csv" for f in files))


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else FOLDER)
