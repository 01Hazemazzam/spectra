from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from .sync import training_matrix


@dataclass(frozen=True, slots=True)
class ChannelEstimate:
    taps: NDArray[np.complex128]
    """Symbol-spaced; index `precursors` is the on-time tap."""
    precursors: int
    noise_power: float
    """Per matched-filter output symbol."""


def estimate_channel(z: NDArray[np.complex128], taps: int, precursors: int) -> ChannelEstimate:
    """Least squares on the known preamble; `z` starts at the first preamble symbol."""
    a, rows = training_matrix(taps, precursors)
    h, *_ = np.linalg.lstsq(a, z[rows])
    residual = z[rows] - a @ h
    noise = float(np.sum(np.abs(residual) ** 2) / (rows.size - taps))
    return ChannelEstimate(h, precursors, noise)


@dataclass(frozen=True, slots=True)
class Equalizer:
    taps: NDArray[np.complex128]
    delay: int
    """Output k is the estimate of symbol k when the filter spans z[k+delay-n+1 … k+delay]."""
    sinr: float
    """Predicted from the channel estimate."""


def design_equalizer(
    channel: ChannelEstimate, kind: Literal["none", "zf", "mmse"], length: int
) -> Equalizer:
    """Linear symbol-spaced equaliser g with output Σ g[i]·z[k + delay - i].

    zf: least-squares inverse of the channel; ignores noise and can amplify it.
    mmse: smallest total error, then scaled so that the wanted symbol has gain 1 (unbiased).
    none: one complex gain on the strongest tap.
    """
    h, noise = channel.taps, channel.noise_power
    if kind == "none":
        i = int(np.argmax(np.abs(h)))
        g = np.array([1 / h[i]])
        return _finish(h, noise, g, i - channel.precursors, i)
    # Column n of the convolution matrix: total response for g = unit vector at n.
    matrix = np.zeros((h.size + length - 1, length), complex)
    for i in range(length):
        matrix[i : i + h.size, i] = h
    gram = matrix.conj().T @ matrix
    if kind == "mmse":
        gram = gram + noise * np.eye(length)
    else:
        gram = gram + 1e-10 * np.trace(gram).real / length * np.eye(length)
    solutions = np.linalg.solve(gram, matrix.conj().T)  # one column per target position
    error = 1 - np.einsum("ij,ji->i", matrix, solutions).real
    if kind == "zf":
        # Only positions that really invert the channel count; among them, the smallest total error.
        inverts = error <= max(1e-4, 2 * error.min())
        total = np.maximum(error, 0) + noise * np.sum(np.abs(solutions) ** 2, axis=0)
        error = np.where(inverts, total, np.inf)
    target = int(np.argmin(error))
    return _finish(h, noise, solutions[:, target], target - channel.precursors, target)


def _finish(h: NDArray, noise: float, g: NDArray, delay: int, target: int) -> Equalizer:
    total = np.convolve(h, g)
    g = g / total[target]
    total = total / total[target]
    leftover = np.sum(np.abs(total) ** 2) - 1 + noise * np.sum(np.abs(g) ** 2)
    return Equalizer(g, delay, float(1 / leftover) if leftover > 0 else float("inf"))


def equalize(z: NDArray[np.complex128], first: int, count: int, eq: Equalizer) -> NDArray:
    """Equalised symbols first … first+count-1; `z` must hold enough symbols on both sides."""
    index = first + np.arange(count)[:, None] + eq.delay - np.arange(eq.taps.size)
    valid = (index >= 0) & (index < z.size)
    return np.where(valid, z[np.clip(index, 0, z.size - 1)], 0) @ eq.taps
