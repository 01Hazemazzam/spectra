"""The PDF report of one experiment."""

import io
import json
import re
from collections.abc import Sequence
from datetime import datetime
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import matplotlib
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import registerFont, registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Flowable,
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Table,
)

from .. import __version__
from ..core import plain
from ..experiments.catalog import STUDIES
from ..experiments.plan import scheme_name
from ..experiments.store import Record
from ..experiments.summary import crossing_interval
from ..labs import Eye, Lines, Points
from .figures import figures
from .tables import rows
from .text import (
    LAB_LIMITS,
    LAB_METHOD,
    LIMITS,
    assumptions,
    data_limits,
    method,
    without_effect,
)

INK, SOFT, RULE = HexColor("#1c1e20"), HexColor("#5f6467"), HexColor("#b9bdbb")
WIDTH = A4[0] - 44 * mm
MAX_ROWS = 400


@cache
def _fonts() -> None:
    """STIX: a serif made for science, with Greek letters and mathematical signs."""
    folder = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    files = {"Text": "", "Text-Bold": "Bol", "Text-Italic": "Italic", "Text-BoldItalic": "BolIta"}
    for name, ending in files.items():
        registerFont(TTFont(name, folder / f"STIXGeneral{ending}.ttf"))
    registerFontFamily("Text", *files)


def _style(size: float, lead: float, font: str = "Text", **more: Any) -> ParagraphStyle:
    return ParagraphStyle(f"{font}{size}{sorted(more.items())}", fontName=font, fontSize=size,
                          leading=lead, textColor=more.pop("color", INK), **more)  # fmt: skip


BODY = _style(10, 13.5, spaceAfter=5)
BULLET = _style(10, 13.5, leftIndent=11, bulletIndent=2, spaceAfter=2)
HEAD = _style(12.5, 16, "Text-Bold", spaceBefore=12, spaceAfter=5, keepWithNext=1)
CAPTION = _style(8.8, 11.5, spaceBefore=3, spaceAfter=9)
ABOVE = _style(8.8, 11.5, spaceBefore=5, spaceAfter=3, keepWithNext=1)
CELL = _style(8.6, 10.8)
NUMBER = _style(8.6, 10.8, alignment=2)


def number(value: Any, digits: int = 4) -> str:
    if value is None:
        return "–"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int) or (isinstance(value, float) and digits > 4 and value.is_integer()
                                  and abs(value) < 1e12):  # fmt: skip
        value = int(value)
        return f"{value:,}".replace(",", " ")
    if isinstance(value, float):
        if value and not 1e-3 <= abs(value) < 1e6:
            mantissa, exponent = f"{value:.{digits - 1}e}".split("e")
            return f"{mantissa} · 10<super>{int(exponent)}</super>".replace("-", "−")
        return f"{value:.{digits}g}".replace("-", "−")
    if isinstance(value, (list, tuple, dict)):
        if isinstance(value, dict) or not value:
            return escape(json.dumps(value, ensure_ascii=False)) if value else "none"
        if (short := _range(value)) is not None:
            return short
        if len(value) > 8 and all(isinstance(v, (int, float)) for v in value):
            return f"{len(value)} values from {number(min(value))} to {number(max(value))}"
        return ", ".join(number(v, digits) for v in value)
    return escape(str(value))


def _minus(text: str) -> str:
    return re.sub(r"(?<![^\s(])-(?=\d)", "−", text)


def _range(value: Any) -> str | None:
    """Evenly spaced numbers in a few words."""
    if (
        not isinstance(value, list)
        or len(value) < 4
        or not all(type(v) in (int, float) for v in value)
    ):
        return None
    step = value[1] - value[0]
    if any(abs(b - a - step) > 1e-9 for a, b in pairwise(value)):
        return None
    return f"{number(value[0], 6)} to {number(value[-1], 6)} in steps of {number(step, 6)}"


def title(text: str) -> str:
    """The report font has no raised minus sign."""
    return re.sub("⁻([²³])", lambda m: f"<super>−{'23'['²³'.index(m[1])]}</super>", escape(text))


class _Canvas(Canvas):
    """Page numbers "k of n" need the total, so the pages are written at the end."""

    footer = ""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._pages: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        for page in self._pages:
            self.__dict__.update(page)
            self.setFont("Text", 8.5)
            self.setFillColor(SOFT)
            self.drawString(22 * mm, 11 * mm, self.footer)
            text = f"{self._pageNumber} of {len(self._pages)}"
            self.drawRightString(A4[0] - 22 * mm, 11 * mm, text)
            super().showPage()
        super().save()


def _table(head: Sequence[str], body: Sequence[Sequence[str]], widths: Sequence[float],
           text_columns: int = 1) -> Table:  # fmt: skip
    """Ruled like a journal table: lines above, below the head and at the end."""

    def line(cells: Sequence[str], bold: bool = False) -> list[Paragraph]:
        return [
            Paragraph(f"<b>{c}</b>" if bold else c, CELL if i < text_columns else NUMBER)
            for i, c in enumerate(cells)
        ]

    total = sum(widths)
    data = ([line(head, True)] if head else []) + [line(r) for r in body]
    style = [
        ("LINEABOVE", (0, 0), (-1, 0), 0.8, INK), ("LINEBELOW", (0, -1), (-1, -1), 0.8, INK),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]  # fmt: skip
    if head:
        style.append(("LINEBELOW", (0, 0), (-1, 0), 0.4, INK))
    else:
        style.append(("LINEBELOW", (0, 0), (-1, -2), 0.25, RULE))
    return Table(data, [w / total * WIDTH for w in widths], repeatRows=1 if head else 0,
                 style=style, spaceAfter=8)  # fmt: skip


def _flat(value: Any, name: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            k: v for key, part in value.items() for k, v in _flat(part, f"{name}.{key}").items()
        }
    if isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
        return {k: v for i, part in enumerate(value)
                for k, v in _flat(part, f"{name}[{i + 1}]").items()}  # fmt: skip
    return {name.removeprefix("."): value}


def _parameters(record: Record) -> list[Flowable]:
    """Equal parameters once, different ones side by side."""
    unused = [without_effect(record.kind, c.spec) for c in record.cases]
    flat = [
        {k: v for k, v in _flat(c.spec).items() if k not in skip}
        for c, skip in zip(record.cases, unused, strict=True)
    ]
    keys = list(dict.fromkeys(k for f in flat for k in f))
    same = [k for k in keys if all(k in f and f[k] == flat[0].get(k) for f in flat)]
    other = [k for k in keys if k not in same]
    out: list[Flowable] = []
    if other:
        out += [
            Paragraph("<b>Table 2.</b> Parameters that differ between the cases.", ABOVE),
            _table(["Parameter", *(escape(c.label) for c in record.cases)],
                   [[escape(k), *(number(f.get(k)) for f in flat)] for k in other],
                   [2.2, *[2] * len(flat)], text_columns=1 + len(flat)),
        ]  # fmt: skip
    cells = [c for k in same for c in (escape(k), number(flat[0][k], 6))]
    pairs = [cells[i : i + 4] for i in range(0, len(cells), 4)]
    if pairs and len(pairs[-1]) < 4:
        pairs[-1] += ["", ""]
    out += [
        Paragraph(f"<b>Table {3 if other else 2}.</b> "
                  f"{'Common parameters' if other else 'Parameters'}, as stored."
                  f"{' Settings without effect are left out.' if any(unused) else ''}", ABOVE),
        _table(["Parameter", "Value"] * 2, pairs, [2.9, 1.7, 2.9, 1.7], text_columns=4),
    ]  # fmt: skip
    return out


def _with_unit(m: dict[str, Any]) -> str:
    if m["value"] is None:
        return "not reached"
    if m["unit"] in ("dB", "%", "σ"):
        return f"{m['value']:.{1 if m['unit'] == '%' else 2}f} {m['unit']}".replace("-", "−")
    return f"{number(m['value'])} {m['unit']}".strip()


def _comparison(record: Record, next_table: int) -> list[Flowable]:
    if not any(c.summary for c in record.cases):
        return []
    caption = Paragraph(f"<b>Table {next_table}.</b> Key figures.", ABOVE)
    names = [m["name"] for m in record.cases[0].summary]
    if len(names) <= 4 and all([m["name"] for m in c.summary] == names for c in record.cases):
        head = ["Case", *map(title, names), "Computing time"]
        body = [
            [escape(c.label), *(_with_unit(m) for m in c.summary), f"{c.seconds or 0:.1f} s"]
            for c in record.cases
        ]
        return [caption, _table(head, body, [1.6, *[1.3] * len(names), 1])]
    body = [
        [escape(c.label), title(m["name"]), _with_unit(m)] for c in record.cases for m in c.summary
    ]
    return [caption, _table(["Case", "Quantity", "Value"], body, [1.3, 3, 1.3], text_columns=2)]


def _findings(record: Record) -> list[str]:
    """Comparisons that follow from the numbers alone."""
    if record.kind not in ("ber", "link") or len(record.cases) < 2:
        return []
    wanted = "Eb/N0 for BER 10⁻³"
    reached = {
        c.label: next((m["value"] for m in c.summary if m["name"] == wanted), None)
        for c in record.cases
    }
    known = {k: v for k, v in reached.items() if v is not None}
    out = []
    if len(known) > 1:
        ranges = {c.label: crossing_interval(c.result["points"], 1e-3) for c in record.cases}
        order = sorted(known, key=known.__getitem__)
        listed = "; ".join(
            f"{escape(k)} {known[k]:.2f} dB".replace(" -", " −")
            + (
                f" ({ranges[k][0]:.2f} to {ranges[k][1]:.2f})".replace("-", "−")
                if ranges[k]
                else ""
            )
            for k in order
        )
        out.append(
            "Energy per bit needed for a bit error rate of 10<super>−3</super>, with the range that "
            f"follows from the 95 % intervals: {listed}."
        )
        first = ranges[order[0]]
        same = [k for k in order[1:] if first and ranges[k] and ranges[k][0] <= first[1]]
        if same:
            out.append(
                f"The ranges of {escape(order[0])} and {', '.join(map(escape, same))} overlap, so "
                "this study does not show which of them is better."
            )
    missing = [escape(k) for k, v in reached.items() if v is None]
    if missing:
        out.append(f"Within the simulated range these cases do not reach 10<super>−3</super>: "
                   f"{', '.join(missing)}.")  # fmt: skip
    return out


def _stored_and_repeated(record: Record, views: dict[str, Any]) -> str:
    fresh = plain({k: v for k, v in views.items() if not isinstance(v, (Lines, Points, Eye))})
    if fresh == record.cases[0].result:
        return "For this report all readings were computed again. They agree with the stored ones."
    return (
        f"<b>Attention:</b> the readings computed again with SPECTRA {__version__} differ from the "
        f"stored ones, which come from SPECTRA {escape(record.conditions.spectra)}. The figures show "
        "the new computation, the table the stored readings."
    )


def _data(record: Record, first_table: int) -> list[Flowable]:
    if record.kind in ("convergence", "classifier") or record.kind.startswith("lab/"):
        return []
    keep = {
        "ber": ["ebn0_db", "ber", "ber_errors", "ber_total", "ber_low95", "ber_high95", "ber_theory", "ser"],
        "link": ["ebn0_db", "ber", "ber_errors", "ber_total", "ser", "evm", "frames", "missed"],
        "roc": ["pfa_nominal", "pfa", "pfa_low95", "pfa_high95", "pd", "pd_low95", "pd_high95", "pd_theory"],
    }[record.kind]  # fmt: skip
    titles = {
        "ebn0_db": "Eb/N0 (dB)", "ber": "BER", "ber_errors": "Bit errors", "ber_total": "Bits",
        "ber_low95": "95 % from", "ber_high95": "to", "ber_theory": "Theory", "ser": "SER",
        "evm": "EVM", "frames": "Frames", "missed": "Missed", "pfa_nominal": "Pfa set", "pfa": "Pfa",
        "pfa_low95": "95 % from", "pfa_high95": "to", "pd": "Pd", "pd_low95": "95 % from",
        "pd_high95": "to", "pd_theory": "Theory",
    }  # fmt: skip
    out: list[Flowable] = [Paragraph("Appendix: all points", HEAD)]
    for i, c in enumerate(record.cases):
        lines = rows(record.kind, c.result)[:MAX_ROWS]
        out += [
            Paragraph(f"<b>Table {first_table + i}.</b> {escape(c.label)}.", ABOVE),
            _table([titles[k] for k in keep], [[number(r[k]) for k in keep] for r in lines],
                   [1] * len(keep), text_columns=0),
        ]  # fmt: skip
    return out


def _bullets(items: Sequence[str]) -> list[Flowable]:
    return [Paragraph(t, BULLET, bulletText="•") for t in items]


def build(record: Record, views: dict[str, Any] | None = None) -> bytes:
    _fonts()
    lab = record.kind.startswith("lab/")
    kind = "Laboratory record" if lab else STUDIES[record.kind].title
    created = datetime.fromisoformat(record.created)
    c = record.conditions
    specs = [case.spec for case in record.cases]
    how = LAB_METHOD if lab else method(record.kind, specs)
    limits = LAB_LIMITS if lab else LIMITS[record.kind] + data_limits(
        record.kind, [case.model_dump() for case in record.cases]
    )  # fmt: skip

    story: list[Flowable] = [
        Paragraph(escape(record.name), _style(19, 23, "Text-Bold", spaceAfter=3)),
        Paragraph(escape(kind), _style(11.5, 15, color=SOFT, spaceAfter=8)),
        _table([], [
            ["Experiment", record.id], ["Date", f"{created:%Y-%m-%d %H:%M} (UTC{created:%z})"],
            ["Software", f"SPECTRA {escape(c.spectra)}, Python {escape(c.python)}, "
                         f"NumPy {escape(c.numpy)}, SciPy {escape(c.scipy)}"],
            ["Computer", escape(f"{c.system}, {c.processor_threads or '?'} processor threads"
                                + (f", {c.workers} worker processes" if c.workers else ""))],
        ], [1, 5], text_columns=2),
    ]  # fmt: skip
    if record.imported:
        story.append(Paragraph("This record was imported from a file. Its numbers were not computed "
                               "on this computer.", BODY))  # fmt: skip
    if record.notes.strip():
        story += [Paragraph(escape(t), BODY) for t in record.notes.splitlines() if t.strip()]

    story += [Paragraph("1. Method", HEAD), *(Paragraph(t, BODY) for t in how)]
    if not lab:
        story += [Paragraph("2. Assumptions", HEAD), *_bullets(assumptions(record.kind, specs))]
    section = 2 if lab else 3
    story += [
        Paragraph(f"{section}. Configuration", HEAD),
        Paragraph("<b>Table 1.</b> Cases.", ABOVE),
        _table(["Case", "Algorithm", "Channel", "Seed"],
               [[_minus(escape(x)) or "–" for x in (k.label, k.algorithm, k.channel, k.seed)]
                for k in record.cases], [1.3, 2.6, 2.6, 0.6], text_columns=3),
        *(parameters := _parameters(record)),
    ]  # fmt: skip
    tables = 1 + len(parameters) // 2

    story.append(Paragraph(f"{section + 1}. Results", HEAD))
    if lab:
        story.append(Paragraph(_stored_and_repeated(record, views or {}), BODY))
        readings = _flat(record.cases[0].result)
        short = [
            [escape(k), number(v)]
            for k, v in readings.items()
            if not isinstance(v, list) or len(v) < 9
        ]
        tables += 1
        story += [Paragraph(f"<b>Table {tables}.</b> Readings.", ABOVE),
                  _table(["Reading", "Value"], short, [2, 2])]  # fmt: skip
    for i, (caption, picture, ratio) in enumerate(figures(record, views, scheme_name), 1):
        # A heading keeps to the next paragraph by itself, but not to a group like this one.
        alone = isinstance(story[-1], Paragraph) and story[-1].style is HEAD
        story.append(KeepTogether([
            *([story.pop()] if alone else []),
            Image(io.BytesIO(picture), WIDTH, WIDTH * ratio),
            Paragraph(f"<b>Figure {i}.</b> {escape(caption)}", CAPTION),
        ]))  # fmt: skip
    if comparison := _comparison(record, tables + 1):
        tables += 1
        story += [KeepTogether([Paragraph(f"{section + 2}. Comparison", HEAD), *comparison]),
                  *(Paragraph(t, BODY) for t in _findings(record))]  # fmt: skip
        section += 1
    story += [
        KeepTogether([Paragraph(f"{section + 2}. Limitations", HEAD), *_bullets(limits)]),
        KeepTogether([
            Paragraph(f"{section + 3}. How to repeat it", HEAD),
            Paragraph("The parameters and seeds above define the random numbers completely. The same "
                      "version of SPECTRA gives the same counts on any number of worker processes. "
                      "Import the JSON file of this experiment, open it and run it again.", BODY),
        ]),
        *_data(record, tables + 1),
    ]  # fmt: skip

    out = io.BytesIO()
    footer = f"SPECTRA {c.spectra}, experiment {record.id}"
    canvas = type("NumberedCanvas", (_Canvas,), {"footer": footer})
    SimpleDocTemplate(
        out, pagesize=A4, leftMargin=22 * mm - 6, rightMargin=22 * mm - 6, topMargin=20 * mm,
        bottomMargin=20 * mm, title=record.name, author="SPECTRA", subject=kind,
    ).build(story, canvasmaker=canvas)  # fmt: skip
    return out.getvalue()
