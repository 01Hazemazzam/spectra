"""Results of an experiment as one table, one row per measured point."""

import csv
import io
from typing import Any

from ..experiments.store import Record


def _rate(prefix: str, count: dict[str, Any]) -> dict[str, Any]:
    return {
        f"{prefix}": count["rate"], f"{prefix}_errors": count["errors"],
        f"{prefix}_total": count["total"], f"{prefix}_low95": count["low"],
        f"{prefix}_high95": count["high"],
    }  # fmt: skip


def _points(result: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for p in result["points"]:
        row: dict[str, Any] = {}
        for key, value in p.items():
            row |= _rate(key, value) if isinstance(value, dict) else {key: value}
        rows.append(row)
    return rows


def _convergence(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Error and misalignment have different sample positions, so they are separate rows."""
    rows = []
    for c in result["curves"]:
        for quantity, x, y in (
            ("excess_mse_db", result["sample"], c["excess_mse_db"]),
            ("misalignment_db", result["history_sample"], c["misalignment_db"]),
        ):
            rows += [
                {"filter": c["label"], "quantity": quantity, "sample": a, "value_db": b}
                for a, b in zip(x, y, strict=True)
            ]
    return rows


def _classifier(result: dict[str, Any]) -> list[dict[str, Any]]:
    rows = [
        {"quantity": "accuracy", "esn0_db": e, "value": a} for e, a in result["accuracy_by_esn0"]
    ]
    names = result["schemes"]
    for sent, line in zip(names, result["confusion"], strict=True):
        rows += [
            {"quantity": "confusion", "sent": sent, "decided": decided, "value": n}
            for decided, n in zip(names, line, strict=True)
        ]
    return rows


def _readings(result: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for name, value in result.items():
        if isinstance(value, dict):
            rows += [{"quantity": f"{name}.{r['quantity']}", "value": r["value"]}
                     for r in _readings(value)]  # fmt: skip
        else:
            rows.append({"quantity": name, "value": value})
    return rows


def rows(kind: str, result: dict[str, Any]) -> list[dict[str, Any]]:
    match kind:
        case "ber" | "link" | "roc":
            return _points(result)
        case "convergence":
            return _convergence(result)
        case "classifier":
            return _classifier(result)
    return _readings(result)


def table(record: Record) -> str:
    """CSV with the origin in comment lines. Empty cells mean "not measured"."""
    lines = [
        {"case": c.label, **row} for c in record.cases if c.result for row in rows(record.kind, c.result)
    ]  # fmt: skip
    columns = list(dict.fromkeys(key for line in lines for key in line))
    out = io.StringIO()
    out.write(f"# SPECTRA {record.conditions.spectra}, experiment {record.id}, {record.kind}\n")
    out.write(f"# {' '.join(record.name.split())}, {record.created}\n")
    for c in record.cases:
        out.write(f"# {c.label}: {c.algorithm}; {c.channel}; seed {c.seed or 'none'}\n")
    writer = csv.DictWriter(out, columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(lines)
    return out.getvalue()
