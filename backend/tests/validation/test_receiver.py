import inspect

import numpy as np
import pytest

from spectra.channels import ChannelSpec, Path
from spectra.core import ParameterError, db, undb
from spectra.experiments.link import LinkBerSpec, LinkSpec, run_link, run_link_ber
from spectra.metrics import ber_awgn
from spectra.modulation import LINEAR_SCHEMES, random_bits
from spectra.receiver import FrameConfig, ReceiverConfig, receive, transmit
from spectra.receiver.equalizer import ChannelEstimate, design_equalizer
from spectra.receiver.frame import PREAMBLE, PREAMBLE_LENGTH
from spectra.signals import gaussian_noise

pytestmark = pytest.mark.validation

# Mild echo channel: deepest fade about -8 dB, so a linear equaliser can undo it.
ECHOES = [
    Path(),
    Path(delay_s=1.4e-6, power_db=-9, phase_deg=70),
    Path(delay_s=3.0e-6, power_db=-14, phase_deg=200),
]


def link(frame=None, rx=None, ebn0=20.0, seed=1, **channel):
    return LinkSpec(
        receiver=ReceiverConfig(frame=FrameConfig(**(frame or {})), **(rx or {})),
        channel=ChannelSpec(**channel),
        ebn0_db=ebn0,
        seed=seed,
    )


def test_receiver_is_never_given_the_answer():
    assert list(inspect.signature(receive).parameters) == ["samples", "fs", "cfg"]
    fields = set(ReceiverConfig.model_fields) | set(FrameConfig.model_fields)
    assert not fields & {"bits", "delay", "cfo_hz", "paths", "snr_db", "ebn0_db", "channel"}
    # Different data through the same channel comes out different, and correct.
    a, b = run_link(link(seed=1)), run_link(link(seed=2))
    assert a.bits.errors == b.bits.errors == 0
    assert not np.array_equal(a.received.bits, b.received.bits)


def test_frame_layout():
    cfg = FrameConfig(payload_symbols=100, pilot_spacing=16)
    np.testing.assert_array_equal(cfg.pilot_positions, [16, 33, 50, 67, 84, 101])
    assert cfg.data_mask.sum() == 100 and cfg.section_length == 106
    np.testing.assert_allclose(np.abs(PREAMBLE), 1)
    tx = transmit(random_bits(cfg.payload_bits, 0), cfg, 0)
    assert np.sum(np.abs(tx.samples) ** 2) == pytest.approx(PREAMBLE_LENGTH + 106, rel=0.05)
    with pytest.raises(ParameterError, match="carries 200 bits"):
        transmit(np.zeros(10, np.uint8), cfg)


@pytest.mark.parametrize("scheme", LINEAR_SCHEMES)
def test_bits_survive_every_impairment_at_once(scheme):
    r = run_link(
        link(
            {"scheme": scheme}, {"channel_taps": 12, "precursors": 4}, 28.0,
            paths=ECHOES, timing_offset=5.3, clock_ppm=20, cfo_hz=-18_000, phase_deg=123,
            phase_noise_hz=2,
        )
    )  # fmt: skip
    assert r.received.detected
    assert r.bits.errors == 0, (r.bits, r.evm)


@pytest.mark.parametrize("cfo", [-30_000.0, -500.0, 0.0, 12_345.6, 30_000.0])
def test_cfo_estimate(cfo):
    r = run_link(link(cfo_hz=cfo, ebn0=15.0)).received
    # Cramér-Rao bound for 256 known symbols, in Hz at 1 Msymbol/s.
    esn0 = undb(15.0) * 2
    crb = 1e6 * np.sqrt(6 / (4 * np.pi**2 * esn0 * 256 * (256**2 - 1)))
    assert abs(r.cfo - cfo) < 6 * crb


@pytest.mark.parametrize("timing", ["preamble", "oerder-meyr", "gardner"])
@pytest.mark.parametrize("delay", [0.0, 2.5, 7.9])
def test_timing_estimate(timing, delay):
    r = run_link(link(rx={"timing": timing}, timing_offset=delay)).received
    expected = 32 * 8 + 8 * 16 / 2 + delay + PREAMBLE_LENGTH * 8  # first payload symbol
    assert np.mean(r.instants[:50]) - 24.5 * 8 == pytest.approx(expected, abs=0.15)


def test_only_the_loop_follows_a_clock_error():
    frame, channel = {"payload_symbols": 20_000}, {"clock_ppm": 50.0}
    r = run_link(link(frame, **channel))
    assert r.bits.errors == 0
    slope = np.polyfit(np.arange(r.received.instants.size), r.received.instants, 1)[0]
    assert 8 / slope - 1 == pytest.approx(50e-6, abs=5e-6)
    assert run_link(link(frame, {"timing": "preamble"}, **channel)).bits.errors > 100


@pytest.mark.parametrize("scheme", ["qpsk", "16qam", "64qam"])
def test_ber_with_real_synchronisation_is_close_to_theory(scheme):
    """Never better than ideal, and at most 0.6 dB worse on a flat channel."""
    ebn0 = {"qpsk": 5.0, "16qam": 9.0, "64qam": 13.0}[scheme]
    spec = LinkBerSpec(
        link=link({"scheme": scheme}, {"channel_taps": 4, "precursors": 1, "equalizer_taps": 15},
                  cfo_hz=7000, timing_offset=3.3, phase_deg=40),
        ebn0_db=[ebn0], min_errors=10**9, max_frames=25,
    )  # fmt: skip
    p = run_link_ber(spec)[0]
    assert p.missed == 0 and p.bits.errors > 300
    low, high = p.bits.interval(0.999)
    assert high > ber_awgn(scheme, ebn0)[0]
    assert low < ber_awgn(scheme, ebn0 - 0.6)[0], (p.bits.rate, p.ber_awgn_theory)


def test_noise_alone_is_not_a_burst():
    cfg = ReceiverConfig()
    for seed in range(30):
        r = receive(gaussian_noise(25_000, 1.0, True, seed), 8e6, cfg)
        assert not r.detected and r.bits is None


def test_low_snr_detection():
    hits = [run_link(link(ebn0=0.0, seed=s, cfo_hz=9000)).received.detected for s in range(30)]
    assert np.mean(hits) > 0.95


def mmse_limit(h, esn0):
    """SINR of an unbiased MMSE linear equaliser with unlimited length."""
    spectrum = np.abs(np.fft.fft(h, 4096)) ** 2
    return 1 / np.mean(1 / (1 + esn0 * spectrum)) - 1


@pytest.mark.parametrize("esn0", [3.0, 30.0, 1000.0])
def test_equalizer_theory(esn0):
    h = np.array([0.1, 0.9, 0.4j, -0.2])
    h = h / np.linalg.norm(h)
    estimate = ChannelEstimate(h, 1, 1 / esn0)
    sinr = {k: design_equalizer(estimate, k, 63).sinr for k in ("none", "zf", "mmse")}
    assert sinr["mmse"] == pytest.approx(mmse_limit(h, esn0), rel=1e-3)
    zf_limit = esn0 / np.mean(1 / np.abs(np.fft.fft(h, 4096)) ** 2)
    assert sinr["zf"] == pytest.approx(zf_limit, rel=1e-3)
    assert sinr["zf"] <= sinr["mmse"] <= esn0  # matched-filter bound


def test_equalizers_on_received_data():
    results = {}
    for kind in ("none", "zf", "mmse"):
        rx = {"equalizer": kind, "channel_taps": 12, "precursors": 4}
        r = run_link(link(None, rx, 12.0, paths=ECHOES))
        results[kind] = r
        # The receiver's own prediction agrees with the measurement against the sent symbols.
        assert db(r.sinr) == pytest.approx(db(r.received.equalizer.sinr), abs=0.8)
    assert results["mmse"].sinr > 1.5 * results["none"].sinr
    assert results["mmse"].sinr > 0.98 * results["zf"].sinr
    assert results["mmse"].sinr < undb(12.0) * 2


@pytest.mark.parametrize("phase", ["pilots", "decisions"])
def test_phase_tracking_removes_phase_noise(phase):
    def errors(mode):
        rx = {"phase": mode, "phase_bandwidth": 0.04}
        spec = LinkBerSpec(link=link({"scheme": "16qam"}, rx, phase_noise_hz=60.0), ebn0_db=[18.0],
                           min_errors=10**9, max_frames=8)  # fmt: skip
        return run_link_ber(spec)[0].bits.rate

    assert errors(phase) < 2e-3 < 2e-2 < errors("none")


def test_same_seed_same_frame():
    a, b = run_link(link(seed=5, ebn0=4.0)), run_link(link(seed=5, ebn0=4.0))
    assert a.received.symbols.tobytes() == b.received.symbols.tobytes() and a.bits == b.bits
