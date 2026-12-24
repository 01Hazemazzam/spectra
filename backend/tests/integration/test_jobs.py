import json
import time
from dataclasses import asdict

import numpy as np
import psutil
import pytest
from test_api import SCENE, start_engine

from spectra.core import db, get_max_samples, plain
from spectra.experiments import BerSpec, run_ber, worker_pool
from spectra.experiments.convergence import ConvergenceSpec, run_convergence
from spectra.experiments.plan import Case, Plan
from spectra.experiments.summary import summarize
from spectra.jobs import FINISHED, JobManager

LONG = {"scheme": "16qam", "ebn0_db": [14.0, 15.0], "min_errors": 10**6, "max_bits": 10**9}


def plan(spec):
    return {"kind": "ber", "cases": [{"label": "Test", "spec": spec}]}


def wait(job, seconds=60):
    end = time.monotonic() + seconds
    while job.state not in FINISHED:
        assert time.monotonic() < end, "the job did not end"
        time.sleep(0.02)
    return job


@pytest.fixture
def manager():
    m = JobManager(workers=2)
    yield m
    m.close()


@pytest.fixture
def engine():
    p, http = start_engine()
    yield p, http
    p.kill()


def test_processes_stay_small(engine):
    """Without the thread limit every process reserved more than 1 GB, enough to bring down other
    programs on the computer."""
    p, http = engine
    job = http.post("/jobs", json=plan(LONG)).json()
    while http.get(f"/jobs/{job['id']}").json()["partial"] is None:
        time.sleep(0.05)
    family = [psutil.Process(p.pid), *psutil.Process(p.pid).children(recursive=True)]
    reserved = [q.memory_info().vms / 2**20 for q in family]  # Windows: private (committed) memory
    http.post(f"/jobs/{job['id']}/cancel")
    assert max(reserved) < 400, reserved


def test_plain_json():
    value = {"a": np.array([1.0, np.nan]), "b": np.int64(3), "c": 1 + 2j, "d": float("inf")}
    assert plain(value) == {"a": [1.0, None], "b": 3, "c": [1.0, 2.0], "d": None}
    with pytest.raises(TypeError):
        plain(object())


def test_job_gives_the_same_curve_as_the_engine(manager):
    spec = {"scheme": "qpsk", "ebn0_db": [0, 4], "min_errors": 500, "seed": 3}
    job = wait(manager.start(Plan(**plan(spec))))
    assert job.state == "done" and job.fraction == 1
    direct = run_ber(BerSpec(**spec))
    assert [p["ber"]["errors"] for p in job.result["cases"][0]["result"]["points"]] == [
        p.bits.errors for p in direct
    ]


def test_bad_plan_is_refused_with_the_name_of_the_case():
    with pytest.raises(ValueError, match="Unknown study"):
        Plan(kind="nonsense", cases=[Case(label="A")])
    with pytest.raises(ValueError, match="Second: ebn0_db: List should have at least 1 item"):
        Plan(kind="ber", cases=[
            Case(label="First", spec={"ebn0_db": [0]}), Case(label="Second", spec={"ebn0_db": []}),
        ])  # fmt: skip
    with pytest.raises(ValueError, match="its own name"):
        Plan(kind="roc", cases=[Case(label="A"), Case(label="A")])


def test_cases_run_one_after_the_other(manager):
    cases = [Case(label=str(n), spec={"ebn0_db": [0, 2], "seed": n}) for n in range(3)]
    job = wait(manager.start(Plan(kind="ber", cases=cases)))
    assert job.state == "done" and len(job.result["cases"]) == 3
    errors = [c["result"]["points"][0]["ber"]["errors"] for c in job.result["cases"]]
    assert len(set(errors)) == 3 and all(c["seconds"] > 0 for c in job.result["cases"])


def children():
    return {p.pid for p in psutil.Process().children(recursive=True)}


def test_idle_workers_give_their_memory_back():
    manager, before = JobManager(workers=2, idle_seconds=0.3), children()
    try:
        for _ in range(2):  # the second study starts new workers
            job = wait(
                manager.start(Plan.model_validate(plan({"ebn0_db": [0, 2], "max_bits": 20_000})))
            )
            assert job.state == "done", job.error
            end = time.monotonic() + 10
            while children() - before:
                assert time.monotonic() < end, "the workers are still there"
                time.sleep(0.05)
    finally:
        manager.close()


def test_workers_know_the_sample_limit():
    with worker_pool(1, 123_456) as pool:
        assert pool.submit(get_max_samples).result() == 123_456


def test_running_and_queued_jobs_can_be_cancelled(manager):
    first, second = manager.start(Plan(**plan(LONG))), manager.start(Plan(**plan(LONG)))
    while first.partial is None:
        time.sleep(0.02)
    manager.cancel(second.id)
    assert second.state == "cancelled"
    began = time.monotonic()
    manager.cancel(first.id)
    wait(first, 5)
    assert first.state == "cancelled" and time.monotonic() - began < 2
    # The manager still works after a cancel.
    assert wait(manager.start(Plan(**plan({"ebn0_db": [0]})))).state == "done"


def test_lost_worker_is_reported_and_replaced(manager):
    job = manager.start(Plan(**plan(LONG)))
    while job.partial is None:
        time.sleep(0.02)
    for child in psutil.Process().children(recursive=True):
        child.kill()
    wait(job, 20)
    assert job.state == "failed" and "worker process" in job.error
    assert wait(manager.start(Plan(**plan({"ebn0_db": [0]})))).state == "done"


def test_progress_stream_and_live_sweeps_during_a_job(engine):
    _, http = engine
    job = http.post("/jobs", json=plan(LONG)).json()
    seen, sweeps = [], []
    with http.stream("GET", f"/jobs/{job['id']}/events") as stream:
        for line in stream.iter_lines():
            seen.append(json.loads(line))
            if seen[-1]["partial"] and len(sweeps) < 5:
                began = time.perf_counter()
                body = {"scenes": [SCENE]}
                assert http.post("/spectrum/sweep", json=body).status_code == 200
                sweeps.append(time.perf_counter() - began)
            if len(sweeps) == 5:
                http.post(f"/jobs/{job['id']}/cancel")
                sweeps.append(0)
    assert seen[-1]["state"] == "cancelled"
    fractions = [s["fraction"] for s in seen]
    assert fractions == sorted(fractions) and seen[0]["state"] in ("queued", "running")
    assert np.median(sweeps[:5]) < 0.5
    assert http.get("/jobs").json()[0]["id"] == job["id"]
    assert http.get("/jobs/unknown").status_code == 422


@pytest.mark.parametrize("how", ["shutdown", "kill"])
def test_no_process_is_left_when_the_engine_ends_during_a_job(engine, how):
    p, http = engine
    job = http.post("/jobs", json=plan(LONG)).json()
    while http.get(f"/jobs/{job['id']}").json()["partial"] is None:
        time.sleep(0.05)
    family = psutil.Process(p.pid).children(recursive=True)
    assert len(family) >= 2
    if how == "shutdown":
        http.post("/shutdown")
    else:
        psutil.Process(http.get("/health").json()["pid"]).kill()
    p.wait(10)
    assert psutil.wait_procs(family, timeout=5)[1] == []


@pytest.mark.validation
def test_convergence_matches_theory_and_does_not_depend_on_workers():
    taps, mu = 8, 0.02
    filters = [
        {"algorithm": "lms", "taps": taps, "mu": mu},
        {"algorithm": "rls", "taps": taps, "forgetting": 0.99},
    ]
    spec = ConvergenceSpec(filters=filters, samples=1500, runs=60, snr_db=20)
    alone = run_convergence(spec)
    with worker_pool(2) as pool:
        shared = run_convergence(spec, pool=pool, lookahead=4)
    for a, b in zip(alone.curves, shared.curves, strict=True):
        np.testing.assert_array_equal(a.excess_mse_db, b.excess_mse_db)
    lms, rls = alone.curves
    # White unit-power input: misalignment = excess error = noise · μM/(2 - μM) (Haykin, small μ),
    # and noise · M(1-λ)/(1+λ) for RLS.
    assert lms.settled_db == pytest.approx(float(db(0.01 * mu * taps / (2 - mu * taps))), abs=0.7)
    assert rls.settled_db == pytest.approx(float(db(0.01 * taps * 0.01 / 1.99)), abs=0.7)
    speed = {m["name"]: m["value"] for m in summarize("convergence", asdict(alone))}
    assert 0 < speed["RLS, λ = 0.99: samples to reach −20 dB"]
    assert (
        speed["RLS, λ = 0.99: samples to reach −20 dB"]
        < speed["LMS, μ = 0.02: samples to reach −20 dB"]
    )


def test_convergence_refuses_unlike_filters():
    with pytest.raises(ValueError, match="same number of taps"):
        ConvergenceSpec(filters=[{"taps": 4}, {"taps": 8}])
