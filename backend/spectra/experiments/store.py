"""Saved experiments: one readable JSON file each. MATLAB reads them with `jsondecode`."""

import os
import platform
import re
import secrets
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import scipy
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .. import __version__
from ..core import ParameterError
from ..settings import write_file

_ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{6}")


class CaseRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=80)
    algorithm: str = ""
    channel: str = ""
    seed: str = ""
    spec: dict[str, Any]
    seconds: float | None = None
    summary: list[dict[str, Any]] = Field(default_factory=list)
    result: dict[str, Any] | None = None
    """None for a stored configuration that has not run."""


class Conditions(BaseModel):
    """Where the numbers were computed."""

    spectra: str = __version__
    python: str = Field(default_factory=platform.python_version)
    numpy: str = np.__version__
    scipy: str = scipy.__version__
    system: str = Field(default_factory=platform.platform)
    processor: str = Field(default_factory=platform.processor)
    processor_threads: int | None = Field(default_factory=os.cpu_count)
    workers: int | None = None


def _new_id() -> str:
    return f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["spectra-experiment-1"] = "spectra-experiment-1"
    id: str = Field(default_factory=_new_id, pattern=rf"^{_ID.pattern}$")
    name: str = Field(min_length=1, max_length=120)
    notes: str = Field("", max_length=5000)
    created: str = Field(default_factory=_now)
    kind: str
    """A study, or `lab/<name>` for the state of a laboratory."""
    cases: list[CaseRecord] = Field(min_length=1, max_length=8)
    conditions: Conditions = Field(default_factory=Conditions)
    screen: dict[str, Any] | None = None
    """The settings as they were on the screen, for a laboratory."""
    imported: bool = False

    @property
    def finished(self) -> bool:
        return all(c.result is not None for c in self.cases)

    def overview(self) -> dict[str, Any]:
        """For the list: everything except settings and results."""
        return {
            **self.model_dump(include={"id", "name", "notes", "created", "kind", "imported"}),
            "finished": self.finished,
            "version": self.conditions.spectra,
            "seconds": sum(c.seconds or 0 for c in self.cases),
            "cases": [c.model_dump(exclude={"spec", "result"}) for c in self.cases],
        }


class ExperimentStore:
    def __init__(self, folder: Path) -> None:
        self.folder = folder / "Experiments"
        self._known: dict[str, tuple[int, dict[str, Any]]] = {}
        self._lock = threading.Lock()

    def _path(self, key: str) -> Path:
        if not _ID.fullmatch(key):  # also keeps the path inside the folder
            raise ParameterError("This is not the number of an experiment.")
        return self.folder / f"{key}.json"

    def save(self, record: Record) -> Record:
        write_file(self._path(record.id), record.model_dump_json(indent=1))
        return record

    def get(self, key: str) -> Record:
        try:
            return Record.model_validate_json(self._path(key).read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ParameterError("This experiment does not exist any more.") from None
        except ValidationError:
            raise ParameterError("The file of this experiment is damaged.") from None

    def list(self) -> list[dict[str, Any]]:
        """Newest first. A damaged file is listed with its problem instead of hiding the others."""
        found = []
        with self._lock:
            for path in sorted(self.folder.glob("*.json"), reverse=True):
                if not _ID.fullmatch(path.stem):
                    continue
                try:
                    changed = path.stat().st_mtime_ns
                    known = self._known.get(path.stem)
                    if known is None or known[0] != changed:
                        known = (changed, self.get(path.stem).overview())
                        self._known[path.stem] = known
                    found.append(known[1])
                except (OSError, ParameterError) as e:
                    found.append({"id": path.stem, "problem": str(e)})
        return found

    def add(self, text: str) -> Record:
        """Take over a file from another computer. Its numbers were not computed here, and the
        record says so."""
        try:
            record = Record.model_validate_json(text)
        except ValidationError:
            raise ParameterError("This file is not a SPECTRA experiment.") from None
        if self._path(record.id).exists():
            raise ParameterError("This experiment is already in the list.")
        record.imported = True
        return self.save(record)

    def remove(self, key: str) -> Path:
        """Move the file to the folder "Deleted", so a mistake can be undone."""
        path = self._path(key)
        target = self.folder.parent / "Deleted" / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.replace(path, target)
        except FileNotFoundError:
            raise ParameterError("This experiment does not exist any more.") from None
        return target
