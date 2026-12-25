"""Remote company episodes and bounded deterministic worker batches."""

import json
import secrets
import threading
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .company import COMPANY_VERSION, OPS, ROLES, TASKS, CompanyEpisode, replay_company
from .company_learning import evaluate_company, train_company, validate_checkpoint
from .engine import digest


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CompanyCreate(Strict):
    seed: int = Field(default=0, ge=0, lt=2**31)
    split: Literal["train", "validation", "test", "stress"] = "train"
    task: Literal[
        "procure_to_pay", "freight_to_cash", "revenue_cutoff", "treasury_close", "company_close"
    ] = "company_close"
    role: Literal["controller", "operations", "payables", "treasury", "revenue"] = "controller"
    edition: dict | None = None


class CompanyStep(Strict):
    action: int = Field(ge=0, lt=len(OPS))
    expected_step: int = Field(ge=0, lt=40)
    request_id: str = Field(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")


class TrainBatch(Strict):
    seed: int = Field(default=17, ge=0, lt=2**31)
    episodes: int = Field(default=100, ge=1, le=1000)
    checkpoint: dict | None = None


class EvaluateBatch(Strict):
    policy: Literal["reference", "random", "wait", "qlearning"] = "reference"
    start_seed: int = Field(default=5000, ge=0, le=2**31 - 201)
    episodes: int = Field(default=20, ge=1, le=200)
    split: Literal["validation", "test", "stress"] = "test"
    checkpoint: dict | None = None
    edition: dict | None = None


def install_company_api(app, connect, manager, bearer, max_episodes):
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS company_episodes (
                id TEXT PRIMARY KEY, token_hash TEXT NOT NULL,
                role TEXT NOT NULL, record TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS company_requests (
                episode_id TEXT NOT NULL, request_id TEXT NOT NULL, body TEXT NOT NULL,
                response TEXT NOT NULL, PRIMARY KEY(episode_id,request_id));
        """)
    work = threading.Lock()
    agent_auth = Depends(bearer)
    cache = getattr(app.state, "episode_cache", None)

    def get(db, episode_id, token=None, *, verify_replay=False):
        row = db.execute("SELECT * FROM company_episodes WHERE id=?", (episode_id,)).fetchone()
        import hmac

        if (
            row is None
            or token is not None
            and not hmac.compare_digest(row["token_hash"], digest(token))
        ):
            raise HTTPException(404, "company episode unavailable")
        record = json.loads(row["record"])
        if cache is not None and not verify_replay:
            cached = cache.get("v2", episode_id, record.get("head"))
            if cached is not None:
                return cached, row["role"]
        world = replay_company(record)
        if cache is not None:
            cache.put("v2", episode_id, world.head, world)
        return world, row["role"]

    @app.get("/v2/catalog", dependencies=[Depends(manager)])
    def catalog():
        return {
            "version": COMPANY_VERSION,
            "tasks": [{"id": k, "goals": list(v)} for k, v in TASKS.items()],
            "actions": list(OPS),
            "roles": ROLES,
            "training": "resumable Q-learning batches",
            "classification": "SCENARIO_NOT_COMPANY_CANON",
        }

    @app.post("/v2/episodes", dependencies=[Depends(manager)], status_code=201)
    def create(body: CompanyCreate):
        try:
            world = CompanyEpisode(body.seed, body.split, body.task, edition=body.edition)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        episode_id, token = secrets.token_hex(16), secrets.token_urlsafe(32)
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM company_episodes").fetchone()[0] >= max_episodes:
                raise HTTPException(429, "company episode quota reached")
            db.execute(
                "INSERT INTO company_episodes VALUES (?,?,?,?)",
                (episode_id, digest(token), body.role, json.dumps(world.export())),
            )
            if cache is not None:
                cache.put("v2", episode_id, world.head, world)
        return {
            "episode_id": episode_id,
            "agent_token": token,
            "observation": world.observation(body.role),
            "step": 0,
        }

    @app.get("/v2/episodes/{episode_id}")
    def observe(episode_id: str, token=agent_auth):
        with connect() as db:
            world, role = get(db, episode_id, token)
        return {
            "observation": world.observation(role),
            "step": world.tick,
            "terminated": world.terminated,
        }

    @app.post("/v2/episodes/{episode_id}/step")
    def step(episode_id: str, body: CompanyStep, token=agent_auth):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            world, role = get(db, episode_id, token)
            prior = db.execute(
                "SELECT * FROM company_requests WHERE episode_id=? AND request_id=?",
                (episode_id, body.request_id),
            ).fetchone()
            encoded = body.model_dump_json()
            if prior:
                if prior["body"] != encoded:
                    raise HTTPException(409, "request id conflict")
                return json.loads(prior["response"])
            if world.tick != body.expected_step:
                raise HTTPException(409, "stale company step")
            try:
                result = world.step(body.action, role)
            except ValueError as exc:
                if cache is not None:
                    cache.invalidate("v2", episode_id)
                raise HTTPException(409, str(exc)) from exc
            result["step"] = world.tick
            exported = world.export()
            db.execute(
                "UPDATE company_episodes SET record=? WHERE id=?",
                (json.dumps(exported), episode_id),
            )
            db.execute(
                "INSERT INTO company_requests VALUES (?,?,?,?)",
                (episode_id, body.request_id, encoded, json.dumps(result)),
            )
            if cache is not None:
                cache.put("v2", episode_id, world.head, world)
        return result

    @app.get("/v2/manage/episodes/{episode_id}", dependencies=[Depends(manager)])
    def export(episode_id: str):
        with connect() as db:
            world, _ = get(db, episode_id, verify_replay=True)
        return world.export()

    @app.post("/v2/train", dependencies=[Depends(manager)])
    def train(body: TrainBatch):
        if not work.acquire(blocking=False):
            raise HTTPException(429, "company worker busy")
        try:
            return {"checkpoint": train_company(body.seed, body.episodes, body.checkpoint)}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            work.release()

    @app.post("/v2/checkpoints/validate", dependencies=[Depends(manager)])
    def validate(value: dict):
        try:
            checkpoint = validate_checkpoint(value)
            return {
                "sha256": checkpoint["sha256"],
                "version": checkpoint["version"],
                "training_seed": checkpoint["training_seed"],
                "training_episodes": checkpoint["training_episodes"],
            }
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/v2/evaluate", dependencies=[Depends(manager)])
    def evaluate(body: EvaluateBatch):
        if not work.acquire(blocking=False):
            raise HTTPException(429, "company worker busy")
        try:
            q = validate_checkpoint(body.checkpoint)["q"] if body.checkpoint is not None else None
            if body.policy == "qlearning" and q is None:
                raise ValueError("learned evaluation requires checkpoint")
            return {
                "report": evaluate_company(
                    body.policy,
                    start_seed=body.start_seed,
                    episodes=body.episodes,
                    split=body.split,
                    q=q,
                    edition=body.edition,
                )
            }
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            work.release()
