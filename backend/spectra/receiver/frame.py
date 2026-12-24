"""Burst format shared by transmitter and receiver.

    | short training: 8 x 16 symbols | long training: 128 symbols | payload with pilots |

* The short part repeats, so its frequency offset can be measured before anything else is known.
* The long part does not repeat; it gives the exact start, the fine offset and the channel.
* One known pilot follows every `pilot_spacing` data symbols, for phase tracking.
"""

from dataclasses import dataclass
from functools import cached_property

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core import ParameterError
from ..modulation import LINEAR_SCHEMES, Constellation, get_constellation, rrc_taps, shape_pulses

SHORT_LENGTH, SHORT_REPEATS, LONG_LENGTH = 16, 8, 128
PREAMBLE_LENGTH = SHORT_LENGTH * SHORT_REPEATS + LONG_LENGTH
_SEQUENCE_SEED = 20_240_501  # part of the format: both sides must use the same value


def _qpsk_sequence(n: int, stream: int) -> NDArray[np.complex128]:
    k = np.random.default_rng([_SEQUENCE_SEED, stream]).integers(0, 4, n)
    return np.exp(1j * np.pi * (2 * k + 1) / 4)


def _preamble() -> NDArray[np.complex128]:
    n = np.arange(SHORT_LENGTH)
    short = np.exp(-1j * np.pi * n**2 / SHORT_LENGTH)  # Zadoff-Chu: flat spectrum and envelope
    return np.concatenate((np.tile(short, SHORT_REPEATS), _qpsk_sequence(LONG_LENGTH, 0)))


PREAMBLE = _preamble()
PREAMBLE.setflags(write=False)


class FrameConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)

    scheme: str = "qpsk"
    payload_symbols: int = Field(2000, ge=64, le=50_000)
    pilot_spacing: int = Field(16, ge=0, le=512, description="Data symbols per pilot; 0 = none")
    sps: int = Field(8, ge=4, le=32)
    rolloff: float = Field(0.25, ge=0.1, le=1)
    span: int = Field(16, ge=8, le=64)

    @model_validator(mode="after")
    def _check(self) -> "FrameConfig":
        if self.scheme not in LINEAR_SCHEMES:
            raise ParameterError(f"The receiver supports: {', '.join(LINEAR_SCHEMES)}.")
        if self.sps % 2:
            raise ParameterError("The receiver needs an even number of samples per symbol.")
        return self

    @property
    def constellation(self) -> Constellation:
        return get_constellation(self.scheme)

    @property
    def payload_bits(self) -> int:
        return self.payload_symbols * self.constellation.bits_per_symbol

    @cached_property
    def pilot_positions(self) -> NDArray[np.int64]:
        """Indices inside the payload section."""
        if not self.pilot_spacing:
            return np.zeros(0, np.int64)
        count = self.payload_symbols // self.pilot_spacing
        return np.arange(1, count + 1) * (self.pilot_spacing + 1) - 1

    @cached_property
    def pilots(self) -> NDArray[np.complex128]:
        return _qpsk_sequence(self.pilot_positions.size, 1)

    @property
    def section_length(self) -> int:
        """Payload section: data plus pilots."""
        return self.payload_symbols + self.pilot_positions.size

    @cached_property
    def data_mask(self) -> NDArray[np.bool_]:
        mask = np.ones(self.section_length, dtype=bool)
        mask[self.pilot_positions] = False
        return mask

    @cached_property
    def taps(self) -> NDArray[np.float64]:
        return rrc_taps(self.rolloff, self.sps, self.span)


@dataclass(frozen=True, slots=True)
class TxFrame:
    samples: NDArray[np.complex128]
    bits: NDArray[np.uint8]
    data_symbols: NDArray[np.complex128]


def transmit(bits: NDArray[np.uint8], cfg: FrameConfig, guard_symbols: int = 32) -> TxFrame:
    """One burst with silence of `guard_symbols` on both sides. Unit energy per symbol."""
    if bits.size != cfg.payload_bits:
        raise ParameterError(f"This frame carries {cfg.payload_bits} bits, not {bits.size}.")
    data = cfg.constellation.modulate(bits)
    section = np.empty(cfg.section_length, complex)
    section[cfg.data_mask] = data
    section[cfg.pilot_positions] = cfg.pilots
    x = shape_pulses(np.concatenate((PREAMBLE, section)), cfg.taps, cfg.sps)
    silence = np.zeros(guard_symbols * cfg.sps, complex)
    return TxFrame(np.concatenate((silence, x, silence)), bits, data)
