"""Random forest trained on simulated signals. Accuracy is always measured on signals generated
from separate seeds that were never used in training."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field
from sklearn.ensemble import RandomForestClassifier

from ..channels import ChannelSpec, apply_channel
from ..core import undb
from ..experiments.runner import Cancelled, chunk_seed
from ..modulation import (
    SCHEMES,
    FskConfig,
    bits_to_labels,
    fsk_modulate,
    get_constellation,
    random_bits,
    rrc_taps,
    shape_pulses,
)
from .features import FEATURE_NAMES, extract_features


class ClassifierSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    schemes: list[str] = Field(default_factory=lambda: list(SCHEMES), min_length=2)
    esn0_db: list[float] = Field(default_factory=lambda: [0.0, 5.0, 10.0, 15.0, 20.0], min_length=1)
    symbols: int = Field(1024, ge=128, le=16_384)
    sps: int = Field(8, ge=5, le=32)
    rolloff: float = Field(0.35, gt=0, le=1)
    max_cfo: float = Field(0.01, ge=0, le=0.05, description="Largest offset over symbol rate")
    train_per_class: int = Field(60, ge=5, le=5000, description="Signals per scheme and Es/N0")
    test_per_class: int = Field(40, ge=5, le=5000)
    trees: int = Field(200, ge=10, le=2000)
    seed: int = Field(0, ge=0)


@dataclass(frozen=True, slots=True)
class ClassifierReport:
    schemes: list[str]
    accuracy: float
    accuracy_by_esn0: list[tuple[float, float]]
    confusion: NDArray[np.int64]
    """Rows: true scheme. Columns: decision. Test signals only."""
    test_signals: int
    feature_importance: dict[str, float]


@dataclass(frozen=True, slots=True)
class ModulationClassifier:
    spec: ClassifierSpec
    forest: RandomForestClassifier

    def classify(self, x: NDArray[np.complex128]) -> dict[str, float]:
        """Share of trees that vote for each scheme."""
        f = extract_features(x, self.spec.sps, self.spec.rolloff)
        votes = self.forest.predict_proba(f[None, :])[0]
        return {
            self.spec.schemes[int(c)]: float(v)
            for c, v in zip(self.forest.classes_, votes, strict=True)
        }


def example(
    scheme: str, esn0_db: float, spec: ClassifierSpec, rng: np.random.Generator
) -> NDArray[np.complex128]:
    """One received signal with random data, phase, timing and carrier offset."""
    if scheme.endswith("fsk"):
        cfg = FskConfig(order=int(scheme[0]), sps=spec.sps)
        labels = rng.integers(0, cfg.order, spec.symbols)
        x = fsk_modulate(labels, cfg)
    else:
        c = get_constellation(scheme)
        bits = random_bits(spec.symbols * c.bits_per_symbol, rng)
        symbols = c.points[bits_to_labels(bits, c.bits_per_symbol)]
        x = shape_pulses(symbols, rrc_taps(spec.rolloff, spec.sps, 16), spec.sps)
    channel = ChannelSpec(
        timing_offset=float(rng.random() * spec.sps),
        phase_deg=float(rng.random() * 360),
        cfo_hz=float(rng.uniform(-1, 1) * spec.max_cfo / spec.sps),
        seed=int(rng.integers(2**31)),
    )
    return apply_channel(x, 1.0, channel, noise_power=1 / float(undb(esn0_db))).samples


def _dataset(
    spec: ClassifierSpec, part: int, per_class: int, tick: Callable[[], None]
) -> tuple[NDArray, NDArray, NDArray]:
    features, labels, levels = [], [], []
    for i, scheme in enumerate(spec.schemes):
        for j, level in enumerate(spec.esn0_db):
            rng = np.random.default_rng(chunk_seed(spec.seed, part, i * len(spec.esn0_db) + j))
            for _ in range(per_class):
                features.append(
                    extract_features(example(scheme, level, spec, rng), spec.sps, spec.rolloff)
                )
                labels.append(i)
                levels.append(level)
            tick()
    return np.array(features), np.array(labels), np.array(levels)


def train_classifier(
    spec: ClassifierSpec,
    on_progress: Callable[[float], None] = lambda fraction: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> tuple[ModulationClassifier, ClassifierReport]:
    groups = 2 * len(spec.schemes) * len(spec.esn0_db)
    finished = 0

    def tick() -> None:
        nonlocal finished
        if cancelled():
            raise Cancelled
        finished += 1
        on_progress(0.95 * finished / groups)

    x, y, _ = _dataset(spec, 0, spec.train_per_class, tick)
    x_test, y_test, level = _dataset(spec, 1, spec.test_per_class, tick)
    forest = RandomForestClassifier(spec.trees, random_state=spec.seed, n_jobs=1).fit(x, y)
    decided = forest.predict(x_test)
    n = len(spec.schemes)
    confusion = np.zeros((n, n), dtype=np.int64)
    np.add.at(confusion, (y_test, decided), 1)
    correct = decided == y_test
    on_progress(1.0)
    return ModulationClassifier(spec, forest), ClassifierReport(
        schemes=spec.schemes,
        accuracy=float(correct.mean()),
        accuracy_by_esn0=[(e, float(correct[level == e].mean())) for e in spec.esn0_db],
        confusion=confusion,
        test_signals=int(y_test.size),
        feature_importance=dict(
            zip(FEATURE_NAMES, map(float, forest.feature_importances_), strict=True)
        ),
    )
