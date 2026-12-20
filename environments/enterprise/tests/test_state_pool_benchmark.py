"""All diagnostic and checkpoint gates run before any held-out evaluation."""

import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def benchmark(monkeypatch):
    directory = Path(__file__).parents[1] / "examples"
    monkeypatch.syspath_prepend(str(directory))
    spec = importlib.util.spec_from_file_location(
        "state_pool_benchmark_test", directory / "unified_state_pool_benchmark.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def diagnostic(benchmark):
    return {
        "mode": "development",
        "identity": benchmark.identity(),
        "configuration": benchmark.CONFIG,
        "population": benchmark.POPULATIONS["development"],
        "training": [
            {"method": m, "seed": 17, "q_sha256": "test-only-not-a-real-table"}
            for m in benchmark.METHODS
        ],
    }


def test_every_checkpoint_precedes_diagnostic_failure_and_no_evaluation(
    benchmark, monkeypatch, tmp_path
):
    frozen = benchmark.make_freeze(diagnostic(benchmark), "TEST-ONLY ordering check")
    trained, checked = [], []

    def train(body, **kwargs):
        trained.append(kwargs["seed"])
        return {"q": {}, "training_seed": kwargs["seed"]}

    def validate(cp, body):
        checked.append(cp["training_seed"])
        return cp

    def forbidden(*args, **kwargs):
        raise AssertionError("held-out evaluation ran before diagnostic Q check")

    monkeypatch.setattr(benchmark.B, "train_checkpoint", train)
    monkeypatch.setattr(benchmark.P, "train", train)
    monkeypatch.setattr(benchmark.U, "validate_checkpoint", validate)
    monkeypatch.setattr(benchmark.P, "validate_checkpoint", validate)
    monkeypatch.setattr(benchmark, "evaluate", forbidden)
    with pytest.raises(ValueError, match="no final cases evaluated"):
        benchmark.run("final", tmp_path, frozen)
    assert trained == checked == [0, 17, 42, 0, 17, 42]


def test_changed_source_or_incomplete_diagnostic_cannot_freeze(benchmark):
    report = diagnostic(benchmark)
    report["identity"] = {}
    with pytest.raises(ValueError, match="exact current development"):
        benchmark.make_freeze(report, "test-only")
    report = diagnostic(benchmark)
    report["training"].pop()
    with pytest.raises(ValueError, match="exact current development"):
        benchmark.make_freeze(report, "test-only")


def test_generated_training_cases_exclude_old_development_and_fresh_final(benchmark):
    for seed in (0, 17, 42):
        values = benchmark.operating_training_seeds(seed)
        assert len(values) == 200
        assert not benchmark.RESERVED.intersection(values)
