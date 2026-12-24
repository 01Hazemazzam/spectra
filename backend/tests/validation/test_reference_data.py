"""The stored reference data for MATLAB must still be what the engine calculates."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).parents[3]
_spec = importlib.util.spec_from_file_location(
    "reference_data", ROOT / "scripts" / "reference_data.py"
)
reference_data = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reference_data)


@pytest.mark.parametrize("name", list(reference_data.DATASETS))
def test_stored_reference_data_matches_the_engine(name):
    config, files = reference_data.DATASETS[name]()
    folder = reference_data.FOLDER / name
    stored = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    stored.pop("made_with")
    assert stored.keys() == config.keys()
    for key, value in config.items():
        assert stored[key] == (value if isinstance(value, str) else pytest.approx(value, rel=1e-9))
    assert {p.stem for p in folder.glob("*.csv")} == set(files)
    for file, columns in files.items():
        lines = (folder / f"{file}.csv").read_text(encoding="utf-8").splitlines()
        assert lines[0].split(",") == list(columns)
        table = np.array([[float(v) for v in line.split(",")] for line in lines[1:]])
        for j, (column, values) in enumerate(columns.items()):
            scale = np.nanmax(np.abs(values))
            np.testing.assert_allclose(
                table[:, j], values, rtol=0, atol=1e-9 * scale, err_msg=f"{file}.{column}"
            )
