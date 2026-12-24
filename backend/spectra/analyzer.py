"""Spectrum analyser measurement: from instrument settings to traces, waterfall and readings."""

from dataclasses import dataclass, field, replace

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .core import ParameterError, average_power, get_max_samples
from .scene import Scene, render
from .spectrum import (
    Peak,
    Spectrum,
    band_power,
    find_peaks,
    noise_floor,
    occupied_bandwidth,
    spectrogram,
    welch,
    zoom_band,
)

_FILTER_MARGIN = 64  # output samples used up by the decimation filter, at most


class AnalyzerSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    fft_size: int = Field(2048, ge=64, le=262_144)
    window: str = "hann"
    beta: float = Field(8.6, ge=0, le=50)
    overlap: float = Field(0.5, ge=0, le=0.95)
    averages: int = Field(16, ge=1, le=2000)
    detector: str = "mean"
    center: float | None = Field(None, description="Hz; None = middle of the band")
    span: float | None = Field(None, gt=0, description="Hz; None = whole band")
    peak_threshold_db: float = Field(12.0, ge=3, le=100)
    peak_excursion_db: float = Field(6.0, ge=0, le=60)
    max_peaks: int = Field(8, ge=0, le=50)
    occupied_fraction: float = Field(0.99, gt=0.1, lt=1)
    waterfall_rows: int = Field(1, ge=0, le=512)

    @property
    def hop(self) -> int:
        return max(1, self.fft_size - round(self.overlap * self.fft_size))

    @model_validator(mode="after")
    def _check(self) -> "AnalyzerSettings":
        if self.detector not in ("mean", "median", "max", "min"):
            raise ParameterError("The detector must be mean, median, max or min.")
        return self


@dataclass(frozen=True, slots=True)
class Measurement:
    spectrum: Spectrum
    freqs: NDArray[np.float64]
    """Absolute frequency of the bins, inside the displayed range."""
    visible: slice
    low: float
    high: float
    record_seconds: float
    total_power: float
    """Mean |x|² of the record, whole band."""
    span_power: float
    noise_psd: float | None = None
    peaks: list[Peak] = field(default_factory=list)
    occupied: tuple[float, float, float] | None = None
    waterfall: NDArray[np.float64] | None = None
    """Power per bin, rows in time order, columns like `freqs`."""


def _range(scene: Scene, s: AnalyzerSettings) -> tuple[float, float]:
    low, high = (-scene.fs / 2, scene.fs / 2) if scene.iq else (0.0, scene.fs / 2)
    if s.center is None and s.span is None:
        return low, high
    center = (low + high) / 2 if s.center is None else s.center
    if not low <= center <= high:
        raise ParameterError(f"The centre frequency must lie between {low:g} and {high:g} Hz.")
    span = high - low if s.span is None else s.span
    return max(low, center - span / 2), min(high, center + span / 2)


def _affordable_averages(s: AnalyzerSettings, factor: int) -> int:
    """Averages that fit in the sample limit. A narrow span needs a long record per average.

    `Measurement.spectrum.averages` tells how many were used; one that does not fit is an error.
    """
    room = get_max_samples() / max(factor, 1) - (_FILTER_MARGIN if factor >= 2 else 0)
    return max(1, min(s.averages, 1 + int((room - s.fft_size) // s.hop)))


def measure(scene: Scene, s: AnalyzerSettings, sweep: int = 0) -> Measurement:
    """One sweep. A narrow span is mixed down and decimated first, so the same FFT size resolves
    finer detail, as in a real analyser."""
    low, high = _range(scene, s)
    if high <= low:
        raise ParameterError("The frequency range is empty.")
    factor = int(scene.fs // (1.28 * (high - low)))
    averages = _affordable_averages(s, factor)
    needed = s.fft_size + s.hop * (averages - 1)
    centre = 0.0
    if factor >= 2:
        n = factor * (needed + _FILTER_MARGIN)
        raw = render(scene, n, sweep)
        centre = (low + high) / 2
        x, fs = zoom_band(raw.samples, scene.fs, centre, high - low)
        x = x[:needed]
    else:
        raw = render(scene, needed, sweep)
        x, fs = raw.samples, scene.fs
    spectrum = welch(x, fs, s.fft_size, s.overlap, None, s.window, s.beta, s.detector, averages)
    freqs = spectrum.freqs + centre
    first = int(np.searchsorted(freqs, low - spectrum.bin_width / 2))
    last = int(np.searchsorted(freqs, high + spectrum.bin_width / 2))
    visible = slice(first, last)
    if last - first < 3:
        raise ParameterError("The span is smaller than three frequency bins. Raise the FFT size.")

    noise = occupied = None
    peaks: list[Peak] = []
    if s.detector == "mean":
        shown = replace(
            spectrum,
            freqs=freqs[visible],
            power=spectrum.power[visible],
            psd=spectrum.psd[visible],
        )
        noise = noise_floor(shown)
        if s.max_peaks:
            peaks = find_peaks(shown, s.peak_threshold_db, s.max_peaks, s.peak_excursion_db)
        if np.max(shown.psd) > 4 * noise:
            occupied = occupied_bandwidth(shown, s.occupied_fraction, noise)
    waterfall = None
    if s.waterfall_rows:
        frames = spectrogram(x, fs, s.fft_size, s.overlap, None, s.window, s.beta).power
        groups = np.array_split(frames[:averages, visible], min(s.waterfall_rows, averages))
        waterfall = np.array([g.mean(axis=0) for g in groups])
    return Measurement(
        spectrum=spectrum,
        freqs=freqs[visible],
        visible=visible,
        low=low,
        high=high,
        record_seconds=len(raw) / scene.fs,
        total_power=average_power(raw.samples),
        span_power=band_power(spectrum, low - centre, high - centre),
        noise_psd=noise,
        peaks=peaks,
        occupied=occupied,
        waterfall=waterfall,
    )
