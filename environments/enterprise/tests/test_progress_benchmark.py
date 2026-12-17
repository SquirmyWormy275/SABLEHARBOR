"""Freeze and evidence failures must stop the opt-in comparison before evaluation."""

import copy
import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def benchmark(monkeypatch):
    directory = Path(__file__).parents[1] / "examples"
    monkeypatch.syspath_prepend(str(directory))
    spec = importlib.util.spec_from_file_location(
        "unified_progress_benchmark", directory / "unified_progress_benchmark.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("field", ["identity", "configuration", "population", "sha256"])
def test_tampered_freeze_refuses_to_train_or_evaluate(benchmark, monkeypatch, tmp_path, field):
    diagnostic = {
        "mode": "development",
        "configuration": benchmark.CONFIG,
        "identity": benchmark.identity(),
        "training": [{"q_sha256": "test-only"}],
    }
    frozen = benchmark.freeze(diagnostic, "TEST-ONLY freeze validation")
    altered = copy.deepcopy(frozen)
    altered[field] = "changed"

    def forbidden(*args, **kwargs):
        raise AssertionError("changed freeze must not execute training or evaluation")

    monkeypatch.setattr(benchmark.B, "train_checkpoint", forbidden)
    monkeypatch.setattr(benchmark, "evaluate", forbidden)
    with pytest.raises(ValueError, match="unchanged frozen"):
        benchmark.run("final", tmp_path, altered)
    with pytest.raises(ValueError, match="unchanged frozen"):
        benchmark.run("final", tmp_path)


def test_declared_training_generators_never_visit_reserved_operating_seeds(benchmark):
    populations = [benchmark.training_seeds(seed) for seed in (0, 17, 42)]
    assert all(len(values) == 200 for values in populations)
    assert not benchmark.RESERVED.intersection(value for values in populations for value in values)


def test_evidence_is_deterministic_and_cannot_be_silently_replaced(benchmark, tmp_path):
    target = tmp_path / "journal.json.gz"
    first = benchmark.save_json(target, {"journal": "test-only"})
    assert benchmark.save_json(target, {"journal": "test-only"}) == first
    with pytest.raises(ValueError, match="refusing to replace"):
        benchmark.save_json(target, {"journal": "different"})
