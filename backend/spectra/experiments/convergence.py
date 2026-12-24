"""Learning curves of adaptive filters, averaged over independent runs.

System identification: every algorithm adapts to the output of the same unknown FIR system, driven
by the same white or coloured input, with the same measurement noise. The excess error and the
misalignment are therefore directly comparable.
"""

from collections.abc import Callable
from concurrent.futures import Executor
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy import signal as ss

from ..adaptive import AdaptiveConfig, adapt
from ..core import ParameterError, db, undb
from ..signals import gaussian_noise
from .runner import chunk_seed, run_points


class ConvergenceSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    filters: list[AdaptiveConfig] = Field(
        default_factory=lambda: [
            AdaptiveConfig(algorithm="lms", mu=0.01),
            AdaptiveConfig(algorithm="nlms", mu=0.5),
            AdaptiveConfig(algorithm="rls", forgetting=0.999),
        ],
        min_length=1,
        max_length=6,
    )
    samples: int = Field(2000, ge=100, le=50_000)
    runs: int = Field(50, ge=1, le=5000)
    snr_db: float = Field(30.0, ge=-20, le=120, description="System output over measurement noise")
    colour: float = Field(0.0, ge=0, le=0.99, description="Pole of the input: 0 is white noise")
    seed: int = Field(0, ge=0)

    @model_validator(mode="after")
    def _check(self) -> "ConvergenceSpec":
        if len({f.taps for f in self.filters}) != 1:
            raise ParameterError("Give all filters the same number of taps to compare them.")
        if len({f.snapshots for f in self.filters}) != 1:
            raise ParameterError("Give all filters the same number of stored weight vectors.")
        if self.samples < 2 * self.filters[0].taps:
            raise ParameterError("Use at least twice as many samples as taps.")
        return self


@dataclass(frozen=True, slots=True)
class _Tally:
    squared_error: NDArray[np.float64]
    """Sum over runs of |e - noise|², per filter and sample."""
    misalignment: NDArray[np.float64]
    runs: int

    def __add__(self, o: "_Tally") -> "_Tally":
        return _Tally(
            self.squared_error + o.squared_error, self.misalignment + o.misalignment,
            self.runs + o.runs,
        )  # fmt: skip


@dataclass(frozen=True, slots=True)
class ConvergenceCurve:
    algorithm: str
    label: str
    excess_mse_db: NDArray[np.float64]
    """Error beyond the measurement noise, relative to the output of the unknown system."""
    misalignment_db: NDArray[np.float64]
    settled_db: float
    """Mean misalignment over the last tenth."""
    settling_sample: int | None
    """First sample within 3 dB of the settled misalignment."""


@dataclass(frozen=True, slots=True)
class ConvergenceResult:
    sample: NDArray[np.int64]
    history_sample: NDArray[np.int64]
    curves: list[ConvergenceCurve]
    runs: int


def _chunk(spec: ConvergenceSpec, _point: int, index: int) -> _Tally:
    rng = np.random.default_rng(chunk_seed(spec.seed, 0, index))
    taps, n = spec.filters[0].taps, spec.samples
    h = gaussian_noise(taps, 1.0, True, rng)
    h /= np.linalg.norm(h)
    # Stationary first-order process with unit power: run it in for a while and drop the start.
    warm = 200 if spec.colour else 0
    u = gaussian_noise(n + warm, 1 - spec.colour**2, True, rng)
    u = ss.lfilter([1], [1, -spec.colour], u)[warm:]
    clean = np.convolve(u, h.conj())[:n]  # wᴴu convention
    noise = gaussian_noise(n, 1 / float(undb(spec.snr_db)), True, rng)
    errors, distance = [], []
    for cfg in spec.filters:
        r = adapt(u, clean + noise, cfg)
        errors.append(np.abs(r.error - noise) ** 2)
        distance.append(np.sum(np.abs(r.history - h) ** 2, axis=1))
    return _Tally(np.array(errors), np.array(distance, dtype=float), 1)


def _label(c: AdaptiveConfig) -> str:
    return f"RLS, λ = {c.forgetting:g}" if c.algorithm == "rls" else (
        f"{c.algorithm.upper()}, μ = {c.mu:g}"
    )  # fmt: skip


def run_convergence(
    spec: ConvergenceSpec,
    *,
    pool: Executor | None = None,
    lookahead: int = 1,
    on_progress: Callable[[float], None] = lambda fraction: None,
    cancelled: Callable[[], bool] = lambda: False,
    max_points: int = 1000,
) -> ConvergenceResult:
    t = run_points(
        _chunk, spec, 1, lambda _: False, spec.runs, pool=pool, lookahead=lookahead,
        on_update=lambda _p, _t, done: on_progress(done / spec.runs), cancelled=cancelled,
    )[0]  # fmt: skip
    # Averages over neighbouring samples: shorter curves without hiding anything systematic.
    group = max(1, -(-spec.samples // max_points))
    whole = spec.samples // group * group
    curves = []
    snapshots = min(spec.filters[0].snapshots, spec.samples)
    index = np.unique(np.linspace(0, spec.samples - 1, snapshots).astype(np.int64))
    for i, cfg in enumerate(spec.filters):
        mse = t.squared_error[i, :whole].reshape(-1, group).mean(axis=1) / t.runs
        distance = t.misalignment[i] / t.runs
        settled = float(distance[-max(1, distance.size // 10) :].mean())
        inside = np.flatnonzero(distance > 2 * settled)
        first = 0 if inside.size == 0 else int(inside[-1]) + 1
        curves.append(
            ConvergenceCurve(
                cfg.algorithm, _label(cfg), db(mse), db(distance), float(db(settled)),
                int(index[first]) if first < index.size else None,
            )
        )  # fmt: skip
    return ConvergenceResult(np.arange(whole // group) * group + group // 2, index, curves, t.runs)
