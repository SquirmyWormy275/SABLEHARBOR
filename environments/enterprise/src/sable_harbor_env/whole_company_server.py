"""Persistent whole-company episodes with manager and role-bound actor credentials."""

import hmac
import json
import secrets
import threading
from typing import Literal

from fastapi import Depends, HTTPException
from pydantic import Field, model_validator

from .company_server import Strict
from .engine import digest
from .whole_company import ACTIONS, LINES, ROLES, VERSION, WholeCompanyWorld, fork, replay
from .whole_company_learning import evaluate_whole_company, train_whole_company, validate_checkpoint


class Create(Strict):
    seed: int = Field(default=0, ge=0, lt=2**31)
    split: Literal["train", "validation", "test", "stress"] = "train"
    periods: int = Field(default=3, ge=1, le=12)
    roles: list[str] = Field(default_factory=lambda: ["scheduler"], min_length=1, max_length=30)
    edition: dict | None = None

    @model_validator(mode="after")
    def valid_roles(self):
        if len(set(self.roles)) != len(self.roles) or any(
            role not in {*ROLES.values(), "scheduler"} for role in self.roles
        ):
            raise ValueError("roles must be unique supported simulated seats")
        return self


class Step(Strict):
    action: int = Field(ge=0, lt=len(ACTIONS))
    expected_step: int = Field(ge=0, lt=960)
    request_id: str = Field(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")


class Train(Strict):
    seed: int = Field(default=17, ge=0, lt=2**31)
    episodes: int = Field(default=20, ge=1, le=200)
    periods: int = Field(default=3, ge=1, le=12)
    checkpoint: dict | None = None


class Evaluate(Strict):
    policy: Literal["reference", "random", "masked_random", "wait", "qlearning"] = "reference"
    start_seed: int = Field(default=5000, ge=0, le=2**31 - 201)
    episodes: int = Field(default=20, ge=1, le=100)
    split: Literal["validation", "test", "stress"] = "test"
    periods: int = Field(default=3, ge=1, le=12)
    checkpoint: dict | None = None
    edition: dict | None = None


class Fork(Strict):
    step: int = Field(ge=0, le=960)


def install_whole_company_api(app, connect, manager, bearer, max_episodes):
    with connect() as db:
        db.executescript("""
          CREATE TABLE IF NOT EXISTS whole_episodes(id TEXT PRIMARY KEY,record TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS whole_actors(episode_id TEXT NOT NULL,role TEXT NOT NULL,
            token_hash TEXT NOT NULL,PRIMARY KEY(episode_id,role));
          CREATE TABLE IF NOT EXISTS whole_requests(episode_id TEXT NOT NULL,role TEXT NOT NULL,
            request_id TEXT NOT NULL,body TEXT NOT NULL,response TEXT NOT NULL,
            PRIMARY KEY(episode_id,role,request_id));
        """)
    work = threading.Lock()
    auth = Depends(bearer)
    cache = getattr(app.state, "episode_cache", None)

    def get(db, episode_id, token=None, *, verify_replay=False):
        row = db.execute("SELECT record FROM whole_episodes WHERE id=?", (episode_id,)).fetchone()
        role = None
        if token is not None:
            for actor in db.execute("SELECT * FROM whole_actors WHERE episode_id=?", (episode_id,)):
                if hmac.compare_digest(actor["token_hash"], digest(token)):
                    role = actor["role"]
                    break
        if row is None or token is not None and role is None:
            raise HTTPException(404, "whole-company episode unavailable")
        record = json.loads(row["record"])
        if cache is not None and not verify_replay:
            cached = cache.get("v3", episode_id, record.get("head"))
            if cached is not None:
                return cached, role
        world = replay(record)
        if cache is not None:
            cache.put("v3", episode_id, world.head, world)
        return world, role

    def retain(db, world, roles):
        if db.execute("SELECT count(*) FROM whole_episodes").fetchone()[0] >= max_episodes:
            raise HTTPException(429, "whole-company retained episode quota reached")
        episode_id = secrets.token_hex(16)
        credentials = {role: secrets.token_urlsafe(32) for role in roles}
        db.execute(
            "INSERT INTO whole_episodes VALUES(?,?)", (episode_id, json.dumps(world.export()))
        )
        for role, token in credentials.items():
            db.execute("INSERT INTO whole_actors VALUES(?,?,?)", (episode_id, role, digest(token)))
        if cache is not None:
            cache.put("v3", episode_id, world.head, world)
        return {
            "episode_id": episode_id,
            "actor_tokens": credentials,
            "agent_token": credentials.get("scheduler"),
            "step": world.tick,
            "observation": world.observation(),
        }

    @app.get("/v3/catalog", dependencies=[Depends(manager)])
    def catalog():
        return {
            "version": VERSION,
            "environment": "whole_company",
            "businesses": list(LINES),
            "actions": list(ACTIONS),
            "roles": sorted(set(ROLES.values())),
            "periods": {"min": 1, "max": 12},
            "policies": list(Evaluate.model_fields["policy"].annotation.__args__),
            "classification": "SCENARIO_NOT_COMPANY_CANON",
            "authority": "Source-bound simulated seats; scheduler explicitly coordinates all seats",
        }

    @app.post("/v3/episodes", dependencies=[Depends(manager)], status_code=201)
    def create(body: Create):
        try:
            world = WholeCompanyWorld(body.seed, body.split, body.periods, edition=body.edition)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            return retain(db, world, body.roles)

    @app.get("/v3/episodes/{episode_id}")
    def observe(episode_id: str, token=auth):
        with connect() as db:
            world, role = get(db, episode_id, token)
        obs = world.observation()
        return {
            "observation": obs,
            "role": role,
            "step": world.tick,
            "terminated": world.terminated,
            "authorized_actions": [
                i for i, op in enumerate(ACTIONS) if role == "scheduler" or ROLES[op] == role
            ],
        }

    @app.post("/v3/episodes/{episode_id}/step")
    def step(episode_id: str, body: Step, token=auth):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            world, role = get(db, episode_id, token)
            encoded = body.model_dump_json()
            prior = db.execute(
                "SELECT * FROM whole_requests WHERE episode_id=? AND role=? AND request_id=?",
                (episode_id, role, body.request_id),
            ).fetchone()
            if prior:
                if prior["body"] != encoded:
                    raise HTTPException(409, "request id conflict")
                return json.loads(prior["response"])
            if body.expected_step != world.tick:
                raise HTTPException(409, "stale whole-company step")
            try:
                result = world.step(body.action, actor=None if role == "scheduler" else role)
            except ValueError as exc:
                if cache is not None:
                    cache.invalidate("v3", episode_id)
                raise HTTPException(409, str(exc)) from exc
            result["step"] = world.tick
            exported = world.export()
            db.execute(
                "UPDATE whole_episodes SET record=? WHERE id=?",
                (json.dumps(exported), episode_id),
            )
            db.execute(
                "INSERT INTO whole_requests VALUES(?,?,?,?,?)",
                (episode_id, role, body.request_id, encoded, json.dumps(result)),
            )
            if cache is not None:
                cache.put("v3", episode_id, world.head, world)
        return result

    @app.get("/v3/manage/episodes/{episode_id}", dependencies=[Depends(manager)])
    def export(episode_id: str):
        with connect() as db:
            world, _ = get(db, episode_id, verify_replay=True)
        return world.export()

    @app.post(
        "/v3/manage/episodes/{episode_id}/fork", dependencies=[Depends(manager)], status_code=201
    )
    def branch(episode_id: str, body: Fork):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            world, _ = get(db, episode_id, verify_replay=True)
            roles = [
                r[0]
                for r in db.execute(
                    "SELECT role FROM whole_actors WHERE episode_id=?", (episode_id,)
                )
            ]
            try:
                child = fork(world.export(), body.step)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            return {
                **retain(db, child, roles),
                "parent_episode_id": episode_id,
                "fork_step": body.step,
            }

    @app.delete("/v3/manage/episodes/{episode_id}", dependencies=[Depends(manager)])
    def delete(episode_id: str):
        with connect() as db:
            db.execute("BEGIN IMMEDIATE")
            get(db, episode_id)
            for table in ("whole_requests", "whole_actors"):
                db.execute(f"DELETE FROM {table} WHERE episode_id=?", (episode_id,))
            db.execute("DELETE FROM whole_episodes WHERE id=?", (episode_id,))
        if cache is not None:
            cache.invalidate("v3", episode_id)
        return {"deleted": episode_id}

    @app.post("/v3/checkpoints/validate", dependencies=[Depends(manager)])
    def validate(value: dict):
        try:
            cp = validate_checkpoint(value)
            return {
                k: cp[k]
                for k in (
                    "format",
                    "version",
                    "periods",
                    "training_seed",
                    "training_episodes",
                    "sha256",
                )
            }
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.post("/v3/train", dependencies=[Depends(manager)])
    def train(body: Train):
        if not work.acquire(blocking=False):
            raise HTTPException(429, "whole-company worker busy")
        try:
            return {
                "checkpoint": train_whole_company(
                    body.seed, body.episodes, body.checkpoint, periods=body.periods
                )
            }
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            work.release()

    @app.post("/v3/evaluate", dependencies=[Depends(manager)])
    def evaluate(body: Evaluate):
        if not work.acquire(blocking=False):
            raise HTTPException(429, "whole-company worker busy")
        try:
            cp = validate_checkpoint(body.checkpoint) if body.checkpoint is not None else None
            if cp and cp["periods"] != body.periods:
                raise ValueError("checkpoint periods differ from evaluation")
            return {
                "report": evaluate_whole_company(
                    body.policy,
                    start_seed=body.start_seed,
                    episodes=body.episodes,
                    split=body.split,
                    periods=body.periods,
                    q=cp["q"] if cp else None,
                    edition=body.edition,
                )
            }
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            work.release()
