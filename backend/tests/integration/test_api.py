import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import numpy as np
import psutil
import pytest
from fastapi.testclient import TestClient

from spectra.api import create_app
from spectra.api.encoding import envelope, max_columns

TOKEN = "test-token-0123456789"
AUTH = {"x-spectra-token": TOKEN}
SCENE = {"components": [{"kind": "cosine", "frequency": 1e5}, {"kind": "noise", "power": 1e-6}]}


def unpack(a):
    return np.frombuffer(base64.b64decode(a["data"]), a["dtype"]).reshape(a["shape"])


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(TOKEN, tmp_path), base_url="http://127.0.0.1", headers=AUTH)


def test_access_control(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/health", headers={"x-spectra-token": "wrong"}).status_code == 401
    assert client.get("/health", headers={"host": "evil.example"}).status_code == 400
    preflight = {"origin": "https://evil.example", "access-control-request-method": "POST"}
    assert "access-control-allow-origin" not in client.options("/health", headers=preflight).headers
    preflight["origin"] = "http://tauri.localhost"
    assert client.options("/health", headers=preflight).status_code == 200
    with pytest.raises(ValueError):
        create_app("short", Path())


def test_sweep(client):
    r = client.post(
        "/spectrum/sweep", json={"scenes": [SCENE, SCENE], "settings": {"waterfall_rows": 4}}
    )
    assert r.status_code == 200
    first, second = r.json()["traces"]
    x, y = unpack(first["freqs"]), unpack(first["level_db"])
    assert x[np.argmax(y)] == pytest.approx(1e5, abs=first["bin_width"])
    assert first["peaks"][0]["level_db"] == pytest.approx(0, abs=0.05)
    assert unpack(first["waterfall"]).shape == (4, 900) and second["waterfall"] is None


def test_csv_export_has_every_bin(client):
    body = {"scenes": [SCENE], "settings": {"fft_size": 16_384}}
    lines = client.post("/spectrum/sweep.csv", json=body).text.splitlines()
    data = np.loadtxt([x for x in lines if not x.startswith("#")], delimiter=",", skiprows=1)
    assert data.shape == (16_384, 5)
    assert data[np.argmax(data[:, 2]), 0] == pytest.approx(1e5, abs=100)
    np.testing.assert_allclose(10 * np.log10(data[:, 1]), data[:, 2], atol=1e-6)


def test_errors_are_readable(client):
    r = client.post("/spectrum/sweep", json={"scenes": [{"components": []}]})
    assert r.status_code == 422 and r.json()["error"]["message"] == "Add at least one signal."
    body = {"scenes": [SCENE], "settings": {"fft_size": 262_144, "span": 1000}}
    r = client.post("/spectrum/sweep", json=body)
    assert r.status_code == 422 and "the limit is 5,000,000" in r.json()["error"]["message"]


def test_display_reduction_keeps_extremes():
    y = np.random.default_rng(0).standard_normal(100_003)
    y[[17, 50_000, 100_002]] = 50, -60, 70
    x, reduced = envelope(np.arange(y.size, dtype=float), y, 1000)
    assert reduced.size <= 1000 and {50, -60, 70} <= set(reduced) and np.all(np.diff(x) > 0)
    assert max_columns(y[None, :], 100).max() == 70


# Set this to build/engine/spectra-engine/spectra-engine.exe to test the packaged program instead.
PACKAGED = os.environ.get("SPECTRA_ENGINE_EXE") and os.path.abspath(
    os.environ["SPECTRA_ENGINE_EXE"]
)
ENGINE = [PACKAGED] if PACKAGED else [sys.executable, "-m", "spectra.api"]
DATA = tempfile.TemporaryDirectory(prefix="spectra-test-", ignore_cleanup_errors=True)


def start_engine(*args):
    # The folder of the user is never touched by a test.
    env = {
        "SPECTRA_DATA": tempfile.mkdtemp(dir=DATA.name),
        **os.environ,
        "SPECTRA_TOKEN": TOKEN,
    }
    p = subprocess.Popen([*ENGINE, "--workers", "2", *args], stdout=subprocess.PIPE, env=env)
    port = json.loads(p.stdout.readline())["port"]
    return p, httpx.Client(base_url=f"http://127.0.0.1:{port}", headers=AUTH, timeout=20)


def test_process_starts_answers_and_stops():
    p, http = start_engine()
    try:
        assert http.get("/health").json()["pid"] in {
            p.pid, *(c.pid for c in psutil.Process(p.pid).children(recursive=True))
        }  # fmt: skip
        http.post("/shutdown")
        assert p.wait(10) == 0
    finally:
        p.kill()


def test_engine_ends_with_its_parent():
    parent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    p, http = start_engine("--parent-pid", str(parent.pid))
    try:
        assert http.get("/health").status_code == 200
        for child in psutil.Process(parent.pid).children(recursive=True):
            child.kill()
        parent.kill()
        began = time.monotonic()
        assert p.wait(10) == 0 and time.monotonic() - began < 8
    finally:
        p.kill()
        parent.kill()


def test_token_is_required_to_start():
    env = {k: v for k, v in os.environ.items() if k != "SPECTRA_TOKEN"}
    p = subprocess.run(ENGINE, env=env, capture_output=True, timeout=30)
    assert p.returncode == 2


def test_self_check():
    p = subprocess.run([*ENGINE, "--self-check"], capture_output=True, timeout=90)
    report = json.loads(p.stdout)
    assert p.returncode == 0 and report["ok"], report


def test_labs_work_in_the_running_engine():
    """Each lab once, in a process of its own: the packaged program must contain all of them."""
    p, http = start_engine()
    try:
        for name in ("modulation", "filter", "channel", "detection", "adaptive", "receiver"):
            r = http.post(f"/labs/{name}", json={})
            assert r.status_code == 200 and r.json()["readings"], f"{name}: {r.text[:300]}"
        http.post("/shutdown")
        assert p.wait(10) == 0
    finally:
        p.kill()
