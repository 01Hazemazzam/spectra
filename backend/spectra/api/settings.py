import os
import sys
import threading
from typing import Any

from fastapi import APIRouter, Request

from ..core import ParameterError, set_max_samples
from ..jobs import default_workers
from ..selfcheck import run
from ..settings import Settings

router = APIRouter(prefix="/settings")
_check = threading.Lock()


def _state(request: Request) -> dict[str, Any]:
    state = request.app.state
    return {
        **state.settings.model_dump(),
        "workers_now": state.jobs.workers,
        "workers_automatic": default_workers(),
        "processor_threads": os.cpu_count(),
        "folder": str(state.data),
    }


@router.get("")
def read(request: Request) -> dict:
    return _state(request)


@router.post("")
def change(body: Settings, request: Request) -> dict:
    """Applied and stored at once. A running study keeps its workers to its end."""
    state = request.app.state
    workers_changed = body.workers != state.settings.workers
    limit_changed = body.max_samples != state.settings.max_samples
    body.save(state.data)
    state.settings = body
    set_max_samples(body.max_samples)
    if workers_changed or limit_changed:  # workers learn the sample limit when they start
        state.jobs.set_workers(body.workers)
    return _state(request)


@router.post("/open-folder")
def open_folder(request: Request) -> dict:
    if sys.platform != "win32":
        raise ParameterError("Opening the folder works on Windows only.")
    request.app.state.data.mkdir(parents=True, exist_ok=True)
    os.startfile(request.app.state.data)
    return {}


@router.post("/self-check")
def self_check() -> dict:
    """Takes a few seconds; one at a time."""
    if not _check.acquire(blocking=False):
        raise ParameterError("The self-check is already running.")
    try:
        return run()
    finally:
        _check.release()
