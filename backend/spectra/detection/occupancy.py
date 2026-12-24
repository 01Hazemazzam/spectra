from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy import stats

from ..spectrum import Spectrogram
from .floor import adaptive_noise_floor


@dataclass(frozen=True, slots=True)
class OccupiedBand:
    low: float
    high: float
    duty: float
    """Largest share of time any bin of the band was active."""
    snr_db: float


@dataclass(frozen=True, slots=True)
class Occupancy:
    freqs: NDArray[np.float64]
    duty: NDArray[np.float64]
    """Share of time each bin was above the threshold, corrected for false alarms."""
    active: NDArray[np.bool_]
    """Shape (time, frequency)."""
    noise_psd: float
    threshold_psd: float
    bands: list[OccupiedBand]
    occupied_fraction: float
    """Share of the observed bandwidth covered by the bands."""


def occupancy(
    g: Spectrogram, pfa: float = 1e-3, min_duty: float = 0.05, merge_bins: int = 2
) -> Occupancy:
    """Per-bin duty cycle and list of occupied bands.

    Every time-frequency cell is one periodogram bin, so noise cells are exponential and the
    threshold is -ln(pfa) times the noise level.
    """
    noise, _ = adaptive_noise_floor(g.psd.ravel())
    threshold = noise * -np.log(pfa)
    active = g.psd > threshold
    raw = active.mean(axis=0)
    duty = np.clip((raw - pfa) / (1 - pfa), 0, 1)
    # A noise-only bin must not reach the limit by chance: 1e-6 per bin.
    frames = g.psd.shape[0]
    limit = max(min_duty, stats.binom.isf(1e-6, frames, pfa) / frames)
    bins = np.flatnonzero(raw > limit)
    width = g.freqs[1] - g.freqs[0]
    bands = []
    if bins.size:
        for group in np.split(bins, np.flatnonzero(np.diff(bins) > merge_bins) + 1):
            first, last = group[0], group[-1]
            cells = g.psd[:, first : last + 1]
            on = active[:, first : last + 1]
            level = cells[on].mean() / noise - 1
            bands.append(
                OccupiedBand(
                    float(g.freqs[first] - width / 2),
                    float(g.freqs[last] + width / 2),
                    float(duty[first : last + 1].max()),
                    float(10 * np.log10(level)),
                )
            )
    span = width * g.freqs.size
    return Occupancy(
        g.freqs, duty, active, noise, threshold, bands,
        float(sum(b.high - b.low for b in bands) / span),
    )  # fmt: skip
