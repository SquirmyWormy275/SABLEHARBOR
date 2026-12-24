"""Tests for the frozen-protocol TPA benchmark runner and baseline comparisons."""

from __future__ import annotations

import copy
import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "tpa_benchmark",
    Path(__file__).parents[1] / "examples" / "tpa_benchmark.py",
)
benchmark = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(benchmark)


def test_tpa_protocol_freeze_and_benchmark_execution():
    freeze = benchmark.make_protocol_freeze(
        start_seed=5000,
        episodes=2,
        periods=2,
        suites=("processing_integrity", "access_review"),
    )
    benchmark.verify_freeze(freeze)

    # Tampering with protocol freeze fails verification.
    tampered = copy.deepcopy(freeze)
    tampered["episodes"] = 99
    with pytest.raises(ValueError, match="SHA-256"):
        benchmark.verify_freeze(tampered)

    report = benchmark.run_benchmark(frozen=freeze)
    assert report["protocol_freeze_sha256"] == freeze["sha256"]
    for suite in ("processing_integrity", "access_review"):
        for variant in ("CLEAN", "MESSY"):
            ref = report["results"][suite][variant]["reference"]
            rnd = report["results"][suite][variant]["masked_random"]
            assert ref["success_rate"] == 1.0
            assert ref["mean_f1"] == 1.0
            assert ref["opinion_accuracy"] == 1.0
            assert ref["invalid_actions"] == 0
            assert ref["replay_verified_rate"] == 1.0
            assert rnd["invalid_actions"] == 0
            assert rnd["replay_verified_rate"] == 1.0
            assert ref["mean_return"] > rnd["mean_return"]
