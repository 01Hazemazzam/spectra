"""What a plot needs: data with names and units. The API thins it out for display, or writes all of
it to CSV."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from ..core import db
from ..spectrum import Spectrum, welch


@dataclass(frozen=True, slots=True)
class Lines:
    x: NDArray
    series: dict[str, NDArray]
    x_name: str
    x_unit: str
    y_name: str
    y_unit: str = ""
    shape: Literal["line", "stem"] = "line"


@dataclass(frozen=True, slots=True)
class Points:
    """Scatter in the complex plane."""

    series: dict[str, NDArray[np.complex128]]
    name: str = "Symbols"


@dataclass(frozen=True, slots=True)
class Eye:
    """Overlaid traces, one per row, against time in symbols."""

    x: NDArray[np.float64]
    series: dict[str, NDArray[np.float64]]
    y_name: str = "Amplitude"
    y_unit: str = ""


def estimate(x: NDArray, fs: float, resolution: int = 1024) -> Spectrum:
    """PSD with as many averages as the record allows at a useful resolution."""
    return welch(x, fs, max(16, min(resolution, x.size // 4)), 0.5, window="hann")


def psd_lines(signals: dict[str, NDArray], fs: float, resolution: int = 1024) -> Lines:
    """All signals on one frequency axis, so they need the same length class: the shortest rules."""
    size = max(16, min(resolution, min(x.size for x in signals.values()) // 4))
    spectra = {k: welch(x, fs, size, 0.5, window="hann") for k, x in signals.items()}
    first = next(iter(spectra.values()))
    return Lines(
        first.freqs, {k: db(s.psd) for k, s in spectra.items()}, "Frequency", "Hz",
        "Power density", "dB/Hz",
    )  # fmt: skip


def time_lines(signals: dict[str, NDArray], fs: float, name: str = "Amplitude") -> Lines:
    """Complex signals become two series, I and Q."""
    size = max(x.size for x in signals.values())
    series = {}
    for key, x in signals.items():
        full = np.concatenate((x, np.full(size - x.size, np.nan))) if x.size < size else x
        label = f"{key} " if key else ""
        if np.iscomplexobj(x):
            series[f"{label}I"], series[f"{label}Q"] = full.real, full.imag
        else:
            series[key or name] = full
    return Lines(np.arange(size) / fs, series, "Time", "s", name)
