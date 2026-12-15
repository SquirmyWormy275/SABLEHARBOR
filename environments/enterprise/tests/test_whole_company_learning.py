"""Learning must resume exactly, preserve evidence and run without a teacher at evaluation."""

import copy
import json

import pytest

from sable_harbor_env import whole_company_learning as learn
from sable_harbor_env.engine import digest


def test_exact_resume_and_json_portability():
    start = learn.train_whole_company(17, 2, periods=1)
    before = copy.deepcopy(start)
    continued = learn.train_whole_company(17, 2, start, periods=1)
    assert start == before
    assert continued == learn.train_whole_company(17, 4, periods=1)
    assert learn.validate_checkpoint(json.loads(json.dumps(continued))) == continued
    with pytest.raises(ValueError, match="preserve"):
        learn.train_whole_company(18, 1, start, periods=1)
    with pytest.raises(ValueError, match="preserve"):
        learn.train_whole_company(17, 1, start, periods=2)


def test_invalid_checkpoints_rejected():
    cp = learn.train_whole_company(17, 1, periods=1)
    for field, value in (
        ("version", "other"),
        ("periods", True),
        ("training_seed", -1),
        ("training_episodes", 1000001),
        ("actions", []),
    ):
        bad = {**cp, field: value}
        bad["sha256"] = digest({k: v for k, v in bad.items() if k != "sha256"})
        with pytest.raises(ValueError):
            learn.validate_checkpoint(bad)
    bad = copy.deepcopy(cp)
    next(iter(bad["q"].values()))[0] += 1
    with pytest.raises(ValueError, match="hash"):
        learn.validate_checkpoint(bad)
    bad["q"]["invalid"] = [float("nan")] * len(learn.ACTIONS)
    with pytest.raises(ValueError, match="row"):
        learn.validate_checkpoint(bad)


def test_learned_evaluation_never_calls_reference(monkeypatch):
    cp = learn.train_whole_company(17, 8, periods=1)

    def forbidden(*args):
        raise AssertionError("teacher called during learned evaluation")

    monkeypatch.setattr(learn, "reference_action", forbidden)
    report = learn.evaluate_whole_company("qlearning", episodes=2, periods=1, q=cp["q"])
    assert report["tasks"]["whole_company"]["invalid_actions"] == 0
    assert report["tasks"]["whole_company"]["invariant_failures"] == 0
    assert len(report["business_results"]) == 7
    assert learn.evaluate_whole_company("qlearning", episodes=2, periods=1, q=cp["q"]) == report
    with pytest.raises(ValueError, match="missing"):
        learn.evaluate_whole_company("qlearning", periods=1)


def test_baselines_expose_mask_and_wait_failure():
    wait = learn.evaluate_whole_company("wait", episodes=1, periods=1)
    assert wait["mean_success"] == 0
    for policy in ("reference", "masked_random", "random"):
        report = learn.evaluate_whole_company(policy, episodes=1, periods=1)
        assert report["policy"] == policy
        assert report["tasks"]["whole_company"]["invariant_failures"] == 0
