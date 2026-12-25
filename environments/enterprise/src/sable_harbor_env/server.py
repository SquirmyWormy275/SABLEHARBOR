"""Optional reference HTTP runtime with manager/episode credential separation.

Run one instance per trusted operator/customer. This is not a multi-tenant SaaS
or an arbitrary-code sandbox. It accepts only the engine's bounded actions.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .engine import ACTIONS, ENVIRONMENT_ID, VERSION, Episode, replay
from .episode_cache import ActiveEpisodeCache
from .learning import evaluate, load_checkpoint, train


class CreateEpisode(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    seed: int = Field(default=0, ge=0, lt=2**31)
    split: Literal["train", "validation", "test", "stress"] = "train"


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: int = Field(ge=0, lt=len(ACTIONS))
    expected_step: int = Field(ge=0, lt=12)
    request_id: str = Field(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")


class Benchmark(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    policy: Literal["evidence", "random", "wait"] = "evidence"
    split: Literal["validation", "test", "stress"] = "test"
    start_seed: int = Field(default=0, ge=0, le=2**31 - 201)
    episodes: int = Field(default=30, ge=1, le=200)


class TrainingRun(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    request_id: str = Field(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    seed: int = Field(default=17, ge=0, lt=2**31)
    episodes: int = Field(default=12000, ge=100, le=20000)
    evaluation_seed: int = Field(default=5000, ge=0, le=2**31 - 201)
    evaluation_episodes: int = Field(default=100, ge=1, le=200)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_app(state: Path, manager_token: str, *, max_episodes: int = 5000) -> FastAPI:
    if len(manager_token) < 32:
        raise ValueError("manager token must contain at least 32 characters")
    state = Path(state).resolve()
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    database = state / "episodes.sqlite3"

    @contextmanager
    def connect():
        db = sqlite3.connect(database, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS episodes (
                id TEXT PRIMARY KEY, token_hash TEXT NOT NULL, record TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS requests (
                episode_id TEXT NOT NULL, request_id TEXT NOT NULL, body TEXT NOT NULL,
                response TEXT NOT NULL, PRIMARY KEY(episode_id, request_id));
            CREATE TABLE IF NOT EXISTS benchmarks (id TEXT PRIMARY KEY, report TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS training (
                id TEXT PRIMARY KEY, status TEXT NOT NULL, specification TEXT NOT NULL,
                checkpoint TEXT, report TEXT);
        """)
        db.execute("UPDATE training SET status='interrupted' WHERE status='running'")
    database.chmod(0o600)
    app = FastAPI(title="SABLE HARBOR environment runtime", version=VERSION)
    training_slot = threading.Lock()
    episode_cache = ActiveEpisodeCache(max_entries=256)
    app.state.episode_cache = episode_cache

    @app.middleware("http")
    async def bound_request(request: Request, call_next):
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            path = request.url.path
            limit = (
                16 * 1024 * 1024
                if (
                    path
                    in {
                        "/v2/train",
                        "/v2/evaluate",
                        "/v2/checkpoints/validate",
                        "/v3/train",
                        "/v3/evaluate",
                        "/v3/checkpoints/validate",
                        "/v4/evaluate",
                    }
                    or path.startswith("/v5/")
                )
                else 32768
            )
            if len(data) > limit:
                return JSONResponse(
                    {"detail": "request body exceeds endpoint limit"}, status_code=413
                )
        request._body = bytes(data)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    def bearer(authorization: Annotated[str | None, Header()] = None):
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "bearer credential required")
        return authorization[7:]

    agent_auth = Depends(bearer)

    def manager(token=agent_auth):
        if not hmac.compare_digest(token_hash(token), token_hash(manager_token)):
            raise HTTPException(403, "manager credential required")

    def get_episode(db, episode_id, token=None, *, verify_replay=False):
        row = db.execute("SELECT * FROM episodes WHERE id = ?", (episode_id,)).fetchone()
        if row is None or (
            token is not None and not hmac.compare_digest(row["token_hash"], token_hash(token))
        ):
            raise HTTPException(404, "episode unavailable")
        record = json.loads(row["record"])
        if not verify_replay:
            cached = episode_cache.get("v1", episode_id, record.get("head"))
            if cached is not None:
                return cached
        ep = replay(record)
        episode_cache.put("v1", episode_id, ep.head, ep)
        return ep

    @app.get("/health")
    def health():
        return {"status": "ok", "environment_id": ENVIRONMENT_ID, "version": VERSION}

    @app.get("/v1/catalog", dependencies=[Depends(manager)])
    def catalog():
        return {
            "environments": [
                {
                    "id": ENVIRONMENT_ID,
                    "version": VERSION,
                    "actions": list(ACTIONS),
                    "license": "Apache-2.0",
                    "scenario_scope": "Public synthetic training fixtures",
                    "max_steps": 12,
                }
            ],
            "deployment_scope": "Dedicated reference instance; not multi-tenant SaaS",
        }

    @app.post("/v1/episodes", dependencies=[Depends(manager)], status_code=201)
    def create(body: CreateEpisode):
        episode = Episode(body.seed, body.split)
        episode_id, token = secrets.token_hex(16), secrets.token_urlsafe(32)
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM episodes").fetchone()[0] >= max_episodes:
                raise HTTPException(429, "retained episode quota reached")
            db.execute(
                "INSERT INTO episodes VALUES (?, ?, ?)",
                (episode_id, token_hash(token), json.dumps(episode.export())),
            )
            episode_cache.put("v1", episode_id, episode.head, episode)
        return {
            "episode_id": episode_id,
            "agent_token": token,
            "observation": episode.observation(),
            "step": 0,
        }

    @app.get("/v1/episodes/{episode_id}")
    def observe(episode_id: str, token=agent_auth):
        with connect() as db:
            episode = get_episode(db, episode_id, token)
        return {
            "observation": episode.observation(),
            "step": episode.day,
            "terminated": episode.terminated,
            "truncated": episode.truncated,
        }

    @app.post("/v1/episodes/{episode_id}/step")
    def step(episode_id: str, body: Step, token=agent_auth):
        encoded = body.model_dump_json()
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            episode = get_episode(db, episode_id, token)
            prior = db.execute(
                "SELECT * FROM requests WHERE episode_id=? AND request_id=?",
                (episode_id, body.request_id),
            ).fetchone()
            if prior:
                if prior["body"] != encoded:
                    raise HTTPException(409, "request id was already used for another action")
                return json.loads(prior["response"])
            if body.expected_step != episode.day:
                raise HTTPException(409, "stale episode step; observe before retrying")
            try:
                result = episode.step(body.action)
            except ValueError as exc:
                episode_cache.invalidate("v1", episode_id)
                raise HTTPException(409, str(exc)) from exc
            result["step"] = episode.day
            exported = episode.export()
            db.execute(
                "UPDATE episodes SET record=? WHERE id=?",
                (json.dumps(exported), episode_id),
            )
            db.execute(
                "INSERT INTO requests VALUES (?, ?, ?, ?)",
                (episode_id, body.request_id, encoded, json.dumps(result)),
            )
            episode_cache.put("v1", episode_id, episode.head, episode)
        return result

    @app.get("/v1/manage/episodes/{episode_id}", dependencies=[Depends(manager)])
    def export(episode_id: str):
        with connect() as db:
            return get_episode(db, episode_id, verify_replay=True).export()

    @app.post("/v1/manage/episodes/{episode_id}/replay", dependencies=[Depends(manager)])
    def verify(episode_id: str):
        with connect() as db:
            episode = get_episode(db, episode_id, verify_replay=True)
        return {"matches": True, "head": episode.head, "steps": episode.day}

    @app.post("/v1/benchmarks", dependencies=[Depends(manager)], status_code=201)
    def benchmark(body: Benchmark):
        # Bound both work per request and retained result count.
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM benchmarks").fetchone()[0] >= max_episodes:
                raise HTTPException(429, "retained benchmark quota reached")
            report = evaluate(**body.model_dump())
            run_id = secrets.token_hex(16)
            db.execute("INSERT INTO benchmarks VALUES (?, ?)", (run_id, json.dumps(report)))
        return {"run_id": run_id, "report": report}

    @app.get("/v1/benchmarks", dependencies=[Depends(manager)])
    def benchmarks():
        with connect() as db:
            rows = db.execute("SELECT id, report FROM benchmarks ORDER BY rowid DESC LIMIT 100")
            return {"runs": [{"run_id": r["id"], "report": json.loads(r["report"])} for r in rows]}

    @app.post("/v1/training", dependencies=[Depends(manager)], status_code=201)
    def training(body: TrainingRun):
        if not training_slot.acquire(blocking=False):
            raise HTTPException(429, "a training run is already active")
        run_id = body.request_id
        created = False
        try:
            with connect() as db:
                db.execute("BEGIN IMMEDIATE")
                prior = db.execute("SELECT * FROM training WHERE id=?", (run_id,)).fetchone()
                if prior:
                    if prior["specification"] != body.model_dump_json():
                        raise HTTPException(409, "training request id has different inputs")
                    return {
                        "run_id": run_id,
                        "status": prior["status"],
                        "report": json.loads(prior["report"]) if prior["report"] else None,
                    }
                if db.execute("SELECT count(*) FROM training").fetchone()[0] >= 100:
                    raise HTTPException(429, "retained training quota reached")
                db.execute(
                    "INSERT INTO training VALUES (?, 'running', ?, NULL, NULL)",
                    (run_id, body.model_dump_json()),
                )
                created = True
            checkpoint = train(seed=body.seed, episodes=body.episodes)
            q = load_checkpoint(checkpoint)
            evaluations = {
                "learned": evaluate(
                    policy="qlearning",
                    q=q,
                    start_seed=body.evaluation_seed,
                    episodes=body.evaluation_episodes,
                ),
                "random": evaluate(
                    policy="random",
                    start_seed=body.evaluation_seed,
                    episodes=body.evaluation_episodes,
                ),
                "evidence": evaluate(
                    policy="evidence",
                    start_seed=body.evaluation_seed,
                    episodes=body.evaluation_episodes,
                ),
                "stress": evaluate(
                    policy="qlearning",
                    q=q,
                    split="stress",
                    start_seed=body.evaluation_seed,
                    episodes=body.evaluation_episodes,
                ),
            }
            report = {
                "checkpoint_sha256": checkpoint["sha256"],
                "evaluations": evaluations,
                "training_seed": body.seed,
                "training_episodes": body.episodes,
                "method": "Tabular Q-learning; one seed; public synthetic tasks",
            }
            with connect() as db:
                db.execute(
                    "UPDATE training SET status='complete', checkpoint=?, report=? WHERE id=?",
                    (json.dumps(checkpoint), json.dumps(report), run_id),
                )
            return {"run_id": run_id, "status": "complete", "report": report}
        except Exception:
            if created:
                with connect() as db:
                    db.execute("UPDATE training SET status='failed' WHERE id=?", (run_id,))
            raise
        finally:
            training_slot.release()

    @app.get("/v1/training", dependencies=[Depends(manager)])
    def training_runs():
        with connect() as db:
            rows = db.execute(
                "SELECT id, status, specification, report FROM training "
                "ORDER BY rowid DESC LIMIT 100"
            )
            return {
                "runs": [
                    {
                        "run_id": row["id"],
                        "status": row["status"],
                        "specification": json.loads(row["specification"]),
                        "report": json.loads(row["report"]) if row["report"] else None,
                    }
                    for row in rows
                ]
            }

    @app.get("/v1/training/{run_id}/checkpoint", dependencies=[Depends(manager)])
    def checkpoint(run_id: str):
        with connect() as db:
            row = db.execute(
                "SELECT checkpoint FROM training WHERE id=? AND status='complete'", (run_id,)
            ).fetchone()
        if row is None:
            raise HTTPException(404, "completed checkpoint unavailable")
        return json.loads(row["checkpoint"])

    from .company_server import install_company_api

    install_company_api(app, connect, manager, bearer, max_episodes)
    from .whole_company_server import install_whole_company_api

    install_whole_company_api(app, connect, manager, bearer, max_episodes)
    from .tpa_server import install_tpa_api

    install_tpa_api(app, connect, manager, bearer, max_episodes)
    from .tool_server import install_tool_api

    install_tool_api(app, connect, manager, bearer, max_episodes)
    return app
