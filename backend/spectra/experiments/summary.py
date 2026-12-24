"""The few numbers that compare the cases of a study. Taken from the result, never assumed."""

from collections.abc import Sequence
from typing import Any, TypedDict

import numpy as np


class Metric(TypedDict):
    name: str
    value: float | None
    """None when the study did not reach it."""
    unit: str


TARGETS = (1e-2, 1e-3)
ROC_POINT = 1e-2
LEARNED_DB = -20
"""Weight error at which the speeds of adaptive filters are compared: the same for all of them."""


def _metric(name: str, value: float | None, unit: str = "") -> Metric:
    return {"name": name, "value": None if value is None else float(value), "unit": unit}


def crossing(x: Sequence[float], rate: Sequence[float | None], target: float) -> float | None:
    """Where a falling error rate reaches `target`: straight lines between points, with the rate on
    a logarithmic scale. Points without errors have no logarithm and end the curve."""
    before: tuple[float, float] | None = None
    for a, r in sorted(zip(x, rate, strict=True)):
        if not r:
            return None
        if r <= target:
            if before is None:
                return a if r == target else None
            a0, r0 = before
            return a0 + (a - a0) * float(np.log10(r0 / target) / np.log10(r0 / r))
        before = (a, r)
    return None


def crossing_interval(points: list[dict[str, Any]], target: float) -> tuple[float, float] | None:
    """Eb/N0 range in which the 95 % intervals of the points reach the target."""
    x = [p["ebn0_db"] for p in points]
    ends = [crossing(x, [p["ber"][end] for p in points], target) for end in ("low", "high")]
    return None if None in ends else (min(ends), max(ends))


def _error_rates(result: dict[str, Any]) -> list[Metric]:
    points = result["points"]
    x = [p["ebn0_db"] for p in points]
    out = []
    for target in TARGETS:
        measured = crossing(x, [p["ber"]["rate"] for p in points], target)
        theory = crossing(x, [p["ber_theory"] for p in points], target)
        exponent = "⁻²" if target == 1e-2 else "⁻³"
        out.append(_metric(f"Eb/N0 for BER 10{exponent}", measured, "dB"))
        if target == TARGETS[-1]:
            gap = None if measured is None or theory is None else measured - theory
            out.append(_metric("Loss against theory", gap, "dB"))
    if "missed" in points[0]:
        frames = sum(p["frames"] for p in points)
        out.append(_metric("Missed frames", sum(p["missed"] for p in points) / frames * 100, "%"))
    return out


def _roc(result: dict[str, Any]) -> list[Metric]:
    points = sorted(result["points"], key=lambda p: p["pfa_nominal"])
    nominal = [p["pfa_nominal"] for p in points]
    inside = nominal[0] <= ROC_POINT <= nominal[-1]

    def at(values: list[float]) -> float | None:
        return float(np.interp(np.log(ROC_POINT), np.log(nominal), values)) if inside else None

    # The worst distance between set and measured false-alarm rate, in standard deviations.
    trials = points[0]["pfa"]["total"]
    sigma = [np.sqrt(p * (1 - p) / trials) for p in nominal]
    worst = max(
        abs(p["pfa"]["rate"] - q) / s for p, q, s in zip(points, nominal, sigma, strict=True)
    )
    return [
        _metric("Detection at false alarm 10⁻²", at([p["pd"]["rate"] for p in points])),
        _metric("Theory", at([p["pd_theory"] for p in points])),
        _metric("False alarms, worst deviation", worst, "σ"),
    ]


def _learned(result: dict[str, Any], curve: dict[str, Any]) -> int | None:
    """First sample with a mean weight error of LEARNED_DB or less."""
    points = zip(result["history_sample"], curve["misalignment_db"], strict=True)
    return next((n for n, error in points if error is not None and error <= LEARNED_DB), None)


def summarize(kind: str, result: dict[str, Any]) -> list[Metric]:
    match kind:
        case "ber" | "link":
            return _error_rates(result)
        case "roc":
            return _roc(result)
        case "convergence":
            return [
                m
                for c in result["curves"]
                for m in (
                    _metric(f"{c['label']}: final weight error", c["settled_db"], "dB"),
                    _metric(
                        f"{c['label']}: samples to reach −{-LEARNED_DB} dB", _learned(result, c)
                    ),
                )
            ]
        case "classifier":
            return [
                _metric("Correct decisions", 100 * result["accuracy"], "%"),
                _metric("Test signals", result["test_signals"]),
            ]
    return []
