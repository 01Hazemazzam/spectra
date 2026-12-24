"""BER, SER and EVM against Eb/N0 with ideal synchronisation.

`waveform` mode runs bits → symbols → RRC → noise → matched filter → decision, sample by sample.
`symbol` mode skips the pulse. Both must give the same curve; the tests check that.
"""

from collections.abc import Callable
from concurrent.futures import Executor
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..channels import awgn, fading_gain
from ..core import ParameterError, average_power, undb
from ..metrics import ErrorCount, ber_awgn, ber_fading, bits_per_symbol, ser_awgn
from ..modulation import (
    SCHEMES,
    FskConfig,
    bits_to_labels,
    fsk_demodulate,
    fsk_modulate,
    get_constellation,
    labels_to_bits,
    matched_filter,
    random_bits,
    rrc_taps,
    shape_pulses,
)
from .runner import chunk_seed, run_points


class BerSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    scheme: str = "qpsk"
    ebn0_db: list[float] = Field(min_length=1, max_length=100)
    mode: Literal["waveform", "symbol"] = "waveform"
    fading: Literal["none", "rayleigh", "rician"] = "none"
    k_factor_db: float = 6.0
    sps: int = Field(8, ge=2, le=64)
    rolloff: float = Field(0.25, ge=0, le=1)
    span: int = Field(16, ge=4, le=64, description="RRC length in symbols")
    fsk_h: float = 1.0
    fsk_coherent: bool = False
    min_errors: int = Field(200, ge=1)
    max_bits: int = Field(2_000_000, ge=1000, le=1_000_000_000)
    chunk_symbols: int = Field(20_000, ge=100, le=1_000_000)
    seed: int = Field(0, ge=0)

    @model_validator(mode="after")
    def _check(self) -> "BerSpec":
        if self.scheme not in SCHEMES:
            raise ParameterError(f"Unknown modulation. Use one of: {', '.join(SCHEMES)}.")
        if self.fading != "none" and (self.mode != "symbol" or self.scheme.endswith("fsk")):
            raise ParameterError(
                "The ideal fading reference works at symbol rate with linear modulation. "
                "Use the Communication Receiver for fading waveforms."
            )
        if self.scheme.endswith("fsk"):
            self.fsk_config()
        return self

    @property
    def k_factor(self) -> float:
        return float(undb(self.k_factor_db)) if self.fading == "rician" else 0.0

    def fsk_config(self) -> FskConfig:
        return FskConfig(
            order=int(self.scheme[0]), sps=self.sps, h=self.fsk_h, coherent=self.fsk_coherent
        )


@dataclass(frozen=True, slots=True)
class _Tally:
    bits: ErrorCount
    symbols: ErrorCount
    error_energy: float = 0.0
    reference_energy: float = 0.0

    def __add__(self, other: "_Tally") -> "_Tally":
        return _Tally(
            self.bits + other.bits,
            self.symbols + other.symbols,
            self.error_energy + other.error_energy,
            self.reference_energy + other.reference_energy,
        )


@dataclass(frozen=True, slots=True)
class BerPoint:
    ebn0_db: float
    bits: ErrorCount
    symbols: ErrorCount
    evm: float | None
    """Data-aided RMS EVM as a ratio. None for FSK, and with fading: after the division by a random
    gain the mean squared error is infinite, so an average over the symbols never settles."""
    ber_theory: float
    ser_theory: float | None


def _chunk(spec: BerSpec, point: int, index: int) -> _Tally:
    rng = np.random.default_rng(chunk_seed(spec.seed, point, index))
    k = bits_per_symbol(spec.scheme)
    bits = random_bits(spec.chunk_symbols * k, rng)
    labels = bits_to_labels(bits, k)
    n0 = 1 / (float(undb(spec.ebn0_db[point])) * k)  # Es = 1
    if spec.scheme.endswith("fsk"):
        cfg = spec.fsk_config()
        decided = fsk_demodulate(awgn(fsk_modulate(labels, cfg), n0, rng), cfg)
        energy = (0.0, 0.0)
    else:
        c = get_constellation(spec.scheme)
        sent = c.points[labels]
        if spec.mode == "waveform":
            taps = rrc_taps(spec.rolloff, spec.sps, spec.span)
            received = matched_filter(awgn(shape_pulses(sent, taps, spec.sps), n0, rng), taps)
            received = received[taps.size - 1 :: spec.sps][: sent.size]
        elif spec.fading == "none":
            received = awgn(sent, n0, rng)
        else:
            h = fading_gain(spec.k_factor, sent.size, rng)
            received = awgn(h * sent, n0, rng) / h
        decided = c.decide(received)
        if spec.fading == "none":
            energy = (average_power(received - sent) * sent.size, average_power(sent) * sent.size)
        else:
            energy = (0.0, 0.0)
    # The bits of one symbol share its noise and its fade, so their errors come together.
    wrong = np.count_nonzero((labels_to_bits(decided, k) != bits).reshape(-1, k), axis=1)
    return _Tally(
        ErrorCount(int(wrong.sum()), bits.size, labels.size, int(wrong @ wrong)),
        ErrorCount(int(np.count_nonzero(decided != labels)), labels.size),
        *energy,
    )


def run_ber(
    spec: BerSpec,
    *,
    pool: Executor | None = None,
    lookahead: int = 1,
    on_update: Callable[[int, BerPoint, float], None] = lambda point, result, fraction: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> list[BerPoint]:
    """Each point stops at `min_errors` bit errors or `max_bits`, whichever comes first."""
    if spec.fading == "none":
        ber = ber_awgn(spec.scheme, spec.ebn0_db, spec.fsk_coherent)
        ser = ser_awgn(spec.scheme, spec.ebn0_db, spec.fsk_coherent)
    else:
        ber, ser = ber_fading(spec.scheme, spec.ebn0_db, spec.k_factor), None
    max_chunks = -(-spec.max_bits // (spec.chunk_symbols * bits_per_symbol(spec.scheme)))

    def point(i: int, t: _Tally) -> BerPoint:
        ratio = t.error_energy / t.reference_energy if t.reference_energy else None
        return BerPoint(
            spec.ebn0_db[i],
            t.bits,
            t.symbols,
            None if ratio is None else float(np.sqrt(ratio)),
            float(ber[i]),
            None if ser is None else float(ser[i]),
        )

    def update(i: int, t: _Tally, chunks: int) -> None:
        finished = max(chunks / max_chunks, min(t.bits.errors / spec.min_errors, 1.0))
        on_update(i, point(i, t), finished)

    tallies = run_points(
        _chunk, spec, len(spec.ebn0_db), lambda t: t.bits.errors >= spec.min_errors, max_chunks,
        pool=pool, lookahead=lookahead, on_update=update, cancelled=cancelled,
    )  # fmt: skip
    return [point(i, t) for i, t in enumerate(tallies)]
