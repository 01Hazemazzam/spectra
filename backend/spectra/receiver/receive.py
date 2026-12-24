"""The receiver. It sees only samples, its configuration and the published frame format.

It is never given the transmitted bits, the true offsets, the delay or the channel.
"""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy import signal as ss

from ..channels import interpolate_at
from ..core import ParameterError
from ..metrics import evm
from .equalizer import ChannelEstimate, Equalizer, design_equalizer, equalize, estimate_channel
from .frame import PREAMBLE_LENGTH, FrameConfig
from .sync import (
    detect_burst,
    find_start,
    fine_cfo,
    track_phase_decisions,
    track_phase_pilots,
)
from .timing import gardner, oerder_meyr

_MARGIN = 64  # extra symbols on both sides for the equaliser


class ReceiverConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    frame: FrameConfig = Field(default_factory=FrameConfig)
    coarse_cfo: bool = True
    timing: Literal["preamble", "oerder-meyr", "gardner"] = "gardner"
    timing_bandwidth: float = Field(0.005, gt=0, le=0.05)
    fine_cfo: bool = True
    channel_taps: int = Field(8, ge=1, le=32)
    precursors: int = Field(3, ge=0, le=16)
    equalizer: Literal["none", "zf", "mmse"] = "mmse"
    equalizer_taps: int = Field(31, ge=1, le=127)
    phase: Literal["none", "pilots", "decisions"] = "pilots"
    phase_bandwidth: float = Field(0.01, gt=0, le=0.1)
    detection_threshold: float = Field(0.1, gt=0, lt=1)

    @model_validator(mode="after")
    def _check(self) -> "ReceiverConfig":
        if self.precursors >= self.channel_taps:
            raise ParameterError("The channel estimate needs more taps than precursors.")
        if self.phase == "pilots" and self.frame.pilot_positions.size < 2:
            raise ParameterError("Pilot phase tracking needs pilots in the frame.")
        return self


@dataclass(frozen=True, slots=True)
class RxResult:
    detected: bool
    detection_metric: float
    bits: NDArray[np.uint8] | None = None
    start_sample: float = 0.0
    sync_quality: float = 0.0
    cfo_coarse: float = 0.0
    """Hz."""
    cfo_fine: float = 0.0
    """Hz, on top of the coarse value."""
    matched: NDArray[np.complex128] | None = None
    """Matched-filter output at full rate, after coarse correction."""
    instants: NDArray[np.float64] | None = None
    """Sample position of every payload-section symbol in `matched`."""
    symbols_timed: NDArray[np.complex128] | None = None
    symbols_carrier: NDArray[np.complex128] | None = None
    symbols_equalized: NDArray[np.complex128] | None = None
    symbols: NDArray[np.complex128] | None = None
    """Final data symbols, pilots removed. The stages above still contain the pilots."""
    phase: NDArray[np.float64] | None = None
    channel: ChannelEstimate | None = None
    equalizer: Equalizer | None = None
    evm_decisions: float = float("nan")
    """Decision-directed EVM: optimistic when decisions are wrong."""

    @property
    def cfo(self) -> float:
        return self.cfo_coarse + self.cfo_fine


def receive(samples: NDArray[np.complex128], fs: float, cfg: ReceiverConfig) -> RxResult:
    frame, sps = cfg.frame, cfg.frame.sps
    if not np.iscomplexobj(samples):
        raise ParameterError("The receiver needs an I/Q signal.")

    # 1. Burst detection and coarse offset, before the matched filter (see ROADMAP, deviations).
    burst = detect_burst(samples, frame)
    if burst.metric < cfg.detection_threshold:
        return RxResult(False, burst.metric)
    coarse = burst.cfo if cfg.coarse_cfo else 0.0
    x = samples * np.exp(-2j * np.pi * coarse * np.arange(samples.size))

    # 2. Matched filter, centred: a symbol peaks where its pulse is centred in the input.
    y = ss.oaconvolve(x, frame.taps[::-1], mode="same")

    # 3. Timing recovery.
    start, quality = find_start(y, burst.start, frame)
    total = PREAMBLE_LENGTH + frame.section_length
    if cfg.timing == "gardner":
        inside = y[int(max(start, 0)) : int(start) + total * sps : sps]
        power = float(np.mean(np.abs(inside) ** 2)) if inside.size else 1.0
        loop = gardner(
            y, start, total + _MARGIN, sps, frame.taps, cfg.timing_bandwidth, max(power, 1e-30)
        )
        instants = np.concatenate((loop[0] - sps * np.arange(_MARGIN, 0, -1), loop))
    else:
        if cfg.timing == "oerder-meyr":
            begin = max(round(start), 0)
            offset = oerder_meyr(y[begin : begin + total * sps], sps)
            start = begin + (offset + sps / 2) % sps - sps / 2
        instants = start + sps * np.arange(-_MARGIN, total + _MARGIN, dtype=float)
    timed = interpolate_at(y, instants)

    # 4. Carrier synchronisation on the preamble.
    fine = 0.0
    if cfg.fine_cfo:
        fine = fine_cfo(timed[_MARGIN:], cfg.channel_taps, cfg.precursors)
    carrier = timed * np.exp(-2j * np.pi * fine * np.arange(-_MARGIN, timed.size - _MARGIN))

    # 5. Channel estimation, 6. equalisation.
    channel = estimate_channel(carrier[_MARGIN:], cfg.channel_taps, cfg.precursors)
    eq = design_equalizer(channel, cfg.equalizer, cfg.equalizer_taps)
    first = _MARGIN + PREAMBLE_LENGTH
    equalized = equalize(carrier, first, frame.section_length, eq)

    # 7. Remaining phase: residual offset and phase noise.
    phase = np.zeros(equalized.size)
    if cfg.phase == "pilots":
        phase = track_phase_pilots(equalized, frame.pilot_positions, frame.pilots)
    elif cfg.phase == "decisions":
        known = np.full(equalized.size, np.nan, complex)
        known[frame.pilot_positions] = frame.pilots
        phase = track_phase_decisions(equalized, frame.constellation, known, cfg.phase_bandwidth)

    # 8. Demodulation.
    data = (equalized * np.exp(-1j * phase))[frame.data_mask]
    c = frame.constellation
    decided = c.decide(data)
    section = slice(first, first + frame.section_length)
    return RxResult(
        detected=True,
        detection_metric=burst.metric,
        bits=c.demodulate(data),
        start_sample=start,
        sync_quality=quality,
        cfo_coarse=coarse * fs,
        cfo_fine=fine * fs / sps,
        matched=y,
        instants=instants[section],
        symbols_timed=timed[section],
        symbols_carrier=carrier[section],
        symbols_equalized=equalized,
        symbols=data,
        phase=phase,
        channel=channel,
        equalizer=eq,
        evm_decisions=evm(data, c.points[decided]),
    )
