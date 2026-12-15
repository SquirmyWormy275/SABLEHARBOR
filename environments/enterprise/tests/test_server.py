from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from sable_harbor_env.learning import evidence_policy, load_checkpoint
from sable_harbor_env.server import create_app

TOKEN = "test-only-manager-credential-0123456789"
MANAGER = {"Authorization": "Bearer " + TOKEN}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, TOKEN)) as client:
        yield client


def create(client, seed=0):
    result = client.post("/v1/episodes", headers=MANAGER, json={"seed": seed, "split": "test"})
    assert result.status_code == 201, result.text
    value = result.json()
    return value, {"Authorization": "Bearer " + value["agent_token"]}


def test_agent_cannot_read_other_episodes_or_evaluator(client):
    a, auth = create(client)
    b, other = create(client, 1)
    assert client.get("/v1/catalog").status_code == 401
    assert client.get("/v1/catalog", headers=auth).status_code == 403
    assert client.get(f"/v1/episodes/{b['episode_id']}", headers=auth).status_code == 404
    assert client.get(f"/v1/episodes/{a['episode_id']}", headers=MANAGER).status_code == 404
    assert client.get(f"/v1/manage/episodes/{a['episode_id']}", headers=auth).status_code == 403
    assert client.get(f"/v1/episodes/{b['episode_id']}", headers=other).status_code == 200


def test_steps_are_atomic_idempotent_and_resumable(tmp_path):
    app = create_app(tmp_path, TOKEN)
    with TestClient(app) as client:
        episode, auth = create(client)
        url = f"/v1/episodes/{episode['episode_id']}/step"
        body = {"action": 0, "expected_step": 0, "request_id": "request_0001"}
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: client.post(url, headers=auth, json=body), range(2)))
        assert all(r.status_code == 200 for r in results)
        assert results[0].json() == results[1].json()
        assert results[0].json()["step"] == 1
        assert client.post(url, headers=auth, json={**body, "action": 1}).status_code == 409
        assert (
            client.post(url, headers=auth, json={**body, "request_id": "stale_0002"}).status_code
            == 409
        )
    with TestClient(create_app(tmp_path, TOKEN)) as client:
        current = client.get(url.removesuffix("/step"), headers=auth).json()
        assert current["step"] == 1
        while not (current.get("terminated") or current.get("truncated")):
            current = client.post(
                url,
                headers=auth,
                json={
                    "action": evidence_policy(current["observation"]),
                    "expected_step": current["step"],
                    "request_id": f"request_{current['step']:04d}_next",
                },
            ).json()
        record = client.get(f"/v1/manage/episodes/{episode['episode_id']}", headers=MANAGER).json()
        assert record["grade"]["success"]
        assert "agent_token" not in str(record) and TOKEN not in str(record)
        assert client.post(
            f"/v1/manage/episodes/{episode['episode_id']}/replay", headers=MANAGER
        ).json()["matches"]


def test_strict_inputs_limits_and_benchmarks(client, tmp_path):
    for body in ({"seed": True}, {"seed": 0, "truth": {}}, {"split": "hidden"}):
        assert client.post("/v1/episodes", headers=MANAGER, json=body).status_code == 422
    assert client.post("/v1/episodes", headers=MANAGER, content=b"x" * 33000).status_code == 413
    run = client.post(
        "/v1/benchmarks", headers=MANAGER, json={"episodes": 20, "policy": "evidence"}
    )
    assert run.status_code == 201
    assert run.json()["report"]["success_rate"] == 1
    assert len(client.get("/v1/benchmarks", headers=MANAGER).json()["runs"]) == 1
    with TestClient(create_app(tmp_path / "quota", TOKEN, max_episodes=1)) as bounded:
        create(bounded)
        assert bounded.post("/v1/episodes", headers=MANAGER, json={}).status_code == 429


def test_training_checkpoint_is_scoped_retained_and_idempotent(client):
    episode, auth = create(client)
    body = {"request_id": "training_test_001", "episodes": 500, "evaluation_episodes": 20}
    assert client.post("/v1/training", headers=auth, json=body).status_code == 403
    result = client.post("/v1/training", headers=MANAGER, json=body)
    assert result.status_code == 201, result.text
    assert result.json()["status"] == "complete"
    assert client.post("/v1/training", headers=MANAGER, json=body).json() == result.json()
    assert (
        client.post("/v1/training", headers=MANAGER, json={**body, "episodes": 501}).status_code
        == 409
    )
    assert len(client.get("/v1/training", headers=MANAGER).json()["runs"]) == 1
    url = "/v1/training/training_test_001/checkpoint"
    assert client.get(url, headers=auth).status_code == 403
    checkpoint = client.get(url, headers=MANAGER).json()
    assert load_checkpoint(checkpoint)
    assert checkpoint["sha256"] == result.json()["report"]["checkpoint_sha256"]


def test_failed_training_does_not_block_future_runs(client, monkeypatch):
    from sable_harbor_env import server

    original = server.train

    def failed(**kwargs):
        raise RuntimeError("test-only failure")

    monkeypatch.setattr(server, "train", failed)
    with pytest.raises(RuntimeError):
        client.post(
            "/v1/training",
            headers=MANAGER,
            json={"request_id": "training_failure", "episodes": 100},
        )
    assert client.get("/v1/training", headers=MANAGER).json()["runs"][0]["status"] == "failed"
    monkeypatch.setattr(server, "train", original)
    result = client.post(
        "/v1/training",
        headers=MANAGER,
        json={"request_id": "training_recovery", "episodes": 100, "evaluation_episodes": 1},
    )
    assert result.json()["status"] == "complete"


def test_restart_preserves_completed_training_and_marks_interrupted(tmp_path):
    import sqlite3

    body = {"request_id": "completed_training", "episodes": 100, "evaluation_episodes": 1}
    with TestClient(create_app(tmp_path, TOKEN)) as first:
        result = first.post("/v1/training", headers=MANAGER, json=body).json()
        checkpoint = first.get("/v1/training/completed_training/checkpoint", headers=MANAGER).json()
    with sqlite3.connect(tmp_path / "episodes.sqlite3") as db:
        db.execute(
            "INSERT INTO training VALUES ('interrupted_training', 'running', '{}', NULL, NULL)"
        )
    with TestClient(create_app(tmp_path, TOKEN)) as restarted:
        rows = restarted.get("/v1/training", headers=MANAGER).json()["runs"]
        assert rows[0]["status"] == "interrupted"
        assert (
            restarted.get(
                "/v1/training/interrupted_training/checkpoint", headers=MANAGER
            ).status_code
            == 404
        )
        assert restarted.post("/v1/training", headers=MANAGER, json=body).json() == result
        assert (
            restarted.get("/v1/training/completed_training/checkpoint", headers=MANAGER).json()
            == checkpoint
        )
