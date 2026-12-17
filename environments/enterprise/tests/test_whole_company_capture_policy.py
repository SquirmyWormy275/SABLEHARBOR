"""Rule boundary and preregistration checks; no operating-case evaluations."""

import copy
import random

import pytest

from sable_harbor_env import whole_company_capture_policy as H
from sable_harbor_env import whole_company_learning as L
from sable_harbor_env.whole_company import ACTIONS


def observation():
    return {
        "action_mask": [int(a in {"capture", "cradle_bypass", "wait"}) for a in ACTIONS],
        "evidence": {"payload": {"cradle_available": 1}},
        "remaining_in_month": 50,
        "books": {"SHI": {"cash": 100000}},
    }


def table(obs, chosen):
    values = [0.0] * len(ACTIONS)
    values[ACTIONS.index(chosen)] = 1.0
    return {L.key(obs): values}


def test_available_capture_preserves_original_rng_and_inputs():
    obs = observation()
    q = table(obs, "cradle_bypass")
    before = copy.deepcopy((obs, q))
    baseline, candidate = random.Random(7), random.Random(7)
    assert ACTIONS[L.policy_action(obs, "qlearning", baseline, q)] == "cradle_bypass"
    assert ACTIONS[H.capture_action(obs, candidate, q)] == "capture"
    assert candidate.getstate() == baseline.getstate()
    assert (obs, q) == before


@pytest.mark.parametrize(
    "condition", ["unavailable", "no_evidence", "illegal_capture", "other_choice"]
)
def test_every_other_choice_is_identical(condition):
    obs = observation()
    if condition == "unavailable":
        obs["evidence"]["payload"]["cradle_available"] = 0
    elif condition == "no_evidence":
        obs["evidence"] = None
    elif condition == "illegal_capture":
        obs["action_mask"][ACTIONS.index("capture")] = 0
    q = table(obs, "wait" if condition == "other_choice" else "cradle_bypass")
    baseline, candidate = random.Random(8), random.Random(8)
    assert H.capture_action(obs, candidate, q) == L.policy_action(obs, "qlearning", baseline, q)
    assert candidate.getstate() == baseline.getstate()


def test_unknown_state_keeps_draw_and_changes_only_allowed_bypass():
    obs = observation()
    for seed in range(40):
        baseline, candidate = random.Random(seed), random.Random(seed)
        original = L.policy_action(obs, "qlearning", baseline, {})
        actual = H.capture_action(obs, candidate, {})
        assert actual == (
            ACTIONS.index("capture") if ACTIONS[original] == "cradle_bypass" else original
        )
        assert candidate.getstate() == baseline.getstate()
