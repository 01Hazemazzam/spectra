from dataclasses import dataclass, field
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .errors import ParameterError

DB_FLOOR = -300.0


def average_power(x: ArrayLike) -> float:
    x = np.asarray(x)
    return float(np.mean(x.real**2 + x.imag**2)) if x.size else 0.0


def db(power: ArrayLike) -> NDArray[np.float64]:
    """10*log10(power), limited at -300 dB so that zeros stay finite."""
    p = np.asarray(power, dtype=float)
    return 10.0 * np.log10(np.maximum(p, 10.0 ** (DB_FLOOR / 10.0)))


def undb(value_db: ArrayLike) -> NDArray[np.float64]:
    return np.power(10.0, np.asarray(value_db, dtype=float) / 10.0)


@dataclass(frozen=True, slots=True)
class Signal:
    """Uniformly sampled signal, real (float64) or complex baseband (complex128)."""

    samples: NDArray[Any]
    fs: float
    label: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        x = np.asarray(self.samples)
        if x.ndim != 1 or x.size == 0:
            raise ParameterError("A signal must be a non-empty one-dimensional array.")
        x = x.astype(np.complex128 if np.iscomplexobj(x) else np.float64, copy=False)
        if not np.all(np.isfinite(x)):
            raise ParameterError("The signal contains NaN or infinite values.")
        if not (np.isfinite(self.fs) and self.fs > 0):
            raise ParameterError("The sampling frequency must be positive.")
        object.__setattr__(self, "samples", x)
        object.__setattr__(self, "fs", float(self.fs))

    def __len__(self) -> int:
        return int(self.samples.size)

    @property
    def is_complex(self) -> bool:
        return np.iscomplexobj(self.samples)

    @property
    def duration(self) -> float:
        return len(self) / self.fs

    @property
    def time(self) -> NDArray[np.float64]:
        return np.arange(len(self)) / self.fs

    @property
    def power(self) -> float:
        return average_power(self.samples)
