"""Chunked Monte Carlo execution.

Chunks are *consumed in index order*, and the stop rule is checked after each one. Chunks that were
started in advance but not needed are thrown away. The result is therefore the same for any number
of workers.
"""

import multiprocessing
import os
import threading
from collections import deque
from collections.abc import Callable
from concurrent.futures import Executor, ProcessPoolExecutor
from typing import Any, Protocol, Self

import numpy as np
from threadpoolctl import threadpool_limits

from ..core.limits import DEFAULT_MAX_SAMPLES, set_max_samples


class Tally(Protocol):
    def __add__(self, other: Self) -> Self: ...


class Cancelled(Exception):
    """The user stopped the run."""


def chunk_seed(seed: int, point: int, chunk: int) -> np.random.SeedSequence:
    """Same child as SeedSequence(seed).spawn(...)[point].spawn(...)[chunk]."""
    return np.random.SeedSequence(seed, spawn_key=(point, chunk))


def _end_with_parent() -> None:
    multiprocessing.parent_process().join()
    os._exit(1)


def _start_worker(max_samples: int) -> None:
    threadpool_limits(1)
    set_max_samples(max_samples)
    # A worker holds both ends of its work queue, so it would wait forever for work from an engine
    # that was killed.
    threading.Thread(target=_end_with_parent, daemon=True).start()


def worker_pool(workers: int, max_samples: int = DEFAULT_MAX_SAMPLES) -> ProcessPoolExecutor:
    return ProcessPoolExecutor(workers, initializer=_start_worker, initargs=(max_samples,))


def run_points[T: Tally](
    chunk: Callable[[Any, int, int], T],
    spec: Any,
    points: int,
    done: Callable[[T], bool],
    max_chunks: int,
    *,
    pool: Executor | None = None,
    lookahead: int = 1,
    on_update: Callable[[int, T, int], None] = lambda point, tally, chunks: None,
    cancelled: Callable[[], bool] = lambda: False,
) -> list[T]:
    """Run `chunk(spec, point, index)` until `done(sum)` or `max_chunks`, for every point."""
    results: list[T] = []
    for point in range(points):
        total: T | None = None
        pending: deque = deque()
        submitted = 0
        try:
            for index in range(max_chunks):
                if cancelled():
                    raise Cancelled
                if pool is None:
                    part = chunk(spec, point, index)
                else:
                    while submitted < max_chunks and len(pending) < lookahead:
                        pending.append(pool.submit(chunk, spec, point, submitted))
                        submitted += 1
                    part = pending.popleft().result()
                total = part if total is None else total + part
                on_update(point, total, index + 1)
                if done(total):
                    break
        finally:
            for future in pending:
                future.cancel()
        results.append(total)
    return results
