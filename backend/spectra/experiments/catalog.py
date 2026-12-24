"""The studies that run in the background and can be stored as experiments.

A study is a name, a validated specification and a function. The function reports partial results
through `Progress`, so curves grow on screen while the study runs. Results are plain JSON.
"""

from collections.abc import Callable
from concurrent.futures import Executor
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from ..classification import ClassifierSpec, ModulationClassifier, train_classifier
from ..core import plain
from ..metrics import ErrorCount
from .ber import BerPoint, BerSpec, run_ber
from .convergence import ConvergenceSpec, run_convergence
from .link import LinkBerSpec, LinkPoint, run_link_ber
from .roc import RocSpec, run_roc


@dataclass(slots=True)
class Progress:
    """What a running study needs from its surroundings."""

    pool: Executor | None = None
    lookahead: int = 1
    report: Callable[[float, dict[str, Any] | None], None] = lambda fraction, partial: None
    cancelled: Callable[[], bool] = lambda: False
    keep: dict[str, Any] = field(default_factory=dict)
    """Objects that stay in memory after the study, such as a trained classifier."""

    @property
    def running(self) -> dict[str, Any]:
        return {"pool": self.pool, "lookahead": self.lookahead, "cancelled": self.cancelled}


def _count(c: ErrorCount) -> dict[str, Any]:
    low, high = c.interval()
    return {"errors": c.errors, "total": c.total, "rate": c.rate, "low": low, "high": high}


def _ber_point(p: BerPoint) -> dict[str, Any]:
    return plain(
        {
            "ebn0_db": p.ebn0_db,
            "ber": _count(p.bits),
            "ser": _count(p.symbols),
            "evm": p.evm,
            "ber_theory": p.ber_theory,
            "ser_theory": p.ser_theory,
        }
    )


def _link_point(p: LinkPoint) -> dict[str, Any]:
    return plain(
        {
            "ebn0_db": p.ebn0_db,
            "ber": _count(p.bits),
            "ser": _count(p.symbols),
            "evm": p.evm,
            "ber_theory": p.ber_awgn_theory,
            "frames": p.frames,
            "missed": p.missed,
            "frame_errors": p.frame_errors,
        }
    )


def _curve(run: Callable, convert: Callable, total: int, progress: Progress) -> dict[str, Any]:
    """Run a study point by point and pass the growing curve on."""
    points: list[dict[str, Any]] = []

    def update(i: int, point: Any, fraction: float) -> None:
        points[i:] = [convert(point)]
        progress.report((i + min(fraction, 1.0)) / total, {"points": list(points)})

    return {"points": [convert(p) for p in run(on_update=update, **progress.running)]}


def _ber(spec: BerSpec, progress: Progress) -> dict[str, Any]:
    return _curve(lambda **k: run_ber(spec, **k), _ber_point, len(spec.ebn0_db), progress)


def _link(spec: LinkBerSpec, progress: Progress) -> dict[str, Any]:
    return _curve(lambda **k: run_link_ber(spec, **k), _link_point, len(spec.ebn0_db), progress)


def _roc(spec: RocSpec, progress: Progress) -> dict[str, Any]:
    points = run_roc(spec, on_progress=lambda f: progress.report(f, None), **progress.running)
    return {
        "points": [
            plain(
                {
                    "pfa_nominal": p.pfa_nominal,
                    "pfa": _count(p.false_alarms),
                    "pd": _count(p.detections),
                    "pd_theory": p.pd_theory,
                }
            )
            for p in points
        ]
    }


def _classifier(spec: ClassifierSpec, progress: Progress) -> dict[str, Any]:
    model, report = train_classifier(spec, lambda f: progress.report(f, None), progress.cancelled)
    progress.keep["classifier"] = model
    return plain(report)


def _convergence(spec: ConvergenceSpec, progress: Progress) -> dict[str, Any]:
    return plain(
        run_convergence(spec, on_progress=lambda f: progress.report(f, None), **progress.running)
    )


@dataclass(frozen=True, slots=True)
class Study:
    title: str
    spec: type[BaseModel]
    run: Callable[[Any, Progress], dict[str, Any]]


STUDIES: dict[str, Study] = {
    "ber": Study("BER, SER and EVM with ideal synchronisation", BerSpec, _ber),
    "link": Study("BER through the complete receiver", LinkBerSpec, _link),
    "roc": Study("Detector ROC", RocSpec, _roc),
    "convergence": Study("Convergence of adaptive filters", ConvergenceSpec, _convergence),
    "classifier": Study("Modulation classifier training and test", ClassifierSpec, _classifier),
}

__all__ = ["STUDIES", "ModulationClassifier", "Progress", "Study"]
