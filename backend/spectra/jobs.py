"""Background work: one study at a time, with progress, partial results and cancel.

Studies run in one thread and hand their Monte Carlo chunks to worker processes, so the interface
and the live analyser stay responsive.
"""

import logging
import os
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, field
from typing import Any, Literal

import psutil

from .core import ParameterError, SpectraError
from .experiments import Cancelled, worker_pool
from .experiments.catalog import STUDIES, Progress

State = Literal["queued", "running", "done", "cancelled", "failed"]
FINISHED = ("done", "cancelled", "failed")
KEEP_FINISHED = 20
log = logging.getLogger("spectra.jobs")


@dataclass(slots=True)
class Job:
    kind: str
    spec: Any
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    state: State = "queued"
    fraction: float = 0.0
    partial: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    error: str | None = None
    created: float = field(default_factory=time.time)
    started: float | None = None
    finished: float | None = None
    version: int = 0
    """Grows with every change; a listener compares it to know when to look again."""
    stop: threading.Event = field(default_factory=threading.Event)

    def snapshot(self) -> dict[str, Any]:
        end = self.finished or time.time()
        return {
            "id": self.id,
            "kind": self.kind,
            "state": self.state,
            "fraction": self.fraction,
            "seconds": end - self.started if self.started else 0.0,
            "partial": None if self.state in FINISHED else self.partial,
            "result": self.result,
            "error": self.error,
        }


WORKER_MEMORY = 400 * 2**20  # a worker needs about 110 MB; the rest is room for its data


def default_workers() -> int:
    """Leave two processor threads for the interface and the live analyser, and half of the free
    memory for other programs."""
    by_memory = psutil.virtual_memory().available // 2 // WORKER_MEMORY
    return max(1, min(12, (os.cpu_count() or 2) - 2, by_memory))


class JobManager:
    def __init__(self, workers: int | None = None) -> None:
        self.workers = workers or default_workers()
        self.kept: dict[str, Any] = {}
        """Results that stay in memory, such as the trained classifier."""
        self._jobs: OrderedDict[str, Job] = OrderedDict()
        self._lock = threading.Lock()
        self._thread = ThreadPoolExecutor(1, thread_name_prefix="study")
        self._pool: ProcessPoolExecutor | None = None

    def start(self, kind: str, spec: dict[str, Any]) -> Job:
        if kind not in STUDIES:
            raise ParameterError(f"Unknown study. Use one of: {', '.join(STUDIES)}.")
        job = Job(kind, STUDIES[kind].spec.model_validate(spec))
        with self._lock:
            self._jobs[job.id] = job
            old = [j.id for j in self._jobs.values() if j.state in FINISHED][:-KEEP_FINISHED]
            for key in old:
                del self._jobs[key]
        self._thread.submit(self._run, job)
        return job

    def get(self, job_id: str) -> Job:
        job = self._jobs.get(job_id)
        if job is None:
            raise ParameterError("This job does not exist any more.")
        return job

    def all(self) -> list[Job]:
        with self._lock:
            return list(self._jobs.values())

    def cancel(self, job_id: str) -> Job:
        job = self.get(job_id)
        job.stop.set()
        if job.state == "queued":
            self._finish(job, "cancelled")
        return job

    def set_workers(self, workers: int) -> None:
        """Takes effect with the next study."""
        if not 1 <= workers <= 61:  # Windows cannot wait for more processes than this
            raise ParameterError("Use between 1 and 61 worker processes.")
        self._thread.submit(self._drop_pool)
        self.workers = workers

    def close(self) -> None:
        for job in self.all():
            job.stop.set()
        self._thread.shutdown(wait=False, cancel_futures=True)
        end_child_processes()

    def _finish(self, job: Job, state: State, error: str | None = None) -> None:
        job.state, job.error, job.finished = state, error, time.time()
        job.version += 1

    def _drop_pool(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None

    def _run(self, job: Job) -> None:
        if job.state != "queued":
            return
        job.state, job.started = "running", time.time()
        job.version += 1

        def report(fraction: float, partial: dict[str, Any] | None) -> None:
            job.fraction = max(job.fraction, min(fraction, 1.0))
            if partial is not None:
                job.partial = partial
            job.version += 1

        try:
            if self._pool is None:
                self._pool = worker_pool(self.workers)
            progress = Progress(self._pool, 2 * self.workers, report, job.stop.is_set, self.kept)
            job.result = STUDIES[job.kind].run(job.spec, progress)
            job.fraction = 1.0
            self._finish(job, "done")
        except Cancelled:
            self._finish(job, "cancelled")
        except SpectraError as e:
            self._finish(job, "failed", str(e))
        except BrokenProcessPool:
            self._drop_pool()
            message = "A worker process ended unexpectedly, perhaps for lack of memory. Try again."
            self._finish(job, "failed", message)
        except MemoryError:
            self._finish(job, "failed", "Not enough memory for this study. Make it smaller.")
        except Exception as e:
            log.exception("Study %s failed", job.kind)
            self._finish(job, "failed", f"Internal error: {type(e).__name__}: {e}")


def end_child_processes() -> None:
    """Workers finish their chunk before they notice a closed pool; do not wait for that."""
    for child in psutil.Process().children(recursive=True):
        try:
            child.terminate()
        except psutil.NoSuchProcess:
            pass
