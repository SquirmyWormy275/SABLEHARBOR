"""Regression tests for Section 0 operational reliability fixes.

Verifies:
- Explicit machine-readable failure reason codes across all operational envs.
- Action-budget and legal-book cash failures never produce positive total reward.
- Partial milestone credit remains monotonic within the non-positive failure band.
- Legal-book cash sufficiency is surfaced before obligations post without leaking
  unreleased future proposals, and opt-in insolvent-proposal masking works.
- Continuous evidence emission is bound into exact replay hash chains.
- Legacy whole-company-world-2 replay remains preserved alongside world-3.
- Reference policies never exhaust budgets and learned checkpoints beat masked random.
"""

from __future__ import annotations

import random

import pytest

from sable_harbor_env.company import OPS, CompanyEpisode, reference_action, replay_company
from sable_harbor_env.grading_contract import FailureCode, cap_failed_reward
from sable_harbor_env.strategic import unified as U
from sable_harbor_env.whole_company import (
    ACTIONS,
    WholeCompanyWorld,
    fork,
    replay,
)
from sable_harbor_env.whole_company import (
    reference_action as wc_reference,
)
from sable_harbor_env.whole_company_learning import evaluate_whole_company, train_whole_company


def test_cap_failed_reward_is_non_positive_and_monotonic_in_milestones():
    c0, _ = cap_failed_reward(
        5.0, milestones_completed=0, milestones_total=4, budget_exhausted=True
    )
    c2, _ = cap_failed_reward(
        5.0, milestones_completed=2, milestones_total=4, budget_exhausted=True
    )
    c3, _ = cap_failed_reward(
        5.0, milestones_completed=3, milestones_total=4, budget_exhausted=True
    )
    assert c0 < c2 < c3 < 0.0
    neg, adj = cap_failed_reward(
        -3.8, milestones_completed=0, milestones_total=4, budget_exhausted=True
    )
    assert neg == -3.8 and adj == 0.0


def test_company_episode_budget_exhaustion_and_evidence_chain():
    world = CompanyEpisode(seed=17, split="test", task="company_close")
    while not world.terminated:
        world.step(OPS.index("wait"))
    grade = world.grade()
    assert not grade["success"]
    assert grade["budget_exhausted"] is True
    assert FailureCode.ACTION_BUDGET_EXHAUSTED in grade["failure_codes"]
    assert grade["completion_under_constraint"] == 0.0
    assert world.total_reward <= 0.0
    assert replay_company(world.export()).export() == world.export()

    solved = CompanyEpisode(seed=17, split="test", task="company_close")
    while not solved.terminated:
        solved.step(reference_action(solved.observation()))
    sgrade = solved.grade()
    assert sgrade["success"]
    assert sgrade["failure_codes"] == []
    assert sgrade["completion_under_constraint"] > 0.0
    assert len(solved.emitted_evidence) >= 4
    assert "audit_features" in solved.observation()
    assert replay_company(solved.export()).export() == solved.export()


def test_whole_company_budget_exhaustion_never_yields_positive_reward():
    # Complete month 1 cleanly, then exhaust action budget in month 2.
    world = WholeCompanyWorld(seed=7, split="test", periods=2)
    while not world.terminated:
        if world.month == 1:
            world.step(wc_reference(world.observation()))
        else:
            world.step(ACTIONS.index("wait"))
    grade = world.grade()
    assert not grade["success"]
    assert grade["periods_closed"] == 1
    assert grade["budget_exhausted"] is True
    assert FailureCode.ACTION_BUDGET_EXHAUSTED in grade["failure_codes"]
    assert grade["completion_under_constraint"] == 0.0
    assert world.total_reward <= 0.0
    assert len(world.emitted_evidence) >= 4
    assert replay(world.export()).export() == world.export()


def test_whole_company_v2_legacy_replay_and_fork_preserved():
    from sable_harbor_env.whole_company_legacy_v2 import WholeCompanyWorld as V2World
    from sable_harbor_env.whole_company_legacy_v2 import reference_action as v2_ref

    old = V2World(seed=3, split="test", periods=1)
    while not old.terminated:
        old.step(v2_ref(old.observation()))
    record = old.export()
    assert record["version"] == "whole-company-world-2"
    assert replay(record).export() == record
    assert fork(record, 4).events == record["events"][:4]


def test_unified_cash_sufficiency_visible_before_obligation_and_opt_in_mask():
    body = U.unified_example()
    world = U.Episode(body, periods=4, seed=17, split="test")
    # Month 0 (July): August proposal is NOT yet released; no future leakage.
    obs0 = world.observation()
    assert obs0["known_future_obligations_cents"]["SHI"] == 0
    assert obs0["cash_headroom_cents"]["SHI"] == 100000
    assert obs0["cash_sufficient_by_book"]["SHI"] is True
    assert obs0["proposals"] == []

    # Advance through July operations to August decision phase.
    rng = random.Random(17)
    while world.month == 0:
        world.step(U.action_for(world, "reference", rng))
    obs1 = world.observation()
    assert obs1["phase"] == "decisions" and obs1["month"] == 1
    assert len(obs1["proposals"]) == 1
    proposal = obs1["proposals"][0]
    assert proposal["required_cash_by_book_cents"]["SHI"] == 200000
    assert proposal["would_exhaust_legal_book"] is True

    # Selecting it immediately reduces visible SHI cash headroom below zero BEFORE October.
    world.step(proposal["action"])
    obs_after = world.observation()
    assert obs_after["cash_headroom_cents"]["SHI"] < 0
    assert obs_after["cash_sufficient_by_book"]["SHI"] is False

    # Finish episode: fails on SHI cash exhaustion with non-positive reward & explicit code.
    while not world.terminated:
        world.step(U.action_for(world, "reference", rng))
    grade = world.grade()
    assert not grade["success"]
    assert FailureCode.LEGAL_BOOK_CASH_EXHAUSTED in grade["failure_codes"]
    assert grade["exhausted_books"] == ["SHI"]
    assert world.total_reward <= 0.0
    assert U.replay(body, world.export())["verified"]

    # Opt-in mask_insolvent_proposals=True masks out the insolvent August proposal.
    masked = U.Episode(body, periods=4, seed=17, split="test", mask_insolvent_proposals=True)
    while masked.month == 0:
        masked.step(U.action_for(masked, "reference", rng))
    assert masked.observation()["proposals"] == []
    assert masked.available() == [U.BEGIN]
    while not masked.terminated:
        masked.step(U.action_for(masked, "reference", rng))
    assert masked.grade()["success"]
    assert len(masked.evidence_stream) >= 8
    assert U.replay(body, masked.export())["verified"]


def test_unified_operating_budget_exhaustion_is_explicit_and_non_positive():
    body = U.unified_example()
    world = U.Episode(body, periods=4, seed=17, split="test")
    rng = random.Random(17)
    while world.month < 2:
        world.step(U.action_for(world, "reference", rng))
    world.step(U.BEGIN)
    while not world.terminated:
        world.step(ACTIONS.index("wait"))
    grade = world.grade()
    assert not grade["success"]
    assert grade["budget_exhausted"] is True
    assert FailureCode.OPERATING_BUDGET_EXHAUSTED in grade["failure_codes"]
    assert FailureCode.ACTION_BUDGET_EXHAUSTED in grade["failure_codes"]
    assert world.total_reward <= 0.0
    assert U.replay(body, world.export())["verified"]


@pytest.mark.parametrize("split", ["test", "stress"])
def test_reference_policies_never_exhaust_budgets(split):
    for seed in range(5):
        wc = WholeCompanyWorld(seed=seed, split=split, periods=3)
        while not wc.terminated:
            wc.step(wc_reference(wc.observation()))
        assert wc.grade()["success"]
        assert not wc.grade()["budget_exhausted"]

        uni = U.Episode(U.unified_example(), periods=4, seed=seed, split=split)
        rng = random.Random(seed)
        while not uni.terminated:
            uni.step(U.action_for(uni, "reference", rng))
        assert uni.grade()["success"]
        assert not uni.grade()["budget_exhausted"]


def test_learned_policies_outperform_masked_random_on_new_suite():
    body = U.unified_example()
    cp = U.train(body, seed=17, episodes=60, periods=4, method="first_visit_mc")
    learned = U.evaluate(
        body, "qlearning", start_seed=9000, episodes=10, split="test", periods=4, checkpoint=cp
    )
    rand = U.evaluate(body, "random", start_seed=9000, episodes=10, split="test", periods=4)
    assert learned["mean_success"] >= rand["mean_success"]
    assert (
        learned["tasks"]["shared_company"]["mean_return"]
        > rand["tasks"]["shared_company"]["mean_return"]
    )

    wc_cp = train_whole_company(seed=17, episodes=300, periods=2)
    wc_learned = evaluate_whole_company(
        "qlearning", start_seed=5000, episodes=10, split="test", periods=2, q=wc_cp["q"]
    )
    wc_rand = evaluate_whole_company(
        "masked_random", start_seed=5000, episodes=10, split="test", periods=2
    )
    assert (
        wc_learned["tasks"]["whole_company"]["mean_return"]
        > wc_rand["tasks"]["whole_company"]["mean_return"]
    )
    assert (
        wc_learned["business_results"]["project-cradle"]["output_rate"]
        >= wc_rand["business_results"]["project-cradle"]["output_rate"]
    )
