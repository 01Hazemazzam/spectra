"""Serializable description of a composite signal. The same object goes into experiment records."""

from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core import ParameterError, Signal, check_samples, make_rng
from . import generators as g
from .noise import add_noise, gaussian_noise

Kind = Literal[
    "sine", "cosine", "square", "triangle", "sawtooth", "chirp", "impulse", "noise"
]  # fmt: skip


class Component(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    kind: Kind = "sine"
    frequency: float = 1000.0
    amplitude: float = Field(1.0, ge=0)
    phase_deg: float = 0.0
    frequency_end: float | None = Field(None, description="Chirp only: frequency at the end, Hz")
    delay: float = Field(0.0, ge=0, description="Impulse only: position in seconds")
    band_limited: bool = Field(True, description="Square, triangle and sawtooth only")
    power: float = Field(1.0, ge=0, description="Noise only: total variance")


class SignalSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    fs: float = Field(48_000.0, gt=0)
    duration: float | None = Field(None, gt=0)
    num_samples: int | None = Field(None, gt=0)
    iq: bool = False
    components: list[Component] = Field(min_length=1, max_length=32)
    snr_db: float | None = Field(None, description="Per-sample SNR; None adds no noise")
    allow_aliasing: bool = False
    seed: int = Field(0, ge=0)

    @model_validator(mode="after")
    def _check(self) -> "SignalSpec":
        resolve_length(self.fs, self.duration, self.num_samples)
        for c in self.components:
            if c.kind in ("impulse", "noise"):
                continue
            tops = [c.frequency]
            if c.kind == "chirp":
                if c.frequency_end is None:
                    raise ParameterError("A chirp needs an end frequency.")
                tops.append(c.frequency_end)
            for f in tops:
                if f < 0 and not self.iq:
                    raise ParameterError("Negative frequencies need an I/Q signal.")
                if abs(f) >= self.fs / 2 and not self.allow_aliasing:
                    raise ParameterError(
                        f"{f:g} Hz is at or above half the sampling frequency "
                        f"({self.fs / 2:g} Hz) and would alias."
                    )
        return self


def resolve_length(fs: float, duration: float | None, num_samples: int | None) -> int:
    if duration is None and num_samples is None:
        raise ParameterError("Give a duration or a number of samples.")
    if duration is None:
        return int(num_samples)
    n = round(duration * fs)
    if n < 1:
        raise ParameterError("The duration is shorter than one sample.")
    if num_samples is not None and num_samples != n:
        raise ParameterError(
            f"Duration and number of samples disagree: {duration:g} s at {fs:g} Hz is {n} "
            f"samples, not {num_samples}."
        )
    return n


def generate(spec: SignalSpec) -> Signal:
    n = check_samples(resolve_length(spec.fs, spec.duration, spec.num_samples), "This signal")
    rng = make_rng(spec.seed)
    fs, iq = spec.fs, spec.iq
    x = np.zeros(n, dtype=np.complex128 if iq else np.float64)
    warnings: list[str] = []
    for c in spec.components:
        phase = np.deg2rad(c.phase_deg)
        match c.kind:
            case "sine" | "cosine":
                x += getattr(g, c.kind)(n, fs, c.frequency, c.amplitude, phase, iq)
            case "square" | "triangle" | "sawtooth":
                x += getattr(g, c.kind)(n, fs, c.frequency, c.amplitude, phase, iq, c.band_limited)
                available = g.harmonics_below_nyquist(fs, c.frequency)
                if c.band_limited and available > g.MAX_HARMONICS:
                    warnings.append(
                        f"{c.kind} at {c.frequency:g} Hz uses the first {g.MAX_HARMONICS} of "
                        f"{available} harmonics below half the sampling frequency."
                    )
            case "chirp":
                x += g.chirp(n, fs, c.frequency, c.frequency_end, c.amplitude, phase, iq)
            case "impulse":
                x += g.impulse(n, round(c.delay * fs), c.amplitude, iq)
            case "noise":
                x += gaussian_noise(n, c.power, iq, rng)
    meta: dict = {"spec": spec.model_dump(), "warnings": warnings, "noise_power": 0.0}
    if spec.snr_db is not None:
        x, meta["noise_power"] = add_noise(x, spec.snr_db, rng)
    return Signal(x, fs, meta=meta)
