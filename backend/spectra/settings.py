"""The data folder and the settings of the program, stored as plain files the user can read."""

import ctypes
import os
import sys
import uuid
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .core.limits import DEFAULT_MAX_SAMPLES


def _documents() -> Path:
    if sys.platform == "win32":  # The folder may have been moved, for example into OneDrive.
        documents = uuid.UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7").bytes_le
        found = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(documents, 0, None, ctypes.byref(found)) == 0:
            path = Path(found.value)
            ctypes.windll.ole32.CoTaskMemFree(found)
            return path
    return Path.home() / "Documents"


def data_folder() -> Path:
    return Path(os.environ.get("SPECTRA_DATA") or _documents() / "SPECTRA")


def write_file(path: Path, text: str) -> None:
    """All or nothing: a crash or a full disk never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(f".{uuid.uuid4().hex[:8]}.tmp")
    try:
        draft.write_text(text, encoding="utf-8")
        os.replace(draft, path)
    finally:
        draft.unlink(missing_ok=True)


class Settings(BaseModel):
    model_config = ConfigDict(extra="ignore")

    max_samples: int = Field(DEFAULT_MAX_SAMPLES, ge=100_000, le=100_000_000)
    workers: int | None = Field(None, ge=1, le=61, description="None: chosen from the free memory")

    @classmethod
    def load(cls, folder: Path) -> "Settings":
        """A missing or damaged file gives the defaults; the program must start in any case."""
        try:
            return cls.model_validate_json((folder / "settings.json").read_text(encoding="utf-8"))
        except (OSError, ValidationError):
            return cls()

    def save(self, folder: Path) -> None:
        write_file(folder / "settings.json", self.model_dump_json(indent=2))
