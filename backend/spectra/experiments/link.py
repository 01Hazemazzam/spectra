"""End-to-end link: bits → frame → channel → receiver → bits. Errors are counted here, outside the
receiver, by comparing with the transmitted bits."""

from collections.abc import Callable
from concurrent.futures import Executor
from dataclasses import dataclass

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from ..channels import ChannelOutput, ChannelSpec, apply_channel
from ..core import undb
from ..metrics import ErrorCount, ber_awgn, count_bit_errors, count_symbol_errors, evm, sinr
from ..modulation import bits_to_labels, random_bits
from ..receiver import FrameConfig, ReceiverConfig, RxResult, TxFrame, receive, transmit
from .runner import chunk_seed, run_points


class LinkSpec(BaseModel):
    """`channel.snr_db` is ignored: noise is set by Eb/N0 of the payload symbols. Preamble and
    pilot energy is not charged to the bits."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    symbol_rate: float = Field(1e6, gt=0)
    receiver: ReceiverConfig = Field(default_factory=ReceiverConfig)
    channel: ChannelSpec = Field(default_factory=ChannelSpec)
    ebn0_db: float | None = Field(10.0, description="None switches the noise off")
    guard_symbols: int = Field(32, ge=0, le=1000)
    seed: int = Field(0, ge=0)

    @property
    def frame(self) -> FrameConfig:
        return self.receiver.frame

    @property
    def fs(self) -> float:
        return self.symbol_rate * self.frame.sps


@dataclass(frozen=True, slots=True)
class LinkResult:
    sent: TxFrame
    channel: ChannelOutput
    received: RxResult
    bits: ErrorCount
    symbols: ErrorCount
    evm: float
    """Data-aided."""
    sinr: float


def _run(spec: LinkSpec, seed: np.random.SeedSequence, ebn0_db: float | None) -> LinkResult:
    bit_seed, channel_seed = seed.spawn(2)
    frame = spec.frame
    sent = transmit(random_bits(frame.payload_bits, np.random.default_rng(bit_seed)), frame,
                    spec.guard_symbols)  # fmt: skip
    k = frame.constellation.bits_per_symbol
    n0 = 0.0 if ebn0_db is None else 1 / (float(undb(ebn0_db)) * k)
    channel = spec.channel.model_copy(
        update={"seed": int(channel_seed.generate_state(1)[0]), "snr_db": None}
    )
    out = apply_channel(sent.samples, spec.fs, channel, noise_power=n0)
    rx = receive(out.samples, spec.fs, spec.receiver)
    labels = bits_to_labels(sent.bits, k)
    if not rx.detected:
        # A missed burst delivers nothing: count half of the bits as wrong, as guessing would.
        return LinkResult(sent, out, rx, ErrorCount(sent.bits.size // 2, sent.bits.size),
                          ErrorCount(labels.size, labels.size), float("nan"), 0.0)  # fmt: skip
    return LinkResult(
        sent,
        out,
        rx,
        count_bit_errors(sent.bits, rx.bits),
        count_symbol_errors(labels, bits_to_labels(rx.bits, k)),
        evm(rx.symbols, sent.data_symbols),
        sinr(rx.symbols, sent.data_symbols)[0],
    )


def run_link(spec: LinkSpec) -> LinkResult:
    return _run(spec, np.random.SeedSequence(spec.seed), spec.ebn0_db)


class LinkBerSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    link: LinkSpec = Field(default_factory=LinkSpec)
    ebn0_db: list[float] = Field(min_length=1, max_length=100)
    min_errors: int = Field(200, ge=1)
    min_frames: int = Field(20, ge=1, le=100_000)
    """Errors in one frame go together, so the interval needs several frames."""
    max_frames: int = Field(100, ge=1, le=100_000)


@dataclass(frozen=True, slots=True)
class _Tally:
    bits: ErrorCount
    symbols: ErrorCount
    frames: int
    missed: int
    frame_errors: int
    error_power: float

    def __add__(self, o: "_Tally") -> "_Tally":
        return _Tally(
            self.bits + o.bits, self.symbols + o.symbols, self.frames + o.frames,
            self.missed + o.missed, self.frame_errors + o.frame_errors,
            self.error_power + o.error_power,
        )  # fmt: skip


@dataclass(frozen=True, slots=True)
class LinkPoint:
    ebn0_db: float
    bits: ErrorCount
    symbols: ErrorCount
    frames: int
    missed: int
    frame_errors: int
    evm: float
    """Data-aided, over detected frames."""
    ber_awgn_theory: float


def _chunk(spec: LinkBerSpec, point: int, index: int) -> _Tally:
    r = _run(spec.link, chunk_seed(spec.link.seed, point, index), spec.ebn0_db[point])
    found = r.received.detected
    return _Tally(
        r.bits.as_group(), r.symbols.as_group(), 1, int(not found), int(r.bits.errors > 0),
        r.evm**2 if found else 0.0,
    )  # fmt: skip


def run_link_ber(
    spec: LinkBerSpec,
    *,
    pool: Executor | None = None,
    lookahead: int = 1,
    on_update: Callable[[int, LinkPoint, float], None] = lambda point, result, fraction: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> list[LinkPoint]:
    """BER against Eb/N0 with every synchronisation step running on its own estimates."""
    theory = ber_awgn(spec.link.frame.scheme, spec.ebn0_db)

    def point(i: int, t: _Tally) -> LinkPoint:
        found = t.frames - t.missed
        return LinkPoint(
            spec.ebn0_db[i], t.bits, t.symbols, t.frames, t.missed, t.frame_errors,
            float(np.sqrt(t.error_power / found)) if found else float("nan"), float(theory[i]),
        )  # fmt: skip

    def update(i: int, t: _Tally, chunks: int) -> None:
        wanted = min(t.bits.errors / spec.min_errors, t.frames / spec.min_frames, 1.0)
        finished = max(chunks / spec.max_frames, wanted)
        on_update(i, point(i, t), finished)

    tallies = run_points(
        _chunk, spec, len(spec.ebn0_db),
        lambda t: t.bits.errors >= spec.min_errors and t.frames >= spec.min_frames,
        spec.max_frames, pool=pool, lookahead=lookahead, on_update=update, cancelled=cancelled,
    )  # fmt: skip
    return [point(i, t) for i, t in enumerate(tallies)]


__all__: list[str] = [
    "LinkBerSpec", "LinkPoint", "LinkResult", "LinkSpec", "run_link", "run_link_ber",
]  # fmt: skip
