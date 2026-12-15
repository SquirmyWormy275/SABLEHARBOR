"""Regression coverage for authored settlement and knowledge dates in the kernel."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from sable_harbor_env.strategic import engine as E
from sable_harbor_env.strategic import ledger as L
from sable_harbor_env.strategic.example import example
from sable_harbor_env.strategic.schema import Event, Scenario, ScenarioError


def scenario(months=4):
    body = example()["scenario"]
    body["months"] = months
    return body


@pytest.mark.parametrize("lag", [0, 1, 3])
def test_collection_lag_settles_exactly_once_in_the_authored_month(lag):
    body = scenario()
    body["lines"][0]["collection_lag_months"] = lag
    result = E.run(Scenario.model_validate(body))
    for elapsed, key in enumerate(("2026-07", "2026-08", "2026-09", "2026-10"), 1):
        st = result.states[key]
        bal = E.consolidated(st, through=key)
        assert bal.get("AR", 0) == min(elapsed, lag) * 1000
        assert bal["CASH"] == 100000 + elapsed * 400 - min(elapsed, lag) * 1000
        assert all(x["date"] > L.month_end(key) for x in st.scheduled if x["lines"])
        assert not E.invariants(st, key)
    if lag == 0:
        july = result.states["2026-07"]
        # The collection and its bill become known together at the authored close.
        assert E.consolidated_cash(july, known=date(2026, 7, 31)) == 100000
        assert E.consolidated_cash(july, known=E.close_date(july, "2026-07")) == 100400


@pytest.mark.parametrize("lag", [0, 1, 3])
def test_intercompany_lag_settles_both_entities_without_stranded_balances(lag):
    body = scenario()
    body["opening"]["balances"]["ARU"] = {"CASH": "50000", "PAID_IN_CAPITAL": "-50000"}
    baseline = E.run(Scenario.model_validate(body))
    body["intercompany"] = [
        {
            "agreement_id": "TEST-RECHARGE",
            "provider": "SHI",
            "recipient": "ARU",
            "monthly_amount": "250",
            "settle_lag_months": lag,
            "basis": body["lines"][0]["basis"],
        }
    ]
    result = E.run(Scenario.model_validate(body))
    for elapsed, key in enumerate(("2026-07", "2026-08", "2026-09", "2026-10"), 1):
        st = result.states[key]
        provider = st.ledger.balances(entity="SHI", through=key)
        recipient = st.ledger.balances(entity="ARU", through=key)
        paid = max(elapsed - lag, 0) * 250
        assert provider.get("IC_RECEIVABLE", 0) == min(elapsed, lag) * 250
        assert recipient.get("IC_PAYABLE", 0) == -min(elapsed, lag) * 250
        assert provider["CASH"] == baseline.states[key].ledger.balances(entity="SHI")["CASH"] + paid
        assert recipient["CASH"] == 50000 - paid
        assert E.consolidated_cash(st) == E.consolidated_cash(baseline.states[key])
        assert all(x["date"] > L.month_end(key) for x in st.scheduled if x["lines"])
        assert not E.invariants(st, key)


def penalty(*, recorded="2026-10-01", days=30, **payload):
    return {
        "event_id": "TEST-REGULATORY-PENALTY",
        "kind": "SHOCK_REGULATORY_ACTION",
        "effective_at": "2026-07-01",
        "recorded_at": recorded,
        "rationale": "SCENARIO regression input; no historical assertion.",
        "payload": {
            "line_id": "EXAMPLE_SERVICE",
            "from": "2026-07",
            "to": "2026-10",
            "revenue_factor": "1",
            "penalty": "125",
            "penalty_days": days,
            **payload,
        },
    }


@pytest.mark.parametrize("days", [0, 30, 44, 92, 120])
def test_late_recorded_penalty_preserves_as_reported_and_revised_periods(days):
    body = scenario(months=5)
    baseline = E.run(Scenario.model_validate(body))
    body["events"] = [penalty(days=days)]
    result = E.run(Scenario.model_validate(body))
    st = result.final
    event_id = "TEST-REGULATORY-PENALTY"

    # No latent penalty enters earlier snapshots or their board projections.
    for key in ("2026-07", "2026-08", "2026-09"):
        assert result.snapshots[key] == baseline.snapshots[key]
    assert E.info_set(st, date(2026, 8, 20), result.states) == E.info_set(
        baseline.final, date(2026, 8, 20), baseline.states
    )
    assert E.consolidated(st, through="2026-07", known=date(2026, 8, 1)) == E.consolidated(
        baseline.final, through="2026-07", known=date(2026, 8, 1)
    )
    revised = E.consolidated(st, through="2026-07", known=date(2026, 10, 1))
    assert revised["REGULATORY_PENALTY"] == Decimal("125")
    assessment = next(
        j for j in st.ledger.journals if j.event_id == event_id and "assessed" in j.memo
    )
    assert assessment.period == assessment.original_period == "2026-07"
    assert assessment.recorded_at == date(2026, 10, 1)
    assert assessment.date == date(2026, 10, 1)
    payment = next(j for j in st.ledger.journals if j.event_id == event_id and "paid" in j.memo)
    due = date(2026, 7, 1) + timedelta(days=days)
    assert payment.period == L.month_key(due)
    assert payment.recorded_at == max(due, date(2026, 10, 1))
    assert payment.date == payment.recorded_at
    assert payment.original_period == (
        payment.period if payment.recorded_at > E.close_date(st, payment.period) else None
    )
    before_recording = date(2026, 9, 30)
    assert E.consolidated_cash(
        st, through="2026-09", known=before_recording
    ) == E.consolidated_cash(baseline.final, through="2026-09", known=before_recording)
    assert E.consolidated_cash(st) == E.consolidated_cash(baseline.final) - 125
    logged = next(e for e in st.events if e["event_id"] == event_id)
    assert logged["date"] == date(2026, 7, 1)
    assert logged["recorded_at"] == date(2026, 10, 1)
    assert not E.invariants(st, st.month)
    assert result.head == E.run(Scenario.model_validate(body)).head


@pytest.mark.parametrize("days", [44, 89])
def test_board_forecast_includes_newly_known_penalty_and_payment_exactly_once(days):
    body = scenario()
    baseline = E.run(Scenario.model_validate(body))
    body["events"] = [penalty(recorded="2026-09-20", days=days)]
    result = E.run(Scenario.model_validate(body))
    snapshot = E.digest(E.state_view(result.states["2026-08"]))
    before = date(2026, 9, 19)
    after = date(2026, 9, 25)
    assert E.info_set(result.final, before, result.states) == E.info_set(
        baseline.final, before, baseline.states
    )
    expected = E.info_set(baseline.final, after, baseline.states)
    for _ in range(2):
        actual = E.info_set(result.final, after, result.states)
        assert (
            actual["info.projected_min_headroom_before"]
            == expected["info.projected_min_headroom_before"] - 125
        )
    assert E.digest(E.state_view(result.states["2026-08"])) == snapshot
    assert result.snapshots["2026-08"] == baseline.snapshots["2026-08"]


@pytest.mark.parametrize("unrealized", [False, True])
def test_delayed_blocked_and_unrealized_event_logs_keep_the_knowledge_date(unrealized):
    body = scenario()
    event = penalty()
    if unrealized:
        body["mode"] = "SEEDED"
        event["probability"] = "0"
    else:
        event["payload"]["line_id"] = "MISSING-LINE"
    body["events"] = [event]
    st = E.run(Scenario.model_validate(body)).final
    logged = next(e for e in st.events if e["event_id"] == event["event_id"])
    assert logged["kind"] == ("SHOCK_NOT_REALIZED" if unrealized else "BLOCKED")
    assert logged["recorded_at"] == date(2026, 10, 1)
    assert not [j for j in st.ledger.journals if j.event_id == event["event_id"]]


@pytest.mark.parametrize("payload", [{"revenue_factor": "0.5"}, {"extra_monthly_cost": "20"}])
def test_delayed_driver_revision_is_explicitly_rejected_before_line_mutation(payload):
    st = E.initial_state(Scenario.model_validate(scenario()))
    before = E.digest(E.state_view(st))
    with pytest.raises(ScenarioError, match="DELAYED_DRIVER_REVISION"):
        E.apply_event(st, Event.model_validate(penalty(**payload)), None)
    assert E.digest(E.state_view(st)) == before
