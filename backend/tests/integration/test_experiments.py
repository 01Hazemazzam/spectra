import csv
import io
import json
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_api import AUTH, TOKEN

from spectra.api import create_app
from spectra.core import get_max_samples, set_max_samples
from spectra.experiments.examples import EXAMPLES
from spectra.experiments.plan import Plan, about
from spectra.experiments.summary import crossing, crossing_interval, summarize
from spectra.metrics import ber_awgn

SMALL = {
    "ber": {"ebn0_db": [0, 4, 8], "min_errors": 50, "max_bits": 40_000},
    "link": {"ebn0_db": [4, 8], "max_frames": 2, "link": {"channel": {"cfo_hz": 500}}},
    "roc": {"trials": 2000, "pfa": [0.01, 0.1, 0.5]},
    "convergence": {"runs": 3, "samples": 400},
    "classifier": {"schemes": ["bpsk", "qpsk"], "symbols": 256, "train_per_class": 6,
                   "test_per_class": 6, "trees": 10},
}  # fmt: skip


@pytest.fixture
def folder(tmp_path):
    return tmp_path


@pytest.fixture
def http(folder):
    app = create_app(TOKEN, folder, workers=1)
    yield TestClient(app, base_url="http://127.0.0.1", headers=AUTH)
    app.state.jobs.close()
    set_max_samples(5_000_000)


def run(http, kind, *specs):
    cases = [{"label": f"Case {i + 1}", "spec": s} for i, s in enumerate(specs)]
    job = http.post("/jobs", json={"kind": kind, "cases": cases}).json()
    for _ in range(3000):
        state = http.get(f"/jobs/{job['id']}").json()
        if state["state"] in ("done", "failed"):
            assert state["state"] == "done", state["error"]
            return state
        time.sleep(0.02)
    raise AssertionError("the study did not end")


@pytest.mark.parametrize("kind", SMALL)
def test_every_study_is_saved_exported_and_reported(http, folder, kind):
    job = run(http, kind, SMALL[kind], SMALL[kind] | (
        {"link": {"seed": 7}} if kind == "link" else {"seed": 7}))  # fmt: skip
    saved = http.post("/experiments", json={"name": "Größe µ <b>", "job": job["id"]}).json()
    assert saved["finished"] and [c["seed"] for c in saved["cases"]] == ["0", "7"]
    record = http.get(f"/experiments/{saved['id']}").json()
    # What is stored is what the engine computed, and the settings are complete.
    for stored, computed in zip(record["cases"], job["result"]["cases"], strict=True):
        assert stored["result"] == computed["result"] and stored["seconds"] > 0
        assert stored["algorithm"] and stored["channel"] and len(stored["spec"]) >= 4
    assert record["conditions"]["workers"] == 1 and record["conditions"]["numpy"]
    on_disk = json.loads((folder / "Experiments" / f"{saved['id']}.json").read_text("utf-8"))
    assert on_disk == record

    text = http.get(f"/experiments/{saved['id']}/table.csv").text
    rows = list(csv.DictReader(line for line in io.StringIO(text) if not line.startswith("#")))
    assert {r["case"] for r in rows} == {"Case 1", "Case 2"}
    if kind == "ber":
        points = record["cases"][0]["result"]["points"]
        assert [int(r["ber_errors"]) for r in rows[:3]] == [p["ber"]["errors"] for p in points]
    pdf = http.get(f"/experiments/{saved['id']}/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and len(pdf.content) > 50_000


def test_same_seed_gives_the_same_record(http):
    a, b = (run(http, "ber", SMALL["ber"])["result"]["cases"][0]["result"] for _ in range(2))
    assert a == b


def test_laboratory_state(http):
    spec = {"receiver": {"frame": {"scheme": "16qam"}}, "ebn0_db": 16, "seed": 5}
    body = {"name": "Receiver", "lab": "receiver", "spec": spec, "screen": {"any": 1}}
    saved = http.post("/experiments", json=body).json()
    record = http.get(f"/experiments/{saved['id']}").json()
    direct = http.post("/labs/receiver", json={"spec": spec}).json()
    assert record["cases"][0]["result"]["readings"] == direct["readings"]
    assert record["screen"] == {"any": 1} and "16-QAM" in record["cases"][0]["algorithm"]
    assert http.get(f"/experiments/{saved['id']}/report.pdf").content.startswith(b"%PDF")


def test_plan_without_results(http):
    plan = {"kind": "ber", "cases": [{"label": "A", "spec": {"ebn0_db": [1]}}]}
    saved = http.post("/experiments", json={"name": "Later", "plan": plan}).json()
    assert not saved["finished"]
    stored = http.get(f"/experiments/{saved['id']}").json()["cases"][0]
    assert stored["spec"]["min_errors"] == 200 and stored["result"] is None
    refused = http.get(f"/experiments/{saved['id']}/report.pdf")
    assert refused.status_code == 422 and "no results yet" in refused.json()["error"]["message"]


def test_rename_import_delete_and_damaged_files(http, folder):
    body = {"name": "One", "lab": "generator", "spec": {"duration": 0.01, "components": [{}]}}
    saved = http.post("/experiments", json=body).json()
    key = saved["id"]
    changed = {"name": "Two", "notes": "why"}
    assert http.post(f"/experiments/{key}", json=changed).json()["name"] == "Two"
    exported = http.get(f"/experiments/{key}/record.json").content
    again = http.post("/experiments/import", content=exported)
    assert again.status_code == 422 and "already" in again.json()["error"]["message"]

    moved = http.delete(f"/experiments/{key}").json()["moved_to"]
    assert http.get("/experiments").json() == []
    assert json.loads(open(moved, encoding="utf-8").read())["name"] == "Two"
    taken = http.post("/experiments/import", content=exported).json()
    assert taken["imported"] and taken["id"] == key
    assert http.post("/experiments/import", content=b"{}").status_code == 422

    (folder / "Experiments" / "20260101-000000-abcdef.json").write_text("{ broken")
    listed = http.get("/experiments").json()
    assert [e["id"] for e in listed] == [key, "20260101-000000-abcdef"]
    assert "damaged" in listed[1]["problem"]


@pytest.mark.parametrize("key", ["..%2F..%2Fsettings", "settings", "20260101-000000-abcdef"])
def test_no_file_outside_the_store_can_be_reached(http, key):
    assert http.get(f"/experiments/{key}").status_code in (404, 422)
    assert http.delete(f"/experiments/{key}").status_code in (404, 422)


def test_settings_are_applied_and_survive_a_restart(http, folder):
    now = http.get("/settings").json()
    assert now["max_samples"] == 5_000_000 and now["folder"] == str(folder)
    assert http.post("/settings", json={"max_samples": 5}).status_code == 422
    changed = http.post("/settings", json={"max_samples": 200_000, "workers": 2}).json()
    assert changed["workers_now"] == 2 and get_max_samples() == 200_000
    set_max_samples(5_000_000)
    second = create_app(TOKEN, folder)
    assert get_max_samples() == 200_000 and second.state.jobs.workers == 2
    second.state.jobs.close()
    (folder / "settings.json").write_text("{ broken")
    third = create_app(TOKEN, folder)
    assert third.state.settings.max_samples == 5_000_000
    third.state.jobs.close()


def test_examples_are_valid_plans(http):
    sent = http.get("/experiments/examples").json()
    assert sent[3]["cases"][0]["spec"]["link"]["channel"]["paths"][0]["power_db"] == 0
    assert len({e["id"] for e in EXAMPLES}) == len(EXAMPLES) >= 9
    for e in EXAMPLES:
        plan = Plan(kind=e["kind"], cases=e["cases"])
        assert all(about(plan.kind, c.spec)["algorithm"] for c in plan.cases)


def test_crossing_is_found_between_points():
    x = np.arange(0, 11.0)
    exact = 6.7895  # dB, BPSK at BER 1e-3: Q(sqrt(2 Eb/N0)) = 1e-3
    assert crossing(x, ber_awgn("bpsk", x), 1e-3) == pytest.approx(exact, abs=0.03)
    assert crossing([0, 1], [0.1, 0.05], 1e-3) is None  # never reached
    assert crossing([0, 1, 2], [0.1, 0.0, 0.0], 1e-3) is None  # no errors: no logarithm
    assert crossing([5, 6], [1e-4, 1e-5], 1e-3) is None  # already below at the start
    points = [
        {"ebn0_db": x, "ber": {"low": 0.8 * 10**-x, "high": 1.2 * 10**-x}} for x in (2.0, 3.0, 4.0)
    ]
    low, high = crossing_interval(points, 1e-3)
    assert low == pytest.approx(3 + np.log10(0.8)) and high == pytest.approx(3 + np.log10(1.2))
    assert summarize("lab/filter", {}) == []


def test_trained_classifier_names_new_signals(http):
    trial = {"case": "Case 1", "scheme": "qpsk", "esn0_db": 20}
    refused = http.post("/classifier/try", json=trial)
    assert refused.status_code == 422 and "Train" in refused.json()["error"]["message"]
    run(http, "classifier", SMALL["classifier"])
    answers = [http.post("/classifier/try", json=trial | {"seed": s}).json() for s in range(5)]
    assert sum(a["decision"] == "qpsk" for a in answers) >= 4
    assert all(sum(a["votes"].values()) == pytest.approx(1) for a in answers)
    assert http.post("/classifier/try", json=trial | {"scheme": "64qam"}).status_code == 422
