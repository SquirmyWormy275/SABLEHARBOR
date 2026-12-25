"""Observed episode returns credit delayed costs without changing company rules."""

import copy
import random

import pytest

from sable_harbor_env.strategic import unified as U
from sable_harbor_env.strategic.schema import ScenarioError


@pytest.mark.parametrize("method", U.METHODS)
def test_four_month_resume_preserves_exact_learning_method_and_values(method):
    body = U.unified_example()
    first = U.train(body, seed=17, episodes=3, periods=4, method=method)
    resumed = U.train(body, seed=17, episodes=4, periods=4, checkpoint=first)
    whole = U.train(body, seed=17, episodes=7, periods=4, method=method)
    assert resumed == whole
    assert resumed["method"] == method
    assert U.validate_checkpoint(copy.deepcopy(resumed), body) == resumed
    other = next(name for name in U.METHODS if name != method)
    with pytest.raises(ScenarioError, match="preserve the learning method"):
        U.train(body, seed=17, episodes=1, periods=4, checkpoint=first, method=other)


def test_checkpoint_method_is_required_valid_and_covered_by_checksum():
    body = U.unified_example()
    original = U.train(body, episodes=1, periods=1)
    assert original["method"] == U.DEFAULT_METHOD == "first_visit_mc"
    assert original["format"] == "sable-unified-company-q-4"
    tampered = copy.deepcopy(original)
    tampered["method"] = "online_q"
    with pytest.raises(ScenarioError, match="hash mismatch"):
        U.validate_checkpoint(tampered, body)
    for method in ("unknown", None, {}, []):
        bad = {**original, "method": method}
        bad["sha256"] = U.E.digest({k: v for k, v in bad.items() if k != "sha256"})
        with pytest.raises(ScenarioError, match="Invalid unified checkpoint"):
            U.validate_checkpoint(bad, body)
    legacy = {k: v for k, v in original.items() if k != "method"}
    legacy["format"] = "sable-unified-company-q-1"
    legacy["sha256"] = U.E.digest({k: v for k, v in legacy.items() if k != "sha256"})
    with pytest.raises(ScenarioError, match="Invalid unified checkpoint"):
        U.validate_checkpoint(legacy, body)
    with pytest.raises(ScenarioError, match="Unknown unified learning method"):
        U.train(body, episodes=1, method="unknown")


def test_repeated_state_action_receives_only_its_first_observed_return():
    values = {"repeat": [0.0, 7.0], "end": [0.0, 0.0]}
    U._episode_returns(values, [("repeat", 0, 1.0), ("repeat", 0, 3.0), ("end", 1, -10.0)])
    assert values["repeat"][0] == pytest.approx(0.2 * (1 + 0.99 * 3 - 0.99**2 * 10))
    assert values["repeat"][1] == 7.0
    assert values["end"][1] == -2.0


def test_authored_october_payment_reaches_the_august_proposal_return():
    world = U.Episode(U.unified_example(), periods=4, seed=17, split="validation")
    rng = random.Random(17)
    trajectory = []
    selected_at = None
    while not world.terminated:
        choices = [a for a in world.available() if a > U.BEGIN]
        action = choices[0] if choices else U.action_for(world, "reference", rng)
        if choices:
            selected_at = len(trajectory)
        key = U.qkey(world.observation())
        result = world.step(action)
        trajectory.append((key, action, result["reward"]))
    assert selected_at is not None
    # Selecting a proposal that exceeds disclosed SHI headroom carries an immediate soft penalty.
    assert trajectory[selected_at][2] == pytest.approx(-0.35)
    assert len(trajectory) - selected_at > 60
    assert world.failure == "Strategic obligations exhausted SHI cash"
    payment = next(j for j in world.st.ledger.journals if "vendor payment" in j.memo)
    assert payment.period == "2026-10"
    assert sum(line.credit for line in payment.lines if line.account == "CASH") == 2000
    width = U.BEGIN + 1 + len(world.candidates)
    values = {key: [0.0] * width for key, _, _ in trajectory}
    U._episode_returns(values, trajectory)
    key, action, _ = trajectory[selected_at]
    observed_return = sum(
        0.99**offset * reward for offset, (_, _, reward) in enumerate(trajectory[selected_at:])
    )
    assert values[key][action] == pytest.approx(0.2 * observed_return)
    # The update uses the entire observed episode, including the actual failed
    # close; an immediate-reward-only update would leave this proposal at zero.
    assert values[key][action] != 0


def test_learned_validation_uses_no_reference_fallback(monkeypatch):
    body = U.unified_example()
    checkpoint = U.train(body, seed=17, episodes=60, periods=4, method="first_visit_mc")

    def forbidden(*args, **kwargs):
        raise AssertionError("Learned evaluation called the reference scheduler")

    monkeypatch.setattr(U.W, "reference_action", forbidden)
    standard = U.evaluate(
        body,
        "qlearning",
        start_seed=7000,
        episodes=3,
        split="validation",
        periods=4,
        checkpoint=checkpoint,
    )
    stress = U.evaluate(
        body,
        "qlearning",
        start_seed=7000,
        episodes=3,
        split="stress",
        periods=4,
        checkpoint=checkpoint,
    )
    assert standard["learning_method"] == stress["learning_method"] == "first_visit_mc"
    assert standard["mean_success"] == 1.0
    assert stress["mean_success"] == 1.0
    assert stress["tasks"]["shared_company"]["failures"] == []
    assert standard["tasks"]["shared_company"]["invalid_actions"] == 0
    assert stress["tasks"]["shared_company"]["invalid_actions"] == 0
