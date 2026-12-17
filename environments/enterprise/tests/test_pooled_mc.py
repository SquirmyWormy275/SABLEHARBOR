"""Decision abstraction stays public, exact-source-bound and opt-in."""

import copy
import random

import pytest

from sable_harbor_env.strategic import pooled_mc as P
from sable_harbor_env.strategic import unified as U
from sable_harbor_env.strategic.schema import ScenarioError


def test_strategic_aliasing_is_explicit_and_operating_liquidity_key_is_unchanged():
    world = U.Episode(U.unified_example(), periods=4)
    a = world.observation()
    b = copy.deepcopy(a)
    b["features"][2] = "different-operating-mask"
    assert P.key(a) == P.key(b)
    assert U.qkey(a) != U.qkey(b)
    b["cash_available_cents"]["SHI"] = 100
    assert P.key(a) == P.key(b)
    b["features"].append(U.BEGIN + 1)
    assert P.key(a) != P.key(b)
    world.step(U.BEGIN)
    op = world.observation()
    assert P.key(op) == U.qkey(op)


def test_resume_is_exact_and_default_selector_rejects_new_format():
    body = U.unified_example()
    first = P.train(body, seed=17, episodes=3)
    continued = P.train(body, seed=17, episodes=4, checkpoint=first)
    assert continued == P.train(body, seed=17, episodes=7)
    assert P.validate_checkpoint(continued, body) == continued
    with pytest.raises(ScenarioError, match="Invalid unified checkpoint"):
        U.validate_checkpoint(continued, body)
    bad = copy.deepcopy(continued)
    bad["q"][next(iter(bad["q"]))][0] += 1
    with pytest.raises(ScenarioError, match="checksum"):
        P.validate_checkpoint(bad, body)
    with pytest.raises(ScenarioError, match="preserve seed"):
        P.train(body, seed=0, episodes=1, checkpoint=continued)


def test_evaluation_has_no_reference_fallback_and_preserves_replay(monkeypatch):
    body = U.unified_example()
    cp = P.train(body, seed=17, episodes=3)

    def forbidden(*args, **kwargs):
        raise AssertionError("evaluation must not use reference scheduling")

    monkeypatch.setattr(U.W, "reference_action", forbidden)
    world = U.Episode(body, seed=1612345600, periods=4, split="validation")
    rng = random.Random(17)
    while not world.terminated:
        obs = world.observation()
        action = P.action_for(obs, rng, cp["q"])
        assert action in obs["available_actions"]
        world.step(action)
    assert U.replay(body, world.export())["verified"]
    assert not world.grade()["strategic_invariant_failures"]
    assert all(world.grade()["operating"]["invariants"].values())
