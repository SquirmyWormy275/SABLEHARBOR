"""The open strategic adapter executes authored inputs through the reused kernel."""

import copy
from decimal import Decimal

import pytest

from sable_harbor_env.strategic import engine as E
from sable_harbor_env.strategic.example import example
from sable_harbor_env.strategic.rl import (
    Episode,
    catalog,
    evaluate,
    replay,
    train,
    validate_checkpoint,
    validate_input,
)
from sable_harbor_env.strategic.schema import ScenarioError


def finish(world):
    while not world.terminated:
        world.step(0)
    return world


def test_authored_capital_action_has_board_cash_and_ledger_consequences():
    body = example()
    base = finish(Episode(body, periods=4))
    chosen = Episode(body, periods=4)
    assert chosen.available() == [0]  # August proposal cannot act during July.
    chosen.step(0)
    assert chosen.available() == [0, 1]
    chosen.step(1)
    finish(chosen)
    assert base.grade()["cash"] - chosen.grade()["cash"] == 2000
    assert chosen.result.final.board[0]["result"] == "PASSED"
    assert Decimal(
        chosen.result.final.projects["EXAMPLE-CAPITAL"]["phases"][0]["incurred"]
    ) == Decimal("2000")
    assert not E.invariants(chosen.st, chosen.st.month)
    assert chosen.result.snapshots["2026-07"] == base.result.snapshots["2026-07"]
    assert replay(body, chosen.export())["verified"]


def test_replay_reexecutes_even_if_an_outer_hash_is_recomputed():
    body = example()
    record = finish(Episode(body)).export()
    record["steps"][0]["reward"] += 1
    record["steps"][0]["sha256"] = E.digest(
        {k: v for k, v in record["steps"][0].items() if k != "sha256"}
    )
    with pytest.raises(ScenarioError, match="independently executed"):
        replay(body, record)


def test_invalid_actions_do_not_change_authored_economics_or_earn_success():
    body = example()
    base = finish(Episode(body))
    invalid = Episode(body)
    result = invalid.step(1)
    assert result["reward"] < 0 and invalid.month == 0
    finish(invalid)
    assert invalid.grade()["cash"] == base.grade()["cash"]
    assert not invalid.grade()["success"]
    with pytest.raises(ScenarioError, match="terminated"):
        invalid.step(0)


def test_checkpoint_resume_source_binding_and_json_integral_numbers():
    body = example()
    first = train(body, seed=19, episodes=5, periods=4)
    resumed = train(body, seed=19, episodes=5, periods=4, checkpoint=first)
    assert resumed == train(body, seed=19, episodes=10, periods=4)
    normalized = copy.deepcopy(resumed)
    normalized["q"] = {
        k: [int(x) if x.is_integer() else x for x in row] for k, row in normalized["q"].items()
    }
    normalized["binding"]["reward"]["terminal_success"] = 1
    normalized["binding"]["reward"]["terminal_failure"] = -1
    assert validate_checkpoint(normalized, body) == resumed
    result = evaluate(body, policy="qlearning", checkpoint=resumed, periods=4, episodes=3)
    assert result["mean_success"] == 1
    assert "share this population" in result["scope"]
    modified = copy.deepcopy(body)
    modified["scenario"]["purpose"] += " changed input"
    with pytest.raises(ScenarioError, match="binding changed"):
        validate_checkpoint(resumed, modified)
    resumed["q"][next(iter(resumed["q"]))][0] += 1
    with pytest.raises(ScenarioError, match="hash mismatch"):
        validate_checkpoint(resumed, body)
    resumed["q"][next(iter(resumed["q"]))][0] = 10**400
    with pytest.raises(ScenarioError, match="Invalid strategic Q row"):
        validate_checkpoint(resumed, body)
    resumed["q"][next(iter(resumed["q"]))][0] = 1e308
    with pytest.raises(ScenarioError, match="Invalid strategic Q row"):
        validate_checkpoint(resumed, body)


def test_intake_preserves_authored_terms_and_rejects_forbidden_causes():
    body = example()
    action = body["forks"]["AUTHORED-CAPITAL-PROPOSAL"][0]
    assert catalog(body)["actions"][1]["sha256"] == E.digest(
        validate_input(body)[1][0].model_dump(mode="json")
    )
    action["payload"]["person.trait.loyalty"] = 10
    with pytest.raises(ScenarioError, match="NON_CAUSAL_INPUT"):
        validate_input(body)
    action["payload"].pop("person.trait.loyalty")
    action["kind"] = "SHOCK_OPERATIONAL_DISRUPTION"
    with pytest.raises(ScenarioError, match="shocks belong"):
        validate_input(body)


def test_future_recorded_proposal_cannot_leak_into_month_start_observation():
    body = example()
    body["forks"]["AUTHORED-CAPITAL-PROPOSAL"][0]["recorded_at"] = "2026-09-01"
    with pytest.raises(ScenarioError, match="KNOWLEDGE_DATE"):
        Episode(body)
