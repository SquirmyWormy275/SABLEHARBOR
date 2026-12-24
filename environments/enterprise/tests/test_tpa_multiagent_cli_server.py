"""Tests for TPA multi-agent policies, sable-tpa CLI, and /v4 HTTP API."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from sable_harbor_env.server import create_app
from sable_harbor_env.tpa.cli import main as tpa_cli_main
from sable_harbor_env.tpa.gym_env import (
    TPAExaminationEpisode,
    reference_auditor_action,
    replay_tpa,
)
from sable_harbor_env.tpa.multiagent import (
    AdversarialOperatingPolicy,
    ClientMode,
    ClientResponsePolicy,
    ContinuousMonitorPolicy,
)
from sable_harbor_env.tpa.scenarios import TPAScenarioConfig, generate_tpa_scenario
from sable_harbor_env.whole_company import WholeCompanyWorld


@pytest.mark.parametrize("client_mode", ["COOPERATIVE", "DELAYED", "PARTIAL"])
def test_client_response_modes_and_continuous_monitor(client_mode):
    ep = TPAExaminationEpisode(
        TPAScenarioConfig(
            suite_name="config_and_restore",
            variant="MESSY",
            seed=12,
            periods=2,
            client_mode=client_mode,
        )
    )
    while not ep.terminated:
        ep.step(reference_auditor_action(ep.observation()))
    assert ep.grade()["success"] is True
    assert len(ep.monitor.alerts) > 0
    assert replay_tpa(ep.export()).export() == ep.export()

    # Standalone ContinuousMonitorPolicy detects injected defects cleanly.
    bundle = generate_tpa_scenario(
        TPAScenarioConfig(suite_name="access_review", variant="MESSY", seed=3, periods=1)
    )
    mon = ContinuousMonitorPolicy()
    alerts = [mon.inspect(art) for art in bundle.artifacts]
    assert any(a is not None for a in alerts)

    # Partial client policy returns staged status on attempt 1 and fulfilled on attempt 2.
    pol = ClientResponsePolicy(mode=ClientMode.PARTIAL, seed=3)
    assert pol.fulfill(bundle.artifacts[0], attempt=1)["status"] == "PARTIAL_STAGED"
    assert pol.fulfill(bundle.artifacts[0], attempt=2)["status"] == "FULFILLED"


def test_adversarial_operating_policy_runs_valid_whole_company_steps():
    world = WholeCompanyWorld(seed=7, split="test", periods=1)
    adv = AdversarialOperatingPolicy(seed=7, aggressiveness=0.8)
    steps = 0
    while not world.terminated and steps < 90:
        act = adv.choose_whole_company_action(world.observation(), steps)
        res = world.step(act)
        assert res["info"]["invalid_action"] is False
        steps += 1
    assert world.terminated


def test_sable_tpa_cli_end_to_end(tmp_path, capsys):
    trace_path = tmp_path / "tpa-trace.json"
    report_path = tmp_path / "tpa-report.json"
    eval_path = tmp_path / "tpa-eval.json"

    tpa_cli_main(["catalog"])
    cat = json.loads(capsys.readouterr().out)
    assert "processing_integrity" in cat["suites"]
    assert "SH-IAM-007" in cat["controls"]

    tpa_cli_main(
        [
            "run",
            "--suite",
            "access_review",
            "--variant",
            "MESSY",
            "--seed",
            "42",
            "--periods",
            "2",
            "--output",
            str(trace_path),
        ]
    )
    assert trace_path.is_file()

    tpa_cli_main(["replay", str(trace_path)])
    rep_out = json.loads(capsys.readouterr().out)
    assert rep_out["matches"] is True
    assert rep_out["grade"]["success"] is True

    tpa_cli_main(["report", str(trace_path), "--output", str(report_path)])
    report = json.loads(report_path.read_text())
    assert report["report_schema"] == "SH-TPA-SOC-REPORT-V1"
    assert report["auditor_opinion"]["opinion"] in {"QUALIFIED", "ADVERSE"}

    tpa_cli_main(
        [
            "evaluate",
            "--suite",
            "processing_integrity",
            "--variant",
            "CLEAN",
            "--episodes",
            "2",
            "--periods",
            "1",
            "--output",
            str(eval_path),
        ]
    )
    ev = json.loads(eval_path.read_text())
    assert ev["success_rate"] == 1.0
    assert ev["replay_verified_rate"] == 1.0


def test_http_v4_tpa_api_auth_idempotency_fork_and_replay(tmp_path):
    manager = {"Authorization": "Bearer " + "m" * 40}
    with TestClient(create_app(tmp_path, "m" * 40)) as client:
        cat = client.get("/v4/catalog", headers=manager)
        assert cat.status_code == 200
        assert "multi_criterion" in cat.json()["suites"]

        created = client.post(
            "/v4/episodes",
            headers=manager,
            json={
                "suite_name": "processing_integrity",
                "variant": "MESSY",
                "seed": 17,
                "periods": 1,
            },
        )
        assert created.status_code == 201
        ep_id = created.json()["episode_id"]
        actor = {"Authorization": "Bearer " + created.json()["agent_token"]}

        # Actor cannot call manager endpoints; manager cannot act on actor endpoints.
        assert client.get(f"/v4/manage/episodes/{ep_id}", headers=actor).status_code == 403
        assert client.get(f"/v4/episodes/{ep_id}", headers=manager).status_code == 404

        obs = created.json()["observation"]
        action = reference_auditor_action(obs)
        req = {"action": action, "expected_step": 0, "request_id": "step_00000"}
        r1 = client.post(f"/v4/episodes/{ep_id}/step", headers=actor, json=req)
        r2 = client.post(f"/v4/episodes/{ep_id}/step", headers=actor, json=req)
        assert r1.status_code == 200 and r1.json() == r2.json()

        # Reusing request_id with different body returns 409; stale step returns 409.
        assert (
            client.post(
                f"/v4/episodes/{ep_id}/step",
                headers=actor,
                json={**req, "action": action + 1},
            ).status_code
            == 409
        )
        assert (
            client.post(
                f"/v4/episodes/{ep_id}/step",
                headers=actor,
                json={"action": action, "expected_step": 0, "request_id": "step_stale_1"},
            ).status_code
            == 409
        )

        # Finish episode via reference auditor over HTTP.
        cur = r1.json()
        step_num = cur["step"]
        while not cur["terminated"]:
            act = reference_auditor_action(cur["observation"])
            cur = client.post(
                f"/v4/episodes/{ep_id}/step",
                headers=actor,
                json={
                    "action": act,
                    "expected_step": step_num,
                    "request_id": f"step_{step_num:05d}",
                },
            ).json()
            step_num = cur["step"]

        # Verify replay and fork via manager routes.
        verified = client.post(f"/v4/manage/episodes/{ep_id}/replay", headers=manager)
        assert verified.status_code == 200
        assert verified.json()["matches"] is True
        assert verified.json()["grade"]["success"] is True

        forked = client.post(f"/v4/manage/episodes/{ep_id}/fork", headers=manager, json={"step": 2})
        assert forked.status_code == 201 and forked.json()["step"] == 2

        eval_resp = client.post(
            "/v4/evaluate",
            headers=manager,
            json={"suite_name": "access_review", "variant": "CLEAN", "episodes": 2, "periods": 1},
        )
        assert eval_resp.status_code == 200
        assert eval_resp.json()["report"]["success_rate"] == 1.0
