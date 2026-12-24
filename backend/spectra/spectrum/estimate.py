"""Spectral estimators. Scaling rules: CONVENTIONS section 3."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy import fft as sfft
from scipy import signal as ss

from ..core import ParameterError
from .windows import get_window

Detector = Literal["mean", "median", "max", "min"]
_CHUNK_SAMPLES = 2_000_000


def fft(x: NDArray, nfft: int | None = None) -> NDArray[np.complex128]:
    """Unscaled DFT, bins in the natural order 0 … nfft-1."""
    return sfft.fft(x, nfft)


def ifft(spectrum: NDArray, nfft: int | None = None) -> NDArray[np.complex128]:
    """Inverse DFT with the 1/N factor."""
    return sfft.ifft(spectrum, nfft)


@dataclass(frozen=True, slots=True)
class Spectrum:
    """One estimate in both scalings: `power` (unit², for tones) and `psd` (unit²/Hz, for noise)."""

    freqs: NDArray[np.float64]
    power: NDArray[np.float64]
    psd: NDArray[np.float64]
    fs: float
    nfft: int
    segment_length: int
    window: str
    beta: float
    two_sided: bool
    averages: int
    effective_averages: float
    detector: str

    @property
    def bin_width(self) -> float:
        return self.fs / self.nfft

    @property
    def enbw_hz(self) -> float:
        w = get_window(self.window, self.segment_length, beta=self.beta)
        return float(self.fs * np.sum(w**2) / np.sum(w) ** 2)


@dataclass(frozen=True, slots=True)
class Spectrogram:
    freqs: NDArray[np.float64]
    times: NDArray[np.float64]
    psd: NDArray[np.float64]
    """Shape (time, frequency), unit²/Hz."""
    power: NDArray[np.float64]
    two_sided: bool


def _check_segments(n: int, nperseg: int, overlap: float, nfft: int | None) -> tuple[int, int]:
    if nperseg < 8:
        raise ParameterError("The segment length must be at least 8 samples.")
    if nperseg > n:
        raise ParameterError(f"The segment length ({nperseg}) is longer than the signal ({n}).")
    if not 0 <= overlap < 1:
        raise ParameterError("The overlap must be at least 0 and below 1.")
    nfft = nperseg if nfft is None else nfft
    if nfft < nperseg:
        raise ParameterError("The FFT size cannot be smaller than the segment length.")
    return nfft, max(1, nperseg - round(overlap * nperseg))


def _axis(fs: float, nfft: int, two_sided: bool) -> NDArray[np.float64]:
    if two_sided:
        return np.fft.fftshift(np.fft.fftfreq(nfft, 1 / fs))
    return np.fft.rfftfreq(nfft, 1 / fs)


def _segments_power(frames: NDArray, w: NDArray, nfft: int, two_sided: bool) -> NDArray:
    """|DFT|² of each windowed frame, ordered like `_axis`, one-sided bins already doubled."""
    if two_sided:
        s = np.fft.fftshift(sfft.fft(frames * w, nfft, axis=-1), axes=-1)
        return s.real**2 + s.imag**2
    s = sfft.rfft(frames * w, nfft, axis=-1)
    p = s.real**2 + s.imag**2
    p[..., 1 : -1 if nfft % 2 == 0 else None] *= 2  # not DC, not Nyquist
    return p


def _effective_averages(w: NDArray, hop: int, count: int) -> float:
    """Number of independent periodograms with the same variance (Welch 1967)."""
    energy = np.sum(w**2)
    factor = 1.0
    for m in range(1, count):
        lag = m * hop
        if lag >= w.size:
            break
        rho = (np.dot(w[lag:], w[: w.size - lag]) / energy) ** 2
        factor += 2 * (1 - m / count) * rho
    return count / factor


def welch(
    x: NDArray,
    fs: float,
    nperseg: int = 1024,
    overlap: float = 0.5,
    nfft: int | None = None,
    window: str = "hann",
    beta: float = 8.6,
    detector: Detector = "mean",
    max_averages: int | None = None,
) -> Spectrum:
    """Averaged periodogram. Memory stays bounded for long signals."""
    nfft, hop = _check_segments(x.size, nperseg, overlap, nfft)
    two_sided = np.iscomplexobj(x)
    w = get_window(window, nperseg, beta=beta)
    frames = np.lib.stride_tricks.sliding_window_view(x, nperseg)[::hop]
    if max_averages is not None:
        if max_averages < 1:
            raise ParameterError("The number of averages must be at least 1.")
        frames = frames[:max_averages]
    count = frames.shape[0]
    per_chunk = max(1, _CHUNK_SAMPLES // nfft)
    chunks = (
        _segments_power(frames[i : i + per_chunk], w, nfft, two_sided)
        for i in range(0, count, per_chunk)
    )
    match detector:
        case "mean":
            raw = sum(c.sum(axis=0) for c in chunks) / count
        case "max":
            raw = np.maximum.reduce([c.max(axis=0) for c in chunks])
        case "min":
            raw = np.minimum.reduce([c.min(axis=0) for c in chunks])
        case "median":
            raw = np.median(np.concatenate(list(chunks)), axis=0)
        case _:
            raise ParameterError(f"Unknown detector '{detector}'.")
    return Spectrum(
        freqs=_axis(fs, nfft, two_sided),
        power=raw / np.sum(w) ** 2,
        psd=raw / (fs * np.sum(w**2)),
        fs=fs,
        nfft=nfft,
        segment_length=nperseg,
        window=window,
        beta=beta,
        two_sided=two_sided,
        averages=count,
        effective_averages=_effective_averages(w, hop, count),
        detector=detector,
    )


def periodogram(
    x: NDArray, fs: float, nfft: int | None = None, window: str = "rectangular", beta: float = 8.6
) -> Spectrum:
    """Single windowed FFT over the whole record."""
    return welch(x, fs, x.size, 0.0, nfft, window, beta)


def stft(
    x: NDArray,
    fs: float,
    nperseg: int = 512,
    overlap: float = 0.5,
    nfft: int | None = None,
    window: str = "hann",
    beta: float = 8.6,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.complex128]]:
    """Complex, unscaled STFT: (freqs, segment-centre times, frames as rows)."""
    nfft, hop = _check_segments(x.size, nperseg, overlap, nfft)
    two_sided = np.iscomplexobj(x)
    w = get_window(window, nperseg, beta=beta)
    frames = np.lib.stride_tricks.sliding_window_view(x, nperseg)[::hop] * w
    if two_sided:
        s = np.fft.fftshift(sfft.fft(frames, nfft, axis=-1), axes=-1)
    else:
        s = sfft.rfft(frames, nfft, axis=-1)
    times = (np.arange(frames.shape[0]) * hop + nperseg / 2) / fs
    return _axis(fs, nfft, two_sided), times, s


def istft(
    s: NDArray[np.complex128],
    nperseg: int,
    overlap: float = 0.5,
    nfft: int | None = None,
    window: str = "hann",
    beta: float = 8.6,
    two_sided: bool = True,
) -> NDArray:
    """Weighted overlap-add inverse of `stft`. Samples no window covers come back as zero."""
    nfft, hop = _check_segments(nperseg, nperseg, overlap, nfft)
    w = get_window(window, nperseg, beta=beta)
    if two_sided:
        frames = sfft.ifft(np.fft.ifftshift(s, axes=-1), nfft, axis=-1)[:, :nperseg]
    else:
        frames = sfft.irfft(s, nfft, axis=-1)[:, :nperseg]
    n = (s.shape[0] - 1) * hop + nperseg
    out = np.zeros(n, dtype=frames.dtype)
    norm = np.zeros(n)
    for i, frame in enumerate(frames):
        out[i * hop : i * hop + nperseg] += frame * w
        norm[i * hop : i * hop + nperseg] += w**2
    covered = norm > 1e-10 * norm.max()
    out[covered] /= norm[covered]
    out[~covered] = 0
    return out


def spectrogram(
    x: NDArray,
    fs: float,
    nperseg: int = 512,
    overlap: float = 0.5,
    nfft: int | None = None,
    window: str = "hann",
    beta: float = 8.6,
) -> Spectrogram:
    nfft, hop = _check_segments(x.size, nperseg, overlap, nfft)
    two_sided = np.iscomplexobj(x)
    w = get_window(window, nperseg, beta=beta)
    frames = np.lib.stride_tricks.sliding_window_view(x, nperseg)[::hop]
    raw = _segments_power(frames, w, nfft, two_sided)
    return Spectrogram(
        freqs=_axis(fs, nfft, two_sided),
        times=(np.arange(frames.shape[0]) * hop + nperseg / 2) / fs,
        psd=raw / (fs * np.sum(w**2)),
        power=raw / np.sum(w) ** 2,
        two_sided=two_sided,
    )


def zoom_band(
    x: NDArray, fs: float, center: float, span: float
) -> tuple[NDArray[np.complex128], float]:
    """Mix `center` to 0 Hz, low-pass and decimate, so a given FFT size resolves finer detail.

    The band `center ± span/2` is flat within 0.1 dB and aliases are at least 80 dB down.
    Real input: only the positive-frequency half is kept, so tone power reads A²/4, and the result
    is multiplied by √2 to restore the one-sided reading A²/2.
    """
    if span <= 0:
        raise ParameterError("The span must be positive.")
    factor = int(fs // (1.28 * span))
    y = x * np.exp(-2j * np.pi * center / fs * np.arange(x.size))
    if not np.iscomplexobj(x):
        y = y * np.sqrt(2)
    if factor < 2:
        return y, fs
    fs_out = fs / factor
    # Aliases that fold back inside the span start at fs_out - span/2.
    transition = fs_out - span
    taps, beta = ss.kaiserord(85, transition / (fs / 2))
    taps |= 1
    h = ss.firwin(taps, fs_out / 2, window=("kaiser", beta), fs=fs)
    if x.size < 2 * taps:
        raise ParameterError(
            f"This span needs at least {2 * taps:,} samples; the signal has {x.size:,}."
        )
    # Keep only outputs where the filter was completely inside the signal.
    return ss.upfirdn(h, y, 1, factor)[
        -(-(taps - 1) // factor) : (x.size - 1) // factor + 1
    ], fs_out
