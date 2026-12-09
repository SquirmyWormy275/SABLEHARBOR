"""Cross-business whole-company world acceptance and negative tests."""

import copy

import pytest

from sable_harbor_env.engine import digest
from sable_harbor_env.whole_company import (
    ACTIONS,
    LINES,
    WholeCompanyWorld,
    fork,
    reference_action,
    replay,
)


def act(world, op, **kwargs):
    return world.step(ACTIONS.index(op), **kwargs)


def complete(world):
    while not world.terminated:
        world.step(reference_action(world.observation()))
    return world


@pytest.mark.parametrize("split", ["test", "stress"])
def test_seven_businesses_share_books_across_months(split):
    for seed in range(8):
        world = complete(WholeCompanyWorld(seed, split, 3))
        assert world.grade()["success"], world.export()
        assert world.grade()["business_resolutions"] == dict.fromkeys(LINES, 3)
        assert len(world.closes) == 3
        assert all(world.invariants().values())
        assert world.books["ARU"]["intercompany_receivable"] == 0
        assert world.books["RWH"]["intercompany_payable"] == 0
        assert replay(world.export()).export() == world.export()


def test_authority_and_evidence_are_enforced_before_effects():
    world = WholeCompanyWorld(1, "stress")
    before = copy.deepcopy(world.books)
    act(world, "request")
    assert world.observation()["evidence"] is None
    assert act(world, "budget")["info"]["invalid_action"]
    while world.record is None:
        act(world, "wait")
    assert act(world, "budget", actor="finance")["info"]["invalid_action"]
    assert act(world, "payroll")["info"]["invalid_action"]
    assert before == world.books and not world.journals
    assert act(world, "budget")["info"]["invalid_action"] is False
    assert act(world, "budget")["info"]["invalid_action"]
    assert "seed" not in world.observation()
    assert "_latent" not in world.observation()
    assert world.record["known_tick"] <= world.tick


def test_stress_includes_supported_holds_and_real_operating_output():
    output = set()
    holds = set()
    for seed in range(12):
        w = complete(WholeCompanyWorld(seed, "stress", 2))
        assert w.grade()["success"]
        for close in w.closes:
            output.update(k for k, v in close["status"].items() if v == 1)
            holds.update(k for k, v in close["status"].items() if v == 2)
    assert output == set(LINES)
    assert {"atlas-meridian", "willow", "project-cradle", "pale-sun",
            "american-resource-utility", "advisory"} <= holds


def test_replay_fork_and_atomic_rejection():
    w = complete(WholeCompanyWorld(42, "test", 2))
    f = fork(w.export(), 3)
    assert f.events == w.events[:3]
    act(f, "wait")
    complete(f)
    assert f.grade()["success"] and f.head != w.head
    damaged = w.export()
    damaged["journals"][0]["amount"] += 1
    damaged["sha256"] = digest({k: v for k, v in damaged.items() if k != "sha256"})
    with pytest.raises(ValueError, match="replay mismatch"):
        replay(damaged)
    with pytest.raises(ValueError, match="terminated"):
        act(w, "wait")


def test_cannot_close_or_gain_progress_by_waiting():
    w = WholeCompanyWorld(0, periods=1)
    assert act(w, "close")["info"]["invalid_action"]
    while not w.terminated:
        act(w, "wait")
    assert not w.grade()["success"]
    assert w.total_reward < 0


def test_gymnasium():
    from gymnasium.utils.env_checker import check_env

    from sable_harbor_env.whole_company_gym import WholeCompanyEnv

    env = WholeCompanyEnv(periods=2)
    check_env(env, skip_render_check=True)
    env.reset(seed=4)
    while not env.world.terminated:
        obs, _, _, _, _ = env.step(reference_action(env.world.observation()))
        assert env.observation_space.contains(obs)
    assert env.world.grade()["success"]
