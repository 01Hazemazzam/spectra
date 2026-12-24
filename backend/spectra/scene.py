"""A radio scene: generator components plus modulated carriers, rendered for any record length.

The analyser asks for as many samples as its settings need, sweep after sweep. Tones keep their
phase from one sweep to the next; noise and data are new in every sweep but fixed by (seed, sweep).
"""

from math import ceil

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .core import ParameterError, Signal, check_samples, undb
from .modulation import (
    LINEAR_SCHEMES,
    SCHEMES,
    FskConfig,
    fsk_modulate,
    get_constellation,
    rrc_taps,
    shape_pulses,
)
from .signals import Component, SignalSpec, generate

_SPAN = 40  # pulse length in symbols; a shorter pulse has visible side lobes in the spectrum


class Carrier(BaseModel):
    """Modulated carrier with random data."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    scheme: str = "qpsk"
    frequency: float = 0.0
    power_db: float = Field(0.0, ge=-200, le=100, description="While transmitting")
    sps: int = Field(8, ge=2, le=4096, description="Samples per symbol; symbol rate = fs / sps")
    rolloff: float = Field(0.25, ge=0, le=1)
    burst_period: float | None = Field(None, gt=0, description="Seconds; None = always on")
    burst_duty: float = Field(0.5, gt=0, le=1)

    @model_validator(mode="after")
    def _check(self) -> "Carrier":
        if self.scheme not in SCHEMES:
            raise ParameterError(f"Unknown modulation. Use one of: {', '.join(SCHEMES)}.")
        if self.scheme.endswith("fsk"):
            FskConfig(order=int(self.scheme[0]), sps=min(self.sps, 256))
        return self


class Scene(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    fs: float = Field(1e6, gt=0)
    iq: bool = True
    components: list[Component] = Field(default_factory=list, max_length=32)
    carriers: list[Carrier] = Field(default_factory=list, max_length=16)
    seed: int = Field(0, ge=0)

    @model_validator(mode="after")
    def _check(self) -> "Scene":
        if not self.components and not self.carriers:
            raise ParameterError("Add at least one signal.")
        if self.components:
            SignalSpec(fs=self.fs, num_samples=1, iq=self.iq, components=self.components)
        for c in self.carriers:
            if abs(c.frequency) >= self.fs / 2 or (c.frequency < 0 and not self.iq):
                raise ParameterError(f"The carrier at {c.frequency:g} Hz is outside the band.")
        return self


def _render_carrier(
    c: Carrier, fs: float, iq: bool, n: int, first: int, rng: np.random.Generator
) -> np.ndarray:
    if c.scheme in LINEAR_SCHEMES:
        points = get_constellation(c.scheme).points
        symbols = points[rng.integers(0, points.size, ceil(n / c.sps) + _SPAN + 1)]
        taps = rrc_taps(c.rolloff, c.sps, _SPAN + (_SPAN * c.sps) % 2)
        x = shape_pulses(symbols, taps, c.sps)[_SPAN * c.sps :][:n]
    else:
        cfg = FskConfig(order=int(c.scheme[0]), sps=c.sps)
        x = fsk_modulate(rng.integers(0, cfg.order, ceil(n / c.sps)), cfg)[:n]
    x = x * np.sqrt(float(undb(c.power_db)) * c.sps)  # symbol energy 1 → sample power 1/sps
    t = first + np.arange(n)
    if c.burst_period is not None:
        x = np.where((t / fs / c.burst_period) % 1 < c.burst_duty, x, 0)
    x = x * np.exp(2j * np.pi * ((c.frequency / fs * t) % 1))
    return x if iq else np.sqrt(2) * x.real


def _advance(c: Component, seconds: float) -> Component:
    """Continue a periodic component. Chirps and impulses start again in every sweep."""
    if c.kind in ("noise", "impulse", "chirp"):
        return c
    return c.model_copy(update={"phase_deg": c.phase_deg + 360 * ((c.frequency * seconds) % 1)})


def render(scene: Scene, n: int, sweep: int = 0) -> Signal:
    """Samples n·sweep … n·(sweep+1)-1 of the scene."""
    check_samples(n, "This measurement")
    first = n * sweep
    x = np.zeros(n, complex if scene.iq else float)
    if scene.components:
        advanced = [_advance(c, first / scene.fs) for c in scene.components]
        seed = int(np.random.SeedSequence(scene.seed, spawn_key=(0, sweep)).generate_state(1)[0])
        spec = SignalSpec(fs=scene.fs, num_samples=n, iq=scene.iq, components=advanced, seed=seed)
        x = x + generate(spec).samples
    for i, c in enumerate(scene.carriers):
        rng = np.random.default_rng(np.random.SeedSequence(scene.seed, spawn_key=(1 + i, sweep)))
        x = x + _render_carrier(c, scene.fs, scene.iq, n, first, rng)
    return Signal(x, scene.fs)
