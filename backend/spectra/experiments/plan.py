"""What a study run consists of: one kind of study and one or more cases to compare."""

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from ..core import ParameterError, plain
from .catalog import STUDIES


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=80)
    spec: dict[str, Any] = Field(default_factory=dict)


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    cases: list[Case] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def _check(self) -> "Plan":
        """Every specification is checked and completed with its defaults, so a stored plan says
        everything, even when a later version changes a default."""
        if self.kind not in STUDIES:
            raise ParameterError(f"Unknown study. Use one of: {', '.join(STUDIES)}.")
        labels = [c.label for c in self.cases]
        if len(set(labels)) < len(labels):
            raise ParameterError("Give every case its own name.")
        for case in self.cases:
            case.spec = plain(check_spec(STUDIES[self.kind].spec, case.spec, case.label))
        return self

    def specs(self) -> list[BaseModel]:
        return [STUDIES[self.kind].spec.model_validate(c.spec) for c in self.cases]


def check_spec(model: type[BaseModel], spec: dict[str, Any], label: str) -> BaseModel:
    """Validate and say in one sentence which field of which case is wrong."""
    try:
        return model.model_validate(spec)
    except ValidationError as e:
        first = e.errors()[0]
        field = ".".join(str(p) for p in first["loc"])
        message = first["msg"].removeprefix("Value error, ")
        raise ParameterError(f"{label}: {field + ': ' if field else ''}{message}") from None


def scheme_name(scheme: str) -> str:
    return re.sub(r"^(\d+)(?=qam|ask|fsk)", r"\1-", scheme).upper()


def about(kind: str, spec: dict[str, Any]) -> dict[str, str]:
    """Algorithm, channel conditions and seed in words, for lists and reports."""
    match kind:
        case "ber":
            algorithm, channel, seed = _ber(spec)
        case "link":
            algorithm, channel, seed = _link(spec["link"])
        case "roc":
            algorithm, channel, seed = _roc(spec)
        case "convergence":
            algorithm, channel, seed = _convergence(spec)
        case "classifier":
            algorithm = f"Random forest, {spec['trees']} trees, {len(spec['schemes'])} schemes"
            levels = spec["esn0_db"]
            channel = (
                f"White noise, Es/N0 {min(levels):g} to {max(levels):g} dB; random phase, timing "
                f"and carrier offset up to {spec['max_cfo']:g} of the symbol rate"
            )
            seed = spec["seed"]
        case _:  # a laboratory
            algorithm, seed = kind.removeprefix("lab/").capitalize(), spec.get("seed")
            if "receiver" in spec:
                algorithm, channel, seed = _link(spec)
            else:
                channel = _channel(spec["channel"]) if "channel" in spec else ""
    return {"algorithm": algorithm, "channel": channel, "seed": "" if seed is None else str(seed)}


def _ber(s: dict[str, Any]) -> tuple[str, str, int]:
    name = scheme_name(s["scheme"])
    if s["scheme"].endswith("fsk"):
        name += f", h = {s['fsk_h']:g}, {'coherent' if s['fsk_coherent'] else 'non-coherent'}"
    elif s["mode"] == "waveform":
        name += f", root raised cosine {s['rolloff']:g}, matched filter"
    else:
        name += ", one sample per symbol"
    channel = {
        "none": "White Gaussian noise",
        "rayleigh": "Rayleigh fading, independent per symbol and known to the receiver, and noise",
        "rician": f"Rician fading (K = {s['k_factor_db']:g} dB), independent per symbol and known "
        "to the receiver, and noise",
    }[s["fading"]]
    return name, channel, s["seed"]


TIMING = {"preamble": "timing from the preamble", "oerder-meyr": "Oerder-Meyr timing",
          "gardner": "Gardner timing"}  # fmt: skip
PHASE = {"none": "no phase tracking", "pilots": "pilot phase tracking",
         "decisions": "decision-directed phase tracking"}  # fmt: skip


def _link(s: dict[str, Any]) -> tuple[str, str, int]:
    r = s["receiver"]
    equalizer = "no equaliser" if r["equalizer"] == "none" else (
        f"{r['equalizer'].upper()} equaliser with {r['equalizer_taps']} taps"
    )  # fmt: skip
    parts = [scheme_name(r["frame"]["scheme"]), TIMING[r["timing"]], equalizer, PHASE[r["phase"]]]
    if not r["coarse_cfo"]:
        parts.append("no coarse frequency correction")
    if not r["fine_cfo"]:
        parts.append("no fine frequency correction")
    return ", ".join(parts), _channel(s["channel"]), s["seed"]


def _channel(c: dict[str, Any]) -> str:
    parts = ["White Gaussian noise"]
    paths = c["paths"]
    if c["fading"] != "none":
        kind = "Rayleigh" if c["fading"] == "rayleigh" else f"Rician (K = {c['k_factor_db']:g} dB)"
        speed = f", Doppler {c['doppler_hz']:g} Hz" if c["doppler_hz"] else ", constant per record"
        parts.append(f"{kind} fading{speed}")
    if len(paths) > 1:
        shown = ", ".join(f"{p['delay_s'] * 1e6:g} µs at {p['power_db']:g} dB" for p in paths)
        parts.append(f"{len(paths)} paths ({shown})")
    for key, text in (
        ("cfo_hz", "carrier offset {:g} Hz"), ("phase_deg", "phase {:g}°"),
        ("phase_noise_hz", "phase noise {:g} Hz"), ("timing_offset", "delay {:g} samples"),
        ("clock_ppm", "clock error {:g} ppm"),
        ("impulse_probability", "impulses with probability {:g}"),
    ):  # fmt: skip
        if c[key]:
            parts.append(text.format(c[key]))
    parts += [
        f"{'tone' if i['kind'] == 'tone' else 'band'} interference at {i['frequency']:g} Hz, "
        f"SIR {i['sir_db']:g} dB"
        for i in c["interferers"]
    ]
    return ", ".join(parts)


def _roc(s: dict[str, Any]) -> tuple[str, str, int]:
    if s["detector"] == "energy":
        kind = "constant envelope" if s["signal"] == "constant" else "Gaussian"
        return (
            f"Energy detector over {s['samples']} samples",
            f"White Gaussian noise, {kind} signal at {s['snr_db']:g} dB per sample",
            s["seed"],
        )
    method = s["detector"].removeprefix("cfar-").upper()
    return (
        f"{method}-CFAR with {s['train']} reference cells per side",
        f"Exponential noise power, Swerling 1 target at {s['snr_db']:g} dB per cell",
        s["seed"],
    )


def _convergence(s: dict[str, Any]) -> tuple[str, str, int]:
    names = [
        f"RLS λ = {f['forgetting']:g}" if f["algorithm"] == "rls"
        else f"{f['algorithm'].upper()} μ = {f['mu']:g}"
        for f in s["filters"]
    ]  # fmt: skip
    kind = f"coloured input (pole {s['colour']:g})" if s["colour"] else "white input"
    return (
        f"{', '.join(names)}; {s['filters'][0]['taps']} taps",
        f"Unknown random system, {kind}, measurement noise {-s['snr_db']:g} dB",
        s["seed"],
    )
