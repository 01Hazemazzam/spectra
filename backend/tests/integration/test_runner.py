import pytest

from spectra.experiments import BerSpec, Cancelled, run_ber, worker_pool

SPEC = BerSpec(
    ebn0_db=[0, 4, 6], scheme="16qam", min_errors=300, max_bits=300_000, chunk_symbols=3000, seed=3
)


def test_result_does_not_depend_on_the_number_of_workers():
    alone = run_ber(SPEC)
    with worker_pool(3) as pool:
        assert run_ber(SPEC, pool=pool, lookahead=5) == alone
        assert run_ber(SPEC, pool=pool, lookahead=2) == alone
    assert run_ber(SPEC.model_copy(update={"seed": 4})) != alone


def test_progress_and_cancel():
    seen = []
    run_ber(SPEC, on_update=lambda i, p, f: seen.append((i, f)))
    assert [i for i, _ in seen] == sorted(i for i, _ in seen) and seen[-1] == (2, 1.0)
    calls = iter([False, False, True])
    with pytest.raises(Cancelled):
        run_ber(SPEC, cancelled=lambda: next(calls))


def test_stop_rules():
    points = run_ber(SPEC)
    assert points[0].bits.errors >= 300 and points[0].bits.total < 300_000
    high = run_ber(SPEC.model_copy(update={"ebn0_db": [20.0], "max_bits": 50_000}))[0]
    assert high.bits.errors == 0 and high.bits.total == 60_000  # whole chunks
    assert high.bits.interval()[1] > 0
