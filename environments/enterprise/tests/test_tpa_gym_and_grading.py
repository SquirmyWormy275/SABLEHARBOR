"""Tests for TPAExaminationEpisode, TPAExaminationEnv, grading, reports, and replay."""

from __future__ import annotations

import copy
import random

import pytest

from sable_harbor_env.engine import digest
from sable_harbor_env.grading_contract import FailureCode
from sable_harbor_env.tpa.gym_env import (
    TPAExaminationEnv,
    TPAExaminationEpisode,
    evaluate_tpa_policy,
    fork_tpa,
    masked_random_auditor_action,
    reference_auditor_action,
    replay_tpa,
)
from sable_harbor_env.tpa.report import Opinion, validate_soc_report
from sable_harbor_env.tpa.scenarios import SUITES, TPAScenarioConfig


@pytest.mark.parametrize("suite_name", sorted(SUITES))
@pytest.mark.parametrize("variant", ["CLEAN", "MESSY"])
def test_reference_auditor_solves_all_suites_and_replays_exactly(suite_name, variant):
    ep = TPAExaminationEpisode(
        TPAScenarioConfig(suite_name=suite_name, variant=variant, seed=42, periods=2)
    )
    # Ground truth must never leak into observation.
    obs0 = ep.observation()
    assert "ground_truth" not in obs0
    assert "_ground_truth" not in obs0

    while not ep.terminated:
        obs = ep.observation()
        action = reference_auditor_action(obs)
        res = ep.step(action)
        assert res["info"]["invalid_action"] is False

    grade = ep.grade()
    assert grade["success"] is True, grade
    assert grade["precision"] == 1.0
    assert grade["recall"] == 1.0
    assert grade["f1"] == 1.0
    assert grade["severity_accuracy"] == 1.0
    assert grade["opinion_correct"] is True
    assert grade["opinion_consistent"] is True
    assert grade["workpaper_integrity"] is True
    assert grade["sampling_adequacy_rate"] == 1.0
    assert grade["invalid_actions"] == 0
    assert grade["failure_codes"] == []
    assert ep.total_reward > 0.0

    if variant == "CLEAN":
        assert grade["opinion_submitted"] == Opinion.UNQUALIFIED.value
    else:
        assert grade["opinion_submitted"] in {Opinion.QUALIFIED.value, Opinion.ADVERSE.value}

    report = ep.report()
    validation = validate_soc_report(report, workpapers=ep.workpapers, scoped_controls=ep.controls)
    assert validation["complete"] is True
    assert validation["consistent_with_workpapers"] is True

    exported = ep.export()
    replayed = replay_tpa(exported)
    assert replayed.export() == exported

    # Fork mid-episode and finish independently.
    forked = fork_tpa(exported, 4)
    assert forked.events == ep.events[:4]
    while not forked.terminated:
        forked.step(reference_auditor_action(forked.observation()))
    assert forked.grade()["success"] is True

    # Tampering with exported workpapers or report fails replay verification.
    tampered = copy.deepcopy(exported)
    tampered["events"][-1]["reward"] += 1.0
    tampered["sha256"] = digest({k: v for k, v in tampered.items() if k != "sha256"})
    with pytest.raises(ValueError, match="replay mismatch"):
        replay_tpa(tampered)


def test_budget_exhaustion_is_explicit_and_never_positive():
    ep = TPAExaminationEpisode(
        TPAScenarioConfig(suite_name="processing_integrity", variant="MESSY", seed=3, periods=2)
    )
    wait_id = next(a["id"] for a in ep.actions if a["kind"] == "WAIT")
    while not ep.terminated:
        ep.step(wait_id)
    grade = ep.grade()
    assert grade["success"] is False
    assert grade["budget_exhausted"] is True
    assert FailureCode.ACTION_BUDGET_EXHAUSTED in grade["failure_codes"]
    assert FailureCode.NO_OPINION_SUBMITTED in grade["failure_codes"]
    assert ep.total_reward <= 0.0
    assert replay_tpa(ep.export()).export() == ep.export()


def test_masked_random_has_zero_invalid_actions_and_trails_reference():
    ref = evaluate_tpa_policy(
        suite_name="access_review",
        variant="MESSY",
        policy="reference",
        start_seed=5000,
        episodes=3,
        periods=2,
    )
    rnd = evaluate_tpa_policy(
        suite_name="access_review",
        variant="MESSY",
        policy="masked_random",
        start_seed=5000,
        episodes=3,
        periods=2,
    )
    assert ref["success_rate"] == 1.0
    assert ref["replay_verified_rate"] == 1.0
    assert rnd["invalid_actions"] == 0
    assert rnd["replay_verified_rate"] == 1.0
    assert ref["mean_return"] > rnd["mean_return"]
    assert ref["success_rate"] > rnd["success_rate"]


@pytest.mark.parametrize("backend", ["whole_company", "unified_company"])
def test_dual_mode_integrates_operating_backend_and_preserves_replay(backend):
    ep = TPAExaminationEpisode(
        TPAScenarioConfig(
            suite_name="processing_integrity",
            variant="CLEAN",
            seed=17,
            periods=2,
            mode="dual",
            operating_backend=backend,
        )
    )
    while not ep.terminated:
        ep.step(reference_auditor_action(ep.observation()))
    grade = ep.grade()
    assert grade["success"] is True, grade
    assert grade["operational_grade"] is not None
    assert grade["operational_grade"]["success"] is True
    assert replay_tpa(ep.export()).export() == ep.export()


def test_gymnasium_env_checker_and_rollout():
    check_env = pytest.importorskip("gymnasium.utils.env_checker").check_env

    env = TPAExaminationEnv(suite_name="access_review", variant="MESSY", periods=2)
    check_env(env, skip_render_check=True)
    obs, info = env.reset(seed=17)
    assert env.observation_space.contains(obs)
    assert info["action_mask"].shape == (env.action_space.n,)
    rng = random.Random(17)
    terminated = False
    while not terminated:
        action = reference_auditor_action(env.episode.observation())
        obs, reward, terminated, truncated, info = env.step(action)
        assert env.observation_space.contains(obs)
        assert not truncated
    assert info["grade"]["success"] is True
    assert (
        masked_random_auditor_action(
            TPAExaminationEpisode(TPAScenarioConfig(periods=1)).observation(), rng
        )
        >= 0
    )
