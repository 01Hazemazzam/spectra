"""One short computation per workspace: a specification in, plots and readings out.

A lab must be deterministic (the seed is part of the specification), so its result can be computed
again for a zoom or an export.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from ..experiments.link import LinkSpec
from ..signals import SignalSpec
from . import adaptive, channel, detection, filtering, generator, modulation, receiver, theory
from .views import Eye, Lines, Points


@dataclass(frozen=True, slots=True)
class Lab:
    spec: type[BaseModel]
    run: Callable[[Any], dict[str, Any]]


LABS: dict[str, Lab] = {
    "generator": Lab(SignalSpec, generator.run),
    "modulation": Lab(modulation.ModulationSpec, modulation.run),
    "filter": Lab(filtering.FilterLabSpec, filtering.run),
    "filter-order": Lab(filtering.OrderSpec, filtering.order),
    "channel": Lab(channel.ChannelLabSpec, channel.run),
    "detection": Lab(detection.DetectionSpec, detection.run),
    "adaptive": Lab(adaptive.AdaptiveSpec, adaptive.run),
    "receiver": Lab(LinkSpec, receiver.run),
    "theory": Lab(theory.TheorySpec, theory.run),
}

__all__ = ["LABS", "Eye", "Lab", "Lines", "Points"]
