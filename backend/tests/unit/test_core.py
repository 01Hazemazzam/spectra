import numpy as np
import pytest

from spectra.core import (
    LimitError,
    ParameterError,
    Signal,
    check_samples,
    db,
    make_rng,
    set_max_samples,
    spawn_seeds,
    undb,
)
from spectra.core.limits import DEFAULT_MAX_SAMPLES


def test_db_round_trip_and_floor():
    assert db(100.0) == pytest.approx(20.0)
    assert undb(db(0.37)) == pytest.approx(0.37)
    assert db(0.0) == -300.0


def test_signal_rejects_bad_input():
    with pytest.raises(ParameterError):
        Signal(np.array([1.0, np.nan]), 1.0)
    with pytest.raises(ParameterError):
        Signal(np.zeros((2, 2)), 1.0)
    with pytest.raises(ParameterError):
        Signal(np.array([]), 1.0)
    with pytest.raises(ParameterError):
        Signal(np.ones(4), 0.0)


def test_signal_properties():
    s = Signal(np.array([1, 1j, -1, -1j]), 8.0)
    assert s.is_complex and s.power == pytest.approx(1.0) and s.duration == 0.5
    np.testing.assert_allclose(s.time, [0, 0.125, 0.25, 0.375])


def test_sample_limit():
    try:
        set_max_samples(2048)
        assert check_samples(2048) == 2048
        with pytest.raises(LimitError):
            check_samples(2049)
    finally:
        set_max_samples(DEFAULT_MAX_SAMPLES)


def test_spawned_seeds_depend_only_on_index():
    a = [make_rng(s).standard_normal(4) for s in spawn_seeds(7, 5)]
    b = [make_rng(s).standard_normal(4) for s in spawn_seeds(7, 9)[:5]]
    np.testing.assert_array_equal(a, b)
    assert not np.array_equal(a[0], a[1])
    with pytest.raises(ParameterError):
        make_rng(-1)
