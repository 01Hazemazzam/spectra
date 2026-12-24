"""Does this installation work? Runs each critical part once, with the libraries as installed.

`spectra-engine --self-check` prints one JSON object. The installer check and support use it.
"""

import time
from typing import Any

import numpy as np

from . import __version__
from .analyzer import AnalyzerSettings, measure
from .classification import ClassifierSpec, train_classifier
from .core import db
from .experiments import BerSpec, run_ber, worker_pool
from .scene import Scene
from .signals import Component


def _spectrum() -> str:
    scene = Scene(components=[Component(kind="cosine", frequency=1e5, amplitude=0.1)])
    peak = measure(scene, AnalyzerSettings()).peaks[0]
    level = float(db(peak.power))
    assert abs(peak.frequency - 1e5) < 1 and abs(level + 20) < 0.05
    return f"tone at {peak.frequency:.2f} Hz, {level:.3f} dB"


def _workers() -> str:
    spec = BerSpec(scheme="qpsk", ebn0_db=[4.0], min_errors=2000, seed=1)
    with worker_pool(2) as pool:
        point = run_ber(spec, pool=pool, lookahead=4)[0]
    low, high = point.bits.interval(0.9999)
    assert low < point.ber_theory < high
    return f"BER {point.bits.rate:.4e}, theory {point.ber_theory:.4e}"


def _classifier() -> str:
    spec = ClassifierSpec(
        schemes=["bpsk", "qpsk"],
        esn0_db=[20.0],
        symbols=256,
        train_per_class=10,
        test_per_class=10,
        trees=10,
    )
    _, report = train_classifier(spec)
    assert report.accuracy > 0.9
    return f"accuracy {report.accuracy:.0%} on {report.test_signals} unseen signals"


def run() -> dict[str, Any]:
    results = {}
    for name, check in (
        ("spectrum", _spectrum), ("workers", _workers), ("classifier", _classifier),
    ):  # fmt: skip
        began = time.perf_counter()
        try:
            entry = {"ok": True, "detail": check()}
        except Exception as e:
            entry = {"ok": False, "detail": f"{type(e).__name__}: {e}"}
        results[name] = entry | {"seconds": round(time.perf_counter() - began, 2)}
    return {
        "version": __version__,
        "numpy": np.__version__,
        "ok": all(r["ok"] for r in results.values()),
        "checks": results,
    }
