import copy
from decimal import Decimal

import pytest

from sable_harbor_env import whole_company as W
from sable_harbor_env.strategic import engine as E
from sable_harbor_env.strategic import integration_transitions as T
from sable_harbor_env.strategic.schema import ScenarioError
from sable_harbor_env.strategic.unified import Episode, unified_example


def setup():
    world = Episode(unified_example(), periods=3, seed=0, split="test")
    return world.operating, world.st, world.mapping


def complete(operating):
    while not operating.terminated:
        operating.step(W.reference_action(operating.observation()))
        if operating.month > 1:
            break


def test_declared_price_and_wind_down_scale_only_existing_fee():
    op, st, mapping = setup()
    line = st.lines[mapping["foundry-field"]]
    line["status"] = "WIND_DOWN"
    line["wind_down"] = {"start": "2026-07", "end": "2026-09"}
    line["multipliers"] = [{"from": "2026-07", "to": "2026-09", "factor": "0.8"}]
    original = copy.deepcopy(op._latent)
    records = T.apply_transitions(op, st, mapping, "2026-08")
    expected = int((Decimal(original["foundry_fee"]) * Decimal("0.4")).quantize(Decimal(1)))
    assert op._latent["foundry_fee"] == expected
    for field in (
        "payroll_cost",
        "occupied_positions",
        "willow_qualified",
        "assay_pass",
        "unit_cost",
    ):
        assert op._latent[field] == original[field]
    assert (
        next(r for r in records if r["operating_line"] == "foundry-field")["activity_fraction"]
        == "0.5"
    )


def test_closed_lines_emit_no_new_revenue_and_preserve_legacy_obligations():
    op, st, mapping = setup()
    op.periods = 1
    op._bill("SHI", 1200, "prior_subscription", deferred=True)
    op.subscription = {"rate": 100, "remaining": 1200}
    op._post("SHI", "expense", "host_payable", 50, "prior_host_share")
    op.host_obligations = [{"claim": "old", "amount": 50, "due_month": 1}]
    for line in st.lines.values():
        line["status"] = "CLOSED"
    T.apply_transitions(op, st, mapping, "2026-07")
    complete(op)
    assert op.grade()["success"]
    assert all(close["status"] == dict.fromkeys(W.LINES, W.HELD) for close in op.closes)
    assert op.subscription["remaining"] == 1200
    assert op.books["SHI"]["deferred_revenue"] == -1200
    assert not op.claims and not op.host_obligations
    assert not any(j["credit"] == "revenue" for j in op.journals)
    assert any(j["source"] == "payroll_payment" for j in op.journals)
    assert all(op.invariants().values())


def test_closed_mine_holds_dependent_dispatch_without_destroying_stock():
    op, st, mapping = setup()
    op.supply_units, op.input_cost = 2, 200
    op._post("RWH", "inventory", "cash", 200, "opening_existing_input")
    st.lines[mapping["pale-sun"]]["status"] = "DIVESTED"
    records = T.apply_transitions(op, st, mapping, "2026-07")
    assert op._latent["supplier_units"] == 0
    assert op._latent["mine_allowed"] == 0
    assert op.supply_units == 2 and op.input_cost == 200
    assert op.status["american-resource-utility"] == W.HELD
    assert any("supply_treatment" in r for r in records)


def test_extra_cost_matches_source_driver_and_is_not_double_posted():
    op, st, mapping = setup()
    mapped = mapping["foundry-field"]
    line = st.lines[mapped]
    line["extra_cost"] = [{"from": "2026-07", "to": "2026-08", "amount": "12.34"}]
    before = E.consolidated_cash(st)
    assert E.driver(st, mapped, "2026-07")[1] == Decimal("12.34")
    rows = T.post_extra_costs(st, mapping, "2026-07")
    assert E.consolidated_cash(st) == before - Decimal("12.34")
    assert st.ledger.balances()["OPEX:" + mapped] == Decimal("12.34")
    assert rows[0]["amount_usd"] == "12.34"
    with pytest.raises(ScenarioError, match="already posted"):
        T.post_extra_costs(st, mapping, "2026-07")
    line["status"] = "CLOSED"
    assert T.post_extra_costs(st, mapping, "2026-08") == []


def test_willow_has_no_invented_revenue_or_qualification_elasticity():
    op, st, mapping = setup()
    line = st.lines[mapping["willow"]]
    line["multipliers"] = [{"from": "2026-07", "to": "2026-07", "factor": "0.1"}]
    qualified = op._latent["willow_qualified"]
    T.apply_transitions(op, st, mapping, "2026-07")
    assert op._latent["willow_qualified"] == qualified
    line["plan"]["2026-07"] = (Decimal(10), Decimal(0), Decimal(0))
    with pytest.raises(ScenarioError, match="no operating revenue"):
        T.apply_transitions(W.WholeCompanyWorld(0), st, mapping, "2026-07")


def test_cannot_rewrite_released_operating_evidence():
    op, st, mapping = setup()
    op.step(W.ACTIONS.index("request"))
    with pytest.raises(ScenarioError, match="precede"):
        T.apply_transitions(op, st, mapping, "2026-07")
