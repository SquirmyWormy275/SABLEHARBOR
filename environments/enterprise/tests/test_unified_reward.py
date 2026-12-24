"""Declared cash-change rewards include actual decision and close postings."""

import copy
import random
from decimal import Decimal

import pytest

from sable_harbor_env.grading_contract import FailureCode
from sable_harbor_env.strategic import unified as U


def prepayment_fixture(amount="100"):
    body = U.unified_example()
    scenario = body["scenario"]
    basis = copy.deepcopy(scenario["opening"]["basis"])
    scenario["opening"]["balances"]["SHI"].update(
        {"DEBT:TEST_LOAN": str(-Decimal(amount)), "PAID_IN_CAPITAL": str(Decimal(amount) - 1000)}
    )
    scenario["instruments"] = [
        {
            "instrument_id": "TEST_LOAN",
            "borrower": "SHI",
            "kind": "TERM_LOAN",
            "lender": "SCENARIO test lender",
            "opening_principal": amount,
            "rate": "0",
            "day_count": "ACT/365",
            "interest_settlement": "MONTHLY",
            "maturity": "2027-06-30",
            "accrued_from": "2026-06-30",
            "basis": basis,
        }
    ]
    for director in scenario["directors"]:
        director["incentives"][0]["matter_class"] = "FINANCING_RECAP_DIVIDEND"
    body["forks"] = {
        "TEST-PREPAYMENT": [
            {
                "event_id": "A6-TEST-PREPAYMENT",
                "kind": "A6_FINANCING",
                "effective_at": "2026-07-15",
                "sponsor": "DIR-A",
                "rationale": "SCENARIO zero-interest repayment isolates the cash reward.",
                "payload": {
                    "kind": "PREPAYMENT",
                    "instrument_id": "TEST_LOAN",
                    "amount": amount,
                    "band": 2,
                },
            }
        ]
    }
    return body


def finish(body, *, periods=1, choose=False):
    world = U.Episode(body, periods=periods, seed=17, split="test")
    rng = random.Random(17)
    while not world.terminated:
        proposals = [action for action in world.available() if action > U.BEGIN]
        action = proposals[0] if choose and proposals else U.action_for(world, "reference", rng)
        world.step(action)
    return world


def assert_cash_reward_reconciles(world):
    opening = sum(
        Decimal(accounts.get("CASH", "0")) for accounts in world.scenario.opening.balances.values()
    )
    change = float(U.E.consolidated_cash(world.st) - opening) / world.scale
    # Uncapped economic return always reconciles exact operating + strategic cash deltas.
    assert world.economic_return - world.operating.economic_return == pytest.approx(change)
    if world.grade()["success"]:
        completion = world.grade()["completion_under_constraint"]
        assert world.total_reward - world.operating.total_reward - completion == pytest.approx(
            change
        )
    else:
        assert world.total_reward <= 0.0


@pytest.mark.parametrize("periods", [1, 2])
def test_immediate_prepayment_cost_is_rewarded_once_across_months(periods):
    body = prepayment_fixture()
    baseline = finish(body, periods=periods)
    paid = finish(body, periods=periods, choose=True)
    assert baseline.grade()["success"] and paid.grade()["success"]
    assert paid.st.instruments["TEST_LOAN"]["principal"] == 0
    assert baseline.grade()["cash"] - paid.grade()["cash"] == pytest.approx(100)
    assert baseline.operating.total_reward == paid.operating.total_reward
    assert baseline.total_reward - paid.total_reward == pytest.approx(100 / baseline.scale)
    assert_cash_reward_reconciles(baseline)
    assert_cash_reward_reconciles(paid)
    assert U.replay(body, paid.export())["verified"]


def test_begin_failure_retains_the_cash_cost_already_posted():
    world = finish(prepayment_fixture("1100"), choose=True)
    assert not world.grade()["success"]
    assert world.failure == "Strategic obligations exhausted SHI cash"
    assert FailureCode.LEGAL_BOOK_CASH_EXHAUSTED in world.grade()["failure_codes"]
    assert world.month == 0 and world.operating.total_reward == 0
    assert world.total_reward == pytest.approx(-1.35 - 1100 / world.scale)
    assert world.total_reward <= 0.0
    assert_cash_reward_reconciles(world)


def test_close_failure_retains_the_cash_cost_already_posted():
    world = finish(U.unified_example(), periods=4, choose=True)
    assert not world.grade()["success"]
    assert world.failure == "Strategic obligations exhausted SHI cash"
    assert FailureCode.LEGAL_BOOK_CASH_EXHAUSTED in world.grade()["failure_codes"]
    assert world.grade()["exhausted_books"] == ["SHI"]
    assert world.month == 4
    assert world.total_reward <= 0.0
    assert_cash_reward_reconciles(world)
