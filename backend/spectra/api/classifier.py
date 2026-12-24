import numpy as np
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ..classification import ModulationClassifier
from ..classification.model import example
from ..core import ParameterError

router = APIRouter(prefix="/classifier")


class Trial(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    case: str
    scheme: str
    esn0_db: float = Field(10.0, ge=-30, le=60)
    seed: int = Field(0, ge=0)


@router.post("/try")
def attempt(body: Trial, request: Request) -> dict:
    """One new signal for a classifier of this session. The votes are shares of the trees."""
    model: ModulationClassifier | None = request.app.state.jobs.kept.get(body.case, {}).get(
        "classifier"
    )
    if model is None:
        raise ParameterError("Train this classifier first. It is kept until the program closes.")
    if body.scheme not in model.spec.schemes:
        raise ParameterError("The classifier has not learned this modulation.")
    # A stream of its own: a test signal never repeats a training signal.
    rng = np.random.default_rng(np.random.SeedSequence(body.seed, spawn_key=(2**32 - 1,)))
    votes = model.classify(example(body.scheme, body.esn0_db, model.spec, rng))
    return {"votes": votes, "decision": max(votes, key=votes.__getitem__)}
