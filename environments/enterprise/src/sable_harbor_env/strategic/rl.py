"""RL adapter over authored Company Paths; no new economic transitions.

The task is explicitly liquidity preservation under the supplied scenario. A
successful policy is not a recommendation about investment value or management.
Only authored A1–A10 fork events become selectable proposals. Canon and injected
shocks remain exogenous; the existing engine owns every consequence and vote.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import random
from collections import OrderedDict
from datetime import date
from pathlib import Path
from statistics import mean

from . import engine as E
from . import ledger as L
from .schema import Event, Scenario, ScenarioError, check_payload_namespaces

VERSION = "company-paths-rl-1"
FORMAT = "sable-strategic-q-1"
REWARD = {
    "objective": "Preserve liquidity and satisfy existing covenants over the authored horizon",
    "monthly_cash_change": "change / max(abs(opening consolidated cash), 1 USD)",
    "new_failed_covenant": -0.25,
    "blocked_proposal": -0.1,
    "invalid_action": -0.05,
    "terminal_success": 1.0,
    "terminal_failure": -1.0,
    "classification": "EVALUATION_RULE_NOT_AN_ECONOMIC_TRANSITION",
}


def plain(value):
    return json.loads(E.canonical(value))


def validate_input(body):
    scenario = Scenario.model_validate(body["scenario"])
    baseline_ids = {e.event_id for e in [*scenario.canon_events, *scenario.events]}
    candidates = {}
    for rows in body.get("forks", {}).values():
        for raw in rows:
            event = Event.model_validate(raw)
            check_payload_namespaces(event.payload)
            if not event.kind.startswith("A"):
                raise ScenarioError(
                    "RL candidates must be authored A1–A10 actions; shocks belong in the scenario"
                )
            if event.event_id in baseline_ids:
                raise ScenarioError("RL candidate is already an exogenous scenario event")
            if event.effective_at <= scenario.start:
                raise ScenarioError("HISTORY: an RL candidate cannot rewrite the opening history")
            if event.recorded_at and event.recorded_at > event.effective_at.replace(day=1):
                raise ScenarioError(
                    "KNOWLEDGE_DATE: monthly planning requires proposal terms recorded "
                    "by the start of its effective month"
                )
            if event.probability is not None and scenario.mode != "SEEDED":
                raise ScenarioError(
                    "MODE: probabilistic candidates require an authored SEEDED scenario"
                )
            if L.month_key(event.effective_at) > L.next_month(
                L.month_key(scenario.start), scenario.months
            ):
                raise ScenarioError("RL candidate is outside its authored scenario horizon")
            prior = candidates.get(event.event_id)
            if prior is not None and prior != event:
                raise ScenarioError("A candidate event ID has conflicting authored terms")
            candidates[event.event_id] = event
    if len(candidates) > 64:
        raise ScenarioError("At most 64 authored proposals may appear in one RL scenario")
    return scenario, [candidates[k] for k in sorted(candidates)]


def source(state, scenario_key, periods):
    if type(periods) is not int or not 1 <= periods <= 12:
        raise ScenarioError("Strategic experiment periods must be between 1 and 12")
    body = copy.deepcopy(state) if isinstance(state, dict) else json.loads(Path(state).read_text())
    scenario, candidates = validate_input(body)
    if periods > scenario.months:
        raise ScenarioError("Experiment cannot exceed the authored scenario horizon")
    end = L.next_month(L.month_key(scenario.start), periods)
    candidates = [e for e in candidates if L.month_key(e.effective_at) <= end]
    binding = {
        "scenario_key": scenario_key,
        "input_sha256": E.digest(body),
        "scenario_id": scenario.scenario_id,
        "scenario_version": scenario.scenario_version,
        "source_commit": scenario.canon.public_commit,
        "engine_version": E.ENGINE_VERSION,
        "engine_sha256": E.digest(
            {
                p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in [Path(E.__file__), Path(L.__file__), Path(__file__).with_name("schema.py")]
            }
        ),
        "periods": periods,
        "reward": REWARD,
    }
    return scenario, candidates, binding


def catalog(state, scenario_key="authored", periods=3):
    try:
        scenario, candidates, binding = source(state, scenario_key, periods)
        return {
            "environment": "company_paths",
            "version": VERSION,
            "binding": binding,
            "task": "authored_liquidity_path",
            "reward": REWARD,
            "actions": [{"id": 0, "name": "Advance one month"}]
            + [
                {
                    "id": i + 1,
                    "event_id": e.event_id,
                    "kind": e.kind,
                    "effective_at": e.effective_at.isoformat(),
                    "rationale": e.rationale,
                    "fact_state": e.fact_state,
                    "sha256": E.digest(e.model_dump(mode="json")),
                }
                for i, e in enumerate(candidates)
            ],
            "purpose": scenario.purpose,
            "population": (
                "One exact authored scenario. Split labels do not manufacture independent holdouts."
            ),
        }
    except (ValueError, KeyError) as exc:
        raise ScenarioError(str(exc)) from exc


class Episode:
    def __init__(self, state, scenario_key="authored", periods=3, seed=0, cache=None):
        if type(seed) is not int or not 0 <= seed < 2**31:
            raise ScenarioError("Invalid strategic episode seed")
        self.scenario, self.candidates, self.binding = source(state, scenario_key, periods)
        self.seed, self.periods = seed, periods
        self.cache = cache if cache is not None else OrderedDict()
        self.result = None
        self.initial = E.initial_state(self.scenario)
        self.selected = []
        self.month = 0
        self.invalid = 0
        self.terminated = False
        self.failed = None
        self.total_reward = 0.0
        self.steps = []
        self.head = E.digest({"version": VERSION, "binding": self.binding, "seed": seed})
        self.scale = max(abs(float(E.consolidated_cash(self.initial))), 1.0)

    @property
    def st(self):
        return self.result.final if self.result is not None else self.initial

    def available(self):
        month = L.next_month(L.month_key(self.scenario.start), self.month + 1)
        return [0] + [
            i + 1
            for i, e in enumerate(self.candidates)
            if i not in self.selected and L.month_key(e.effective_at) == month
        ]

    def observation(self):
        # Planning uses only information known at the start of the decision month.
        month = L.next_month(L.month_key(self.scenario.start), self.month + 1)
        on = date.fromisoformat(month + "-01")
        closed = max(L.month_key(self.scenario.start), E.latest_closed(self.st, on))
        balances = E.consolidated(self.st, through=closed, known=on)
        cash = float(balances.get("CASH", 0))
        covenants = [c for c in self.st.covenant_tests if c["month"] <= closed]
        features = [
            self.month,
            round(cash / self.scale, 2),
            sum(not c["pass"] for c in covenants),
            *[int(i in self.selected) for i in range(len(self.candidates))],
        ]
        return {
            "month": month,
            "known_at": on.isoformat(),
            "latest_closed_month": closed,
            "features": features,
            "balances": plain(balances),
            "available_actions": [] if self.terminated else self.available(),
            "proposals": [
                {
                    "action": i + 1,
                    "kind": e.kind,
                    "event_id": e.event_id,
                    "effective_at": e.effective_at.isoformat(),
                    "rationale": e.rationale,
                }
                for i, e in enumerate(self.candidates)
                if i + 1 in self.available()
            ],
            "terminated": self.terminated,
        }

    def metrics(self):
        covenants = self.st.covenant_tests
        return {
            "cash": float(E.consolidated_cash(self.st)),
            "failed_covenants": sum(not c["pass"] for c in covenants),
            "blocked_proposals": sum(e["kind"] == "BLOCKED" for e in self.st.events),
        }

    def step(self, action):
        if self.terminated:
            raise ScenarioError("Strategic episode has terminated")
        reward = 0.0
        if type(action) is not int or action not in self.available():
            self.invalid += 1
            reward = REWARD["invalid_action"]
        elif action:
            self.selected.append(action - 1)
        else:
            before = self.metrics()
            self.month += 1
            key = (self.binding["input_sha256"], self.month, tuple(sorted(self.selected)))
            try:
                if key not in self.cache:
                    scenario = self.scenario.model_copy(update={"months": self.month})
                    self.cache[key] = E.run(
                        scenario, [self.candidates[i] for i in self.selected], "RL-PATH"
                    )
                    if len(self.cache) > 128:
                        self.cache.popitem(last=False)
                self.result = self.cache[key]
                after = self.metrics()
                reward = (after["cash"] - before["cash"]) / self.scale
                reward += REWARD["new_failed_covenant"] * (
                    after["failed_covenants"] - before["failed_covenants"]
                )
                reward += REWARD["blocked_proposal"] * (
                    after["blocked_proposals"] - before["blocked_proposals"]
                )
            except (E.CloseFailure, ScenarioError) as exc:
                self.failed = str(exc)
                self.terminated = True
            self.terminated |= self.month >= self.periods
        if len(self.steps) + 1 >= self.periods + len(self.candidates) + 12:
            self.failed = "Action budget exhausted"
            self.terminated = True
        if self.terminated:
            reward += (
                REWARD["terminal_success"]
                if self.grade()["success"]
                else REWARD["terminal_failure"]
            )
        self.total_reward += reward
        record = {
            "action": action,
            "reward": reward,
            "month": self.month,
            "observation": self.observation(),
            "terminated": self.terminated,
            "state_sha256": E.digest(E.state_view(self.st)),
            "previous": self.head,
        }
        self.head = E.digest(record)
        self.steps.append({**record, "sha256": self.head})
        return {
            "observation": record["observation"],
            "reward": reward,
            "terminated": self.terminated,
        }

    def grade(self):
        metrics = self.metrics()
        return {
            **metrics,
            "invalid_actions": self.invalid,
            "failure": self.failed,
            "success": self.terminated
            and self.month == self.periods
            and not self.failed
            and not self.invalid
            and not metrics["failed_covenants"]
            and metrics["cash"] >= 0,
        }

    def export(self):
        return {
            "version": VERSION,
            "binding": self.binding,
            "seed": self.seed,
            "steps": self.steps,
            "grade": self.grade(),
            "return": self.total_reward,
            "head": self.head,
            "classification": "SCENARIO_NOT_COMPANY_CANON",
        }


def replay(state, value):
    binding = value["binding"]
    episode = Episode(state, binding["scenario_key"], binding["periods"], value["seed"])
    if episode.binding != binding:
        raise ScenarioError("Strategic replay source or evaluator binding changed")
    for step in value["steps"]:
        episode.step(step["action"])
    if episode.export() != value:
        raise ScenarioError("Strategic replay differs from the independently executed path")
    return {"verified": True, "head": episode.head}


def qkey(observation):
    return json.dumps(observation["features"], separators=(",", ":"))


def validate_checkpoint(value, state):
    required = {
        "format",
        "version",
        "scenario_key",
        "periods",
        "binding",
        "training_seed",
        "training_episodes",
        "q",
        "sha256",
    }
    if (
        not isinstance(value, dict)
        or set(value) != required
        or value["format"] != FORMAT
        or value["version"] != VERSION
    ):
        raise ScenarioError("Invalid strategic policy checkpoint")
    _, candidates, binding = source(state, value["scenario_key"], value["periods"])
    if binding != value["binding"]:
        raise ScenarioError("Strategic checkpoint source binding changed")
    if type(value["training_seed"]) is not int or not 0 <= value["training_seed"] < 2**31:
        raise ScenarioError("Invalid training seed")
    if type(value["training_episodes"]) is not int or not 0 <= value["training_episodes"] <= 20000:
        raise ScenarioError("Invalid training episode count")
    if not isinstance(value["q"], dict) or len(value["q"]) > 200000:
        raise ScenarioError("Invalid strategic Q table")
    for key, row in value["q"].items():
        try:
            valid = (
                isinstance(key, str)
                and len(key) <= 2000
                and isinstance(row, list)
                and len(row) == len(candidates) + 1
                and all(
                    type(x) in (int, float) and abs(x) <= 1e100 and math.isfinite(float(x))
                    for x in row
                )
            )
        except (ValueError, TypeError, OverflowError):
            valid = False
        if not valid:
            raise ScenarioError("Invalid strategic Q row")
    normalized = {
        **value,
        "binding": binding,
        "q": {k: [float(x) for x in row] for k, row in value["q"].items()},
    }
    if E.digest({k: v for k, v in normalized.items() if k != "sha256"}) != value["sha256"]:
        raise ScenarioError("Strategic checkpoint hash mismatch")
    return normalized


def train(state, seed=17, episodes=10, periods=3, checkpoint=None, scenario_key="authored"):
    first = Episode(state, scenario_key, periods, seed)
    if type(episodes) is not int or not 1 <= episodes <= 200:
        raise ScenarioError("Strategic training batches permit 1–200 episodes")
    start, q = 0, {}
    if checkpoint is not None:
        checkpoint = validate_checkpoint(checkpoint, state)
        if checkpoint["training_seed"] != seed or checkpoint["binding"] != first.binding:
            raise ScenarioError("Resume must preserve the seed and exact scenario binding")
        start, q = checkpoint["training_episodes"], copy.deepcopy(checkpoint["q"])
    if start + episodes > 20000:
        raise ScenarioError("Strategic training lifetime limit exceeded")
    cache = OrderedDict()
    for number in range(start, start + episodes):
        world = Episode(state, scenario_key, periods, seed, cache)
        rng = random.Random(f"{VERSION}:{seed}:{number}")
        while not world.terminated:
            observation = world.observation()
            row = q.setdefault(qkey(observation), [0.0] * (len(world.candidates) + 1))
            options = observation["available_actions"]
            action = (
                rng.choice(options)
                if rng.random() < max(0.05, 0.6 * 0.99**number)
                else max(options, key=lambda i: row[i])
            )
            result = world.step(action)
            nxt = q.setdefault(qkey(result["observation"]), [0.0] * len(row))
            target = result["reward"] + (
                0
                if result["terminated"]
                else 0.99 * max(nxt[i] for i in result["observation"]["available_actions"])
            )
            row[action] += 0.2 * (target - row[action])
    body = {
        "format": FORMAT,
        "version": VERSION,
        "scenario_key": scenario_key,
        "periods": periods,
        "binding": first.binding,
        "training_seed": seed,
        "training_episodes": start + episodes,
        "q": q,
    }
    return {**body, "sha256": E.digest(body)}


def evaluate(
    state,
    policy="reference",
    start_seed=5000,
    episodes=10,
    split="test",
    periods=3,
    checkpoint=None,
    edition=None,
    scenario_key="authored",
):
    if edition is not None:
        raise ScenarioError(
            "Strategic editions are authored scenario imports, not operational parameter overrides"
        )
    if policy not in {"reference", "wait", "random", "qlearning"} or split not in {
        "test",
        "validation",
        "stress",
    }:
        raise ScenarioError("Invalid strategic evaluation policy or split")
    if type(episodes) is not int or not 1 <= episodes <= 100:
        raise ScenarioError("Strategic evaluation permits 1–100 episodes")
    if checkpoint is not None:
        checkpoint = validate_checkpoint(checkpoint, state)
    if policy == "qlearning" and checkpoint is None:
        raise ScenarioError("A learned strategic policy requires a checkpoint")
    rows, cache = [], OrderedDict()
    for number in range(episodes):
        world = Episode(state, scenario_key, periods, start_seed + number, cache)
        if checkpoint is not None and checkpoint["binding"] != world.binding:
            raise ScenarioError("Evaluation and policy source bindings differ")
        rng = random.Random(f"{VERSION}:evaluation:{start_seed + number}")
        while not world.terminated:
            observation = world.observation()
            options = observation["available_actions"]
            if policy == "random":
                action = rng.choice(options)
            elif policy == "qlearning":
                row = checkpoint["q"].get(qkey(observation), [0.0] * (len(world.candidates) + 1))
                action = max(options, key=lambda i: row[i])
            else:
                action = 0  # Declared capital-preservation baseline: no new proposal.
            world.step(action)
        rows.append({**world.grade(), "return": world.total_reward, "trace_sha256": world.head})
    result = {
        "episodes": episodes,
        "success_rate": mean(r["success"] for r in rows),
        "mean_return": mean(r["return"] for r in rows),
        "mean_cash": mean(r["cash"] for r in rows),
        "invalid_actions": sum(r["invalid_actions"] for r in rows),
        "failed_covenants": sum(r["failed_covenants"] for r in rows),
        "trace_hashes": [r["trace_sha256"] for r in rows],
    }
    return {
        "version": VERSION,
        "environment": "company_paths",
        "policy": policy,
        "split": split,
        "start_seed": start_seed,
        "binding": world.binding,
        "tasks": {"authored_liquidity_path": result},
        "mean_success": result["success_rate"],
        "scope": (
            "Exact authored scenario only; seeds randomize policy exploration, "
            "not economic inputs. Split labels share this population."
        ),
        "reward": REWARD,
    }


def request(operation, body, state):
    try:
        if operation == "train":
            return {"checkpoint": train(state, **body)}
        if operation == "evaluate":
            return {"report": evaluate(state, **body)}
        if operation == "checkpoints/validate":
            value = validate_checkpoint(body, state)
            return {"sha256": value["sha256"], "format": value["format"]}
        raise ScenarioError("Unknown strategic operation")
    except (ValueError, KeyError, TypeError) as exc:
        raise ScenarioError(str(exc)) from exc
