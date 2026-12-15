"""Versioned, resumable tabular experiments across company workflows."""

from __future__ import annotations

import random
from statistics import mean

from .company import COMPANY_VERSION, OPS, TASKS, CompanyEpisode, reference_action
from .engine import digest
from .learning import interval


def key(observation):
    # Keep time remaining: the known finite horizon is part of the state.
    return ",".join(map(str, observation["features"]))


def policy_action(observation, policy, rng, q=None):
    if policy == "reference":
        return reference_action(observation)
    if policy == "random":
        return rng.randrange(len(OPS))
    if policy == "wait":
        return OPS.index("wait")
    if policy == "qlearning":
        values = (q or {}).get(key(observation), [0.0] * len(OPS))
        return max(range(len(OPS)), key=lambda i: values[i])
    raise ValueError("unknown company policy")


def checkpoint(seed, completed, q):
    body = {
        "format": "sable-company-q-1",
        "version": COMPANY_VERSION,
        "training_seed": seed,
        "training_episodes": completed,
        "q": q,
        "method": (
            "Q-learning with 25% reference-policy exploration; mixed public train/stress curriculum"
        ),
    }
    return {**body, "sha256": digest(body)}


def validate_checkpoint(value):
    import math

    if not isinstance(value, dict) or set(value) != {
        "format",
        "version",
        "training_seed",
        "training_episodes",
        "q",
        "method",
        "sha256",
    }:
        raise ValueError("invalid company checkpoint fields")
    if value["format"] != "sable-company-q-1" or value["version"] != COMPANY_VERSION:
        raise ValueError("incompatible company checkpoint")
    if type(value["training_seed"]) is not int or not 0 <= value["training_seed"] < 2**31:
        raise ValueError("invalid training seed")
    if (
        type(value["training_episodes"]) is not int
        or not 0 <= value["training_episodes"] <= 1000000
    ):
        raise ValueError("invalid episode count")
    if not isinstance(value["q"], dict) or len(value["q"]) > 200000:
        raise ValueError("invalid Q table")
    for k, values in value["q"].items():
        if (
            not isinstance(k, str)
            or len(k) > 200
            or not isinstance(values, list)
            or len(values) != len(OPS)
            or any(type(x) not in (float, int) or not math.isfinite(x) for x in values)
        ):
            raise ValueError("invalid Q row")
    # Browsers serialize integral floats as integers. Canonical Q rows always use
    # finite floats, so an equivalent JSON round trip preserves policy identity.
    value = {**value, "q": {k: [float(x) for x in row] for k, row in value["q"].items()}}
    if digest({k: v for k, v in value.items() if k != "sha256"}) != value["sha256"]:
        raise ValueError("checkpoint hash mismatch")
    return value


def train_company(seed=17, episodes=1000, prior=None, progress=None):
    if type(episodes) is not int or not 1 <= episodes <= 50000:
        raise ValueError("batch must contain 1–50000 episodes")
    CompanyEpisode(seed)
    if prior is None:
        q, start = {}, 0
    else:
        import copy

        prior = validate_checkpoint(prior)
        if prior["training_seed"] != seed:
            raise ValueError("checkpoint seed differs")
        q, start = copy.deepcopy(prior["q"]), prior["training_episodes"]
    if start + episodes > 1000000:
        raise ValueError("training lifetime limit exceeded")
    for number in range(start, start + episodes):
        rng = random.Random(f"company-training:{seed}:{number}")
        task = list(TASKS)[number % len(TASKS)]
        split = "stress" if number % 3 == 0 else "train"
        world = CompanyEpisode(rng.randrange(2**31), split, task)
        teacher = number % 4 == 0
        while not world.terminated:
            obs = world.observation()
            row = q.setdefault(key(obs), [0.0] * len(OPS))
            epsilon = max(0.08, 0.6 * 0.9998**number)
            action = (
                reference_action(obs)
                if teacher
                else (
                    rng.randrange(len(OPS))
                    if rng.random() < epsilon
                    else max(range(len(OPS)), key=lambda i: row[i])
                )
            )
            result = world.step(action)
            next_row = q.setdefault(key(result["observation"]), [0.0] * len(OPS))
            target = result["reward"] + (0 if result["terminated"] else 0.99 * max(next_row))
            row[action] += 0.2 * (target - row[action])
        if progress:
            progress(number + 1)
    return checkpoint(seed, start + episodes, q)


def evaluate_company(
    policy="reference",
    *,
    start_seed=5000,
    episodes=20,
    split="test",
    q=None,
    edition=None,
    task=None,
):
    if type(episodes) is not int or not 1 <= episodes <= 200:
        raise ValueError("evaluation batch must contain 1–200 seeds per task")
    if task is not None and task not in TASKS:
        raise ValueError("unknown task")
    if policy not in {"reference", "random", "wait", "qlearning"}:
        raise ValueError("unknown policy")
    results = {}
    for name in [task] if task else TASKS:
        rows = []
        for number in range(episodes):
            world = CompanyEpisode(start_seed + number, split, name, edition=edition)
            rng = random.Random(f"company-eval:{policy}:{start_seed + number}")
            unknown = 0
            while not world.terminated:
                obs = world.observation()
                unknown += int(policy == "qlearning" and key(obs) not in (q or {}))
                world.step(policy_action(obs, policy, rng, q))
            rows.append(
                {
                    "success": world.grade()["success"],
                    "return": world.total_reward,
                    "steps": world.tick,
                    "invalid_actions": world.grade()["invalid_actions"],
                    "unseen_states": unknown,
                    "trace_sha256": world.head,
                }
            )
        passed = sum(x["success"] for x in rows)
        results[name] = {
            "episodes": episodes,
            "success_rate": passed / episodes,
            "success_interval_95": interval(passed, episodes),
            "mean_return": mean(x["return"] for x in rows),
            "mean_steps": mean(x["steps"] for x in rows),
            "invalid_actions": sum(x["invalid_actions"] for x in rows),
            "unseen_states": sum(x["unseen_states"] for x in rows),
            "trace_hashes": [x["trace_sha256"] for x in rows],
        }
    return {
        "version": COMPANY_VERSION,
        "policy": policy,
        "split": split,
        "start_seed": start_seed,
        "tasks": results,
        "mean_success": mean(x["success_rate"] for x in results.values()),
        "edition_fingerprint": digest(edition),
        "scope": (
            "Authored public mechanisms; private edition parameters, if supplied, "
            "are omitted. Episode intervals do not measure across-training-seed uncertainty."
        ),
    }
