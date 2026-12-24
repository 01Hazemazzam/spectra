"""Features for blind modulation classification.

Known to the classifier: samples per symbol and roll-off. Unknown: gain, phase, timing and a small
carrier offset. Every feature is unaffected by gain and phase; the line features search over the
carrier offset.
"""

import numpy as np
from numpy.typing import NDArray

from ..channels import interpolate_at
from ..core import ParameterError
from ..modulation import matched_filter, rrc_taps
from ..receiver.timing import oerder_meyr

FEATURE_NAMES = (
    "envelope_std",
    "envelope_m4",
    "envelope_m6",
    "line_1",
    "line_2",
    "line_4",
    "line_8",
    "raw_envelope_cv",
    "frequency_std",
    "frequency_kurtosis",
)


def _line(z: NDArray[np.complex128], power: int) -> float:
    """Strength (0 … 1) of the strongest spectral line of z^power."""
    w = np.exp(1j * power * np.angle(z)) * np.minimum(np.abs(z), 2)
    return float(np.abs(np.fft.fft(w, 4 * w.size)).max() / np.sum(np.abs(w)))


def extract_features(x: NDArray[np.complex128], sps: int, rolloff: float) -> NDArray[np.float64]:
    if x.size < 64 * sps:
        raise ParameterError("Classification needs at least 64 symbols.")
    y = matched_filter(x, rrc_taps(rolloff, sps, 16))
    start = 16 * sps + oerder_meyr(y, sps)
    z = interpolate_at(y, np.arange(start, y.size - 16 * sps, sps))
    z = z / np.sqrt(np.mean(np.abs(z) ** 2))
    r = np.abs(z)
    raw = np.abs(x) ** 2
    # Phase steps over half a symbol, weighted by nothing else: FSK gives separate clusters.
    lag = max(1, sps // 2)
    f = np.angle(x[lag:] * x[:-lag].conj())
    f = f - np.median(f)
    spread = np.std(f)
    return np.array(
        [
            r.std(),
            np.mean(r**4),
            np.mean(r**6),
            *(_line(z, p) for p in (1, 2, 4, 8)),
            raw.std() / raw.mean(),
            spread,
            np.mean(f**4) / spread**4,
        ]
    )
