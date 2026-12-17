"""Preflight refuses changed identities before any final case."""

import copy
import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def benchmark(monkeypatch):
    examples = Path(__file__).resolve().parents[1] / "examples"
    monkeypatch.syspath_prepend(str(examples))
    path = examples / "capital_abstention_benchmark.py"
    spec = importlib.util.spec_from_file_location("capital_benchmark", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_all_three_identities_and_population_preflight(benchmark):
    protocol = benchmark.read(benchmark.DEFAULT / "freeze.json")
    checkpoints = benchmark.preflight(protocol, benchmark.DEFAULT)
    assert set(checkpoints) == {"0", "17", "42"}
    assert protocol["population_overlap"] == []
    assert protocol["final_operating_seeds"]["published"] == list(range(9000, 9030))
    assert protocol["final_operating_seeds"]["fresh_holdout"] == list(range(2130000000, 2130000060))


def test_changed_last_checkpoint_refused_before_evaluation(benchmark, monkeypatch, tmp_path):
    payloads = benchmark.retained_payloads()
    payloads["artifacts/first_visit_mc-seed42-episodes200.json.gz"] = b"invalid gzip"
    monkeypatch.setattr(benchmark, "retained_payloads", lambda: payloads)
    monkeypatch.setattr(benchmark, "evaluate_policy", lambda *a, **kw: pytest.fail("Final opened"))
    protocol = benchmark.read(benchmark.DEFAULT / "freeze.json")
    with pytest.raises((ValueError, OSError)):
        benchmark.run(protocol, benchmark.DEFAULT, tmp_path / "forbidden")
    assert not (tmp_path / "forbidden").exists()


@pytest.mark.parametrize("field", ["source", "final_operating_seeds", "checkpoints"])
def test_rehashed_changed_freeze_refused(benchmark, field):
    protocol = copy.deepcopy(benchmark.read(benchmark.DEFAULT / "freeze.json"))
    protocol[field] = {}
    protocol["sha256"] = benchmark.U.E.digest({k: v for k, v in protocol.items() if k != "sha256"})
    with pytest.raises(ValueError, match="Frozen source"):
        benchmark.preflight(protocol, benchmark.DEFAULT)
