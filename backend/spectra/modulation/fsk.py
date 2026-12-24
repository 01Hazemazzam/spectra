"""Orthogonal FSK with rectangular pulses. Tones are sampled at mid-sample instants, so that
h = 0.5 is exactly orthogonal for coherent detection."""

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core import ParameterError
from .constellation import gray


class FskConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    order: int = Field(2, description="2 or 4 tones")
    sps: int = Field(8, ge=2, le=4096)
    h: float = Field(1.0, gt=0, le=8, description="Tone spacing over symbol rate")
    coherent: bool = Field(False, description="Coherent detection; the phase restarts per symbol")

    @model_validator(mode="after")
    def _check(self) -> "FskConfig":
        if self.order not in (2, 4):
            raise ParameterError("FSK supports 2 or 4 tones.")
        if not self.coherent and self.h != round(self.h):
            raise ParameterError("Non-coherent detection needs an integer h for orthogonal tones.")
        if self.coherent and 2 * self.h != round(2 * self.h):
            raise ParameterError("Coherent detection needs h in steps of 0.5 for orthogonal tones.")
        if self.order * self.h >= self.sps:
            raise ParameterError(
                "The tones do not fit in the sampled band. Raise the samples per symbol above "
                f"{self.order * self.h:g}."
            )
        return self

    @property
    def tones(self) -> NDArray[np.float64]:
        """Cycles per sample, indexed by label."""
        f = np.empty(self.order)
        k = np.arange(self.order)
        f[gray(k)] = (2 * k - self.order + 1) * self.h / (2 * self.sps)
        return f


def fsk_modulate(labels: NDArray[np.int64], cfg: FskConfig) -> NDArray[np.complex128]:
    f = cfg.tones[labels]
    if cfg.coherent:
        phase = f[:, None] * (np.arange(cfg.sps) + 0.5)
        return np.exp(2j * np.pi * phase).ravel() / np.sqrt(cfg.sps)
    per_sample = np.repeat(f, cfg.sps)
    phase = np.cumsum(per_sample) - per_sample / 2
    return np.exp(2j * np.pi * phase) / np.sqrt(cfg.sps)


def fsk_demodulate(x: NDArray[np.complex128], cfg: FskConfig) -> NDArray[np.int64]:
    """Bank of correlators, one per tone, on symbol-aligned samples. Returns labels."""
    n = x.size // cfg.sps
    blocks = x[: n * cfg.sps].reshape(n, cfg.sps)
    reference = np.exp(-2j * np.pi * np.outer(np.arange(cfg.sps) + 0.5, cfg.tones))
    out = blocks @ reference
    return np.argmax(out.real if cfg.coherent else np.abs(out), axis=1)
