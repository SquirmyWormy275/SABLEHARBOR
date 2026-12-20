"""Final preflight refuses changed identities before any evaluation can begin."""

import copy
import importlib.util
import json
import shutil
from pathlib import Path

import pytest


@pytest.fixture
def benchmark():
    path = Path(__file__).resolve().parents[1] / "examples/whole_company_capture_benchmark.py"
    spec = importlib.util.spec_from_file_location("capture_benchmark", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_all_three_published_identities_and_population_preflight(benchmark):
    protocol = json.loads((benchmark.DEFAULT / "freeze.json").read_text())
    checkpoints = benchmark.preflight(protocol, benchmark.DEFAULT)
    assert set(checkpoints) == {"0", "17", "42"}
    assert protocol["population_overlap"] == []
    assert protocol["final_operating_seeds"]["published"] == list(range(5000, 5030))
    assert protocol["final_operating_seeds"]["fresh_holdout"] == list(range(2110000000, 2110000030))


def test_changed_last_checkpoint_refused_before_first_evaluation(benchmark, tmp_path, monkeypatch):
    directory = tmp_path / "evidence"
    directory.mkdir()
    shutil.copytree(benchmark.DEFAULT / "checkpoints", directory / "checkpoints")
    shutil.copyfile(
        benchmark.DEFAULT / "development-selection.json", directory / "development-selection.json"
    )
    path = directory / "checkpoints/checkpoint-42.json.gz"
    path.write_bytes(b"invalid gzip")
    protocol = json.loads((benchmark.DEFAULT / "freeze.json").read_text())
    monkeypatch.setattr(benchmark, "evaluate", lambda *args: pytest.fail("Evaluation started"))
    with pytest.raises((ValueError, OSError)):
        benchmark.run(protocol, directory, tmp_path / "forbidden-output")
    assert not (tmp_path / "forbidden-output").exists()


@pytest.mark.parametrize("field", ["source", "final_operating_seeds", "checkpoints"])
def test_even_rehashed_changed_freeze_refused(benchmark, field):
    protocol = copy.deepcopy(json.loads((benchmark.DEFAULT / "freeze.json").read_text()))
    protocol[field] = {}
    protocol["sha256"] = benchmark.digest({k: v for k, v in protocol.items() if k != "sha256"})
    with pytest.raises(ValueError, match="Frozen source"):
        benchmark.preflight(protocol, benchmark.DEFAULT)
