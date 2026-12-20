"""Selector/preflight boundaries only; no fresh operating cases."""

import copy
import random

import pytest

from sable_harbor_env.strategic import capital_abstention as A
from sable_harbor_env.strategic import unified as U


class ObservationWorld:
    candidates = (None,)

    def __init__(self, observation):
        self.obs = observation

    def observation(self):
        return self.obs

    def available(self):
        return self.obs["available_actions"]


def observation(phase="decisions"):
    return {
        "phase": phase,
        "features": [1, phase, "fixture"],
        "available_actions": [U.BEGIN, A.OPTIONAL] if phase == "decisions" else [0, 2, 29],
        "proposals": [{"action": A.OPTIONAL, "event_id": A.EVENT_ID}]
        if phase == "decisions"
        else [],
    }


@pytest.mark.parametrize("known", [False, True])
def test_preserves_focal_draw_and_changes_only_optional_capital(known):
    obs = observation()
    row = [0.0] * (A.OPTIONAL + 1)
    row[A.OPTIONAL] = 1.0
    q = {U.qkey(obs): row} if known else {}
    before = copy.deepcopy((obs, q))
    for seed in range(40):
        original, candidate = random.Random(seed), random.Random(seed)
        nominated = U.action_for(ObservationWorld(obs), "qlearning", original, q)
        actual = A.action(obs, candidate, q)
        assert actual == (U.BEGIN if nominated == A.OPTIONAL else nominated)
        assert original.getstate() == candidate.getstate()
    assert (obs, q) == before


def test_every_operating_choice_is_identical():
    obs = observation("operations")
    for known in (False, True):
        row = [float(i % 2) for i in range(A.OPTIONAL + 1)]
        q = {U.qkey(obs): row} if known else {}
        for seed in range(40):
            original, candidate = random.Random(seed), random.Random(seed)
            assert A.action(obs, candidate, q) == U.action_for(
                ObservationWorld(obs), "qlearning", original, q
            )
            assert original.getstate() == candidate.getstate()


def test_rejects_changed_action_domain():
    obs = observation()
    obs["proposals"][0]["event_id"] = "unrelated-investment"
    with pytest.raises(ValueError, match="Unexpected proposal"):
        A.action(obs, random.Random(1), {})
