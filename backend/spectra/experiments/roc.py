"""Measured and theoretical detection performance."""

from collections.abc import Callable
from concurrent.futures import Executor
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field

from ..core import undb
from ..detection import EnergyDetector, cfar_factor, cfar_pd_swerling1
from ..detection.cfar import default_rank
from ..metrics import ErrorCount
from ..signals import gaussian_noise
from .runner import chunk_seed, run_points


class RocSpec(BaseModel):
    """Energy detector: `samples` per block, per-sample SNR. CFAR: one cell with a Swerling 1
    target among `train` reference cells per side, SNR per cell."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    detector: Literal["energy", "cfar-ca", "cfar-go", "cfar-so", "cfar-os"] = "energy"
    signal: Literal["constant", "gaussian"] = "constant"
    samples: int = Field(100, ge=1, le=100_000)
    train: int = Field(16, ge=1, le=512)
    snr_db: float = -5.0
    pfa: list[float] = Field(
        default_factory=lambda: np.geomspace(1e-3, 0.9, 25).tolist(), min_length=1, max_length=200
    )
    trials: int = Field(100_000, ge=100, le=100_000_000)
    seed: int = Field(0, ge=0)


@dataclass(frozen=True, slots=True)
class RocPoint:
    pfa_nominal: float
    false_alarms: ErrorCount
    detections: ErrorCount
    pd_theory: float


@dataclass(frozen=True, slots=True)
class _Counts:
    false_alarms: NDArray[np.int64]
    detections: NDArray[np.int64]
    trials: int

    def __add__(self, other: "_Counts") -> "_Counts":
        return _Counts(
            self.false_alarms + other.false_alarms,
            self.detections + other.detections,
            self.trials + other.trials,
        )


def _trials_per_chunk(spec: RocSpec) -> int:
    width = spec.samples if spec.detector == "energy" else 2 * spec.train + 1
    return max(1, min(spec.trials, 500_000 // width))


def _exceed(statistic: NDArray, limits: NDArray) -> NDArray[np.int64]:
    return statistic.size - np.searchsorted(np.sort(statistic), limits, side="right")


def _chunk(spec: RocSpec, _point: int, index: int) -> _Counts:
    rng = np.random.default_rng(chunk_seed(spec.seed, 0, index))
    size = _trials_per_chunk(spec)
    trials = min(size, spec.trials - index * size)
    snr = float(undb(spec.snr_db))
    if spec.detector == "energy":
        d = EnergyDetector(spec.samples, 1.0)
        noise = gaussian_noise(2 * trials * spec.samples, 1.0, True, rng)
        h0, h1 = noise[: noise.size // 2], noise[noise.size // 2 :]
        if spec.signal == "constant":
            h1 = h1 + np.sqrt(snr) * np.exp(2j * np.pi * 0.1 * np.arange(h1.size))
        else:
            h1 = h1 + gaussian_noise(h1.size, snr, True, rng)
        limits = d.threshold(spec.pfa)
        return _Counts(_exceed(d.statistic(h0), limits), _exceed(d.statistic(h1), limits), trials)
    method = spec.detector.removeprefix("cfar-")
    cells = rng.exponential(size=(trials, 2 * spec.train))
    left, right = cells[:, : spec.train].mean(axis=1), cells[:, spec.train :].mean(axis=1)
    match method:
        case "ca":
            z = (left + right) / 2
        case "go":
            z = np.maximum(left, right)
        case "so":
            z = np.minimum(left, right)
        case _:
            k = default_rank(spec.train)
            z = np.partition(cells, k - 1, axis=1)[:, k - 1]
    limits = np.array([cfar_factor(p, method, spec.train) for p in spec.pfa])
    test = rng.exponential(size=(2, trials))
    return _Counts(_exceed(test[0] / z, limits), _exceed(test[1] * (1 + snr) / z, limits), trials)


def run_roc(
    spec: RocSpec,
    *,
    pool: Executor | None = None,
    lookahead: int = 1,
    on_progress: Callable[[float], None] = lambda fraction: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> list[RocPoint]:
    chunks = -(-spec.trials // _trials_per_chunk(spec))
    counts = run_points(
        _chunk, spec, 1, lambda _: False, chunks, pool=pool, lookahead=lookahead,
        on_update=lambda _p, _t, done: on_progress(done / chunks), cancelled=cancelled,
    )[0]  # fmt: skip
    snr = float(undb(spec.snr_db))
    if spec.detector == "energy":
        pd = EnergyDetector(spec.samples, 1.0).pd(spec.pfa, snr, spec.signal)
    else:
        method = spec.detector.removeprefix("cfar-")
        pd = [cfar_pd_swerling1(p, snr, method, spec.train) for p in spec.pfa]
    return [
        RocPoint(
            p,
            ErrorCount(int(counts.false_alarms[i]), counts.trials),
            ErrorCount(int(counts.detections[i]), counts.trials),
            float(pd[i]),
        )
        for i, p in enumerate(spec.pfa)
    ]
