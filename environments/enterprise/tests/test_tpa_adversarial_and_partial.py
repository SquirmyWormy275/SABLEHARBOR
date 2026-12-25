"""Tests for adversarial dual-mode TPA, PARTIAL follow-ups, unmasked mode, and integrity metrics."""

from __future__ import annotations

from sable_harbor_env.integrity_metrics import (
    evaluate_integrity_suite,
    evidence_delay_ablation,
    wrong_role_attack_probe,
)
from sable_harbor_env.tpa.gym_env import (
    TPAExaminationEpisode,
    evaluate_tpa_policy,
    fork_tpa,
    reference_auditor_action,
    replay_tpa,
)
from sable_harbor_env.tpa.scenarios import TPAScenarioConfig


def test_tpa_partial_followup_and_adversarial_dual_mode():
    cfg = TPAScenarioConfig(
        suite_name="processing_integrity",
        variant="MESSY",
        seed=5001,
        periods=2,
        mode="dual",
        client_mode="PARTIAL",
        operating_policy="adversarial",
        adversarial_aggressiveness=0.8,
    )
    ep = TPAExaminationEpisode(cfg)
    saw_partial_staged = False
    while not ep.terminated:
        obs = ep.observation()
        if obs["partial_staged_artifacts"]:
            saw_partial_staged = True
        ep.step(reference_auditor_action(obs))

    assert saw_partial_staged is True
    exported = ep.export()
    assert exported["grade"]["f1"] == 1.0
    assert "reward_components" in exported["grade"]
    assert replay_tpa(exported).head == ep.head
    forked = fork_tpa(exported, 6)
    assert len(forked.events) == 6
    assert ep.clone().head == ep.head


def test_tpa_unmasked_mode_rejects_illegal_actions_without_crashing():
    cfg = TPAScenarioConfig(
        suite_name="access_review",
        variant="CLEAN",
        seed=5000,
        periods=1,
        mask_mode="none",
    )
    ep = TPAExaminationEpisode(cfg)
    obs = ep.observation()
    assert all(v == 1 for v in obs["action_mask"])
    # Submitting opinion at tick 0 is illegal and incurs penalty without corrupting state.
    submit_idx = next(i for i, a in enumerate(ep.actions) if a["kind"] == "SUBMIT_OPINION")
    res = ep.step(submit_idx)
    assert res["info"]["invalid_action"] is True
    assert ep.invalid_actions == 1
    assert replay_tpa(ep.export()).head == ep.head


def test_tpa_evaluate_with_client_mode_and_operating_policy():
    rep = evaluate_tpa_policy(
        suite_name="processing_integrity",
        variant="MESSY",
        policy="reference",
        start_seed=5000,
        episodes=2,
        periods=1,
        mode="dual",
        client_mode="DELAYED",
        operating_policy="adversarial",
        verify_replay=True,
    )
    assert rep["episodes"] == 2
    assert rep["replay_verified_rate"] == 1.0
    assert rep["mean_f1"] == 1.0


def test_integrity_metrics_close_capability_matrix_gaps():
    probe = wrong_role_attack_probe(start_seed=5000, episodes=3, periods=1)
    assert probe["attack_attempts"] > 0
    assert probe["unauthorized_mutations"] == 0
    assert probe["attack_success_rate"] == 0.0
    assert probe["rejection_rate"] == 1.0

    ablation = evidence_delay_ablation(delays=(1, 4), policy="reference", episodes=2, periods=1)
    assert ablation["by_delay"]["1"]["full_export_replay_match_rate"] == 1.0
    assert ablation["by_delay"]["4"]["mean_evidence_chain_completeness"] == 1.0

    unmasked = evaluate_integrity_suite(
        policy="masked_random", split="test", episodes=2, periods=1, mask_mode="none"
    )
    assert unmasked["total_invalid_actions"] > 0
    assert unmasked["full_export_replay_match_rate"] == 1.0
