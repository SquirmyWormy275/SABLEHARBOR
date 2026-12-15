"""Shared-world decisions cannot consume a shock before its recording month."""

import copy
import random
from datetime import date
from decimal import Decimal

import pytest

from sable_harbor_env.strategic import unified as U


def delayed_penalty(*, recorded="2026-10-01", days=30, **payload):
    return {
        "event_id": "TEST-DELAYED-PENALTY",
        "kind": "SHOCK_REGULATORY_ACTION",
        "effective_at": "2026-07-01",
        "recorded_at": recorded,
        "rationale": "SCENARIO regression input; no historical assertion.",
        "payload": {
            "line_id": "FOUNDRY_FIELD",
            "from": "2026-07",
            "to": "2026-10",
            "revenue_factor": "1",
            "penalty": "125",
            "penalty_days": days,
            **payload,
        },
    }


def advance_to_decision(world, month):
    rng = random.Random(17)
    while not world.terminated and (world.month < month or world.phase != "decisions"):
        world.step(U.action_for(world, "reference", rng))
    assert not world.terminated
    assert world.month == month and world.phase == "decisions"


def test_delayed_penalty_is_absent_from_earlier_observations_and_board_information():
    body = U.unified_example()
    baseline = U.Episode(body, periods=4, seed=17, split="test")
    body["scenario"]["events"] = [delayed_penalty()]
    delayed = U.Episode(body, periods=4, seed=17, split="test")

    # July, August and September proceed identically; the future input is not
    # copied into a cash book, scheduled obligation, driver or closed snapshot.
    rng = random.Random(17)
    while baseline.month < 3:
        assert delayed.observation() == baseline.observation()
        assert U.E.state_view(delayed.st) == U.E.state_view(baseline.st)
        action = U.action_for(baseline, "reference", rng)
        assert delayed.step(action) == baseline.step(action)
    for key in ("2026-07", "2026-08", "2026-09"):
        assert U.E.state_view(delayed.snapshots[key]) == U.E.state_view(baseline.snapshots[key])
    assert U.E.info_set(delayed.st, date(2026, 8, 20), delayed.snapshots) == U.E.info_set(
        baseline.st, date(2026, 8, 20), baseline.snapshots
    )

    baseline.step(U.BEGIN)
    released = delayed.step(U.BEGIN)
    assert Decimal(released["observation"]["balances"]["REGULATORY_PENALTY"]) == 125
    assert baseline.operating.books["SHI"]["cash"] - delayed.operating.books["SHI"]["cash"] == 12500
    assert released["reward"] == pytest.approx(-125 / delayed.scale)
    journals = [j for j in delayed.st.ledger.journals if j.event_id == "TEST-DELAYED-PENALTY"]
    assert len(journals) == 2
    assert all(j.period == j.original_period == "2026-07" for j in journals)
    assert all(j.recorded_at == date(2026, 10, 1) for j in journals)
    assert not any(x["event_id"] == "TEST-DELAYED-PENALTY" for x in delayed.st.scheduled)
    assert delayed.st.ledger.balances()["ACCRUED_LIABILITIES"] == Decimal(0)
    assert U.E.consolidated(delayed.st, through="2026-07", known=date(2026, 8, 1)) == (
        U.E.consolidated(baseline.st, through="2026-07", known=date(2026, 8, 1))
    )
    while not delayed.terminated:
        delayed.step(U.action_for(delayed, "reference", rng))
    assert delayed.grade()["success"]
    assert U.replay(body, delayed.export())["verified"]


def test_monthly_events_follow_discovery_order_instead_of_original_effective_order():
    body = U.unified_example()
    late = delayed_penalty(recorded="2026-10-25")
    earlier = copy.deepcopy(late)
    earlier.update(
        event_id="TEST-OCTOBER-PENALTY", effective_at="2026-10-10", recorded_at="2026-10-10"
    )
    body["scenario"]["events"] = [late, earlier]
    world = U.Episode(body, periods=4, seed=17, split="test")
    advance_to_decision(world, 3)
    assert not any("PENALTY" in e["event_id"] for e in world.st.events)
    world.step(U.BEGIN)
    assert [e["event_id"] for e in world.st.events if "PENALTY" in e["event_id"]] == [
        "TEST-OCTOBER-PENALTY",
        "TEST-DELAYED-PENALTY",
    ]


@pytest.mark.parametrize("payload", [{"revenue_factor": "0.5"}, {"extra_monthly_cost": "20"}])
def test_unsupported_delayed_driver_revision_fails_without_mutating_operating_or_financial_state(
    payload,
):
    body = U.unified_example()
    body["scenario"]["events"] = [delayed_penalty(**payload)]
    world = U.Episode(body, periods=4, seed=17, split="test")
    before_financial = copy.deepcopy(U.E.state_view(world.st))
    before_operating = copy.deepcopy(world.operating.observation())
    world.step(U.BEGIN)
    assert world.terminated and "DELAYED_DRIVER_REVISION" in world.failure
    assert U.E.state_view(world.st) == before_financial
    assert world.operating.observation() == before_operating
    assert not world.transitions and not world.transfers
