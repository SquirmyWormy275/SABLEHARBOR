"""Cross-business whole-company world acceptance and negative tests."""

import copy

import pytest

from sable_harbor_env.engine import digest
from sable_harbor_env.whole_company import (
    ACTIONS,
    LINES,
    WholeCompanyWorld,
    fork,
    reference_action,
    replay,
)


def act(world, op, **kwargs):
    return world.step(ACTIONS.index(op), **kwargs)


def complete(world):
    while not world.terminated:
        world.step(reference_action(world.observation()))
    return world


@pytest.mark.parametrize("split", ["test", "stress"])
def test_seven_businesses_share_books_across_months(split):
    for seed in range(8):
        world = complete(WholeCompanyWorld(seed, split, 3))
        assert world.grade()["success"], world.export()
        assert world.grade()["business_resolutions"] == dict.fromkeys(LINES, 3)
        assert len(world.closes) == 3
        assert all(world.invariants().values())
        assert world.books["ARU"]["intercompany_receivable"] == 0
        assert world.books["RWH"]["intercompany_payable"] == 0
        assert replay(world.export()).export() == world.export()


def test_authority_and_evidence_are_enforced_before_effects():
    world = WholeCompanyWorld(1, "stress")
    before = copy.deepcopy(world.books)
    act(world, "request")
    assert world.observation()["evidence"] is None
    assert act(world, "budget")["info"]["invalid_action"]
    while world.record is None:
        act(world, "wait")
    assert act(world, "budget", actor="board")["info"]["invalid_action"]
    assert act(world, "payroll")["info"]["invalid_action"]
    assert before == world.books and not world.journals
    assert act(world, "budget")["info"]["invalid_action"] is False
    assert act(world, "budget")["info"]["invalid_action"]
    assert "seed" not in world.observation()
    assert "_latent" not in world.observation()
    assert world.record["known_tick"] <= world.tick


def test_stress_includes_supported_holds_and_real_operating_output():
    output = set()
    holds = set()
    for seed in range(12):
        w = complete(WholeCompanyWorld(seed, "stress", 2))
        assert w.grade()["success"]
        for close in w.closes:
            output.update(k for k, v in close["status"].items() if v == 1)
            holds.update(k for k, v in close["status"].items() if v == 2)
    assert output == set(LINES)
    assert {
        "atlas-meridian",
        "willow",
        "project-cradle",
        "pale-sun",
        "american-resource-utility",
        "advisory",
    } <= holds


def test_replay_fork_and_atomic_rejection():
    w = complete(WholeCompanyWorld(42, "test", 2))
    f = fork(w.export(), 3)
    assert f.events == w.events[:3]
    act(f, "wait")
    complete(f)
    assert f.grade()["success"] and f.head != w.head
    damaged = w.export()
    damaged["journals"][0]["amount"] += 1
    damaged["sha256"] = digest({k: v for k, v in damaged.items() if k != "sha256"})
    with pytest.raises(ValueError, match="replay mismatch"):
        replay(damaged)
    with pytest.raises(ValueError, match="terminated"):
        act(w, "wait")


def test_cannot_close_or_gain_progress_by_waiting():
    w = WholeCompanyWorld(0, periods=1)
    assert act(w, "close")["info"]["invalid_action"]
    while not w.terminated:
        act(w, "wait")
    assert not w.grade()["success"]
    assert w.total_reward < 0


def test_gymnasium():
    from gymnasium.utils.env_checker import check_env

    from sable_harbor_env.whole_company_gym import WholeCompanyEnv

    env = WholeCompanyEnv(periods=2)
    check_env(env, skip_render_check=True)
    env.reset(seed=4)
    while not env.world.terminated:
        obs, _, _, _, _ = env.step(reference_action(env.world.observation()))
        assert env.observation_space.contains(obs)
    assert env.world.grade()["success"]


def supported(world):
    act(world, "request")
    while world.record is None:
        act(world, "wait")
    return world


def test_future_measurements_do_not_leak_through_observation_or_mask():
    from sable_harbor_env.whole_company import legal_actions

    world = supported(WholeCompanyWorld(6))
    obs = world.observation()
    assert {"willow_qualified", "willow_replicate", "assay_pass"}.isdisjoint(
        obs["evidence"]["payload"]
    )
    for field in ("willow_qualified", "willow_replicate", "assay_pass"):
        world._latent[field] = 1 - world._latent[field]
    assert world.observation() == obs
    assert legal_actions(obs) == obs["legal_actions"]
    assert obs["action_mask"] == [int(i in obs["legal_actions"]) for i in range(len(ACTIONS))]
    obs["books"]["SHI"]["cash"] = -1
    obs["evidence"]["payload"]["unit_cost"] = -1
    assert world.books["SHI"]["cash"] > 0 and world.record["payload"]["unit_cost"] > 0


@pytest.mark.parametrize("split", ["test", "stress"])
def test_observation_legal_actions_are_executable_without_hidden_preconditions(split):
    import random

    rng = random.Random(14)
    for seed in range(12):
        world = WholeCompanyWorld(seed, split, 2)
        while not world.terminated:
            obs = world.observation()
            available = [i for i in obs["legal_actions"] if ACTIONS[i] != "wait"]
            action = rng.choice(available) if available else ACTIONS.index("wait")
            result = world.step(action)
            assert not result["info"]["invalid_action"], (ACTIONS[action], result["info"])
        assert all(world.invariants().values())


def test_twelve_month_carryforward_preserves_cash_inventory_and_obligations():
    world = complete(WholeCompanyWorld(9, "stress", 12))
    assert world.grade()["success"]
    assert world.grade()["periods_closed"] == 12
    assert all(world.invariants().values())
    assert world.books["SHI"]["deferred_revenue"] == -world.subscription["remaining"]
    assert len({row["month"] for row in world.journals}) == 12
    assert all(c["spending"]["incurred"] <= c["spending"]["ceiling"] for c in world.closes)
    assert replay(world.export()).export() == world.export()


def test_cash_constraint_retains_unpaid_obligations_without_fake_financing():
    for seed in range(6):
        world = complete(WholeCompanyWorld(seed, "stress", 3, edition={"operating_cash": 500}))
        assert world.grade()["valid_close"], world.export()
        assert world.grade()["success"] == (world.grade()["unpaid_obligations"] == 0)
        assert all(row["cash"] >= 0 for row in world.books.values())
        assert all(
            j["source"] not in {"funding", "capital_plug", "financing"} for j in world.journals
        )
        assert all(world.invariants().values())


def test_research_correction_retains_failed_attempt_and_requires_independent_gate():
    world = supported(WholeCompanyWorld(2))
    world._latent["willow_qualified"] = 0
    world._latent["willow_replicate"] = 1
    for op in ("budget", "roster", "experiment"):
        assert not act(world, op)["info"]["invalid_action"]
    assert act(world, "qualification", actor="willow")["info"]["invalid_action"]
    assert not act(world, "qualification")["info"]["invalid_action"]
    assert act(world, "transfer")["info"]["invalid_action"]
    first_cost = world.spending["incurred"]
    act(world, "research_change")
    act(world, "qualification")
    assert world.spending["incurred"] > first_cost
    act(world, "transfer")
    assert world.status["willow"] == 1 and world.transfers == 1
    assert [row["qualified"] for row in world.research_history] == [False, True]
    assert all(row["operator"] != row["reviewer"] for row in world.research_history)
    assert act(world, "research_kill")["info"]["invalid_action"]


def test_research_stop_is_valid_and_preserves_unspent_envelope():
    world = supported(WholeCompanyWorld(2))
    act(world, "budget")
    unspent = world.spending["remaining"]
    result = act(world, "research_kill")
    assert not result["info"]["invalid_action"]
    assert world.spending["remaining"] == unspent
    assert not world.journals and world.status["willow"] == 2
    assert act(world, "experiment")["info"]["invalid_action"]


def test_paid_leave_costs_salary_but_does_not_supply_delivery_capacity():
    world = supported(WholeCompanyWorld(2))
    world.record["payload"]["paid_leave"] = 1
    act(world, "budget")
    act(world, "roster")
    f = world.record["payload"]
    assert sum(world.payroll_due.values()) == 3 * f["occupied_positions"] * f["payroll_cost"]
    assert world.service["capacity"] == 4 * (f["occupied_positions"] - 1)
    assert all(p["authorized"] for p in world.workforce)


def test_quarantine_does_not_generate_sale_or_erase_custody():
    world = supported(WholeCompanyWorld(3))
    world.record["payload"]["cradle_available"] = 1
    world._latent["assay_pass"] = 0
    for op in ("budget", "roster", "capture", "batch_review", "cradle_sale"):
        assert not act(world, op)["info"]["invalid_action"]
    assert world.status["project-cradle"] == 2
    assert world.cradle_cost == 0
    assert world.custody[0]["state"] == "QUARANTINED_NOT_DISPOSED"
    assert not world.claims and not world.host_obligations
    assert all(world.invariants().values())


def test_atlas_prepayment_stays_deferred_until_service_and_is_not_advisory_permission():
    world = supported(WholeCompanyWorld(1))
    world.record["payload"].update(atlas_rights=1, matter_allowed=0)
    for op in ("budget", "roster", "access", "access_review", "atlas", "matter_accept"):
        act(world, op)
    rate = world.record["payload"]["atlas_fee"]
    assert world.books["SHI"]["receivable"] == 12 * rate
    assert world.books["SHI"]["deferred_revenue"] == -11 * rate
    assert world.books["SHI"]["revenue"] == -rate
    assert act(world, "advisory_deliver")["info"]["invalid_action"]
    assert not act(world, "advisory_decline")["info"]["invalid_action"]


def test_host_cash_waits_until_month_after_customer_receipt():
    world = supported(WholeCompanyWorld(4, periods=2))
    world.record["payload"]["cradle_available"] = 1
    world._latent["assay_pass"] = 1
    for op in ("budget", "roster", "capture", "batch_review"):
        act(world, op)
    while world.tick < world.batch["accept_at"]:
        act(world, "wait")
    act(world, "cradle_sale")
    assert world.host_obligations[0]["due_month"] is None
    assert act(world, "host_settle")["info"]["invalid_action"]
    while not world.observation()["due_claims"]:
        act(world, "wait")
    act(world, "collect")
    assert world.host_obligations[0]["due_month"] == 2
    assert act(world, "host_settle")["info"]["invalid_action"]


def test_v1_replay_and_fork_contract_remain_executable():
    from sable_harbor_env.whole_company_legacy import WholeCompanyWorld as OldWorld
    from sable_harbor_env.whole_company_legacy import reference_action as old_reference

    world = OldWorld(1, "test", 1)
    while not world.terminated:
        world.step(old_reference(world.observation()))
    record = world.export()
    assert replay(record).export() == record
    assert fork(record, 3).events == record["events"][:3]


@pytest.mark.parametrize(
    "edition",
    [{"unknown": 1}, {"operating_cash": True}, {"evidence_delay": 0}, {"supplier_units": 13}],
)
def test_private_edition_bounds_reject_undeclared_or_invalid_rules(edition):
    with pytest.raises(ValueError, match="edition"):
        WholeCompanyWorld(0, edition=edition)


def test_payment_can_resume_after_collections_without_erasing_arrears():
    world = WholeCompanyWorld(17, "test", 1, edition={"operating_cash": 500, "payroll_cost": 600})
    complete(world)
    assert world.grade()["valid_close"]
    assert world.grade()["success"] == (world.grade()["unpaid_obligations"] == 0)
    assert any(event["action"] == ACTIONS.index("collect") for event in world.events)
    payroll_steps = [
        i
        for i, event in enumerate(world.events)
        if event["action"] == ACTIONS.index("payroll") and not event["error"]
    ]
    assert len(payroll_steps) > 1
    assert all(world.invariants().values())


def test_due_host_payments_are_performance_obligations_not_just_balanced_liabilities():
    missed = 0
    for seed in range(4):
        world = WholeCompanyWorld(seed, periods=2)
        while not world.terminated:
            obs = world.observation()
            # Deliberately omit paying hosts while preserving every other action.
            obs["host_due"] = 0
            world.step(reference_action(obs))
        if world.observation()["host_due"]:
            missed += 1
            assert world.grade()["valid_close"]
            assert not world.grade()["success"]
            assert world.grade()["unpaid_obligations"] >= world.observation()["host_due"]
    assert missed
