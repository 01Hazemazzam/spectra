"""The full channel. Order of the effects: CONVENTIONS section 6."""

from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core import ParameterError, average_power, spawn_seeds, undb
from ..signals import gaussian_noise
from .fading import doppler_gains, fading_gain
from .interference import band_noise, impulsive_noise, tone
from .timing import _HALF, interpolate_at


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Path(_Model):
    delay_s: float = Field(0.0, ge=0)
    power_db: float = 0.0
    phase_deg: float = Field(0.0, description="Used when fading is 'none'")


class Interferer(_Model):
    kind: Literal["tone", "band"] = "tone"
    frequency: float = 0.0
    bandwidth: float = Field(0.0, ge=0, description="Band interferer only, Hz")
    sir_db: float = 10.0

    @model_validator(mode="after")
    def _check(self) -> "Interferer":
        if self.kind == "band" and self.bandwidth <= 0:
            raise ParameterError("A band interferer needs a bandwidth.")
        return self


class ChannelSpec(_Model):
    paths: list[Path] = Field(default_factory=lambda: [Path()], min_length=1, max_length=32)
    fading: Literal["none", "rayleigh", "rician"] = "none"
    k_factor_db: float = 6.0
    doppler_hz: float = Field(0.0, ge=0, description="0 keeps the gains constant over the record")
    timing_offset: float = Field(0.0, ge=0, description="Delay in samples, may be fractional")
    clock_ppm: float = Field(0.0, ge=-1000, le=1000)
    cfo_hz: float = 0.0
    phase_deg: float = 0.0
    phase_noise_hz: float = Field(0.0, ge=0, description="Lorentzian 3 dB linewidth")
    interferers: list[Interferer] = Field(default_factory=list, max_length=8)
    impulse_probability: float = Field(0.0, ge=0, le=1)
    impulse_power_db: float = Field(20.0, description="Mean power of a hit over signal power")
    snr_db: float | None = Field(None, description="Per-sample SNR; None adds no thermal noise")
    seed: int = Field(0, ge=0)

    @property
    def k_factor(self) -> float:
        return float(undb(self.k_factor_db)) if self.fading == "rician" else 0.0

    @property
    def only_additive(self) -> bool:
        return (
            self.fading == "none"
            and self.paths == [Path()]
            and not (self.timing_offset or self.clock_ppm or self.cfo_hz)
            and not (self.phase_deg or self.phase_noise_hz)
        )


@dataclass(frozen=True, slots=True)
class ChannelOutput:
    samples: NDArray[Any]
    path_gains: NDArray[np.complex128]
    """Gain of each path at the first sample, after normalisation."""
    signal_power: float
    noise_power: float
    interference_power: float
    phase: NDArray[np.float64] | None = None
    gains: list[NDArray[np.complex128]] = field(default_factory=list)
    """Gain over time per path, only with Doppler."""


def apply_channel(
    x: NDArray, fs: float, spec: ChannelSpec, noise_power: float | None = None
) -> ChannelOutput:
    """Pass x through the channel.

    `noise_power` overrides `spec.snr_db`; link simulations use it to set N0 from Es/N0 directly.
    Noise and interference levels refer to the power of x. That equals the average received power,
    because every channel has unit mean gain.

    The output is longer than the input when paths or timing delay it, so no tail is lost.
    """
    # One child seed per effect: switching one effect on does not change the noise of another.
    r_fade, r_phase, r_interference, r_impulse, r_noise = (
        np.random.default_rng(s) for s in spawn_seeds(spec.seed, 5)
    )
    iq = np.iscomplexobj(x)
    if not iq and not spec.only_additive:
        raise ParameterError(
            "Fading, delay, frequency and phase effects need an I/Q signal. "
            "A real signal supports noise and interference only."
        )
    p = average_power(x)
    y, first, series = _propagate(x, fs, spec, r_fade)
    n = y.size

    if spec.timing_offset or spec.clock_ppm:
        rate = 1 + spec.clock_ppm * 1e-6
        length = int(np.ceil((n + spec.timing_offset) / rate))
        y = interpolate_at(y, np.arange(length) * rate - spec.timing_offset)
        n = length

    phase = None
    if spec.cfo_hz or spec.phase_deg or spec.phase_noise_hz:
        phase = 2 * np.pi * spec.cfo_hz / fs * np.arange(n) + np.deg2rad(spec.phase_deg)
        if spec.phase_noise_hz:
            steps = r_phase.standard_normal(n) * np.sqrt(2 * np.pi * spec.phase_noise_hz / fs)
            steps[0] = 0
            phase = phase + np.cumsum(steps)
        y = y * np.exp(1j * phase)

    interference = 0.0
    for i in spec.interferers:
        if abs(i.frequency) + i.bandwidth / 2 > fs / 2 or (not iq and i.frequency < 0):
            raise ParameterError("The interferer lies outside the sampled band.")
        level = p / float(undb(i.sir_db))
        interference += level
        if i.kind == "tone":
            y = y + tone(n, fs, i.frequency, level, iq, r_interference)
        else:
            y = y + band_noise(n, fs, i.frequency, i.bandwidth, level, iq, r_interference)
    if spec.impulse_probability:
        level = p * float(undb(spec.impulse_power_db))
        interference += level * spec.impulse_probability
        y = y + impulsive_noise(n, spec.impulse_probability, level, iq, r_impulse)[0]

    if noise_power is None:
        noise_power = 0.0 if spec.snr_db is None else p / float(undb(spec.snr_db))
    if noise_power:
        y = y + gaussian_noise(n, noise_power, iq, r_noise)
    return ChannelOutput(y, first, p, noise_power, interference, phase, series)


def _propagate(
    x: NDArray, fs: float, spec: ChannelSpec, rng: np.random.Generator
) -> tuple[NDArray, NDArray[np.complex128], list[NDArray[np.complex128]]]:
    if spec.only_additive:
        return x, np.ones(1, complex), []
    power = undb([q.power_db for q in spec.paths])
    amplitude = np.sqrt(power / power.sum())
    delays = np.array([q.delay_s for q in spec.paths]) * fs
    if delays.max() > 1_000_000:
        raise ParameterError("A path delay is longer than one million samples.")
    whole = np.floor(delays + 1e-9).astype(int)
    fractional = delays - whole > 1e-6
    n = x.size + int(whole.max()) + (_HALF if fractional.any() else 0)
    y = np.zeros(n, complex)
    first = np.zeros(delays.size, complex)
    series = []
    for i, q in enumerate(spec.paths):
        if fractional[i]:
            delayed = interpolate_at(x, np.arange(n) - delays[i])
        else:
            delayed = np.zeros(n, complex)
            delayed[whole[i] : whole[i] + x.size] = x
        if spec.fading == "none":
            g = np.exp(1j * np.deg2rad(q.phase_deg))
        elif spec.doppler_hz:
            g = doppler_gains(n, fs, spec.doppler_hz, spec.k_factor, rng)
            series.append(amplitude[i] * g)
        else:
            g = fading_gain(spec.k_factor, None, rng)
        first[i] = amplitude[i] * (g[0] if np.ndim(g) else g)
        y += amplitude[i] * g * delayed
    return y, first, series
