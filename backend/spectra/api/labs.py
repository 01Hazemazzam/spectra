"""One route for all labs. Results are thinned out for the screen; a zoom or an export goes back to
the complete result, which stays in memory for the last few requests."""

import io
import threading
from collections import OrderedDict
from typing import Any

import numpy as np
from fastapi import APIRouter, Response
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field

from .. import __version__
from ..core import ParameterError, plain
from ..labs import LABS, Eye, Lines, Points
from .encoding import envelope, pack

router = APIRouter(prefix="/labs")
MAX_SCATTER = 5000
KEEP_BYTES = 256 * 2**20  # the newest result stays even when it is larger
_results: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()
_lock = threading.Lock()


class LabRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    spec: dict = Field(default_factory=dict)
    max_points: int = Field(2000, ge=100, le=20_000)
    ranges: dict[str, tuple[float, float]] = Field(
        default_factory=dict, description="Visible part of the x axis, per plot"
    )


class TableRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    spec: dict = Field(default_factory=dict)
    plot: str


def _size(result: dict[str, Any]) -> int:
    views = [v for v in result.values() if isinstance(v, (Lines, Points, Eye))]
    arrays = [a for v in views for a in (*v.series.values(), getattr(v, "x", np.empty(0)))]
    return sum(a.nbytes for a in arrays)


def _compute(name: str, raw: dict) -> tuple[BaseModel, dict[str, Any]]:
    if name not in LABS:
        raise ParameterError(f"Unknown laboratory. Use one of: {', '.join(LABS)}.")
    spec = LABS[name].spec.model_validate(raw)
    key = (name, spec.model_dump_json())
    with _lock:
        if key in _results:
            _results.move_to_end(key)
            return spec, _results[key]
    result = LABS[name].run(spec)
    with _lock:
        _results[key] = result
        while len(_results) > 1 and sum(map(_size, _results.values())) > KEEP_BYTES:
            _results.popitem(last=False)
    return spec, result


def _visible(x: NDArray, limits: tuple[float, float] | None) -> slice:
    """The part inside `limits`, and one point more on each side so lines reach the border."""
    if limits is None:
        return slice(None)
    first, last = np.searchsorted(x, limits)
    return slice(max(int(first) - 1, 0), int(last) + 1)


def encode(value: Any, max_points: int, limits: tuple[float, float] | None = None) -> Any:
    if isinstance(value, Lines):
        part = _visible(value.x, limits)
        x = value.x[part]
        series = []
        for name, y in value.series.items():
            sx, sy = envelope(x, np.asarray(y[part], float), max_points)
            series.append({"name": name, "x": pack(sx, "<f8"), "y": pack(sy)})
        return {
            "type": "lines", "series": series, "shape": value.shape, "points": int(value.x.size),
            "x_range": [float(value.x[0]), float(value.x[-1])],
            "x_name": value.x_name, "x_unit": value.x_unit,
            "y_name": value.y_name, "y_unit": value.y_unit,
        }  # fmt: skip
    if isinstance(value, Points):
        series = []
        for name, z in value.series.items():
            step = max(1, -(-z.size // MAX_SCATTER))
            shown = z[::step]
            series.append({"name": name, "i": pack(shown.real), "q": pack(shown.imag),
                           "points": int(z.size)})  # fmt: skip
        return {"type": "points", "name": value.name, "series": series}
    if isinstance(value, Eye):
        series = [{"name": k, "y": pack(v)} for k, v in value.series.items()]
        return {"type": "eye", "x": pack(value.x, "<f8"), "series": series,
                "y_name": value.y_name, "y_unit": value.y_unit}  # fmt: skip
    if isinstance(value, dict):
        return {k: encode(v, max_points) for k, v in value.items()}
    return plain(value)


@router.post("/{name}")
def run(name: str, request: LabRequest) -> dict:
    _, result = _compute(name, request.spec)
    return {
        key: encode(value, request.max_points, request.ranges.get(key))
        for key, value in result.items()
    }


def _columns(view: Any) -> dict[str, NDArray]:
    def title(name: str, unit: str) -> str:
        return f"{name} ({unit})" if unit else name

    if isinstance(view, Lines):
        return {title(view.x_name, view.x_unit): view.x} | {
            title(k if len(view.series) > 1 else view.y_name, view.y_unit): v
            for k, v in view.series.items()
        }
    if isinstance(view, Points):
        out = {}
        for k, z in view.series.items():
            out |= {f"{k} I": z.real, f"{k} Q": z.imag}
        return out
    if isinstance(view, Eye):
        out = {"Time (symbols)": view.x}
        for k, rows in view.series.items():
            out |= {title(f"{k} {i + 1}", view.y_unit): row for i, row in enumerate(rows)}
        return out
    raise ParameterError("This result has no table.")


@router.post("/{name}/table.csv")
def table(name: str, request: TableRequest) -> Response:
    """All points of one plot, not thinned out."""
    spec, result = _compute(name, request.spec)
    if request.plot not in result:
        raise ParameterError(f"There is no plot '{request.plot}' in this result.")
    columns = _columns(result[request.plot])
    size = max(c.size for c in columns.values())
    data = np.full((size, len(columns)), np.nan)
    for j, c in enumerate(columns.values()):
        data[: c.size, j] = c
    out = io.StringIO()
    out.write(f"# SPECTRA {__version__} {name}, {request.plot}\n# {spec.model_dump_json()}\n")
    out.write(",".join(f'"{c}"' for c in columns) + "\n")
    for row in data:
        out.write(",".join("" if np.isnan(v) else format(v, ".10g") for v in row) + "\n")
    return Response(out.getvalue(), media_type="text/csv; charset=utf-8")
