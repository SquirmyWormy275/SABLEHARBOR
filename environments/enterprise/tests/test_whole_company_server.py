"""Real v3 HTTP contract: credential authority, retries, persistence and learning."""

from fastapi.testclient import TestClient

from sable_harbor_env.server import create_app
from sable_harbor_env.whole_company import ACTIONS, replay

TOKEN = "whole-company-manager-credential-" + "x" * 32
MANAGER = {"Authorization": "Bearer " + TOKEN}


def auth(token):
    return {"Authorization": "Bearer " + token}


def test_role_credentials_retries_and_restart(tmp_path):
    client = TestClient(create_app(tmp_path, TOKEN))
    assert client.get("/v3/catalog").status_code == 401
    made = client.post(
        "/v3/episodes", headers=MANAGER, json={"periods": 1, "roles": ["scheduler", "finance"]}
    )
    assert made.status_code == 201, made.text
    made = made.json()
    path = "/v3/episodes/" + made["episode_id"]
    scheduler = auth(made["actor_tokens"]["scheduler"])
    finance = auth(made["actor_tokens"]["finance"])
    assert client.get(path, headers=MANAGER).status_code == 404
    assert (
        client.get("/v3/manage/episodes/" + made["episode_id"], headers=finance).status_code == 403
    )
    assert client.post("/v3/episodes", headers=finance, json={}).status_code == 403
    body = {"action": ACTIONS.index("request"), "expected_step": 0, "request_id": "request-0001"}
    denied = client.post(path + "/step", headers=finance, json=body)
    assert denied.status_code == 200 and denied.json()["info"]["invalid_action"]
    body["expected_step"] = 1
    accepted = client.post(path + "/step", headers=scheduler, json=body)
    assert accepted.status_code == 200 and not accepted.json()["info"]["invalid_action"]
    assert client.post(path + "/step", headers=scheduler, json=body).json() == accepted.json()
    assert (
        client.post(
            path + "/step", headers=scheduler, json={**body, "action": ACTIONS.index("wait")}
        ).status_code
        == 409
    )
    client = TestClient(create_app(tmp_path, TOKEN))
    assert client.get(path, headers=scheduler).json()["step"] == 2
    exported = client.get("/v3/manage/episodes/" + made["episode_id"], headers=MANAGER).json()
    assert replay(exported).export() == exported
    forked = client.post(
        "/v3/manage/episodes/" + made["episode_id"] + "/fork", headers=MANAGER, json={"step": 1}
    )
    assert forked.status_code == 201, forked.text
    assert (
        client.get("/v3/episodes/" + forked.json()["episode_id"], headers=scheduler).status_code
        == 404
    )
    assert (
        client.delete("/v3/manage/episodes/" + made["episode_id"], headers=MANAGER).status_code
        == 200
    )
    assert client.get(path, headers=scheduler).status_code == 404


def test_training_checkpoint_and_environment_boundaries(tmp_path):
    client = TestClient(create_app(tmp_path, TOKEN))
    first = client.post(
        "/v3/train", headers=MANAGER, json={"seed": 17, "episodes": 2, "periods": 1}
    )
    assert first.status_code == 200, first.text
    cp = first.json()["checkpoint"]
    assert client.post("/v3/checkpoints/validate", headers=MANAGER, json=cp).status_code == 200
    assert client.post("/v2/checkpoints/validate", headers=MANAGER, json=cp).status_code == 422
    assert (
        client.post(
            "/v3/train",
            headers=MANAGER,
            json={"seed": 17, "episodes": 1, "periods": 2, "checkpoint": cp},
        ).status_code
        == 422
    )
    evaluation = client.post(
        "/v3/evaluate",
        headers=MANAGER,
        json={"policy": "qlearning", "checkpoint": cp, "periods": 1, "episodes": 1},
    )
    assert evaluation.status_code == 200, evaluation.text
    assert len(evaluation.json()["report"]["business_results"]) == 7
    assert (
        client.post(
            "/v3/evaluate", headers=MANAGER, json={"policy": "qlearning", "periods": 1}
        ).status_code
        == 422
    )
    assert (
        client.post("/v3/episodes", headers=MANAGER, json={"roles": ["invented-ceo"]}).status_code
        == 422
    )
