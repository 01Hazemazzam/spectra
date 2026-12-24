"""FIR and IIR filter design. IIR filters exist only as second-order sections (CONVENTIONS §4)."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator
from scipy import signal as ss

from ..core import ParameterError
from ..spectrum.windows import get_window

Response = Literal["lowpass", "highpass", "bandpass", "bandstop", "notch"]
Method = Literal["window", "butterworth", "chebyshev1", "chebyshev2", "elliptic"]
_SCIPY_NAME = {
    "butterworth": "butter",
    "chebyshev1": "cheby1",
    "chebyshev2": "cheby2",
    "elliptic": "ellip",
}


class FilterSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    fs: float = Field(48_000.0, gt=0)
    response: Response = "lowpass"
    method: Method = "butterworth"
    f1: float = Field(gt=0, description="Cutoff, lower band edge, or notch centre, Hz")
    f2: float | None = Field(None, description="Upper band edge, Hz (band-pass and band-stop)")
    order: int = Field(4, ge=1, le=24, description="IIR prototype order")
    num_taps: int = Field(101, ge=3, le=20_001, description="FIR length")
    window: str = "hamming"
    beta: float = Field(8.6, ge=0)
    ripple_db: float = Field(1.0, gt=0, le=20, description="Pass-band ripple")
    attenuation_db: float = Field(60.0, gt=0, le=200, description="Stop-band attenuation")
    q: float = Field(30.0, gt=0, description="Notch: centre frequency over -3 dB width")

    @model_validator(mode="after")
    def _check(self) -> "FilterSpec":
        nyquist = self.fs / 2
        band = self.response in ("bandpass", "bandstop")
        if self.f1 >= nyquist:
            raise ParameterError(f"The frequency must be below {nyquist:g} Hz (half of fs).")
        if band and self.f2 is None:
            raise ParameterError("This filter needs two band edges.")
        if band and not self.f1 < self.f2 < nyquist:
            raise ParameterError(f"The band edges must rise and stay below {nyquist:g} Hz.")
        if self.method == "window":
            if self.response in ("highpass", "bandstop", "notch") and self.num_taps % 2 == 0:
                raise ParameterError(
                    "A linear-phase FIR with an even length is always zero at half the sampling "
                    f"frequency, so this response needs an odd length, such as {self.num_taps + 1}."
                )
        elif self.method == "elliptic" and self.attenuation_db <= self.ripple_db:
            raise ParameterError("The attenuation must be larger than the pass-band ripple.")
        return self

    @property
    def is_fir(self) -> bool:
        return self.method == "window"


@dataclass(frozen=True, slots=True)
class DesignedFilter:
    spec: FilterSpec
    taps: NDArray[np.float64] | None
    sos: NDArray[np.float64] | None
    zeros: NDArray[np.complex128]
    poles: NDArray[np.complex128]
    gain: float

    @property
    def is_fir(self) -> bool:
        return self.taps is not None

    @property
    def max_pole_radius(self) -> float:
        return float(np.max(np.abs(self.poles), initial=0.0))

    @property
    def is_stable(self) -> bool:
        return self.is_fir or self.max_pole_radius < 1.0

    def transfer_function(self) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
        """(b, a) for display and export only; high orders lose accuracy in this form."""
        return (self.taps, np.ones(1)) if self.is_fir else ss.sos2tf(self.sos)


def _fir(spec: FilterSpec) -> DesignedFilter:
    w = get_window(spec.window, spec.num_taps, periodic=False, beta=spec.beta)
    edges, response = [spec.f1, spec.f2], spec.response
    if response == "notch":
        half = spec.f1 / spec.q / 2
        if spec.f1 + half >= spec.fs / 2:
            raise ParameterError("The notch reaches half the sampling frequency; raise Q.")
        edges, response = [spec.f1 - half, spec.f1 + half], "bandstop"

    def ideal_lowpass(f: float) -> NDArray[np.float64]:
        m = np.arange(spec.num_taps) - (spec.num_taps - 1) / 2
        return 2 * f / spec.fs * np.sinc(2 * f / spec.fs * m)

    delta = np.zeros(spec.num_taps)
    delta[(spec.num_taps - 1) // 2] = 1.0
    match response:
        case "lowpass":
            h, reference = ideal_lowpass(edges[0]), 0.0
        case "highpass":
            h, reference = delta - ideal_lowpass(edges[0]), spec.fs / 2
        case "bandpass":
            h = ideal_lowpass(edges[1]) - ideal_lowpass(edges[0])
            reference = (edges[0] + edges[1]) / 2
        case _:
            h, reference = delta - ideal_lowpass(edges[1]) + ideal_lowpass(edges[0]), 0.0
    h = h * w
    m = np.arange(spec.num_taps) - (spec.num_taps - 1) / 2
    # Unit gain at the reference frequency in the middle of a pass band.
    h = h / np.sum(h * np.cos(2 * np.pi * reference / spec.fs * m))
    # Root finding is O(N³) and loses meaning for long filters, so the diagram is skipped there.
    zeros = np.roots(h).astype(complex) if spec.num_taps <= 401 else np.zeros(0, complex)
    return DesignedFilter(spec, h, None, zeros, np.zeros(0, complex), float(h[0]))


def _notch(spec: FilterSpec) -> DesignedFilter:
    """Second-order notch: zeros on the unit circle, unit gain at 0 Hz and fs/2."""
    w0 = 2 * np.pi * spec.f1 / spec.fs
    if w0 / spec.q >= np.pi:
        raise ParameterError("The notch is wider than the available band; raise Q.")
    t = np.tan(w0 / spec.q / 2)
    g = 1 / (1 + t)
    b = g * np.array([1, -2 * np.cos(w0), 1])
    a = np.array([1, -2 * g * np.cos(w0), 2 * g - 1])
    zeros, poles = np.exp(1j * w0 * np.array([1, -1])), np.roots(a).astype(complex)
    return DesignedFilter(spec, None, np.concatenate((b, a))[None, :], zeros, poles, float(g))


def design(spec: FilterSpec) -> DesignedFilter:
    if spec.is_fir:
        return _fir(spec)
    if spec.response == "notch":
        return _notch(spec)
    edges = [spec.f1, spec.f2] if spec.response in ("bandpass", "bandstop") else spec.f1
    z, p, k = ss.iirfilter(
        spec.order,
        edges,
        rp=spec.ripple_db,
        rs=spec.attenuation_db,
        btype=spec.response,
        ftype=_SCIPY_NAME[spec.method],
        output="zpk",
        fs=spec.fs,
    )
    sos = ss.zpk2sos(z, p, k)
    if not _sections_are_accurate(sos, z, p, k, np.atleast_1d(edges) / spec.fs):
        raise ParameterError(
            "This filter cannot be computed accurately: the band is too narrow for the order. "
            "Lower the order, widen the band, or lower the sampling frequency."
        )
    return DesignedFilter(spec, None, sos, np.asarray(z, complex), np.asarray(p, complex), float(k))


def _sections_are_accurate(
    sos: NDArray, z: NDArray, p: NDArray, k: float, edges: NDArray[np.float64]
) -> bool:
    """Rounded coefficients must stay stable and keep the designed gain (1 %) at the band edges."""
    if max(np.max(np.abs(np.roots(s[3:]))) for s in sos) >= 1:
        return False
    x = np.exp(2j * np.pi * edges)
    designed = np.abs(k * np.prod(x[:, None] - z, axis=1) / np.prod(x[:, None] - p, axis=1))
    powers = np.stack([np.ones_like(x), 1 / x, 1 / x**2])
    actual = np.abs(np.prod((sos[:, :3] @ powers) / (sos[:, 3:] @ powers), axis=0))
    return bool(np.all(np.abs(actual - designed) <= 0.01 * designed))


def minimum_order(
    method: Method,
    fs: float,
    passband: float | tuple[float, float],
    stopband: float | tuple[float, float],
    ripple_db: float,
    attenuation_db: float,
) -> int:
    """Smallest order (IIR) or length (Kaiser-window FIR) that meets the tolerance scheme."""
    if method == "window":
        width = float(np.min(np.abs(np.subtract(passband, stopband))))
        worst = max(attenuation_db, -20 * np.log10(1 - 10 ** (-ripple_db / 20)))
        taps, _ = ss.kaiserord(worst, width / (fs / 2))
        return int(taps) | 1
    finder = {
        "butterworth": ss.buttord,
        "chebyshev1": ss.cheb1ord,
        "chebyshev2": ss.cheb2ord,
        "elliptic": ss.ellipord,
    }[method]
    return int(finder(passband, stopband, ripple_db, attenuation_db, fs=fs)[0])
