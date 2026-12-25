"""HTTP /v5 API for typed JSON-Schema tool-use RLVR episodes.

Follows the exact manager/actor bearer separation, SQLite persistence,
ActiveEpisodeCache O(1) stepping, idempotent ``request_id``, stale-step 409
detection, and exact underlying replay established by /v1-/v4.
"""

from __future__ import annotations

import hmac
import json
import secrets
from typing import Any, Literal

from fastapi import Depends, HTTPException
from pydantic import Field

from .company_server import Strict
from .engine import digest
from .tool_env import SUPPORTED_DOMAINS, TOOL_ENV_VERSION, EnterpriseToolEnv


class ToolEpisodeCreate(Strict):
    domain: Literal["company", "whole_company", "unified_company", "tpa_examination"] = (
        "tpa_examination"
    )
    seed: int = Field(default=0, ge=0, lt=2**31)
    split: Literal["train", "validation", "test", "stress", "ood"] = "test"
    periods: int = Field(default=3, ge=1, le=12)
    task: str = "company_close"
    role: str = "controller"
    suite_name: str = "processing_integrity"
    variant: Literal["CLEAN", "MESSY"] = "MESSY"
    mode: Literal["auditor", "dual"] = "auditor"
    client_mode: Literal["COOPERATIVE", "DELAYED", "PARTIAL"] = "COOPERATIVE"
    operating_policy: Literal["reference", "adversarial"] = "reference"
    mask_mode: Literal["full", "role_only", "none"] = "full"
    procedural: bool = False
    difficulty: Literal["standard", "stress", "ood"] = "standard"
    edition: dict[str, Any] | None = None


class ToolCallBody(Strict):
    tool_name: str = Field(min_length=1, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)
    expected_step: int = Field(ge=0, lt=100000)
    request_id: str = Field(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")


class ToolForkBody(Strict):
    step: int = Field(ge=0, lt=100000)


def _rebuild_tool_env(record: dict[str, Any]) -> EnterpriseToolEnv:
    env = EnterpriseToolEnv(domain=record["domain"], **record["config"])
    for item in record.get("transcript", []):
        env.call_tool(item["tool"], item["arguments"])
    return env


def install_tool_api(app, connect, manager, bearer, max_episodes):
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS tool_episodes (
                id TEXT PRIMARY KEY,
                token_hash TEXT NOT NULL,
                record TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tool_requests (
                episode_id TEXT NOT NULL,
                request_id TEXT NOT NULL,
                body TEXT NOT NULL,
                response TEXT NOT NULL,
                PRIMARY KEY(episode_id, request_id)
            );
        """)
    agent_auth = Depends(bearer)
    cache = getattr(app.state, "episode_cache", None)

    def get(
        db, episode_id: str, token: str | None = None, *, verify_replay: bool = False
    ) -> EnterpriseToolEnv:
        row = db.execute("SELECT * FROM tool_episodes WHERE id=?", (episode_id,)).fetchone()
        if row is None or (
            token is not None and not hmac.compare_digest(row["token_hash"], digest(token))
        ):
            raise HTTPException(404, "tool episode unavailable")
        record = json.loads(row["record"])
        if cache is not None and not verify_replay:
            cached = cache.get("v5", episode_id, record.get("sha256"))
            if cached is not None:
                return cached
        env = _rebuild_tool_env(record)
        env.verify_underlying_replay()
        if cache is not None:
            cache.put("v5", episode_id, env.export()["sha256"], env)
        return env

    @app.get("/v5/catalog", dependencies=[Depends(manager)])
    def tool_catalog():
        return {
            "version": TOOL_ENV_VERSION,
            "domains": list(SUPPORTED_DOMAINS),
            "classification": "SCENARIO_NOT_COMPANY_CANON",
        }

    @app.post("/v5/tool-episodes", dependencies=[Depends(manager)], status_code=201)
    def tool_create(body: ToolEpisodeCreate):
        try:
            env = EnterpriseToolEnv(
                domain=body.domain,
                seed=body.seed,
                split=body.split,
                periods=body.periods,
                task=body.task,
                role=body.role,
                suite_name=body.suite_name,
                variant=body.variant,
                mode=body.mode,
                client_mode=body.client_mode,
                operating_policy=body.operating_policy,
                mask_mode=body.mask_mode,
                procedural=body.procedural,
                difficulty=body.difficulty,
                edition=body.edition,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        episode_id, token = secrets.token_hex(16), secrets.token_urlsafe(32)
        exported = env.export()
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM tool_episodes").fetchone()[0] >= max_episodes:
                raise HTTPException(429, "tool episode quota reached")
            db.execute(
                "INSERT INTO tool_episodes VALUES (?,?,?)",
                (episode_id, digest(token), json.dumps(exported)),
            )
            if cache is not None:
                cache.put("v5", episode_id, exported["sha256"], env)
        return {
            "episode_id": episode_id,
            "agent_token": token,
            "step": env.tool_calls,
            "tools": env.tool_schemas(),
            "observation": env.observation(),
        }

    @app.get("/v5/tool-episodes/{episode_id}")
    def tool_observe(episode_id: str, token=agent_auth):
        with connect() as db:
            env = get(db, episode_id, token)
        return {
            "step": env.tool_calls,
            "terminated": env.terminated,
            "tools": env.tool_schemas(),
            "observation": env.observation(),
        }

    @app.post("/v5/tool-episodes/{episode_id}/tool-call")
    def tool_call(episode_id: str, body: ToolCallBody, token=agent_auth):
        encoded = body.model_dump_json()
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            env = get(db, episode_id, token)
            prior = db.execute(
                "SELECT * FROM tool_requests WHERE episode_id=? AND request_id=?",
                (episode_id, body.request_id),
            ).fetchone()
            if prior:
                if prior["body"] != encoded:
                    raise HTTPException(409, "request id conflict")
                return json.loads(prior["response"])
            if body.expected_step != env.tool_calls:
                raise HTTPException(409, "stale tool episode step")
            res = env.call_tool(body.tool_name, body.arguments)
            res["call_step"] = env.tool_calls
            exported = env.export()
            db.execute(
                "UPDATE tool_episodes SET record=? WHERE id=?",
                (json.dumps(exported), episode_id),
            )
            db.execute(
                "INSERT INTO tool_requests VALUES (?,?,?,?)",
                (episode_id, body.request_id, encoded, json.dumps(res)),
            )
            if cache is not None:
                cache.put("v5", episode_id, exported["sha256"], env)
        return res

    @app.get("/v5/manage/tool-episodes/{episode_id}", dependencies=[Depends(manager)])
    def tool_export(episode_id: str):
        with connect() as db:
            env = get(db, episode_id, verify_replay=True)
        return env.export()

    @app.post(
        "/v5/manage/tool-episodes/{episode_id}/fork",
        dependencies=[Depends(manager)],
        status_code=201,
    )
    def tool_fork(episode_id: str, body: ToolForkBody):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            parent = get(db, episode_id, verify_replay=True)
            parent_record = parent.export()
            transcript = parent_record["transcript"]
            if body.step > len(transcript):
                raise HTTPException(422, "Invalid tool fork step")
            child = EnterpriseToolEnv(domain=parent_record["domain"], **parent_record["config"])
            for item in transcript[: body.step]:
                child.call_tool(item["tool"], item["arguments"])
            if db.execute("SELECT count(*) FROM tool_episodes").fetchone()[0] >= max_episodes:
                raise HTTPException(429, "tool episode quota reached")
            child_id, token = secrets.token_hex(16), secrets.token_urlsafe(32)
            exported = child.export()
            db.execute(
                "INSERT INTO tool_episodes VALUES (?,?,?)",
                (child_id, digest(token), json.dumps(exported)),
            )
            if cache is not None:
                cache.put("v5", child_id, exported["sha256"], child)
        return {
            "episode_id": child_id,
            "agent_token": token,
            "parent_episode_id": episode_id,
            "fork_step": body.step,
            "step": child.tool_calls,
            "tools": child.tool_schemas(),
            "observation": child.observation(),
        }
