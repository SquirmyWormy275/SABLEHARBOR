"""The opt-in policy changes ties only, with no reference or hidden-state input."""

import random

import pytest

from sable_harbor_env.strategic import progress_policy as P
from sable_harbor_env.strategic import unified as U


def observation(phase, options):
    return {"phase": phase, "features": [0, phase, "public-state"], "available_actions": options}


def test_unseen_proposal_tie_begins_operations_without_reference(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("reference or latent state is unavailable")

    monkeypatch.setattr(U.W, "reference_action", forbidden)
    obs = observation("decisions", [U.BEGIN, U.BEGIN + 1])
    assert all(P.action_for(obs, random.Random(seed), {}) == U.BEGIN for seed in range(30))
    row = [0.0] * (U.BEGIN + 2)
    row[U.BEGIN + 1] = 1.0
    assert P.action_for(obs, random.Random(0), {U.qkey(obs): row}) == U.BEGIN + 1


def test_wait_is_removed_only_from_an_equal_best_tie():
    wait = U.W.ACTIONS.index("wait")
    obs = observation("operations", [0, wait])
    assert all(P.action_for(obs, random.Random(seed), {}) == 0 for seed in range(30))
    row = [0.0] * (U.BEGIN + 2)
    row[wait] = 1.0
    assert P.action_for(obs, random.Random(0), {U.qkey(obs): row}) == wait
    assert P.action_for(observation("operations", [wait]), random.Random(0), {}) == wait


def test_unique_choice_preserves_the_original_random_stream():
    world = U.Episode(U.unified_example(), periods=4)
    before, after = random.Random(17), random.Random(17)
    obs = world.observation()
    assert obs["available_actions"] == [U.BEGIN]
    assert U.action_for(world, "qlearning", before, {}) == P.action_for(obs, after, {})
    assert before.getstate() == after.getstate()


def test_progress_policy_retains_journal_replay_and_invariants(monkeypatch):
    body = U.unified_example()
    world = U.Episode(body, periods=4, seed=7317, split="validation")
    rng = random.Random(17)

    def forbidden(*args, **kwargs):
        raise AssertionError("no reference fallback")

    monkeypatch.setattr(U.W, "reference_action", forbidden)
    while not world.terminated:
        world.step(P.action_for(world.observation(), rng, {}))
    assert not world.invalid
    assert not world.selected
    assert U.replay(body, world.export())["verified"]
    assert not world.grade()["strategic_invariant_failures"]
    assert all(world.grade()["operating"]["invariants"].values())
    with pytest.raises(ValueError, match="legal action"):
        P.action_for(observation("operations", []), rng, {})
