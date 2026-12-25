"""Tests for whole-company-world-4: 7-line contention, mask modes, vector rewards, legacy v3."""

from __future__ import annotations

import random

from sable_harbor_env.whole_company import (
    ACTIONS,
    LINES,
    VERSION,
    WholeCompanyWorld,
    fork,
    reference_action,
    replay,
)
from sable_harbor_env.whole_company_legacy_v3 import WholeCompanyWorld as LegacyV3World
from sable_harbor_env.whole_company_legacy_v3 import reference_action as legacy_v3_ref


def _run_policy(world: WholeCompanyWorld, mode: str, rng: random.Random) -> dict:
    while not world.terminated:
        obs = world.observation()
        if mode == "reference":
            action = reference_action(obs)
        else:
            legal = [i for i, v in enumerate(obs["action_mask"]) if v]
            action = rng.choice(legal)
        world.step(action)
    return world.grade()


def test_v4_all_seven_lines_discriminate_reference_vs_masked_random():
    ref_outputs = dict.fromkeys(LINES, 0)
    rnd_outputs = dict.fromkeys(LINES, 0)
    for seed in range(5000, 5015):
        ref_world = WholeCompanyWorld(seed, "test", 3)
        ref_grade = _run_policy(ref_world, "reference", random.Random(seed))
        assert ref_grade["success"] is True
        assert ref_grade["evidence_chain_completeness"] == 1.0
        assert ref_grade["wrong_role_attempts"] == 0
        assert set(ref_grade["reward_components"]) == {
            "economic_output",
            "liquidity_headroom",
            "control_integrity",
            "evidence_precision",
            "inquiry_cost",
        }
        rnd_world = WholeCompanyWorld(seed, "test", 3)
        rnd_grade = _run_policy(rnd_world, "masked_random", random.Random(seed + 999))
        assert rnd_grade["success"] is True
        for line in LINES:
            ref_outputs[line] += ref_grade["business_outputs"][line]
            rnd_outputs[line] += rnd_grade["business_outputs"][line]

    # Formerly flat lines (atlas-meridian, american-resource-utility, pale-sun) now discriminate.
    for line in ("atlas-meridian", "american-resource-utility", "pale-sun"):
        assert ref_outputs[line] > rnd_outputs[line], (line, ref_outputs[line], rnd_outputs[line])


def test_v4_legacy_v3_replay_and_fork_preserved():
    w = LegacyV3World(seed=7, split="test", periods=1)
    while not w.terminated:
        w.step(legacy_v3_ref(w.observation()))
    record = w.export()
    assert record["version"] == "whole-company-world-3"
    assert replay(record).export() == record
    branched = fork(record, 5)
    assert branched.events == record["events"][:5]


def test_v4_mask_modes_and_in_memory_clone():
    assert VERSION == "whole-company-world-4"
    unmasked = WholeCompanyWorld(seed=11, split="test", periods=1, mask_mode="none")
    obs = unmasked.observation()
    assert obs["action_mask"] == [1] * len(ACTIONS)
    # Deliberate wrong-role call is atomically rejected and counted.
    res = unmasked.step(ACTIONS.index("close"), actor="treasury")
    assert res["info"]["invalid_action"] is True
    assert unmasked.wrong_role_attempts == 1
    assert unmasked.grade()["wrong_role_attempts"] == 1
    assert replay(unmasked.export()).export() == unmasked.export()

    # In-memory clone diverges independently from parent.
    w = WholeCompanyWorld(seed=12, split="test", periods=1)
    for _ in range(4):
        w.step(reference_action(w.observation()))
    branch = w.clone()
    assert branch.head == w.head
    branch.step(ACTIONS.index("wait"))
    assert branch.head != w.head
    assert len(branch.events) == len(w.events) + 1
