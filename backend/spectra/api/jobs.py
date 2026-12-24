import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from ..jobs import FINISHED, Job, JobManager

router = APIRouter(prefix="/jobs")
INTERVAL = 0.1  # seconds between progress lines


class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    spec: dict = Field(default_factory=dict)


def manager(request: Request) -> JobManager:
    return request.app.state.jobs


@router.post("")
def start(body: JobRequest, request: Request) -> dict:
    return manager(request).start(body.kind, body.spec).snapshot()


@router.get("")
def listing(request: Request) -> list[dict]:
    """Newest first, without results."""
    return [
        {**j.snapshot(), "partial": None, "result": None} for j in reversed(manager(request).all())
    ]


@router.get("/{job_id}")
def state(job_id: str, request: Request) -> dict:
    return manager(request).get(job_id).snapshot()


@router.post("/{job_id}/cancel")
def cancel(job_id: str, request: Request) -> dict:
    return manager(request).cancel(job_id).snapshot()


async def _lines(job: Job) -> AsyncIterator[str]:
    """One JSON object per line. Only the newest state is sent, so a slow reader never lags."""
    seen = -1
    while True:
        finished = job.state in FINISHED
        if job.version != seen:
            seen = job.version
            yield json.dumps(job.snapshot(), allow_nan=False, separators=(",", ":")) + "\n"
        if finished:
            return
        await asyncio.sleep(INTERVAL)


@router.get("/{job_id}/events")
def events(job_id: str, request: Request) -> StreamingResponse:
    """Progress until the job ends. Closing the connection does not cancel the job."""
    return StreamingResponse(
        _lines(manager(request).get(job_id)), media_type="application/x-ndjson"
    )
