"""Tests for RolePartitionedWholeCompanyEnv (MARL, SoD, handoffs, PettingZoo)."""

from __future__ import annotations

import pytest

from sable_harbor_env.marl import DEFAULT_SEAT_ROLES, RolePartitionedWholeCompanyEnv
from sable_harbor_env.whole_company import ACTIONS, reference_action, replay


def test_role_partitioned_marl_completes_with_sod_and_handoffs():
    env = RolePartitionedWholeCompanyEnv(seed=5, split="test", periods=2)
    obs_map = env.reset(seed=5)
    assert set(obs_map) == set(DEFAULT_SEAT_ROLES)
    # Operations does not receive treasury books; treasury does not receive operations service.
    assert "books" not in obs_map["operations"]
    assert "books" in obs_map["treasury"]
    assert "service" in obs_map["operations"]
    assert "service" not in obs_map["treasury"]

    # Deliberate cross-seat SoD violation: treasury attempts controller's ``close``.
    sod = env.step(ACTIONS.index("close"), seat="treasury")
    assert sod["info"]["invalid_action"] is True
    assert sod["info"]["sod_violation"] is True
    assert env.world.wrong_role_attempts == 1

    # Complete the episode cooperatively using each seat's authorized reference actions.
    steps = 0
    while not env.world.terminated and steps < 300:
        seat = env.agent_selection
        seat_obs = env.observe(seat)
        full_ref = reference_action(env.world.observation())
        action = full_ref if full_ref in seat_obs["legal_actions"] else seat_obs["legal_actions"][0]
        env.step(action, seat=seat)
        steps += 1

    grade = env.grade()
    assert grade["success"] is True
    assert grade["handoff_count"] > 0
    assert replay(env.export()["world"]).export() == env.export()["world"]


def test_pettingzoo_aec_wrapper_if_installed():
    pytest.importorskip("pettingzoo")
    from pettingzoo.test import api_test

    from sable_harbor_env.marl import pettingzoo_aec_env

    aec = pettingzoo_aec_env(seed=3, split="test", periods=1)
    api_test(aec, num_cycles=20)
