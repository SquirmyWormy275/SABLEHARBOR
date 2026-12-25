"""Tests for procedural strategic scenario generation, UnifiedCompanyEnv, and fork_unified."""

from __future__ import annotations

import pytest

from sable_harbor_env.strategic.procedural import (
    PROCEDURAL_VERSION,
    generate_strategic_scenario,
)
from sable_harbor_env.strategic.unified import (
    BEGIN,
    VERSION,
    Episode,
    fork_unified,
    replay,
)
from sable_harbor_env.whole_company import reference_action as wc_ref


def test_procedural_scenarios_disjoint_across_splits_and_deterministic():
    train_a = generate_strategic_scenario(42, "train", periods=4, difficulty="standard")
    train_b = generate_strategic_scenario(42, "train", periods=4, difficulty="standard")
    test_a = generate_strategic_scenario(42, "test", periods=4, difficulty="standard")
    ood_a = generate_strategic_scenario(42, "ood", periods=4, difficulty="ood")

    assert train_a == train_b
    assert train_a["procedural_meta"]["generator"] == PROCEDURAL_VERSION
    assert (
        train_a["procedural_meta"]["scenario_sha256"]
        != test_a["procedural_meta"]["scenario_sha256"]
    )
    assert (
        test_a["procedural_meta"]["scenario_sha256"] != ood_a["procedural_meta"]["scenario_sha256"]
    )
    assert len(train_a["forks"]) >= 2


@pytest.mark.parametrize(
    "split,difficulty", [("train", "standard"), ("test", "stress"), ("ood", "ood")]
)
def test_procedural_scenarios_run_replay_and_fork(split: str, difficulty: str):
    state = generate_strategic_scenario(101, split, periods=2, difficulty=difficulty)
    key = state["scenario"]["scenario_id"]
    op_split = "stress" if split == "ood" else split
    ep = Episode(state, scenario_key=key, periods=2, seed=101, split=op_split)
    assert VERSION == "unified-company-world-3"

    while not ep.terminated:
        obs = ep.observation()
        action = BEGIN if ep.phase == "decisions" else wc_ref(obs["operating"])
        res = ep.step(action)
        assert "reward_components" in res

    exported = ep.export()
    assert replay(state, exported)["verified"] is True
    assert "reward_components" in exported["grade"]

    forked = fork_unified(state, exported, step=3)
    assert len(forked.steps) == 3
    assert forked.head == exported["steps"][2]["sha256"]

    cloned = forked.clone()
    assert cloned.head == forked.head


def test_unified_gym_procedural_and_registry():
    gym = pytest.importorskip("gymnasium")
    from sable_harbor_env.registry import register_gym_envs
    from sable_harbor_env.strategic.unified_gym import UnifiedCompanyEnv

    env = UnifiedCompanyEnv(periods=2, split="test", procedural=True, difficulty="standard")
    obs1, info1 = env.reset(seed=7)
    key1 = env.world.binding["scenario_key"]
    obs2, info2 = env.reset(seed=8)
    key2 = env.world.binding["scenario_key"]
    assert key1 != key2
    assert info1["action_mask"].shape == info2["action_mask"].shape

    ids = register_gym_envs()
    assert "SableHarbor/WholeCompany-v4" in ids
    assert "SableHarbor/UnifiedCompany-v3" in ids
    made = gym.make("SableHarbor/UnifiedCompany-v3", periods=2)
    o, _ = made.reset(seed=5)
    assert "cash_headroom_cents" in o
    made.close()
