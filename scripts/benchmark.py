"""Measure how long typical calculations take: uv run python scripts/benchmark.py

One process, one thread for linear algebra, as in the program. Each line is the median of several
runs after one warm-up run. The result describes this computer on this day, nothing else.
"""

import json
import statistics
import sys
import time
from collections.abc import Callable
from pathlib import Path

import spectra
from spectra.adaptive import AdaptiveConfig, adapt
from spectra.analyzer import AnalyzerSettings, measure
from spectra.channels import awgn
from spectra.core import make_rng
from spectra.detection import cfar
from spectra.experiments.link import LinkSpec, run_link
from spectra.experiments.store import Conditions
from spectra.filters import FilterSpec, apply_filter, design
from spectra.modulation import get_constellation, random_bits
from spectra.scene import Scene
from spectra.spectrum import spectrogram, welch

import numpy as np  # isort: skip  (spectra sets the thread limits first)

FOLDER = Path(__file__).parents[1] / "research" / "benchmarks"


def cases() -> list[tuple[str, Callable[[], object]]]:
    rng = make_rng(1)
    million = awgn(np.zeros(1_000_000, complex), 1.0, rng)
    real = rng.standard_normal(1_000_000)
    short = million[:20_000]
    qam, bits = get_constellation("16qam"), random_bits(1_000_000, 2)
    fir = design(FilterSpec(fs=48_000, method="window", num_taps=101, f1=6000))
    iir = design(FilterSpec(fs=48_000, method="butterworth", order=8, f1=6000))
    settings = AnalyzerSettings()
    scene = Scene(
        components=[{"kind": "noise", "power": 1e-6}],
        carriers=[{"scheme": "qpsk", "frequency": 2e5}, {"scheme": "16qam", "frequency": -1e5}],
    )
    link = LinkSpec()
    return [
        ("One sweep of the Spectrum Analyzer: noise and two modulated carriers",
         lambda: measure(scene, settings)),
        ("Welch spectrum, 1 000 000 I/Q samples, segments of 4096",
         lambda: welch(million, 1e6, 4096)),
        ("Spectrogram, 1 000 000 I/Q samples, segments of 1024",
         lambda: spectrogram(million, 1e6, 1024)),
        ("FIR filter with 101 coefficients, 1 000 000 samples", lambda: apply_filter(fir, real)),
        ("Butterworth filter of order 8, 1 000 000 samples", lambda: apply_filter(iir, real)),
        ("16-QAM: map, add noise, decide 1 000 000 bits",
         lambda: qam.demodulate(awgn(qam.modulate(bits), 0.05, 3))),
        ("Cell-averaging CFAR, 1 000 000 cells",
         lambda: cfar(np.abs(million) ** 2, 1e-3, guard=2, train=16, method="ca")),
        ("LMS with 16 coefficients, 20 000 samples",
         lambda: adapt(short, short, AdaptiveConfig(algorithm="lms", taps=16, mu=0.01))),
        ("RLS with 16 coefficients, 20 000 samples",
         lambda: adapt(short, short, AdaptiveConfig(algorithm="rls", taps=16))),
        ("One frame through transmitter, channel and receiver, first settings",
         lambda: run_link(link)),
    ]  # fmt: skip


def median_ms(work: Callable[[], object], repeat: int = 9) -> float:
    work()
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        work()
        times.append(time.perf_counter() - start)
    return statistics.median(times) * 1000


def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    results = [{"name": name, "median_ms": round(median_ms(work), 2)} for name, work in cases()]
    conditions = Conditions().model_dump(mode="json", exclude={"workers"})
    record = {"date": time.strftime("%Y-%m-%d"), "conditions": conditions, "results": results}
    (folder / "results.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    rows = "\n".join(f"| {r['name']} | {r['median_ms']:.3g} |" for r in results)
    facts = "\n".join(f"- {k.replace('_', ' ')}: {v}" for k, v in conditions.items())
    (folder / "README.md").write_text(
        f"""# How fast the engine is

Written by `uv run python scripts/benchmark.py` on
{record["date"]} with SPECTRA {spectra.__version__}. Median of nine runs in one process with
one thread. Other programs were open on the computer, so the numbers are a guide, not a record.

| Calculation | Time (ms) |
|---|---:|
{rows}

Measured on:

{facts}
""",
        encoding="utf-8",
        newline="\n",
    )
    print(rows)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else FOLDER)
