import re

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ..core import ParameterError, plain
from ..experiments.catalog import STUDIES
from ..experiments.examples import EXAMPLES
from ..experiments.plan import Plan, about
from ..experiments.store import CaseRecord, Conditions, ExperimentStore, Record
from ..labs import LABS, Eye, Lines, Points
from ..reporting import report, table
from .labs import compute

router = APIRouter(prefix="/experiments")


def store(request: Request) -> ExperimentStore:
    return request.app.state.store


class NewExperiment(BaseModel):
    """One of: a finished job, a plan without results, or the state of a laboratory."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    notes: str = Field("", max_length=5000)
    job: str | None = None
    plan: Plan | None = None
    lab: str | None = None
    spec: dict = Field(default_factory=dict)
    screen: dict | None = None


class Changes(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    notes: str = Field("", max_length=5000)


def _cases(plan: Plan, results: list[dict] | None) -> list[CaseRecord]:
    return [
        CaseRecord(label=c.label, spec=c.spec, **about(plan.kind, c.spec), **found)
        for c, found in zip(plan.cases, results or [{}] * len(plan.cases), strict=True)
    ]  # fmt: skip


def _from_lab(name: str, raw: dict) -> CaseRecord:
    """The readings are stored; plots are computed again from the settings, which gives the same."""
    spec, result = compute(name, raw)
    readings = {k: v for k, v in result.items() if not isinstance(v, (Lines, Points, Eye))}
    settings = plain(spec)
    return CaseRecord(label="Settings", spec=settings, **about(f"lab/{name}", settings),
                      result=plain(readings))  # fmt: skip


@router.get("")
def listing(request: Request) -> list[dict]:
    return store(request).list()


@router.get("/examples")
def examples() -> list[dict]:
    """With every setting filled in, as the screen needs them."""
    return [e | Plan(kind=e["kind"], cases=e["cases"]).model_dump() for e in EXAMPLES]


@router.post("")
def create(body: NewExperiment, request: Request) -> dict:
    if sum(x is not None for x in (body.job, body.plan, body.lab)) != 1:
        raise ParameterError("Give one of: a job, a plan or a laboratory.")
    conditions = Conditions()
    if body.job is not None:
        # Results come from the engine's own memory, never from the window.
        job = request.app.state.jobs.get(body.job)
        if job.state != "done":
            raise ParameterError("Only a finished study can be saved with its results.")
        kind, cases = job.plan.kind, _cases(job.plan, job.result["cases"])
        conditions.workers = job.workers
    elif body.plan is not None:
        kind, cases = body.plan.kind, _cases(body.plan, None)
    else:
        kind, cases = f"lab/{body.lab}", [_from_lab(body.lab, body.spec)]
    record = Record(name=body.name, notes=body.notes, kind=kind, cases=cases, screen=body.screen,
                    conditions=conditions)  # fmt: skip
    return store(request).save(record).overview()


@router.post("/import")
async def take(request: Request) -> dict:
    return store(request).add((await request.body()).decode("utf-8", errors="replace")).overview()


@router.get("/{key}")
def read(key: str, request: Request) -> dict:
    return store(request).get(key).model_dump()


@router.post("/{key}")
def change(key: str, body: Changes, request: Request) -> dict:
    record = store(request).get(key)
    record.name, record.notes = body.name, body.notes
    return store(request).save(record).overview()


@router.delete("/{key}")
def remove(key: str, request: Request) -> dict:
    return {"moved_to": str(store(request).remove(key))}


def _known_kind(record: Record) -> None:
    if record.kind not in STUDIES and record.kind.removeprefix("lab/") not in LABS:
        raise ParameterError("This version of SPECTRA does not know this kind of experiment.")


@router.get("/{key}/{part}")
def export(key: str, part: str, request: Request) -> Response:
    record = store(request).get(key)
    match part:
        case "record.json":
            return Response(record.model_dump_json(indent=1), media_type="application/json")
        case "table.csv" | "report.pdf" if not record.finished:
            raise ParameterError("This experiment has no results yet. Run it first.")
        case "table.csv":
            return Response(table(record), media_type="text/csv; charset=utf-8")
        case "report.pdf":
            _known_kind(record)
            views = None
            if record.kind.startswith("lab/"):
                views = compute(record.kind.removeprefix("lab/"), record.cases[0].spec)[1]
            return Response(report(record, views), media_type="application/pdf")
    raise ParameterError(f"Unknown export '{re.sub(r'[^a-z.]', '', part)}'.")
