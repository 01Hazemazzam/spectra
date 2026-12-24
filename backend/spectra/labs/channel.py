"""A modulated signal through the simulated channel, and the channel itself."""

from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy import special

from ..channels import ChannelSpec, apply_channel, fading_gain
from ..core import ParameterError, check_samples, db, undb
from ..metrics import evm, sinr
from ..modulation import (
    LINEAR_SCHEMES,
    get_constellation,
    matched_filter,
    rrc_taps,
    shape_pulses,
)
from .views import Lines, Points, psd_lines, time_lines

SPAN = 16
DRAWS = 50_000


class ChannelLabSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    scheme: str = "qpsk"
    symbols: int = Field(2000, ge=64, le=200_000)
    symbol_rate: float = Field(1e6, gt=0)
    sps: int = Field(8, ge=2, le=64)
    rolloff: float = Field(0.25, ge=0, le=1)
    esn0_db: float | None = Field(20.0, description="Replaces channel.snr_db; None adds no noise")
    channel: ChannelSpec = Field(default_factory=ChannelSpec)
    seed: int = Field(0, ge=0)

    @model_validator(mode="after")
    def _check(self) -> "ChannelLabSpec":
        if self.scheme not in LINEAR_SCHEMES:
            raise ParameterError(f"Use one of: {', '.join(LINEAR_SCHEMES)}.")
        if self.channel.snr_db is not None:
            raise ParameterError("Set the noise with Es/N0 here, not with channel.snr_db.")
        check_samples((self.symbols + SPAN) * self.sps, "This signal")
        return self


def _envelope_pdf(r: np.ndarray, k: float) -> np.ndarray:
    """Rician envelope with E{r²} = 1; K = 0 is Rayleigh. ive keeps large K finite."""
    a = 2 * r * np.sqrt(k * (k + 1))
    return 2 * (k + 1) * r * np.exp(-k - (k + 1) * r**2 + a) * special.ive(0, a)


def run(spec: ChannelLabSpec) -> dict[str, Any]:
    fs = spec.symbol_rate * spec.sps
    c, taps = get_constellation(spec.scheme), rrc_taps(spec.rolloff, spec.sps, SPAN)
    labels = np.random.default_rng([spec.seed, 0]).integers(0, c.order, spec.symbols)
    symbols = c.points[labels]
    sent = shape_pulses(symbols, taps, spec.sps)
    n0 = 0.0 if spec.esn0_db is None else 1 / float(undb(spec.esn0_db))
    out = apply_channel(sent, fs, spec.channel, noise_power=n0)
    unit = np.sqrt(spec.sps)

    delays = np.array([p.delay_s for p in spec.channel.paths])
    gains = out.path_gains
    # Sampled on the strongest path at the start of the record: the lab knows the channel, and
    # leaves every other effect visible.
    main = int(np.argmax(np.abs(gains)))
    offset = round(delays[main] * fs + spec.channel.timing_offset)
    filtered = matched_filter(out.samples, taps)
    seen = filtered[taps.size - 1 + offset :: spec.sps][: spec.symbols]
    reference = symbols[: seen.size]
    ratio, gain = sinr(seen, reference)

    f = np.linspace(-fs / 2, fs / 2, 2001)
    response = np.exp(-2j * np.pi * f[:, None] * delays) @ gains
    weight = undb([p.power_db for p in spec.channel.paths])
    weight = weight / weight.sum()
    spread = float(np.sqrt(max(weight @ delays**2 - (weight @ delays) ** 2, 0)))
    views: dict[str, Any] = {
        "spectrum": psd_lines({"Sent": sent * unit, "Received": out.samples * unit}, fs, 2048),
        "waveform": time_lines({"Sent": sent * unit, "Received": out.samples * unit}, fs),
        "constellation": Points({"Received": seen, "Ideal": c.points}),
        "impulse": Lines(
            delays, {"Path gain": np.abs(gains)}, "Delay", "s", "Magnitude", shape="stem"
        ),
        "response": Lines(
            f, {"Channel": db(np.abs(response) ** 2)}, "Frequency", "Hz", "Gain", "dB"
        ),
    }
    if out.gains:
        t = np.arange(out.gains[0].size) / fs
        views["fading"] = Lines(
            t, {f"Path {i + 1}": db(np.abs(g) ** 2) for i, g in enumerate(out.gains[:4])},
            "Time", "s", "Path gain", "dB",
        )  # fmt: skip
    if spec.channel.fading != "none":
        k = spec.channel.k_factor
        r = np.abs(fading_gain(k, DRAWS, np.random.default_rng([spec.seed, 1])))
        density, edges = np.histogram(r, 60, (0, max(3.0, float(r.max()))), density=True)
        middle = (edges[1:] + edges[:-1]) / 2
        views["envelope"] = Lines(
            middle, {"Simulated": density, "Theory": _envelope_pdf(middle, k)},
            "Envelope", "", "Probability density",
        )  # fmt: skip
    if out.phase is not None:
        views["phase"] = Lines(
            np.arange(out.phase.size) / fs, {"Phase": np.rad2deg(out.phase)}, "Time", "s",
            "Phase", "°",
        )  # fmt: skip
    doppler = spec.channel.doppler_hz
    return views | {
        "readings": {
            "fs": fs,
            "signal_power_db": float(db(out.signal_power * spec.sps)),
            "noise_power_db": float(db(out.noise_power * spec.sps)) if out.noise_power else None,
            "sir_db": float(db(out.signal_power / out.interference_power))
            if out.interference_power
            else None,
            "sinr_db": float(db(ratio)),
            "evm": evm(seen / gain, reference) if gain else None,
            "delay_spread": spread,
            # Rules of thumb: correlation 0.5 (Rappaport, Wireless Communications, ch. 5).
            "coherence_bandwidth": 1 / (5 * spread) if spread else None,
            "coherence_time": 0.423 / doppler
            if doppler and spec.channel.fading != "none"
            else None,
            "draws": DRAWS if spec.channel.fading != "none" else None,
        }
    }
