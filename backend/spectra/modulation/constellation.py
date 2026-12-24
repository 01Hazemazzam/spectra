"""Gray-coded, unit-energy constellations (CONVENTIONS section 5)."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from numpy.typing import NDArray

from ..core import ParameterError, make_rng

LINEAR_SCHEMES = ("bpsk", "qpsk", "8psk", "16qam", "64qam", "2ask", "4ask")
SCHEMES = (*LINEAR_SCHEMES, "2fsk", "4fsk")
_QAM_ORDER = {"bpsk": 2, "qpsk": 4, "16qam": 16, "64qam": 64}


def gray(k: NDArray[np.int64]) -> NDArray[np.int64]:
    return k ^ (k >> 1)


def random_bits(n: int, seed=None) -> NDArray[np.uint8]:
    return make_rng(seed).integers(0, 2, n, dtype=np.uint8)


def bits_to_labels(bits: NDArray[np.uint8], bits_per_symbol: int) -> NDArray[np.int64]:
    """Group bits into integers, most significant bit first."""
    if bits.size % bits_per_symbol:
        raise ParameterError(
            f"{bits.size} bits do not fill whole symbols of {bits_per_symbol} bits."
        )
    groups = bits.reshape(-1, bits_per_symbol).astype(np.int64)
    return groups @ (1 << np.arange(bits_per_symbol - 1, -1, -1))


def labels_to_bits(labels: NDArray[np.int64], bits_per_symbol: int) -> NDArray[np.uint8]:
    shifts = np.arange(bits_per_symbol - 1, -1, -1)
    return ((labels[:, None] >> shifts) & 1).astype(np.uint8).ravel()


@dataclass(frozen=True, slots=True)
class Constellation:
    name: str
    points: NDArray[np.complex128]
    """Indexed by label: the symbol for bits b is points[int(b)]."""
    axis_levels: int
    scale: float
    """Half the distance between neighbouring levels (QAM), or the level step (ASK)."""

    @property
    def order(self) -> int:
        return self.points.size

    @property
    def bits_per_symbol(self) -> int:
        return int(np.log2(self.points.size))

    def modulate(self, bits: NDArray[np.uint8]) -> NDArray[np.complex128]:
        return self.points[bits_to_labels(bits, self.bits_per_symbol)]

    def decide(self, symbols: NDArray[np.complex128]) -> NDArray[np.int64]:
        """Labels of the nearest points (maximum likelihood on AWGN)."""
        if self.name == "8psk":
            return gray(np.round(np.angle(symbols) * 4 / np.pi).astype(np.int64) % 8)
        if self.name.endswith("ask"):
            k = np.round(symbols.real / self.scale)
            return gray(np.clip(k, 0, self.order - 1).astype(np.int64))
        i_label = self._decide_axis(symbols.real)
        if self.name == "bpsk":
            return i_label
        return (i_label << (self.bits_per_symbol // 2)) | self._decide_axis(symbols.imag)

    def _decide_axis(self, x: NDArray[np.float64]) -> NDArray[np.int64]:
        k = np.round((self.axis_levels - 1 - x / self.scale) / 2)
        return gray(np.clip(k, 0, self.axis_levels - 1).astype(np.int64))

    def demodulate(self, symbols: NDArray[np.complex128]) -> NDArray[np.uint8]:
        return labels_to_bits(self.decide(symbols), self.bits_per_symbol)


@lru_cache
def get_constellation(name: str) -> Constellation:
    if name in _QAM_ORDER:
        order = _QAM_ORDER[name]
        levels = 2 if name == "bpsk" else round(np.sqrt(order))
        k = np.arange(levels)
        axis = np.empty(levels)
        axis[gray(k)] = levels - 1 - 2 * k
        points = axis.astype(complex) if name == "bpsk" else (axis[:, None] + 1j * axis).ravel()
        step = 1.0
    elif name == "8psk":
        k, levels, step = np.arange(8), 8, 1.0
        points = np.empty(8, complex)
        points[gray(k)] = np.exp(2j * np.pi * k / 8)
    elif name in ("2ask", "4ask"):
        levels, step = int(name[0]), 1.0
        k = np.arange(levels)
        points = np.empty(levels, complex)
        points[gray(k)] = k
    else:
        raise ParameterError(f"'{name}' has no constellation. Use: {', '.join(LINEAR_SCHEMES)}.")
    norm = np.sqrt(np.mean(np.abs(points) ** 2))
    points = points / norm
    points.setflags(write=False)
    return Constellation(name, points, levels, step / norm)
