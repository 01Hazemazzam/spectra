from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core import ParameterError, undb
from ..metrics import ber_awgn, ber_fading, ser_awgn
from .views import Lines


class TheorySpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    schemes: list[str] = Field(default_factory=lambda: ["bpsk", "qpsk", "16qam"], min_length=1)
    quantity: Literal["ber", "ser"] = "ber"
    fading: Literal["none", "rayleigh", "rician"] = "none"
    k_factor_db: float = 6.0
    start_db: float = Field(0.0, ge=-50, le=100)
    stop_db: float = Field(20.0, ge=-50, le=100)
    points: int = Field(101, ge=2, le=2000)

    @model_validator(mode="after")
    def _check(self) -> "TheorySpec":
        if self.stop_db <= self.start_db:
            raise ParameterError("The last Eb/N0 must be above the first one.")
        if self.fading != "none" and self.quantity == "ser":
            raise ParameterError("Fading curves are available for the bit error rate only.")
        return self


def run(spec: TheorySpec) -> dict[str, Any]:
    x = np.linspace(spec.start_db, spec.stop_db, spec.points)
    if spec.fading == "none":
        curve = ber_awgn if spec.quantity == "ber" else ser_awgn
        series = {s: curve(s, x) for s in spec.schemes}
    else:
        k = float(undb(spec.k_factor_db)) if spec.fading == "rician" else 0.0
        series = {s: ber_fading(s, x, k) for s in spec.schemes}
    name = "Bit error rate" if spec.quantity == "ber" else "Symbol error rate"
    return {"curves": Lines(x, series, "Eb/N0", "dB", name)}
