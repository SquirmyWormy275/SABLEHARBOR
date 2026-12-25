"""Tests for EnterpriseToolEnv, /v5 HTTP API, and MCPToolSession."""

from __future__ import annotations

from fastapi.testclient import TestClient

from sable_harbor_env.mcp_server import MCPToolSession
from sable_harbor_env.server import create_app
from sable_harbor_env.tool_env import EnterpriseToolEnv


def test_tool_env_tpa_end_to_end_and_replay():
    env = EnterpriseToolEnv(
        domain="tpa_examination",
        suite_name="processing_integrity",
        variant="CLEAN",
        seed=5000,
        periods=1,
    )
    schemas = env.tool_schemas()
    names = {s["function"]["name"] for s in schemas}
    assert {"get_status", "list_evidence", "request_evidence", "submit_opinion"} <= names

    # Unknown tool is safely rejected without crashing.
    bad = env.call_tool("nonexistent_tool", {})
    assert bad["output"]["ok"] is False
    assert env.invalid_tool_calls == 1

    # Inspect status and evidence without advancing world step count.
    st = env.call_tool("get_status")
    assert st["output"]["ok"] is True
    assert env.step_count == 0

    # Request and inspect released evidence for PI-RECON-001.
    req = env.call_tool("request_evidence", {"control_id": "PI-RECON-001", "period": 1})
    assert req["output"]["ok"] is True
    assert env.step_count == 1
    ev_list = env.call_tool("list_evidence")
    assert len(ev_list["output"]["evidence"]) >= 1
    aid = ev_list["output"]["evidence"][0]["artifact_id"]
    art = env.call_tool("read_evidence_artifact", {"artifact_id": aid})
    assert art["output"]["ok"] is True
    assert "ground_truth" not in art["output"]

    # Underlying simulator export must pass exact replay verification.
    assert env.verify_underlying_replay() is True
    assert env.clone().export()["sha256"] == env.export()["sha256"]

    spec = env.as_verifiers_rollout_spec()
    assert spec["domain"] == "tpa_examination" and spec["tools"] == schemas


def test_tool_env_whole_company_and_unified_procedural():
    wc = EnterpriseToolEnv(domain="whole_company", seed=4, split="test", periods=1)
    assert wc.call_tool("inspect_ledger")["output"]["ok"] is True
    assert wc.call_tool("execute_action", {"action_name": "request"})["output"]["ok"] is True
    assert wc.verify_underlying_replay() is True

    uni = EnterpriseToolEnv(
        domain="unified_company", seed=9, split="test", periods=2, procedural=True
    )
    led = uni.call_tool("inspect_ledger")
    assert led["output"]["ok"] is True
    assert "cash_headroom_cents" in led["output"]
    assert uni.call_tool("begin_monthly_operations")["output"]["ok"] is True
    assert uni.verify_underlying_replay() is True


def test_mcp_tool_session_jsonrpc():
    env = EnterpriseToolEnv(domain="company", seed=42, split="test", task="procure_to_pay")
    session = MCPToolSession(env)
    init = session.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init["result"]["serverInfo"]["name"] == "sable-harbor-mcp"

    listed = session.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert any(t["name"] == "execute_action" for t in listed["result"]["tools"])

    called = session.handle_jsonrpc(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "execute_action", "arguments": {"action_name": "request_records"}},
        }
    )
    assert called["result"]["isError"] is False
    assert env.step_count == 1


def test_http_v5_tool_episodes_auth_idempotency_and_fork(tmp_path):
    token = "T" * 40
    app = create_app(tmp_path / "state", token)
    mgr = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        cat = client.get("/v5/catalog", headers=mgr)
        assert cat.status_code == 200
        assert "tpa_examination" in cat.json()["domains"]

        created = client.post(
            "/v5/tool-episodes",
            headers=mgr,
            json={
                "domain": "tpa_examination",
                "suite_name": "processing_integrity",
                "variant": "CLEAN",
                "seed": 5000,
                "periods": 1,
            },
        )
        assert created.status_code == 201
        ep_id = created.json()["episode_id"]
        agent = {"Authorization": f"Bearer {created.json()['agent_token']}"}

        # Manager token cannot act as episode actor.
        assert client.get(f"/v5/tool-episodes/{ep_id}", headers=mgr).status_code == 404

        call1 = client.post(
            f"/v5/tool-episodes/{ep_id}/tool-call",
            headers=agent,
            json={
                "tool_name": "request_evidence",
                "arguments": {"control_id": "PI-RECON-001", "period": 1},
                "expected_step": 0,
                "request_id": "v5_tool_req_001",
            },
        )
        assert call1.status_code == 200 and call1.json()["output"]["ok"] is True

        # Idempotent retry.
        retry = client.post(
            f"/v5/tool-episodes/{ep_id}/tool-call",
            headers=agent,
            json={
                "tool_name": "request_evidence",
                "arguments": {"control_id": "PI-RECON-001", "period": 1},
                "expected_step": 0,
                "request_id": "v5_tool_req_001",
            },
        )
        assert retry.status_code == 200 and retry.json() == call1.json()

        # Stale step returns 409.
        stale = client.post(
            f"/v5/tool-episodes/{ep_id}/tool-call",
            headers=agent,
            json={
                "tool_name": "get_status",
                "arguments": {},
                "expected_step": 0,
                "request_id": "v5_tool_req_002",
            },
        )
        assert stale.status_code == 409

        # Fork at step 1 returns independent child episode.
        forked = client.post(
            f"/v5/manage/tool-episodes/{ep_id}/fork",
            headers=mgr,
            json={"step": 1},
        )
        assert forked.status_code == 201
        assert forked.json()["step"] == 1
        assert forked.json()["parent_episode_id"] == ep_id

        exported = client.get(f"/v5/manage/tool-episodes/{ep_id}", headers=mgr)
        assert exported.status_code == 200
        assert exported.json()["step_count"] == 1
