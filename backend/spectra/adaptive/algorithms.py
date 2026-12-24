"""LMS, NLMS and RLS. Conventions: section 8 (y = wᴴu, e = d - y)."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy import ndimage

from ..core import ParameterError, average_power, db

MAX_ADAPTIVE_SAMPLES = 500_000


class AdaptiveConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    algorithm: Literal["lms", "nlms", "rls"] = "nlms"
    taps: int = Field(16, ge=1, le=512)
    mu: float = Field(0.1, gt=0, description="Step size, LMS and NLMS")
    forgetting: float = Field(0.999, gt=0.5, le=1, description="RLS")
    delta: float = Field(0.01, gt=0, description="RLS: P[0] = I/(delta·input power)")
    snapshots: int = Field(200, ge=2, le=2000, description="Stored weight vectors")

    @model_validator(mode="after")
    def _check(self) -> "AdaptiveConfig":
        if self.algorithm == "nlms" and self.mu >= 2:
            raise ParameterError("NLMS is unstable for a step size of 2 or more.")
        return self


@dataclass(frozen=True, slots=True)
class AdaptiveResult:
    output: NDArray
    error: NDArray
    weights: NDArray
    """Final weights."""
    history: NDArray
    """Weight vectors at `history_index`, one per row."""
    history_index: NDArray[np.int64]


def adapt(u: NDArray, d: NDArray, cfg: AdaptiveConfig) -> AdaptiveResult:
    """Adapt an FIR filter so that its output from `u` follows `d`."""
    if u.shape != d.shape:
        raise ParameterError("Input and desired signal have different lengths.")
    n = u.size
    if n > MAX_ADAPTIVE_SAMPLES:
        raise ParameterError(f"Adaptive filters accept up to {MAX_ADAPTIVE_SAMPLES:,} samples.")
    if n < cfg.taps:
        raise ParameterError("The signal is shorter than the filter.")
    power = average_power(u)
    if power == 0:
        raise ParameterError("The adaptive filter input is zero.")
    if cfg.algorithm == "lms" and cfg.mu * cfg.taps * power >= 2:
        raise ParameterError(
            f"LMS can diverge with this step size. Keep it below {2 / (cfg.taps * power):.3g} "
            "for this input (2 / (taps · input power))."
        )
    dtype = np.result_type(u, d, float)
    padded = np.concatenate((np.zeros(cfg.taps - 1, dtype), u.astype(dtype)))
    # Row i is [u[i], u[i-1], …]: a view, no copy.
    rows = np.lib.stride_tricks.sliding_window_view(padded, cfg.taps)[:, ::-1]
    index = np.unique(np.linspace(0, n - 1, cfg.snapshots).astype(np.int64))
    history = np.zeros((index.size, cfg.taps), dtype)
    y, e = np.zeros(n, dtype), np.zeros(n, dtype)
    w = np.zeros(cfg.taps, dtype)
    run = _rls if cfg.algorithm == "rls" else _lms
    slot, state = 0, None
    for start, stop in zip(np.concatenate(([0], index[:-1] + 1)), index + 1, strict=True):
        state = run(rows, d, y, e, w, start, stop, cfg, power, state)
        history[slot] = w
        slot += 1
    if not np.isfinite(e).all():
        raise ParameterError("The adaptive filter diverged. Use a smaller step size.")
    return AdaptiveResult(y, e, w, history, index)


def _lms(rows, d, y, e, w, start, stop, cfg, power, state):
    normalised = cfg.algorithm == "nlms"
    eps = 1e-6 * power * cfg.taps
    energy = np.einsum("ij,ij->i", rows[start:stop], rows[start:stop].conj()).real
    for i in range(start, stop):
        u = rows[i]
        y[i] = np.vdot(w, u)
        e[i] = d[i] - y[i]
        mu = cfg.mu / (eps + energy[i - start]) if normalised else cfg.mu
        w += (mu * np.conj(e[i])) * u
    return state


def _rls(rows, d, y, e, w, start, stop, cfg, power, state):
    p = np.eye(w.size, dtype=w.dtype) / (cfg.delta * power) if state is None else state
    lam = cfg.forgetting
    for i in range(start, stop):
        u = rows[i]
        pu = p @ u
        k = pu / (lam + np.vdot(u, pu).real)
        y[i] = np.vdot(w, u)
        e[i] = d[i] - y[i]
        w += k * np.conj(e[i])
        p = (p - np.outer(k, pu.conj())) / lam
        if i % 64 == 0:
            p = (p + p.conj().T) / 2  # rounding slowly breaks the symmetry
    return p


def smoothed_mse(error: NDArray, window: int = 100) -> NDArray[np.float64]:
    """Learning curve: running mean of |e|² over the last `window` samples."""
    e2 = error.real**2 + error.imag**2
    size = min(window, e2.size)
    return np.maximum(ndimage.uniform_filter1d(e2, size, origin=(size - 1) // 2), 0)


def misalignment_db(history: NDArray, target: NDArray) -> NDArray[np.float64]:
    """‖w - w_target‖² / ‖w_target‖² in dB for every stored weight vector."""
    return db(np.sum(np.abs(history - target) ** 2, axis=1) / np.sum(np.abs(target) ** 2))
