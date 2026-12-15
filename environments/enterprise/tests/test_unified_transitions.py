"""Authored events retain the source kernel's lifecycle in the shared ledger."""

import copy
import random
from decimal import Decimal

from sable_harbor_env import whole_company as W
from sable_harbor_env.strategic import engine as E
from sable_harbor_env.strategic import unified as U


def finish(world, *, select=False):
    rng = random.Random(11)
    while not world.terminated:
        candidates = [a for a in world.available() if a > U.BEGIN]
        action = candidates[0] if select and candidates else U.action_for(world, "reference", rng)
        world.step(action)
    assert world.grade()["success"], world.grade()
    return world


def test_actual_a4_closure_and_surviving_monthly_costs():
    body = U.unified_example()
    mapped = body["integration"]["operating_lines"]["foundry-field"]
    for director in body["scenario"]["directors"]:
        rule = copy.deepcopy(director["incentives"][0])
        rule["matter_class"] = "LINE_PORTFOLIO"
        rule["rationale"] = "Explicit test scenario vote for a complete zero-commitment closure"
        director["incentives"].append(rule)
    body["forks"] = {
        "AUTHORED-CLOSURE": [
            {
                "event_id": "A4-TEST-FOUNDRY-CLOSE",
                "kind": "A4_CLOSE_LINE",
                "effective_at": "2026-07-20",
                "sponsor": "DIR-A",
                "rationale": "Authored regression scenario closure, not company history",
                "payload": {
                    "line_id": mapped,
                    "notice_days": 0,
                    "wind_down_months": 1,
                    "obligation_treatment": "Retain and perform surviving contractual obligations",
                },
            }
        ]
    }
    world = finish(U.Episode(body, periods=3, seed=17, split="test"), select=True)
    assert world.st.board[0]["legal_result"] == "PASSED"
    assert world.st.lines[mapped]["status"] == "CLOSED"
    assert any(event["kind"] == "LINE_CLOSED" for event in world.st.events)
    assert all(close["status"]["foundry-field"] == W.HELD for close in world.operating.closes[1:])
    assert any(
        row["source"] == "payroll_payment" and row["month"] == 3 for row in world.operating.journals
    )
    assert U.replay(body, world.export())["verified"]


def test_opening_receivable_and_payable_settle_once_on_source_schedule():
    baseline = finish(U.Episode(U.unified_example(), periods=1, seed=17, split="test"))
    body = U.unified_example()
    body["scenario"]["opening"]["balances"]["SHI"].update(
        AR="100", AP="-40", PAID_IN_CAPITAL="-1060"
    )
    body["scenario"]["opening"]["settlements"] = [
        {
            "date": "2026-07-10",
            "entity_id": "SHI",
            "debit": "CASH",
            "credit": "AR",
            "amount": "100",
            "memo": "Authored opening customer receipt",
        },
        {
            "date": "2026-07-11",
            "entity_id": "SHI",
            "debit": "AP",
            "credit": "CASH",
            "amount": "40",
            "memo": "Authored opening supplier settlement",
        },
    ]
    world = finish(U.Episode(body, periods=1, seed=17, split="test"))
    balances = world.st.ledger.balances(entity="SHI")
    assert balances["AR"] == balances["AP"] == 0
    assert E.consolidated_cash(world.st) - E.consolidated_cash(baseline.st) == Decimal(60)
    settlements = [j for j in world.st.ledger.journals if j.memo.startswith("Authored opening")]
    assert len(settlements) == 2
    assert {str(j.date) for j in settlements} == {"2026-07-10", "2026-07-11"}
    assert U.replay(body, world.export())["verified"]


def test_early_month_board_uses_latest_closed_snapshot():
    body = U.unified_example()
    action = next(iter(body["forks"].values()))[0]
    action["effective_at"] = "2026-08-01"
    action["payload"]["commitment_date"] = "2026-08-01"
    action["payload"]["phases"][0].update(budget="200", schedule={"2026-09": "200"})
    world = U.Episode(body, periods=3, seed=17, split="test")
    rng = random.Random(11)
    while world.month == 0:
        world.step(U.action_for(world, "reference", rng))
    assert E.consolidated_cash(world.st) != E.consolidated_cash(world.snapshots["2026-06"])
    world.step(next(a for a in world.available() if a > U.BEGIN))
    world.step(U.BEGIN)
    info = world.st.board[0]["information_set"]
    expected = E.project_headroom(
        world.snapshots["2026-06"], world.scenario.policy.projection_months
    )
    assert info["latest_closed"] == "2026-06"
    assert info["projection_before"] == expected
    assert info["info.projected_min_headroom_before"] == Decimal(6000)


def test_price_shock_changes_operating_fee_and_exact_extra_cost_enters_shared_cash():
    body = U.unified_example()
    mapped = body["integration"]["operating_lines"]["foundry-field"]
    body["scenario"]["events"] = [
        {
            "event_id": "SHOCK-TEST-DECLARED-PRICE",
            "kind": "SHOCK_PRICE_PATH",
            "effective_at": "2026-07-01",
            "rationale": "Explicit test scenario price and cost input",
            "payload": {
                "line_id": mapped,
                "from": "2026-07",
                "to": "2026-09",
                "revenue_factor": "0.5",
                "extra_monthly_cost": "12.34",
            },
        }
    ]
    world = finish(U.Episode(body, periods=3, seed=17, split="test"))
    records = [row for row in world.transitions if row["operating_line"] == "foundry-field"]
    assert len(records) == 3
    assert all(row["revenue_factor"] == "0.5" for row in records)
    assert all(
        row["fee_after_cents"] == int((Decimal(row["fee_before_cents"]) / 2).quantize(Decimal(1)))
        for row in records
    )
    assert len(world.extra_costs) == 3
    assert world.st.ledger.balances()["OPEX:" + mapped] == Decimal("37.02")
    assert world.grade()["cash_reconciled"]
    assert U.replay(body, world.export())["verified"]
