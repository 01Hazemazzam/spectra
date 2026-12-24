"""Spectrum sensing on a radio scene: CFAR over frequency, energy over time, occupancy."""

from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from scipy import stats

from ..core import db
from ..detection import adaptive_noise_floor, cfar, energy_detect, occupancy
from ..scene import Scene, render
from ..signals import Component
from ..spectrum import spectrogram, welch
from .views import Lines


def _scene() -> Scene:
    return Scene(components=[Component(kind="noise", power=1.0)])


class DetectionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    scene: Scene = Field(default_factory=_scene)
    fft_size: int = Field(512, ge=32, le=65_536)
    averages: int = Field(8, ge=1, le=1000, description="Spectra averaged before CFAR")
    window: str = "rectangular"
    method: Literal["ca", "go", "so", "os"] = "ca"
    pfa: float = Field(1e-4, gt=0, lt=1, description="CFAR, per cell")
    guard: int = Field(2, ge=0, le=128)
    train: int = Field(16, ge=1, le=512)
    block: int = Field(256, ge=1, le=1_000_000, description="Energy detector: samples per block")
    energy_pfa: float = Field(1e-3, gt=0, lt=1)
    noise_power_db: float | None = Field(
        None, description="Known noise power for the energy detector; None = estimated"
    )
    frames: int = Field(200, ge=8, le=5000, description="Spectra observed for occupancy")


def db_or_nan(power: np.ndarray) -> np.ndarray:
    """CFAR leaves cells without enough neighbours untested: NaN, a gap in the curve."""
    return np.where(np.isnan(power), np.nan, db(np.nan_to_num(power)))


def _groups(hits: np.ndarray, gap: int) -> list[np.ndarray]:
    index = np.flatnonzero(hits)
    return np.split(index, np.flatnonzero(np.diff(index) > gap + 1) + 1) if index.size else []


def run(spec: DetectionSpec) -> dict[str, Any]:
    n = spec.fft_size * max(spec.frames, spec.averages)
    x, fs = render(spec.scene, n).samples, spec.scene.fs
    iq = spec.scene.iq
    s = welch(x, fs, spec.fft_size, 0.0, window=spec.window, max_averages=spec.averages)
    # A window other than the rectangular one correlates neighbouring cells.
    independent = spec.window == "rectangular"
    c = cfar(
        s.psd, spec.pfa, spec.guard, spec.train, spec.method, float(s.averages), wrap=iq,
        correlated=not independent,
    )  # fmt: skip
    floor, _ = adaptive_noise_floor(s.psd, s.averages)
    # For comparison: one threshold above the global noise floor with the same false-alarm rate.
    # CFAR misses signals wider than its training cells, because they raise their own threshold.
    fixed = floor * stats.gamma.isf(spec.pfa, s.averages, scale=1 / s.averages)
    found = []
    for g in _groups(c.detections, spec.guard):
        top = g[np.argmax(s.psd[g])]
        found.append(
            {
                "low": s.freqs[g[0]] - s.bin_width / 2,
                "high": s.freqs[g[-1]] + s.bin_width / 2,
                "peak": s.freqs[top],
                "over_noise_db": float(db(s.psd[top] / floor)),
                "over_threshold_db": float(db(s.psd[top] / c.threshold[top])),
            }
        )

    band = fs if iq else fs / 2
    known = spec.noise_power_db is not None
    noise_power = 10 ** (spec.noise_power_db / 10) if known else floor * band
    energy, limit, decisions = energy_detect(x, spec.block, noise_power, spec.energy_pfa)
    scale = spec.block * noise_power

    g = spectrogram(x, fs, spec.fft_size, 0.0, window=spec.window)
    o = occupancy(g, spec.pfa)
    return {
        "cfar": Lines(
            s.freqs,
            {
                "Spectrum": db(s.psd),
                "CFAR threshold": db_or_nan(c.threshold),
                "Fixed threshold": np.full(s.psd.size, db(fixed)),
            },
            "Frequency",
            "Hz",
            "Power density",
            "dB/Hz",
        ),
        "energy": Lines(
            (np.arange(energy.size) + 0.5) * spec.block / fs,
            {"Energy": db(energy / scale), "Threshold": np.full(energy.size, db(limit / scale))},
            "Time", "s", "Energy over expected noise", "dB",
        ),
        "duty": Lines(o.freqs, {"Duty cycle": 100 * o.duty}, "Frequency", "Hz", "Time in use", "%"),
        "found": found,
        "bands": o.bands,
        "readings": {
            "cells": int(s.psd.size),
            "cells_detected": int(c.detections.sum()),
            "cells_over_fixed": int((s.psd > fixed).sum()),
            "expected_false_alarms": spec.pfa * s.psd.size,
            "factor_db": float(db(c.factor)),
            "noise_psd_db": float(db(floor)),
            "nominal": independent,
            "noise_power_db": float(db(noise_power)),
            "noise_known": known,
            "blocks": int(energy.size),
            "blocks_detected": int(decisions.sum()),
            "occupied_fraction": o.occupied_fraction,
            "seconds": n / fs,
        },
    }  # fmt: skip
