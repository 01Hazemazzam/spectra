"""One modulated signal, looked at from every side. No receiver synchronisation: phase, frequency
and timing errors show up in the constellation and the eye, as they should."""

from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..channels import ChannelSpec, apply_channel
from ..core import ParameterError, average_power, check_samples, db, undb
from ..metrics import ErrorCount, ber_awgn, bits_per_symbol, evm, evm_to_snr_db, ser_awgn
from ..modulation import (
    LINEAR_SCHEMES,
    SCHEMES,
    FskConfig,
    bits_to_labels,
    eye_traces,
    fsk_demodulate,
    fsk_modulate,
    get_constellation,
    labels_to_bits,
    matched_filter,
    random_bits,
    rrc_taps,
    shape_pulses,
)
from ..spectrum import occupied_bandwidth
from .views import Eye, Lines, Points, estimate, psd_lines, time_lines


class ModulationSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    scheme: str = "qpsk"
    symbols: int = Field(2000, ge=64, le=200_000)
    symbol_rate: float = Field(1e6, gt=0)
    sps: int = Field(8, ge=2, le=64)
    rolloff: float = Field(0.25, ge=0, le=1)
    span: int = Field(16, ge=4, le=64)
    fsk_h: float = Field(1.0, gt=0, le=8)
    fsk_coherent: bool = False
    ebn0_db: float | None = Field(15.0, ge=-20, le=100, description="None adds no noise")
    phase_deg: float = 0.0
    cfo_hz: float = 0.0
    timing_offset: float = Field(0.0, ge=0, lt=1, description="Share of a symbol")
    seed: int = Field(0, ge=0)

    @model_validator(mode="after")
    def _check(self) -> "ModulationSpec":
        if self.scheme not in SCHEMES:
            raise ParameterError(f"Unknown modulation. Use one of: {', '.join(SCHEMES)}.")
        if self.scheme in LINEAR_SCHEMES and self.span * self.sps % 2:
            raise ParameterError("Pulse length × samples per symbol must be even.")
        if self.scheme not in LINEAR_SCHEMES:
            self.fsk()
        check_samples((self.symbols + self.span) * self.sps, "This signal")
        return self

    @property
    def fs(self) -> float:
        return self.symbol_rate * self.sps

    def fsk(self) -> FskConfig:
        return FskConfig(
            order=int(self.scheme[0]), sps=self.sps, h=self.fsk_h, coherent=self.fsk_coherent
        )


def _frequency(x: np.ndarray, fs: float) -> np.ndarray:
    """Instantaneous frequency from the phase step between samples."""
    return np.angle(x[1:] * np.conj(x[:-1])) * fs / (2 * np.pi)


def run(spec: ModulationSpec) -> dict[str, Any]:
    linear = spec.scheme in LINEAR_SCHEMES
    k = bits_per_symbol(spec.scheme)
    bits = random_bits(spec.symbols * k, np.random.default_rng([spec.seed, 0]))
    labels = bits_to_labels(bits, k)
    fs, sps = spec.fs, spec.sps
    if linear:
        c, taps = get_constellation(spec.scheme), rrc_taps(spec.rolloff, sps, spec.span)
        sent = shape_pulses(c.points[labels], taps, sps)
    else:
        sent = fsk_modulate(labels, spec.fsk())
    channel = ChannelSpec(
        phase_deg=spec.phase_deg, cfo_hz=spec.cfo_hz, timing_offset=spec.timing_offset * sps,
        seed=spec.seed + 1,
    )  # fmt: skip
    n0 = 0.0 if spec.ebn0_db is None else 1 / (float(undb(spec.ebn0_db)) * k)  # Es = 1
    received = apply_channel(sent, fs, channel, noise_power=n0).samples
    unit = np.sqrt(sps)  # shown with an average power near 1 instead of 1/sps
    views: dict[str, Any] = {
        "waveform": time_lines({"Sent": sent * unit, "Received": received * unit}, fs),
        "spectrum": psd_lines({"Sent": sent * unit, "Received": received * unit}, fs, 2048),
    }
    readings: dict[str, Any] = {}
    if linear:
        filtered = matched_filter(received, taps)
        first = taps.size - 1
        symbols = filtered[first::sps][: spec.symbols]
        decided = c.decide(symbols)
        error = evm(symbols, c.points[labels])
        readings |= {"evm": error, "mer_db": evm_to_snr_db(error) if error > 0 else None}
        inside = filtered[first : first + spec.symbols * sps]
        x, rows = eye_traces(inside, sps, 0)
        views["received"] = Points({"Received": symbols})
        views["eye"] = Eye(x, {"I": rows.real, "Q": rows.imag})
        ideal = {
            "points": Points({"Ideal": c.points}),
            "labels": [format(i, f"0{k}b") for i in range(c.order)],
        }
    else:
        decided = fsk_demodulate(received[: spec.symbols * sps], spec.fsk())
        f = _frequency(received, fs)
        x, rows = eye_traces(f, sps, sps // 2)
        views["eye"] = Eye(x, {"Frequency": rows}, "Frequency", "Hz")
        views["frequency"] = Lines(
            np.arange(f.size) / fs, {"Sent": _frequency(sent, fs)[: f.size], "Received": f}
            if sent.size == received.size else {"Received": f},
            "Time", "s", "Frequency", "Hz",
        )  # fmt: skip
        ideal = None
    bit_count = ErrorCount(int(np.count_nonzero(labels_to_bits(decided, k) != bits)), bits.size)
    symbol_count = ErrorCount(int(np.count_nonzero(decided != labels)), labels.size)
    width = occupied_bandwidth(estimate(sent, fs, 2048))
    middle = sent[spec.span * sps : -spec.span * sps] if linear else sent
    middle = middle if middle.size else sent
    impaired = bool(spec.phase_deg or spec.cfo_hz or spec.timing_offset)
    noisy = spec.ebn0_db is not None
    coherent = spec.fsk_coherent
    readings |= {
        "bits_per_symbol": k,
        "bit_rate": spec.symbol_rate * k,
        "fs": fs,
        "occupied": width,
        "efficiency": spec.symbol_rate * k / width[0],
        "papr_db": float(db(np.max(np.abs(middle)) ** 2 / average_power(middle))),
        "ber": bit_count,
        "ber_interval": bit_count.interval(),
        "ser": symbol_count,
        "ser_interval": symbol_count.interval(),
        # The formulas hold for noise alone.
        "ber_theory": float(ber_awgn(spec.scheme, [spec.ebn0_db], coherent)[0])
        if noisy and not impaired
        else None,
        "ser_theory": float(ser_awgn(spec.scheme, [spec.ebn0_db], coherent)[0])
        if noisy and not impaired
        else None,
    }
    return views | {"ideal": ideal, "readings": readings}
