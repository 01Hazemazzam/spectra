from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core import ParameterError
from ..filters import FilterSpec, analyze, apply_filter, design, minimum_order
from ..filters.design import Method
from ..signals import SignalSpec, generate
from .views import Lines, Points, psd_lines, time_lines


class FilterLabSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    filter: FilterSpec = Field(default_factory=lambda: FilterSpec(f1=4000.0))
    signal: SignalSpec | None = Field(None, description="Test signal at the same sampling rate")
    zero_phase: bool = False

    @model_validator(mode="after")
    def _check(self) -> "FilterLabSpec":
        if self.signal and self.signal.fs != self.filter.fs:
            raise ParameterError("Filter and test signal need the same sampling frequency.")
        return self


def run(spec: FilterLabSpec) -> dict[str, Any]:
    f = design(spec.filter)
    r = analyze(f)
    n = np.arange(r.impulse.size)
    b, a = f.transfer_function()
    out: dict[str, Any] = {
        "magnitude": Lines(r.freqs, {"Magnitude": r.magnitude_db}, "Frequency", "Hz", "Gain", "dB"),
        "phase": Lines(r.freqs, {"Phase": np.rad2deg(r.phase)}, "Frequency", "Hz", "Phase", "°"),
        "delay": Lines(
            r.freqs, {"Group delay": r.group_delay}, "Frequency", "Hz", "Group delay", "samples"
        ),
        "impulse": Lines(n, {"Impulse": r.impulse}, "Sample", "", "Amplitude", shape="stem"),
        "step": Lines(n, {"Step": r.step}, "Sample", "", "Amplitude"),
        "roots": Points({"Zeros": r.zeros, "Poles": r.poles}, "Zeros and poles"),
        "coefficients": {"b": b, "a": a, "sos": f.sos},
        "readings": {
            "stable": f.is_stable,
            "max_pole_radius": f.max_pole_radius,
            "edges_3db": r.edges_3db,
            "length": int(f.taps.size) if f.is_fir else None,
            "sections": None if f.is_fir else int(f.sos.shape[0]),
        },
    }
    if spec.signal:
        x = generate(spec.signal).samples
        y = apply_filter(f, x, spec.zero_phase)
        out["time"] = time_lines({"Input": x, "Output": y}, spec.filter.fs)
        out["spectrum"] = psd_lines({"Input": x, "Output": y}, spec.filter.fs, 2048)
    return out


class OrderSpec(BaseModel):
    """Tolerance scheme: which order does a design need?"""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    method: Method = "butterworth"
    fs: float = Field(48_000.0, gt=0)
    passband: list[float] = Field(min_length=1, max_length=2)
    stopband: list[float] = Field(min_length=1, max_length=2)
    ripple_db: float = Field(1.0, gt=0, le=20)
    attenuation_db: float = Field(60.0, gt=0, le=200)

    @model_validator(mode="after")
    def _check(self) -> "OrderSpec":
        p, s = self.passband, self.stopband
        if len(p) != len(s):
            raise ParameterError("Give as many stop-band edges as pass-band edges.")
        if any(not 0 < f < self.fs / 2 for f in p + s) or p != sorted(p) or s != sorted(s):
            raise ParameterError("The band edges must rise between 0 and half of fs.")
        if any(a == b for a, b in zip(p, s, strict=True)):
            raise ParameterError("Leave room between the pass band and the stop band.")
        if len(p) == 2 and (s[0] < p[0]) == (s[1] < p[1]):
            raise ParameterError("One band must lie completely inside the other.")
        if self.attenuation_db <= self.ripple_db:
            raise ParameterError("The attenuation must be larger than the pass-band ripple.")
        return self


def order(spec: OrderSpec) -> dict[str, Any]:
    single = len(spec.passband) == 1
    p = spec.passband[0] if single else tuple(spec.passband)
    s = spec.stopband[0] if single else tuple(spec.stopband)
    n = minimum_order(spec.method, spec.fs, p, s, spec.ripple_db, spec.attenuation_db)
    return {"order": n, "is_length": spec.method == "window"}
