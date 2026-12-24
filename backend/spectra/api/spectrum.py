import io
import time

import numpy as np
from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field

from .. import __version__
from ..analyzer import AnalyzerSettings, measure
from ..core import db
from ..scene import Scene
from .encoding import envelope, max_columns, pack

router = APIRouter(prefix="/spectrum")


class SweepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenes: list[Scene] = Field(min_length=1, max_length=4, description="One trace each")
    settings: AnalyzerSettings = Field(default_factory=AnalyzerSettings)
    sweep: int = Field(0, ge=0)
    max_points: int = Field(2400, ge=100, le=20_000)
    waterfall_columns: int = Field(900, ge=50, le=4096)


@router.post("/sweep")
def sweep(request: SweepRequest) -> dict:
    """Levels are tone power in dB. PSD in dB/Hz = level - 10·log10(enbw_hz)."""
    began = time.perf_counter()
    traces = []
    for i, scene in enumerate(request.scenes):
        # The waterfall belongs to the first trace.
        settings = (
            request.settings
            if i == 0
            else request.settings.model_copy(update={"waterfall_rows": 0})
        )
        m = measure(scene, settings, request.sweep)
        s = m.spectrum
        x, y = envelope(m.freqs, db(s.power[m.visible]), request.max_points)
        trace = {
            "freqs": pack(x, "<f8"),
            "level_db": pack(y),
            "bins": m.freqs.size,
            "low": m.low,
            "high": m.high,
            "bin_width": s.bin_width,
            "enbw_hz": s.enbw_hz,
            "averages": s.averages,
            "record_seconds": m.record_seconds,
            "total_power_db": float(db(m.total_power)),
            "span_power_db": float(db(m.span_power)),
            "noise_psd_db": None if m.noise_psd is None else float(db(m.noise_psd)),
            "peaks": [
                {"frequency": p.frequency, "level_db": float(db(p.power)), "snr_db": p.snr_db}
                for p in m.peaks
            ],
            "occupied": None
            if m.occupied is None
            else dict(zip(("width", "low", "high"), m.occupied, strict=True)),
            "waterfall": None
            if m.waterfall is None
            else pack(db(max_columns(m.waterfall, request.waterfall_columns))),
        }
        traces.append(trace)
    return {
        "sweep": request.sweep,
        "traces": traces,
        "compute_ms": 1000 * (time.perf_counter() - began),
    }


@router.post("/sweep.csv")
def sweep_csv(request: SweepRequest) -> Response:
    """Every bin of the first trace, not thinned out."""
    scene = request.scenes[0]
    m = measure(scene, request.settings, request.sweep)
    s = m.spectrum
    out = io.StringIO()
    out.write(f"# SPECTRA {__version__} spectrum, sweep {request.sweep}\n")
    out.write(f"# scene: {scene.model_dump_json()}\n")
    out.write(f"# settings: {request.settings.model_dump_json()}\n")
    out.write(f"# averages used: {s.averages}, ENBW: {s.enbw_hz!r} Hz\n")
    out.write("frequency_hz,power,power_db,psd_per_hz,psd_db_per_hz\n")
    power, psd = s.power[m.visible], s.psd[m.visible]
    np.savetxt(out, np.column_stack((m.freqs, power, db(power), psd, db(psd))), "%.12g", ",")
    return Response(out.getvalue(), media_type="text/csv")
