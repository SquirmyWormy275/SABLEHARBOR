"""Tests for ActiveEpisodeCache O(1) HTTP stepping and single-pass fork integrity."""

from __future__ import annotations

from fastapi.testclient import TestClient

from sable_harbor_env.episode_cache import ActiveEpisodeCache
from sable_harbor_env.server import create_app


def test_active_episode_cache_lru_and_head_validation():
    cache = ActiveEpisodeCache(max_entries=2)
    cache.put("v3", "ep1", "h1", {"n": 1})
    cache.put("v3", "ep2", "h2", {"n": 2})
    assert cache.get("v3", "ep1", "h1") == {"n": 1}
    # Adding ep3 evicts ep2 (ep1 was touched most recently).
    cache.put("v3", "ep3", "h3", {"n": 3})
    assert cache.get("v3", "ep2", "h2") is None
    assert cache.get("v3", "ep1", "wrong-head") is None
    assert len(cache) == 1


def test_http_servers_use_active_cache_and_preserve_replay(tmp_path):
    token = "M" * 40
    app = create_app(tmp_path / "state", token)
    mgr = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        # Create a v3 whole-company episode and step twice.
        created = client.post("/v3/episodes", headers=mgr, json={"seed": 3, "periods": 1})
        assert created.status_code == 201
        ep_id = created.json()["episode_id"]
        agent = {"Authorization": f"Bearer {created.json()['agent_token']}"}
        assert len(app.state.episode_cache) >= 1

        step1 = client.post(
            f"/v3/episodes/{ep_id}/step",
            headers=agent,
            json={"action": 0, "expected_step": 0, "request_id": "req_cache_step_001"},
        )
        assert step1.status_code == 200
        # Idempotent retry returns identical response.
        retry1 = client.post(
            f"/v3/episodes/{ep_id}/step",
            headers=agent,
            json={"action": 0, "expected_step": 0, "request_id": "req_cache_step_001"},
        )
        assert retry1.status_code == 200 and retry1.json() == step1.json()

        # Manage export forces full replay verification.
        exported = client.get(f"/v3/manage/episodes/{ep_id}", headers=mgr)
        assert exported.status_code == 200
        assert len(exported.json()["events"]) == 1

        # Deleting invalidates cache.
        deleted = client.delete(f"/v3/manage/episodes/{ep_id}", headers=mgr)
        assert deleted.status_code == 200
        assert app.state.episode_cache.get("v3", ep_id) is None
