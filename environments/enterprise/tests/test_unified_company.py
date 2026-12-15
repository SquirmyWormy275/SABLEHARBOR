import copy
import json
import random
from decimal import Decimal

import pytest

from sable_harbor_env.strategic import unified as U
from sable_harbor_env.strategic.schema import ScenarioError


def run(body=None, *, periods=4, proposal=False):
    w = U.Episode(body or U.unified_example(), periods=periods, seed=17, split="test")
    rng = random.Random(17)
    while not w.terminated:
        candidates = [a for a in w.available() if a > U.BEGIN]
        action = candidates[0] if proposal and candidates else U.action_for(w, "reference", rng)
        w.step(action)
    return w


def test_shared_cash_exact_journals_replay_and_no_double_plan():
    baseline = run(periods=3)
    assert baseline.grade()["success"]
    assert baseline.grade()["cash_reconciled"]
    assert len(baseline.imports) == 3
    assert U.replay(U.unified_example(), json.loads(json.dumps(baseline.export())))["verified"]
    altered = U.unified_example()
    for line in altered["scenario"]["lines"]:
        line["plan"][0]["revenue"] = "99999"
        line["run_rate_after"]["revenue"] = "99999"
    replaced = run(altered, periods=3)
    assert replaced.grade()["cash"] == baseline.grade()["cash"]
    assert not any(j.event_id.startswith("PLAN-") for j in replaced.st.ledger.journals)
    assert not replaced.st.ledger.balances().get(
        "IC_REVENUE", 0
    ) + replaced.st.ledger.balances().get("IC_EXPENSE", 0)


def test_capital_payment_changes_later_operating_cash_without_plugs():
    body = U.unified_example()
    action = next(iter(body["forks"].values()))[0]
    phase = action["payload"]["phases"][0]
    phase["budget"] = "200"
    phase["schedule"]["2026-09"] = "200"
    baseline = run(body)
    chosen = run(body, proposal=True)
    assert chosen.grade()["success"]
    assert baseline.grade()["cash"] - chosen.grade()["cash"] == pytest.approx(200)
    assert chosen.operating.books["SHI"]["cash"] == baseline.operating.books["SHI"]["cash"] - 20000
    assert chosen.transfers[-1]["cents"] == -20000
    assert chosen.st.ledger.balances()["CIP"] == Decimal("200")
    assert all(chosen.operating.invariants().values())
    assert U.replay(body, chosen.export())["verified"]


def test_insufficient_strategic_cash_is_a_failure_not_successful_close():
    chosen = run(proposal=True)
    assert not chosen.grade()["success"]
    assert "exhausted SHI cash" in chosen.failure


def test_explicit_mapping_required_and_inputs_bound():
    body = U.unified_example()
    broken = copy.deepcopy(body)
    del broken["integration"]["operating_lines"]["willow"]
    with pytest.raises(ScenarioError, match="seven"):
        U.Episode(broken)
    trace = run(body, periods=1).export()
    body["scenario"]["opening"]["balances"]["SHI"]["CASH"] = "1001"
    body["scenario"]["opening"]["balances"]["SHI"]["PAID_IN_CAPITAL"] = "-1001"
    with pytest.raises(ScenarioError, match="binding"):
        U.replay(body, trace)


def test_training_resumes_exactly_and_evaluation_is_source_bound():
    body = U.unified_example()
    first = U.train(body, episodes=2, periods=1)
    resumed = U.train(body, episodes=2, periods=1, checkpoint=first)
    full = U.train(body, episodes=4, periods=1)
    assert resumed == full
    assert U.validate_checkpoint(json.loads(json.dumps(full)), body) == full
    report = U.evaluate(body, "qlearning", checkpoint=full, episodes=2, periods=1)
    assert report["tasks"]["shared_company"]["invalid_actions"] == 0
    bad = copy.deepcopy(full)
    next(iter(bad["q"].values()))[0] = 10**400
    with pytest.raises(ScenarioError, match="Q row"):
        U.validate_checkpoint(bad, body)


@pytest.mark.parametrize("kind", ["owner", "opening", "units", "timing"])
def test_reject_inconsistent_integration_contract(kind):
    body = U.unified_example()
    if kind == "owner":
        body["scenario"]["lines"][0]["entity_id"] = "BST"
    elif kind == "opening":
        balances = body["scenario"]["opening"]["balances"]["SHI"]
        balances["OPERATING_AR"] = "100"
        balances["PAID_IN_CAPITAL"] = "-1100"
    else:
        body["integration"][kind] = "unsupported"
    with pytest.raises(ScenarioError):
        U.Episode(body)
