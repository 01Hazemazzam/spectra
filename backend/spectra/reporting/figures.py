"""Figures of the PDF report. Drawn from the stored results, on white, readable in grey."""

import io
from collections.abc import Callable
from typing import Any

import matplotlib
import numpy as np
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import EngFormatter

from ..core.thin import envelope
from ..experiments.store import Record
from ..labs import Eye, Lines, Points

COLORS = ("#9a6b00", "#2a78d6", "#c23a72", "#6a4ce2", "#1c1e20", "#5f6467")
MARKERS = "osD^vP"
STYLE = {
    "font.family": "STIXGeneral", "mathtext.fontset": "stix", "font.size": 9,
    "axes.linewidth": 0.6, "axes.edgecolor": "#5f6467", "axes.grid": True, "axes.axisbelow": True,
    "grid.color": "#dcdedc", "grid.linewidth": 0.5, "lines.linewidth": 1.1, "lines.markersize": 4,
    "legend.frameon": False, "legend.fontsize": 8.5, "xtick.direction": "in",
    "ytick.direction": "in", "axes.unicode_minus": True,
}  # fmt: skip
MAX_POINTS = 4000

Drawing = tuple[str, bytes, float]
"""Caption, PNG picture, height over width."""


def draw(caption: str, plot: Callable[[Axes], None], ratio: float = 0.46) -> Drawing:
    with matplotlib.rc_context(STYLE):
        figure = Figure(figsize=(6.3, 6.3 * ratio), layout="constrained")
        plot(figure.subplots())
        out = io.BytesIO()
        FigureCanvasAgg(figure)
        figure.savefig(out, format="png", dpi=300)
    return caption, out.getvalue(), ratio


def _legend(ax: Axes) -> None:
    if ax.get_legend_handles_labels()[0]:
        ax.legend()


def _rates(record: Record, key: str, theory: str | None, y_name: str) -> Callable[[Axes], None]:
    """Error rates with 95 % intervals. No errors: an arrow down from the upper limit."""

    def plot(ax: Axes) -> None:
        for i, case in enumerate(record.cases):
            points, color = case.result["points"], COLORS[i % len(COLORS)]
            x = np.array([p["ebn0_db"] for p in points])
            r = np.array([p[key]["rate"] for p in points])
            low, high = (np.array([p[key][k] for p in points]) for k in ("low", "high"))
            seen = r > 0
            ax.errorbar(
                x[seen], r[seen], (np.maximum(r - low, 0)[seen], np.maximum(high - r, 0)[seen]),
                color=color, marker=MARKERS[i % len(MARKERS)], linestyle="none" if theory and record.kind == "ber" else "-",
                capsize=2, elinewidth=0.7, label=case.label,
            )  # fmt: skip
            ax.plot(x[~seen], high[~seen], color=color, marker=r"$\downarrow$", linestyle="none")
            values = [p.get(theory) for p in points] if theory else []
            if values and None not in values:
                ax.plot(x, values, color=color, linestyle="--", linewidth=0.8)
        ax.set_yscale("log")
        shown = [p[key]["rate"] or p[key]["high"] for c in record.cases for p in c.result["points"]]
        ax.set_ylim(min(shown) / 3, 1)  # neither theory nor an interval down to zero stretches it
        ax.set_xlabel("Eb/N0 (dB)")
        ax.set_ylabel(y_name)
        _legend(ax)

    return plot


def _evm(record: Record) -> Callable[[Axes], None]:
    def plot(ax: Axes) -> None:
        for i, case in enumerate(record.cases):
            found = [(p["ebn0_db"], 100 * p["evm"]) for p in case.result["points"] if p["evm"]]
            if found:
                ax.plot(*zip(*found, strict=True), color=COLORS[i % len(COLORS)],
                        marker=MARKERS[i % len(MARKERS)], label=case.label)  # fmt: skip
        ax.set_xlabel("Eb/N0 (dB)")
        ax.set_ylabel("EVM, RMS (%)")
        ax.set_ylim(bottom=0)
        _legend(ax)

    return plot


def _roc(record: Record) -> Callable[[Axes], None]:
    def plot(ax: Axes) -> None:
        for i, case in enumerate(record.cases):
            points = sorted(case.result["points"], key=lambda p: p["pfa_nominal"])
            seen = [p for p in points if p["pfa"]["rate"] > 0]
            color = COLORS[i % len(COLORS)]
            ax.plot([p["pfa"]["rate"] for p in seen], [p["pd"]["rate"] for p in seen], color=color,
                    marker=MARKERS[i % len(MARKERS)], linestyle="none", label=case.label)  # fmt: skip
            ax.plot([p["pfa_nominal"] for p in points], [p["pd_theory"] for p in points],
                    color=color, linestyle="--", linewidth=0.8)  # fmt: skip
        ax.set_xscale("log")
        ax.set_xlabel("False-alarm probability")
        ax.set_ylabel("Detection probability")
        ax.set_ylim(0, 1.02)
        _legend(ax)

    return plot


def _curves(result: dict[str, Any], x: str, y: str, y_name: str) -> Callable[[Axes], None]:
    def plot(ax: Axes) -> None:
        for i, c in enumerate(result["curves"]):
            values = np.array(c[y], dtype=float)  # None becomes NaN and leaves a gap
            ax.plot(result[x], values, color=COLORS[i % len(COLORS)], label=c["label"])
        ax.set_xlabel("Sample")
        ax.set_ylabel(y_name)
        _legend(ax)

    return plot


def _accuracy(record: Record) -> Callable[[Axes], None]:
    def plot(ax: Axes) -> None:
        for i, case in enumerate(record.cases):
            x, y = zip(*case.result["accuracy_by_esn0"], strict=True)
            ax.plot(x, 100 * np.array(y), color=COLORS[i % len(COLORS)],
                    marker=MARKERS[i % len(MARKERS)], label=case.label)  # fmt: skip
        ax.set_xlabel("Es/N0 (dB)")
        ax.set_ylabel("Correct decisions (%)")
        ax.set_ylim(0, 102)
        _legend(ax)

    return plot


def _confusion(result: dict[str, Any], names: list[str]) -> Callable[[Axes], None]:
    share = np.array(result["confusion"], dtype=float)
    share = 100 * share / share.sum(axis=1, keepdims=True)

    def plot(ax: Axes) -> None:
        ax.imshow(share, cmap="Blues", vmin=0, vmax=130, aspect="auto")
        for (i, j), v in np.ndenumerate(share):
            if v:
                ax.text(j, i, f"{v:.0f}" if v >= 1 else "<1", ha="center", va="center", fontsize=8,
                        color="white" if v > 85 else "#1c1e20")  # fmt: skip
        ax.set_xticks(range(len(names)), names)
        ax.set_yticks(range(len(names)), names)
        ax.grid(False)
        ax.set_xlabel("Decision")
        ax.set_ylabel("Sent")

    return plot


def _view(view: Any) -> Callable[[Axes], None]:
    def lines(ax: Axes, v: Lines) -> None:
        for i, (name, y) in enumerate(v.series.items()):
            x, y = envelope(v.x, np.asarray(y, dtype=float), MAX_POINTS)
            color = COLORS[i % len(COLORS)]
            if v.shape == "stem":
                ax.vlines(x, 0, y, color=color, linewidth=0.8)
                ax.plot(x, y, "o", color=color, markersize=2.5, label=name)
            else:
                ax.plot(x, y, color=color, linewidth=0.8, label=name)
        if v.x_unit in ("Hz", "s"):
            ax.xaxis.set_major_formatter(EngFormatter(v.x_unit))
            ax.set_xlabel(v.x_name)
        else:
            ax.set_xlabel(f"{v.x_name} ({v.x_unit})" if v.x_unit else v.x_name)
        ax.set_ylabel(f"{v.y_name} ({v.y_unit})" if v.y_unit else v.y_name)
        if len(v.series) > 1:
            _legend(ax)

    def points(ax: Axes, v: Points) -> None:
        for i, (name, z) in enumerate(v.series.items()):
            few = i > 0
            ax.plot(z.real[:MAX_POINTS], z.imag[:MAX_POINTS], "x" if few else ".", label=name,
                    color="#1c1e20" if few else COLORS[0], markersize=5 if few else 1.5)  # fmt: skip
        ax.set_aspect("equal", adjustable="datalim")
        ax.set_xlabel("In-phase")
        ax.set_ylabel("Quadrature")
        _legend(ax)

    def eye(ax: Axes, v: Eye) -> None:
        name, rows = next(iter(v.series.items()))
        ax.plot(v.x, rows.T, color=COLORS[0], linewidth=0.4, alpha=0.4)
        ax.set_xlabel("Time (symbols)")
        ax.set_ylabel(f"{v.y_name}, {name}" if name else v.y_name)

    def plot(ax: Axes) -> None:
        if isinstance(view, Lines):
            lines(ax, view)
        elif isinstance(view, Points):
            points(ax, view)
        else:
            eye(ax, view)

    return plot


def figures(
    record: Record, views: dict[str, Any] | None, names: Callable[[str], str]
) -> list[Drawing]:
    many = "Markers: simulation with 95 % intervals. Dashed: theory."
    match record.kind:
        case "ber" | "link":
            noise = " for white noise alone" if record.kind == "link" else ""
            note = f"Markers: simulation with 95 % intervals. Dashed: theory{noise}."
            out = [
                draw(
                    f"Bit error rate. {note}", _rates(record, "ber", "ber_theory", "Bit error rate")
                )
            ]
            theory = "ser_theory" if record.kind == "ber" else None
            known = theory and all(
                p[theory] is not None for c in record.cases for p in c.result["points"]
            )
            out.append(
                draw(
                    f"Symbol error rate. {many if known else 'Simulation with 95 % intervals.'}",
                    _rates(record, "ser", theory if known else None, "Symbol error rate"),
                )
            )
            if any(p["evm"] for c in record.cases for p in c.result["points"]):
                out.append(draw("Error vector magnitude against the sent symbols.", _evm(record)))
            return out
        case "roc":
            return [
                draw(
                    "Receiver operating characteristic. Markers: simulation. Dashed: theory.",
                    _roc(record),
                )
            ]
        case "convergence":
            return [
                drawing
                for c in record.cases
                for drawing in (
                    draw(
                        f"{c.label}: excess error over the output of the unknown system.",
                        _curves(c.result, "sample", "excess_mse_db", "Excess error (dB)"),
                        0.42,
                    ),
                    draw(
                        f"{c.label}: squared distance of the weights from the unknown system.",
                        _curves(c.result, "history_sample", "misalignment_db", "Misalignment (dB)"),
                        0.42,
                    ),
                )
            ]
        case "classifier":
            return [
                draw("Share of correct decisions on test signals.", _accuracy(record)),
                *(
                    draw(
                        f"{c.label}: decisions in percent of the signals sent.",
                        _confusion(c.result, [names(s) for s in c.result["schemes"]]),
                        0.55,
                    )
                    for c in record.cases
                ),
            ]
    return [
        draw(f"{key.replace('_', ' ').capitalize()}.", _view(v), 0.75 if isinstance(v, Points) else 0.42)
        for key, v in (views or {}).items() if isinstance(v, (Lines, Points, Eye))
    ]  # fmt: skip
