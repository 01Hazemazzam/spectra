"""Interference problems with a known answer, so the improvement can be measured.

The wanted signal has power 1. SINR compares the output with the wanted signal over the second half
of the record, after the filter has settled.
"""

from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..adaptive import (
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
)
from ..channels import impulsive_noise
from ..core import ParameterError, average_power, check_samples, db, undb
from ..metrics import sinr
from ..modulation import get_constellation, rrc_taps, shape_pulses
from ..signals import gaussian_noise
from .views import Lines, psd_lines, time_lines

Task = Literal["canceller", "enhancer", "notch", "identification", "excision", "blanking"]


class AdaptiveSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    task: Task = "canceller"
    fs: float = Field(1e6, gt=0)
    samples: int = Field(20_000, ge=1000, le=300_000)
    wanted: Literal["qpsk", "tone", "noise"] = "qpsk"
    wanted_frequency: float = Field(50e3, description="Tone only, Hz")
    interference_db: float = Field(10.0, ge=-60, le=80, description="Power over the wanted signal")
    interferer_frequency: float = Field(120e3, description="Narrowband tasks, Hz")
    drift_hz: float = Field(0.0, description="Notch: frequency change over the record")
    noise_db: float | None = Field(-30.0, le=60, description="White noise over the wanted signal")
    path_taps: int = Field(8, ge=1, le=256, description="Length of the unknown system")
    filter: AdaptiveConfig = Field(default_factory=lambda: AdaptiveConfig(mu=0.05))
    delay: int = Field(16, ge=1, le=10_000, description="Line enhancer, samples")
    notch_bandwidth: float = Field(2e3, gt=0)
    notch_mu: float = Field(0.01, gt=0, lt=1)
    threshold_db: float = Field(8.0, gt=0, le=60, description="Excision")
    segment: int = Field(256, ge=32, le=8192, description="Excision, samples")
    impulse_probability: float = Field(0.005, gt=0, le=0.2)
    blanking_factor: float = Field(4.0, gt=1, le=100)
    seed: int = Field(0, ge=0)

    @model_validator(mode="after")
    def _check(self) -> "AdaptiveSpec":
        check_samples(self.samples, "This signal")
        used = [self.interferer_frequency, self.interferer_frequency + self.drift_hz]
        if self.wanted == "tone":
            used.append(self.wanted_frequency)
        if any(abs(f) >= self.fs / 2 for f in used):
            raise ParameterError("All frequencies must stay below half of fs.")
        return self


def _wanted(spec: AdaptiveSpec, rng: np.random.Generator) -> np.ndarray:
    n = spec.samples
    if spec.wanted == "noise":
        return gaussian_noise(n, 1.0, True, rng)
    if spec.wanted == "tone":
        return np.exp(2j * np.pi * (spec.wanted_frequency / spec.fs * np.arange(n) % 1))
    sps, span = 4, 16
    symbols = get_constellation("qpsk").points[rng.integers(0, 4, n // sps + span + 1)]
    x = shape_pulses(symbols, rrc_taps(0.35, sps, span), sps)[span * sps :][:n]
    return x * np.sqrt(sps)


def _curve(spec: AdaptiveSpec, error: np.ndarray, extra: dict[str, float]) -> Lines:
    """Learning curve with constant reference levels in dB."""
    e = db(smoothed_mse(error, max(20, spec.samples // 200)))
    levels = {name: np.full(e.size, level) for name, level in extra.items()}
    return Lines(np.arange(e.size) / spec.fs, {"Error": e, **levels}, "Time", "s", "Power", "dB")


def _weights(found: np.ndarray, target: np.ndarray | None) -> Lines:
    series = {"Adapted": np.abs(found)}
    if target is not None:
        series["True system"] = np.concatenate((np.abs(target), np.zeros(found.size)))[: found.size]
    return Lines(np.arange(found.size), series, "Tap", "", "Magnitude", shape="stem")


def run(spec: AdaptiveSpec) -> dict[str, Any]:
    streams = np.random.SeedSequence(spec.seed).spawn(4)
    r_wanted, r_noise, r_other, r_path = (np.random.default_rng(s) for s in streams)
    n, fs = spec.samples, spec.fs
    wanted = _wanted(spec, r_wanted)
    noise_power = 0.0 if spec.noise_db is None else float(undb(spec.noise_db))
    noise = gaussian_noise(n, noise_power, True, r_noise) if noise_power else np.zeros(n, complex)
    level = float(undb(spec.interference_db))
    views: dict[str, Any] = {}
    readings: dict[str, Any] = {}

    if spec.task in ("canceller", "identification"):
        h = gaussian_noise(spec.path_taps, 1.0, True, r_path)
        h /= np.linalg.norm(h)
        source = gaussian_noise(n, 1.0, True, r_other)
        through = np.convolve(source, h.conj())[:n]  # y = wᴴu
        if spec.task == "canceller":
            x = wanted + np.sqrt(level) * through + noise
            result = cancel_noise(x, source, spec.filter)
            y, goal, scale = result.error, wanted, np.sqrt(level)
            limit = wiener_fir(source, x, spec.filter.taps)[2]
            views["learning"] = _curve(
                spec, y - wanted, {"Best fixed filter": float(db(average_power(limit - wanted)))}
            )
        else:
            x = through + noise
            result = adapt(source, x, spec.filter)
            y, goal, scale = result.output, through, 1.0
            views["learning"] = _curve(
                spec, result.error, {"Measurement noise": float(db(noise_power))}
            )
        target = scale * np.concatenate((h, np.zeros(max(0, spec.filter.taps - h.size))))
        views["weights"] = _weights(result.weights, target)
        shown = target[: spec.filter.taps]
        views["misalignment"] = Lines(
            result.history_index / fs, {"Misalignment": misalignment_db(result.history, shown)},
            "Time", "s", "Weight error", "dB",
        )  # fmt: skip
        readings["too_short"] = spec.filter.taps < spec.path_taps
    else:
        goal = wanted
        if spec.task == "blanking":
            hits, _ = impulsive_noise(
                n, spec.impulse_probability, level / spec.impulse_probability, True, r_other
            )
            x = wanted + hits + noise
            y, blanked = blank_impulses(x, spec.blanking_factor)
            readings["samples_blanked"] = int(blanked.sum())
        else:
            drift = spec.drift_hz if spec.task == "notch" else 0.0
            true = spec.interferer_frequency + drift * np.arange(n) / n
            tone = np.exp(2j * np.pi * np.cumsum(true) / fs + 2j * np.pi * r_other.random())
            x = wanted + np.sqrt(level) * tone + noise
            if spec.task == "enhancer":
                result = enhance_lines(x, spec.delay, spec.filter)
                y = result.broadband
                views["weights"] = _weights(result.adaptation.weights, None)
                views["learning"] = _curve(spec, y - wanted, {})
            elif spec.task == "notch":
                start = spec.interferer_frequency
                r = adaptive_notch(x, fs, start, spec.notch_bandwidth, spec.notch_mu)
                y = r.output
                views["tracking"] = Lines(
                    np.arange(n) / fs, {"Tracked": r.frequency, "True": true}, "Time", "s",
                    "Frequency", "Hz",
                )  # fmt: skip
            else:
                y, cut = excise_narrowband(x, fs, spec.segment, spec.threshold_db)
                readings |= {
                    "bins_cut": int(cut.size),
                    "bandwidth_cut": cut.size * fs / spec.segment,
                }

    half = slice(n // 2, None)
    before, after = sinr(x[half], goal[half])[0], sinr(y[half], goal[half])[0]
    return {
        "time": time_lines({"Input": x, "Output": y, "Wanted": goal}, fs),
        "spectrum": psd_lines({"Input": x, "Output": y, "Wanted": goal}, fs, 1024),
        **views,
        "readings": readings
        | {
            "sinr_before_db": float(db(before)),
            "sinr_after_db": float(db(after)),
            "improvement_db": float(db(after) - db(before)),
        },
    }
