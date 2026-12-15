"""Matched benchmark reporting must preserve runtime evaluation and freeze boundaries."""

import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "unified_policy_benchmark",
    Path(__file__).parents[1] / "examples" / "unified_policy_benchmark.py",
)
benchmark = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(benchmark)


@pytest.mark.parametrize("policy", ["reference", "random", "wait"])
def test_diagnostics_preserve_runtime_evaluation(policy):
    body = benchmark.U.unified_example()
    kwargs = {"start_seed": 7000, "episodes": 1, "split": "validation"}
    actual = benchmark.evaluate_policy(body, policy, **kwargs)
    expected = benchmark.U.evaluate(body, policy, periods=4, **kwargs)
    task = expected["tasks"]["shared_company"]
    summary = actual["aggregate"]
    row = actual["episodes"][0]
    assert summary["success_rate"] == task["success_rate"]
    assert summary["mean_return"] == task["mean_return"]
    assert summary["mean_closing_cash_usd"] == task["mean_cash"]
    assert summary["invalid_actions"] == task["invalid_actions"]
    assert [row["trace_sha256"]] == task["trace_hashes"]
    assert row["periods_closed"] == row["grade"]["periods_closed"]
    assert row["steps"] >= row["operating_steps"]
    assert row["proposal_decisions"]
    assert row["unseen_decision_states"] == 0
    assert actual["policy"] == ("masked_random" if policy == "random" else policy)


def test_learned_diagnostics_keep_unseen_ties_and_never_call_teacher(monkeypatch):
    body = benchmark.U.unified_example()
    checkpoint = benchmark.U.train(body, seed=17, episodes=1, periods=4)
    checkpoint["q"] = {}
    checkpoint["sha256"] = benchmark.U.E.digest(
        {key: value for key, value in checkpoint.items() if key != "sha256"}
    )

    def forbidden(*args):
        raise AssertionError("learned evaluation called the reference scheduler")

    monkeypatch.setattr(benchmark.U.W, "reference_action", forbidden)
    kwargs = {"start_seed": 7000, "episodes": 1, "split": "validation", "checkpoint": checkpoint}
    report = benchmark.evaluate_policy(body, "qlearning", **kwargs)
    expected = benchmark.U.evaluate(body, "qlearning", periods=4, **kwargs)
    row = report["episodes"][0]
    assert row["trace_sha256"] == expected["tasks"]["shared_company"]["trace_hashes"][0]
    assert row["unseen_decision_states"] == row["steps"]
    assert sum(row["unseen_by_phase"].values()) == row["steps"]
    assert row["zero_legal_value_states"] == row["steps"]
    assert row["tied_best_action_states"] > 0


def test_training_uses_runtime_continuation_with_same_budget_and_method(monkeypatch):
    calls = []

    def train(body, **kwargs):
        calls.append(kwargs)
        prior = kwargs["checkpoint"]
        count = kwargs["episodes"] + (prior["training_episodes"] if prior else 0)
        return {
            "training_episodes": count,
            "training_seed": kwargs["seed"],
            "method": kwargs["method"],
        }

    monkeypatch.setattr(benchmark.U, "train", train)
    result = benchmark.train_checkpoint({}, method="candidate", seed=17, episodes=450)
    assert result["training_episodes"] == 450
    assert [call["episodes"] for call in calls] == [200, 200, 50]
    assert {call["method"] for call in calls} == {"candidate"}
    assert {call["periods"] for call in calls} == {4}
    assert calls[1]["checkpoint"]["training_episodes"] == 200
    assert calls[2]["checkpoint"]["training_episodes"] == 400


def test_paired_deltas_align_seeds_and_retain_regressions():
    first = {
        "seed": 7000,
        "split": "validation",
        "success": True,
        "return": 3.0,
        "closing_cash_usd": 6000,
        "steps": 130,
        "invalid_actions": 0,
    }
    second = {**first, "seed": 7001, "success": False}
    baseline = {"episodes": [first, second]}
    candidate = {
        "episodes": [
            {**second, "success": True},
            {**first, "success": False, "closing_cash_usd": 4000},
        ]
    }
    result = benchmark.paired_deltas(baseline, candidate)
    assert result["success_improvements"] == result["success_regressions"] == 1
    assert result["mean_deltas"]["closing_cash_usd_delta"] == -1000
    assert result["episodes"][0]["success_delta"] == -1
    with pytest.raises(ValueError, match="populations"):
        benchmark.paired_deltas(baseline, {"episodes": [first]})


def fake_checkpoint(method, seed, episodes):
    result = {
        "format": "TEST_ONLY",
        "training_seed": seed,
        "training_episodes": episodes,
        "periods": 4,
        "method": method,
        "binding": {},
        "q": {"state": [float(seed)]},
    }
    return {**result, "sha256": benchmark.U.E.digest(result)}


def mock_training(monkeypatch):
    def train(body, *, method, seed, episodes):
        return fake_checkpoint(method, seed, episodes)

    def evaluate(body, policy, *, start_seed, episodes, split, checkpoint=None):
        return {
            "aggregate": {"episodes": episodes},
            "episodes": [
                {
                    "seed": seed,
                    "split": split,
                    "success": True,
                    "return": 1.0,
                    "closing_cash_usd": 6000,
                    "steps": 100,
                    "invalid_actions": 0,
                }
                for seed in range(start_seed, start_seed + episodes)
            ],
        }

    monkeypatch.setattr(benchmark, "train_checkpoint", train)
    monkeypatch.setattr(benchmark, "evaluate_policy", evaluate)
    kwargs = {"methods": ["online_q", "candidate"], "baseline_method": "online_q", "episodes": 40}
    return kwargs


def test_final_population_is_reserved_until_matching_freeze_and_diagnostic_q(monkeypatch, tmp_path):
    def forbidden(*args, **kwargs):
        raise AssertionError("evaluation started before validating the freeze")

    with pytest.raises(ValueError, match="freeze-from"):
        benchmark.run_benchmark(
            methods=["online_q", "candidate"],
            baseline_method="online_q",
            episodes=40,
            mode="final",
        )
    kwargs = mock_training(monkeypatch)
    checkpoint_path = tmp_path / "seed17.json"
    checkpoint_path.write_text(json.dumps(fake_checkpoint("candidate", 17, 40)))
    frozen = benchmark.make_freeze(
        **kwargs,
        selection_note="TEST ONLY seed17 validation selection",
        diagnostic_checkpoints=[("candidate", checkpoint_path)],
    )
    assert frozen["selection"]["diagnostic_training_seeds"] == [17]
    assert len(frozen["diagnostic_checkpoints"]) == 1
    assert benchmark.population("final") == {
        "start_seed": 9000,
        "episodes": 30,
        "splits": ["test", "stress"],
    }
    monkeypatch.setattr(benchmark, "evaluate_policy", forbidden)
    changed_source = copy.deepcopy(frozen)
    changed_source["input_sha256"] = "modified"
    with pytest.raises(ValueError, match="matching"):
        benchmark.run_benchmark(**kwargs, mode="final", frozen=changed_source)
    changed_population = copy.deepcopy(frozen)
    changed_population["final_population"]["start_seed"] = 7000
    with pytest.raises(ValueError, match="matching"):
        benchmark.run_benchmark(**kwargs, mode="final", frozen=changed_population)
    changed_checkpoint = copy.deepcopy(frozen)
    changed_checkpoint["diagnostic_checkpoints"][0]["q_sha256"] = "modified"
    changed_checkpoint["sha256"] = benchmark.U.E.digest(
        {key: value for key, value in changed_checkpoint.items() if key != "sha256"}
    )
    with pytest.raises(ValueError, match="Q tables differ"):
        benchmark.run_benchmark(**kwargs, mode="final", frozen=changed_checkpoint)


def test_changed_source_prevents_evaluation(monkeypatch):
    kwargs = mock_training(monkeypatch)
    monkeypatch.setattr(benchmark, "unchanged", lambda identity, body: False)

    def forbidden(*args, **kwargs):
        raise AssertionError("evaluation started after source mutation")

    monkeypatch.setattr(benchmark, "evaluate_policy", forbidden)
    with pytest.raises(RuntimeError, match="changed during training"):
        benchmark.run_benchmark(**kwargs)


def test_checkpoint_files_preserve_exact_bytes_and_canonical_payload(tmp_path):
    checkpoint = fake_checkpoint("online_q", 17, 40)
    metadata = benchmark.checkpoint_artifact(
        checkpoint, tmp_path, method="online_q", seed=17, episodes=40
    )
    target = tmp_path / metadata["checkpoint_file"]
    assert json.loads(target.read_bytes()) == checkpoint
    assert hashlib.sha256(target.read_bytes()).hexdigest() == metadata["checkpoint_file_sha256"]
    assert metadata["checkpoint_payload_sha256"] == checkpoint["sha256"]
    assert metadata["q_sha256"] == benchmark.U.E.digest(checkpoint["q"])
    target.write_text("existing different checkpoint")
    with pytest.raises(ValueError, match="overwrite"):
        benchmark.checkpoint_artifact(checkpoint, tmp_path, method="online_q", seed=17, episodes=40)
    changed = {**checkpoint, "q": {}}
    with pytest.raises(ValueError, match="canonical"):
        benchmark.checkpoint_artifact(changed, tmp_path, method="online_q", seed=17, episodes=40)
