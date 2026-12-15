"""Inspectable tabular Q-learning and baselines; no pretrained-model claims."""

from __future__ import annotations

import math
import random
from statistics import mean

from .engine import ACTIONS, ENVIRONMENT_ID, VERSION, Episode, digest


def state_key(observation: dict) -> str:
    return ",".join(map(str, observation["features"]))


def evidence_policy(observation: dict) -> int:
    f = observation["features"]
    if f[2] == 2:
        return 5
    # Check duplicate settlement before approving or escalating other mismatches.
    if not f[5]:
        return 2
    if f[2] == 0 and not f[8]:
        return 3
    if f[8] or f[0] == 2 or f[1] == 2 or any(f[6:8]):
        return 6
    for i in (0, 1):
        if not f[i + 3]:
            return i
    if f[:3] == [1, 1, 1]:
        return 4
    return 3


def choose(observation: dict, policy: str, rng: random.Random, q: dict | None = None) -> int:
    allowed = [i for i, valid in enumerate(observation["action_mask"]) if valid]
    if policy == "random":
        return rng.choice(allowed)
    if policy == "wait":
        return 3
    if policy == "evidence":
        return evidence_policy(observation)
    if policy == "qlearning" and q is not None:
        values = q.get(state_key(observation), [0.0] * len(ACTIONS))
        return max(allowed, key=lambda i: values[i])
    raise ValueError("unsupported policy")


def run_episode(seed: int, split: str, policy: str, q: dict | None = None) -> Episode:
    episode = Episode(seed, split)
    rng = random.Random(f"agent:{policy}:{seed}")
    while not (episode.terminated or episode.truncated):
        episode.step(choose(episode.observation(), policy, rng, q))
    return episode


def interval(successes: int, count: int) -> list[float]:
    # Wilson 95% binomial interval for sampled episodes, not training-seed uncertainty.
    z = 1.959963984540054
    p = successes / count
    den = 1 + z * z / count
    centre = (p + z * z / (2 * count)) / den
    radius = z * math.sqrt(p * (1 - p) / count + z * z / (4 * count * count)) / den
    return [max(0, centre - radius), min(1, centre + radius)]


def evaluate(*, policy="evidence", split="test", start_seed=0, episodes=100, q=None) -> dict:
    if type(episodes) is not int or not 1 <= episodes <= 10000:
        raise ValueError("episodes must be from 1 through 10000")
    runs = [run_episode(start_seed + i, split, policy, q) for i in range(episodes)]
    successes = sum(bool(r.grade and r.grade["success"]) for r in runs)
    return {
        "environment_id": ENVIRONMENT_ID,
        "engine_version": VERSION,
        "policy": policy,
        "split": split,
        "start_seed": start_seed,
        "episodes": episodes,
        "success_rate": successes / episodes,
        "success_interval_95": interval(successes, episodes),
        "mean_return": mean(r.total_reward for r in runs),
        "mean_steps": mean(r.day for r in runs),
        "truncations": sum(r.truncated for r in runs),
        "budget_exhaustions": sum(r.disposition == "pending" for r in runs),
        "unsupported_decisions": sum(
            bool(r.grade and not r.grade["evidence_supported"]) for r in runs
        ),
        "scenario_hashes": [digest(r.manifest) for r in runs],
        "trajectory_hashes": [r.head for r in runs],
        "scope": "Public synthetic invoice tasks; test seeds are reproducible, not secret. "
        "Interval covers sampled episodes, not variation across training seeds. "
        "No real-enterprise transfer claim.",
    }


def train(*, seed=0, episodes=12000) -> dict:
    if type(episodes) is not int or not 1 <= episodes <= 1000000:
        raise ValueError("training episodes must be from 1 through 1000000")
    Episode(seed, "train")  # validate before allocating a training loop
    rng = random.Random(seed)
    q: dict[str, list[float]] = {}
    for number in range(episodes):
        episode = Episode(rng.randrange(2**31), "train")
        epsilon = max(0.08, 1 - number / max(1, episodes * 0.8))
        while not (episode.terminated or episode.truncated):
            obs = episode.observation()
            key = state_key(obs)
            values = q.setdefault(key, [0.0] * len(ACTIONS))
            allowed = [i for i, mask in enumerate(obs["action_mask"]) if mask]
            action = (
                rng.choice(allowed)
                if rng.random() < epsilon
                else max(allowed, key=lambda i: values[i])
            )
            result = episode.step(action)
            future = 0.0
            if not (result["terminated"] or result["truncated"]):
                next_obs = result["observation"]
                next_q = q.setdefault(state_key(next_obs), [0.0] * len(ACTIONS))
                future = max(next_q[i] for i, mask in enumerate(next_obs["action_mask"]) if mask)
            # The task has a known finite interaction horizon. Budget exhaustion
            # is terminal; external execution cutoffs would instead be truncations.
            values[action] += 0.15 * (result["reward"] + 0.98 * future - values[action])
    payload = {
        "format": "sable-qtable-1",
        "environment_id": ENVIRONMENT_ID,
        "engine_version": VERSION,
        "training_seed": seed,
        "training_episodes": episodes,
        "training_split": "train",
        "q": q,
    }
    return {**payload, "sha256": digest(payload)}


def load_checkpoint(value: dict) -> dict:
    if not isinstance(value, dict):
        raise ValueError("invalid checkpoint")
    expected = {
        "format",
        "environment_id",
        "engine_version",
        "training_seed",
        "training_episodes",
        "training_split",
        "q",
        "sha256",
    }
    if set(value) != expected or value["format"] != "sable-qtable-1":
        raise ValueError("unsupported checkpoint format")
    if value["environment_id"] != ENVIRONMENT_ID or value["engine_version"] != VERSION:
        raise ValueError("checkpoint environment version mismatch")
    payload = {k: v for k, v in value.items() if k != "sha256"}
    if digest(payload) != value["sha256"]:
        raise ValueError("checkpoint checksum mismatch")
    q = value["q"]
    if not isinstance(q, dict) or len(q) > 50000:
        raise ValueError("invalid Q table")
    for key, values in q.items():
        if not isinstance(key, str) or len(key) > 80 or not isinstance(values, list):
            raise ValueError("invalid Q state")
        if len(values) != len(ACTIONS) or any(
            type(v) not in (int, float) or not math.isfinite(v) for v in values
        ):
            raise ValueError("invalid Q values")
    return q
