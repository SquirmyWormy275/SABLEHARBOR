import copy
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from sable_harbor_env.company import (
    OPS,
    TASKS,
    CompanyEpisode,
    fork_company,
    reference_action,
    replay_company,
)
from sable_harbor_env.company_learning import evaluate_company, train_company, validate_checkpoint
from sable_harbor_env.engine import digest
from sable_harbor_env.server import create_app


def complete(world):
    while not world.terminated:
        world.step(reference_action(world.observation()))
    return world


@pytest.mark.parametrize("task", TASKS)
@pytest.mark.parametrize("split", ["test", "stress"])
def test_reference_solves_each_workflow_and_replays(task, split):
    for seed in range(20):
        world = complete(CompanyEpisode(seed, split, task))
        assert world.grade()["success"], world.export()
        assert replay_company(world.export()).export() == world.export()
        assert all(world.invariants().values())


def test_temporal_boundary_roles_and_invalid_actions_are_atomic():
    w = CompanyEpisode(2, "stress")
    w.step(0)
    before = copy.deepcopy(w.balances)
    r = w.step(OPS.index("receive_goods"))
    assert r["info"]["invalid_action"] and w.balances == before
    while len(w.visible) < 7:
        w.step(OPS.index("wait"))
    r = w.step(OPS.index("receive_goods"), role="revenue")
    assert r["info"]["invalid_action"] and w.balances == before
    w.step(OPS.index("receive_goods"), role="operations")
    after = copy.deepcopy(w.balances)
    assert w.step(OPS.index("receive_goods"))["info"]["invalid_action"]
    assert w.balances == after
    assert "seed" not in w.observation() and "edition" not in w.observation()
    assert all(d["known_at"] <= w.tick for d in w.visible.values())


def test_alternative_valid_order_fork_and_reward_exploits():
    w = CompanyEpisode(42)
    w.step(0)
    while len(w.visible) < 7:
        w.step(11)
    w.step(OPS.index("recognize_service"))
    w.step(OPS.index("reconcile_bank"))
    complete(w)
    assert w.grade()["success"]
    branch = fork_company(w.export(), 2)
    assert branch.events == w.events[:2]
    complete(branch)
    assert branch.grade()["success"] and branch.head != w.head
    premature = CompanyEpisode()
    premature.step(12)
    assert not premature.grade()["success"] and premature.total_reward < 0
    waiting = CompanyEpisode()
    while not waiting.terminated:
        waiting.step(11)
    assert not waiting.grade()["success"] and not waiting.truncated
    modified = w.export()
    modified["balances"]["cash"] += 1
    modified["sha256"] = digest({k: v for k, v in modified.items() if k != "sha256"})
    with pytest.raises(ValueError):
        replay_company(modified)


def test_checkpoint_resume_equals_uninterrupted_and_learns():
    a = train_company(17, 400)
    resumed = train_company(17, 400, a)
    assert resumed == train_company(17, 800)
    learned = train_company(17, 2000)
    assert evaluate_company("qlearning", q=learned["q"], episodes=20)["mean_success"] > 0.7
    assert evaluate_company("random", episodes=20)["mean_success"] < 0.3
    damaged = copy.deepcopy(learned)
    damaged["q"]["bad"] = [float("inf")] * 13
    with pytest.raises(ValueError):
        validate_checkpoint(damaged)


def test_company_gym_and_vector_reset():
    import gymnasium as gym
    from gymnasium.utils.env_checker import check_env

    from sable_harbor_env.company_gym import CompanyWorkflowEnv

    check_env(CompanyWorkflowEnv(), skip_render_check=True)
    single = CompanyWorkflowEnv()
    single.reset(seed=42)
    with pytest.raises(ValueError, match="discrete integer"):
        single.step(1.5)
    assert len(single.step(0)[4]["action_mask"]) == len(OPS)
    vector = gym.vector.SyncVectorEnv(
        [lambda: CompanyWorkflowEnv(), lambda: CompanyWorkflowEnv(task="treasury_close")]
    )
    obs, _ = vector.reset(seed=42)
    assert obs.shape == (2, 25)
    assert vector.step([0, 0])[0].shape == (2, 25)
    vector.close()


def test_manager_actor_edition_and_retry_boundaries(tmp_path):
    manager = {"Authorization": "Bearer " + "m" * 40}
    with TestClient(create_app(tmp_path, "m" * 40)) as client:
        created = client.post(
            "/v2/episodes", headers=manager, json={"edition": {"bank_fee": 777}}
        ).json()
        actor = {"Authorization": "Bearer " + created["agent_token"]}
        assert "777" not in str(created["observation"])
        url = "/v2/episodes/" + created["episode_id"]
        assert (
            client.get("/v2/manage/episodes/" + created["episode_id"], headers=actor).status_code
            == 403
        )
        assert client.post("/v2/train", headers=actor, json={}).status_code == 403
        assert client.get(url, headers=manager).status_code == 404
        body = {"action": 0, "expected_step": 0, "request_id": "first_request"}
        with ThreadPoolExecutor(2) as pool:
            responses = list(
                pool.map(lambda _: client.post(url + "/step", headers=actor, json=body), range(2))
            )
        assert responses[0].json() == responses[1].json()
        assert (
            client.post(
                url + "/step", headers=actor, json={**body, "request_id": "new_request"}
            ).status_code
            == 409
        )
        cp = client.post("/v2/train", headers=manager, json={"episodes": 20}).json()["checkpoint"]
        report = client.post(
            "/v2/evaluate",
            headers=manager,
            json={
                "policy": "qlearning",
                "checkpoint": cp,
                "episodes": 1,
                "edition": {"bank_fee": 777},
            },
        ).json()["report"]
        assert "777" not in str(report)
        assert len(report["tasks"]) == 5


def test_checkpoint_browser_round_trip_and_actor_isolation(tmp_path):
    cp = train_company(17, 20)
    browser = copy.deepcopy(cp)
    browser["q"] = {k: [int(x) if x.is_integer() else x for x in row] for k, row in cp["q"].items()}
    assert validate_checkpoint(browser) == cp
    manager = {"Authorization": "Bearer " + "m" * 40}
    app = create_app(tmp_path, "m" * 40)
    with TestClient(app) as client:
        validated = client.post("/v2/checkpoints/validate", headers=manager, json=browser)
        assert validated.status_code == 200
        assert validated.json()["sha256"] == cp["sha256"]
        row = next(iter(browser["q"]))
        browser["q"][row][0] += 1
        assert (
            client.post("/v2/checkpoints/validate", headers=manager, json=browser).status_code
            == 422
        )
        a, b = [client.post("/v2/episodes", headers=manager, json={}).json() for _ in range(2)]
        actor = {"Authorization": "Bearer " + a["agent_token"]}
        assert client.get("/v2/episodes/" + b["episode_id"], headers=actor).status_code == 404
        assert client.post("/v2/checkpoints/validate", headers=actor, json=cp).status_code == 403
        path = "/v2/episodes/" + a["episode_id"]
        initial = client.get(path, headers=actor).json()
        client.post(
            path + "/step",
            headers=actor,
            json={"action": 0, "expected_step": 0, "request_id": "restart_check"},
        )
    with TestClient(create_app(tmp_path, "m" * 40)) as restarted:
        retained = restarted.get(path, headers=actor).json()
        assert initial["step"] == 0 and retained["step"] == 1
        assert retained["observation"]["features"][1] == 1


def test_grader_rejects_flags_only_and_closed_period_blocks_posting():
    forged = CompanyEpisode(42)
    forged.flags.update({k: True for k in forged.flags})
    assert not forged.grade()["success"]
    world = complete(CompanyEpisode(42, task="treasury_close"))
    assert world.grade()["success"]
    before = copy.deepcopy(world.balances)
    with pytest.raises(ValueError, match="closed"):
        world._post("inventory", "goods_received", 100, "forbidden")
    assert world.balances == before
