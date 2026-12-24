"""The labs through the API: right physics in the readings, complete data behind every plot."""

import csv
import io
import tempfile
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_api import AUTH, TOKEN, unpack

from spectra.api import create_app
from spectra.api import labs as labs_api
from spectra.labs import LABS

NOISE = {"kind": "noise", "power": 1.0}


@pytest.fixture(scope="module")
def http():
    return TestClient(
        create_app(TOKEN, Path(tempfile.gettempdir(), "spectra-unused"), workers=1),
        base_url="http://127.0.0.1",
        headers=AUTH,
    )


@pytest.fixture
def lab(http):
    def run(name, spec, **more):
        r = http.post(f"/labs/{name}", json={"spec": spec, **more})
        assert r.status_code == 200, r.text
        return r.json()

    return run


def series(view, name):
    s = next(s for s in view["series"] if s["name"] == name)
    return unpack(s["x"]), unpack(s["y"])


def test_generator_readings(lab):
    r = lab("generator", {"fs": 48000, "duration": 1, "components": [{"kind": "square"}]})
    # A band-limited square wave of amplitude 1 has almost the power of an ideal one.
    assert r["readings"]["power_db"] == pytest.approx(0, abs=0.15)
    assert r["readings"]["samples"] == 48000
    assert r["readings"]["noise_power_db"] is None


def test_modulation_agrees_with_theory(lab):
    r = lab("modulation", {"scheme": "16qam", "symbols": 50_000, "ebn0_db": 8, "seed": 5})
    m = r["readings"]
    assert m["ber_interval"][0] < m["ber_theory"] < m["ber_interval"][1]
    esn0_db = 8 + 10 * np.log10(4)
    assert m["mer_db"] == pytest.approx(esn0_db, abs=0.1)
    assert len(r["ideal"]["labels"]) == 16 and r["ideal"]["labels"][5] == "0101"
    assert r["received"]["series"][0]["points"] == 50_000
    assert unpack(r["received"]["series"][0]["i"]).size <= 5000


def test_impairments_have_no_theory_value(lab):
    m = lab("modulation", {"phase_deg": 45, "ebn0_db": None})["readings"]
    assert m["ber_theory"] is None and m["ber"]["errors"] > 0


@pytest.mark.parametrize("scheme", ["bpsk", "8psk", "4ask", "2fsk", "4fsk"])
def test_clean_signals_have_no_errors(lab, scheme):
    r = lab("modulation", {"scheme": scheme, "ebn0_db": None})
    assert r["readings"]["ber"]["errors"] == 0
    assert ("received" in r) != scheme.endswith("fsk")


def test_filter_lab(lab):
    tones = [{"kind": "sine", "frequency": f} for f in (1000, 15000)]
    signal = {"fs": 48000, "duration": 0.5, "components": tones}
    spec = {"filter": {"f1": 4000, "method": "elliptic", "order": 6}, "signal": signal}
    r = lab("filter", spec)
    assert r["readings"]["stable"] and r["readings"]["sections"] == 3
    f, before = series(r["spectrum"], "Input")
    after = series(r["spectrum"], "Output")[1]
    # Curves are thinned out separately, so compare the strongest value near each tone.
    low, high = abs(f - 1000) < 100, abs(f - 15000) < 100
    assert after[low].max() == pytest.approx(before[low].max(), abs=1.1)
    assert after[high].max() < before[high].max() - 55
    with pytest.raises(ValueError, match="same sampling"):
        LABS["filter"].spec.model_validate(spec | {"signal": signal | {"fs": 44100}})


def test_filter_order(lab):
    spec = {"method": "butterworth", "passband": [1000], "stopband": [2000], "attenuation_db": 40}
    r = lab("filter-order", spec)
    # Butterworth: n >= log10((10^4 - 1)/(10^0.1 - 1)) / (2 log10(warped ratio))
    warp = np.tan(np.pi * 2000 / 48000) / np.tan(np.pi * 1000 / 48000)
    n = np.log10((10**4 - 1) / (10**0.1 - 1)) / (2 * np.log10(warp))
    assert r == {"order": int(np.ceil(n)), "is_length": False}


def test_channel_lab(lab):
    r = lab("channel", {"esn0_db": 15, "symbols": 20_000})
    assert r["readings"]["sinr_db"] == pytest.approx(15, abs=0.2)
    paths = [{"delay_s": 0}, {"delay_s": 1e-6}]
    r = lab("channel", {"channel": {"paths": paths}})
    assert r["readings"]["delay_spread"] == pytest.approx(0.5e-6)
    # Two equal paths 1 µs apart cancel completely at ±500 kHz.
    f, gain = series(r["response"], "Channel")
    assert gain[np.argmin(abs(f - 5e5))] < -40
    assert gain[np.argmin(abs(f))] == pytest.approx(3.01, abs=0.01)


@pytest.mark.parametrize("fading", ["rayleigh", "rician"])
def test_fading_envelope_follows_theory(lab, fading):
    r = lab("channel", {"channel": {"fading": fading, "k_factor_db": 8}})
    x, measured = series(r["envelope"], "Simulated")
    theory = series(r["envelope"], "Theory")[1]
    assert np.trapezoid(theory, x) == pytest.approx(1, abs=0.01)
    assert np.max(abs(measured - theory)) < 0.08


def test_detection_lab(lab):
    r = lab("detection", {"pfa": 1e-2, "fft_size": 4096, "averages": 4})
    false_alarms = r["readings"]["cells_detected"]
    assert 20 <= false_alarms <= 65  # 41 expected, five standard deviations
    assert r["readings"]["noise_psd_db"] == pytest.approx(-60, abs=0.2)
    tone = {"kind": "cosine", "frequency": 1.25e5, "amplitude": 0.5}
    r = lab("detection", {"scene": {"components": [NOISE, tone]}})
    assert [round(b["peak"], -3) for b in r["found"]] == [125_000]


def test_wide_signal_hides_from_cfar_but_not_from_a_fixed_threshold(lab):
    wide = {"scheme": "qpsk", "frequency": 0, "sps": 4, "power_db": 0}
    r = lab("detection", {"scene": {"components": [NOISE], "carriers": [wide]}})["readings"]
    assert r["cells_over_fixed"] > 60 > 4 * r["cells_detected"]


@pytest.mark.parametrize(
    ("task", "gain"),
    [("canceller", 20), ("enhancer", 12), ("notch", 20), ("excision", 15), ("blanking", 20)],
)
def test_interference_is_reduced(lab, task, gain):
    assert lab("adaptive", {"task": task})["readings"]["improvement_db"] > gain


def test_identification_finds_the_system(lab):
    rls = {"algorithm": "rls", "taps": 8}
    r = lab("adaptive", {"task": "identification", "filter": rls})
    target = series(r["weights"], "True system")[1]
    np.testing.assert_allclose(series(r["weights"], "Adapted")[1], target, atol=0.02)


def test_receiver_lab(lab):
    paths = [{"delay_s": 0}, {"delay_s": 1.2e-6, "power_db": -8, "phase_deg": 60}]
    channel = {"cfo_hz": 3000, "timing_offset": 3.3, "paths": paths}
    r = lab("receiver", {"ebn0_db": 14, "channel": channel})
    assert r["readings"]["detected"] and r["readings"]["ber"]["errors"] == 0
    assert r["readings"]["cfo"] == pytest.approx(3000, abs=100)
    lost = lab("receiver", {"ebn0_db": -20})
    assert not lost["readings"]["detected"] and "final" not in lost


def test_theory_curves(lab):
    r = lab("theory", {"schemes": ["bpsk"], "start_db": 0, "stop_db": 10, "points": 11})
    assert series(r["curves"], "bpsk")[1][0] == pytest.approx(0.0786, abs=1e-4)


def test_zoom_shows_more_detail_and_csv_has_everything(http, lab):
    spec = {"fs": 1e6, "duration": 0.5, "components": [{"kind": "sine", "frequency": 1e5}, NOISE]}
    whole = lab("generator", spec, max_points=1000)["time"]
    x, _ = series(whole, "Amplitude")
    assert whole["points"] == 500_000 and x.size <= 1000
    zoomed = lab("generator", spec, max_points=1000, ranges={"time": [0.1, 0.1005]})["time"]
    x, y = series(zoomed, "Amplitude")
    assert x.size == pytest.approx(500, abs=3) and x[0] <= 0.1 and x[-1] >= 0.1005
    text = http.post("/labs/generator/table.csv", json={"spec": spec, "plot": "time"}).text
    rows = list(csv.reader(io.StringIO(text.split("\n", 2)[2])))
    assert rows[0] == ["Time (s)", "Amplitude"] and len(rows) == 500_001
    at = {float(t): float(v) for t, v in rows[1:]}
    assert at[float(f"{x[10]:.10g}")] == pytest.approx(y[10], rel=1e-5)
    wrong = http.post("/labs/generator/table.csv", json={"spec": spec, "plot": "nothing"})
    assert wrong.status_code == 422


def test_kept_results_are_limited_in_size(http):
    for seed in range(6):
        noise = {"fs": 1e6, "duration": 3, "iq": True, "components": [NOISE], "seed": seed}
        assert http.post("/labs/generator", json={"spec": noise}).status_code == 200
    kept = list(labs_api._results.values())
    assert sum(map(labs_api._size, kept)) <= labs_api.KEEP_BYTES and 1 <= len(kept) < 6


def test_every_lab_runs_with_its_defaults_and_repeats_exactly(http):
    for name, lab in LABS.items():
        if name in ("generator", "filter-order"):
            continue  # these need at least one input
        a, b = lab.run(lab.spec()), lab.run(lab.spec())
        for key, view in a.items():
            for label, y in getattr(view, "series", {}).items():
                np.testing.assert_array_equal(y, b[key].series[label], err_msg=f"{name} {key}")


def test_bugs_are_reported_as_bugs(monkeypatch):
    def broken(spec):
        raise RuntimeError("secret detail")

    monkeypatch.setitem(LABS, "theory", type(LABS["theory"])(LABS["theory"].spec, broken))
    client = TestClient(
        create_app(TOKEN, Path(tempfile.gettempdir(), "spectra-unused"), workers=1),
        base_url="http://127.0.0.1",
        headers=AUTH | {"origin": "http://tauri.localhost"},
    )
    r = client.post("/labs/theory", json={})
    assert r.status_code == 500 and "Internal error" in r.json()["error"]["message"]
    assert "secret" not in r.text
    # Without this header the window could not read the message.
    assert r.headers["access-control-allow-origin"] == "http://tauri.localhost"
