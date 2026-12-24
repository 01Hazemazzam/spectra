from typing import Any

import numpy as np

from ..core import db
from ..signals import SignalSpec, generate
from ..spectrum import occupied_bandwidth
from .views import estimate, psd_lines, time_lines


def run(spec: SignalSpec) -> dict[str, Any]:
    signal = generate(spec)
    x, power = signal.samples, signal.power
    peak = float(np.max(np.abs(x)))
    return {
        "time": time_lines({"": x}, spec.fs),
        "spectrum": psd_lines({"Signal": x}, spec.fs, 4096),
        "readings": {
            "samples": len(signal),
            "duration": signal.duration,
            "power_db": float(db(power)),
            "rms": float(np.sqrt(power)),
            "peak": peak,
            "papr_db": float(db(peak**2 / power)) if power else None,
            "mean": abs(x.mean()),
            "occupied": occupied_bandwidth(estimate(x, spec.fs, 4096)) if power else None,
            "noise_power_db": float(db(signal.meta["noise_power"]))
            if signal.meta["noise_power"]
            else None,
        },
        "warnings": signal.meta["warnings"],
    }
