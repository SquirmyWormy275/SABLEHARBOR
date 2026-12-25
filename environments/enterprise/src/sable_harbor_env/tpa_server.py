"""Persistent HTTP /v4 API for TPA / SOC examination episodes.

Follows the exact manager/actor credential separation, SQLite persistence,
idempotent ``request_id``, stale-step conflict detection, and full replay
verification established by /v1, /v2, and /v3.
"""

from __future__ import annotations

import hmac
import json
import secrets
import threading
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import Field

from .company_server import Strict
from .engine import digest
from .tpa.controls import CONTROLS, tsc_coverage_summary
from .tpa.gym_env import (
    TPA_VERSION,
    TPAExaminationEpisode,
    evaluate_tpa_policy,
    fork_tpa,
    replay_tpa,
)
from .tpa.scenarios import SUITES, TPAScenarioConfig


class TPACreate(Strict):
    suite_name: Literal[
        "processing_integrity", "access_review", "config_and_restore", "multi_criterion"
    ] = "processing_integrity"
    variant: Literal["CLEAN", "MESSY"] = "CLEAN"
    seed: int = Field(default=0, ge=0, lt=2**31)
    periods: int = Field(default=3, ge=1, le=12)
    mode: Literal["auditor", "dual"] = "auditor"
    client_mode: Literal["COOPERATIVE", "DELAYED", "PARTIAL"] = "COOPERATIVE"
    operating_policy: Literal["reference", "adversarial"] = "reference"
    mask_mode: Literal["full", "role_only", "none"] = "full"
    operating_backend: Literal["whole_company", "unified_company"] = "whole_company"
    client_mode: Literal["COOPERATIVE", "DELAYED", "PARTIAL"] = "COOPERATIVE"
    operating_policy: Literal["reference", "adversarial"] = "reference"
    mask_mode: Literal["full", "role_only", "none"] = "full"


class TPAStep(Strict):
    action: int = Field(ge=0, lt=10000)
    expected_step: int = Field(ge=0, lt=10000)
    request_id: str = Field(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")


class TPAEvaluate(Strict):
    suite_name: Literal[
        "processing_integrity", "access_review", "config_and_restore", "multi_criterion"
    ] = "processing_integrity"
    variant: Literal["CLEAN", "MESSY"] = "CLEAN"
    policy: Literal["reference", "masked_random"] = "reference"
    start_seed: int = Field(default=5000, ge=0, le=2**31 - 201)
    episodes: int = Field(default=10, ge=1, le=50)
    periods: int = Field(default=3, ge=1, le=12)
    mode: Literal["auditor", "dual"] = "auditor"
    client_mode: Literal["COOPERATIVE", "DELAYED", "PARTIAL"] = "COOPERATIVE"
    operating_policy: Literal["reference", "adversarial"] = "reference"
    mask_mode: Literal["full", "role_only", "none"] = "full"


class TPAFork(Strict):
    step: int = Field(ge=0, lt=10000)


def install_tpa_api(app, connect, manager, bearer, max_episodes):
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS tpa_episodes (
                id TEXT PRIMARY KEY,
                token_hash TEXT NOT NULL,
                record TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tpa_requests (
                episode_id TEXT NOT NULL,
                request_id TEXT NOT NULL,
                body TEXT NOT NULL,
                response TEXT NOT NULL,
                PRIMARY KEY(episode_id, request_id)
            );
        """)
    work = threading.Lock()
    agent_auth = Depends(bearer)
    cache = getattr(app.state, "episode_cache", None)

    def get(db, episode_id: str, token: str | None = None, *, verify_replay: bool = False):
        row = db.execute("SELECT * FROM tpa_episodes WHERE id=?", (episode_id,)).fetchone()
        if row is None or (
            token is not None and not hmac.compare_digest(row["token_hash"], digest(token))
        ):
            raise HTTPException(404, "TPA episode unavailable")
        record = json.loads(row["record"])
        if cache is not None and not verify_replay:
            cached = cache.get("v4", episode_id, record.get("head"))
            if cached is not None:
                return cached
        ep = replay_tpa(record)
        if cache is not None:
            cache.put("v4", episode_id, ep.head, ep)
        return ep

    @app.get("/v4/catalog", dependencies=[Depends(manager)])
    def tpa_catalog():
        return {
            "version": TPA_VERSION,
            "environment": "tpa_examination",
            "suites": {k: list(v) for k, v in SUITES.items()},
            "controls": sorted(CONTROLS),
            "tsc_coverage": tsc_coverage_summary(),
            "variants": ["CLEAN", "MESSY"],
            "modes": ["auditor", "dual"],
            "policies": ["reference", "masked_random"],
            "classification": "SCENARIO_NOT_COMPANY_CANON",
        }

    @app.post("/v4/episodes", dependencies=[Depends(manager)], status_code=201)
    def tpa_create(body: TPACreate):
        try:
            cfg = TPAScenarioConfig(
                suite_name=body.suite_name,
                variant=body.variant,
                seed=body.seed,
                periods=body.periods,
                mode=body.mode,
                operating_backend=body.operating_backend,
                client_mode=body.client_mode,
                operating_policy=body.operating_policy,
                mask_mode=body.mask_mode,
            )
            episode = TPAExaminationEpisode(cfg)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        episode_id, token = secrets.token_hex(16), secrets.token_urlsafe(32)
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM tpa_episodes").fetchone()[0] >= max_episodes:
                raise HTTPException(429, "TPA retained episode quota reached")
            db.execute(
                "INSERT INTO tpa_episodes VALUES (?,?,?)",
                (episode_id, digest(token), json.dumps(episode.export())),
            )
            if cache is not None:
                cache.put("v4", episode_id, episode.head, episode)
        return {
            "episode_id": episode_id,
            "agent_token": token,
            "step": episode.tick,
            "observation": episode.observation(),
        }

    @app.get("/v4/episodes/{episode_id}")
    def tpa_observe(episode_id: str, token=agent_auth):
        with connect() as db:
            ep = get(db, episode_id, token)
        return {
            "observation": ep.observation(),
            "step": ep.tick,
            "terminated": ep.terminated,
        }

    @app.post("/v4/episodes/{episode_id}/step")
    def tpa_step(episode_id: str, body: TPAStep, token=agent_auth):
        encoded = body.model_dump_json()
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            ep = get(db, episode_id, token)
            prior = db.execute(
                "SELECT * FROM tpa_requests WHERE episode_id=? AND request_id=?",
                (episode_id, body.request_id),
            ).fetchone()
            if prior:
                if prior["body"] != encoded:
                    raise HTTPException(409, "request id conflict")
                return json.loads(prior["response"])
            if body.expected_step != ep.tick:
                raise HTTPException(409, "stale TPA episode step")
            try:
                result = ep.step(body.action)
            except ValueError as exc:
                if cache is not None:
                    cache.invalidate("v4", episode_id)
                raise HTTPException(409, str(exc)) from exc
            result["step"] = ep.tick
            exported = ep.export()
            db.execute(
                "UPDATE tpa_episodes SET record=? WHERE id=?",
                (json.dumps(exported), episode_id),
            )
            db.execute(
                "INSERT INTO tpa_requests VALUES (?,?,?,?)",
                (episode_id, body.request_id, encoded, json.dumps(result)),
            )
            if cache is not None:
                cache.put("v4", episode_id, ep.head, ep)
        return result

    @app.get("/v4/manage/episodes/{episode_id}", dependencies=[Depends(manager)])
    def tpa_export(episode_id: str):
        with connect() as db:
            return get(db, episode_id, verify_replay=True).export()

    @app.post("/v4/manage/episodes/{episode_id}/replay", dependencies=[Depends(manager)])
    def tpa_verify_replay(episode_id: str):
        with connect() as db:
            ep = get(db, episode_id, verify_replay=True)
        return {"matches": True, "head": ep.head, "steps": ep.tick, "grade": ep.grade()}

    @app.post(
        "/v4/manage/episodes/{episode_id}/fork", dependencies=[Depends(manager)], status_code=201
    )
    def tpa_fork(episode_id: str, body: TPAFork):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            parent = get(db, episode_id, verify_replay=True)
            try:
                child = fork_tpa(parent.export(), body.step)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            if db.execute("SELECT count(*) FROM tpa_episodes").fetchone()[0] >= max_episodes:
                raise HTTPException(429, "TPA retained episode quota reached")
            child_id, token = secrets.token_hex(16), secrets.token_urlsafe(32)
            db.execute(
                "INSERT INTO tpa_episodes VALUES (?,?,?)",
                (child_id, digest(token), json.dumps(child.export())),
            )
            if cache is not None:
                cache.put("v4", child_id, child.head, child)
        return {
            "episode_id": child_id,
            "agent_token": token,
            "step": child.tick,
            "observation": child.observation(),
        }

    @app.post("/v4/evaluate", dependencies=[Depends(manager)])
    def tpa_evaluate(body: TPAEvaluate):
        if not work.acquire(blocking=False):
            raise HTTPException(429, "TPA worker busy")
        try:
            report = evaluate_tpa_policy(
                suite_name=body.suite_name,
                variant=body.variant,
                policy=body.policy,
                start_seed=body.start_seed,
                episodes=body.episodes,
                periods=body.periods,
                mode=body.mode,
                client_mode=body.client_mode,
                operating_policy=body.operating_policy,
                mask_mode=body.mask_mode,
            )
            return {"report": report}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            work.release()
