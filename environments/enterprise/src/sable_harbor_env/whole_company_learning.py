"""Reproducible learned scheduling in the source-bound whole-company world.

The mask is a public precondition contract, not an oracle. Both learned and
masked-random policies receive it; comparison reports retain that baseline.
"""

from __future__ import annotations

import copy
import math
import random
from statistics import mean

from .engine import digest
from .learning import interval
from .whole_company import ACTIONS, LINES, VERSION, WholeCompanyWorld, reference_action

FORMAT = "sable-whole-company-q-2"
METHOD = "Masked first-visit Monte Carlo; 25% reference exploration; mixed train/stress"
POLICIES = ("reference", "random", "masked_random", "wait", "qlearning")


def key(obs):
    """Only released observations; omit seed, latent state and exact random amounts."""
    mask = sum(int(v) << i for i, v in enumerate(obs["action_mask"]))
    # Public liquidity bins and time budget retain decision-relevant constraints
    # without fragmenting the state space.
    cash = [min(10, max(0, b["cash"] // 10000)) for b in obs["books"].values()]
    return f"{mask:x}:{min(3, obs['remaining_in_month'] // 20)}:" + ",".join(map(str, cash))


def policy_action(obs, policy, rng, q=None):
    if policy == "reference":
        return reference_action(obs)
    if policy == "random":
        return rng.randrange(len(ACTIONS))
    if policy == "wait":
        return ACTIONS.index("wait")
    legal = [i for i, allowed in enumerate(obs["action_mask"]) if allowed]
    if not legal:
        raise ValueError("nonterminal world has no legal action")
    if policy == "masked_random":
        return rng.choice(legal)
    if policy == "qlearning":
        row = (q or {}).get(key(obs), [0.0] * len(ACTIONS))
        best = max(row[i] for i in legal)
        return rng.choice([i for i in legal if row[i] == best])
    raise ValueError("unknown whole-company policy")


def checkpoint(seed, completed, periods, q):
    body = {
        "format": FORMAT,
        "version": VERSION,
        "actions": list(ACTIONS),
        "training_seed": seed,
        "training_episodes": completed,
        "periods": periods,
        "q": q,
        "method": METHOD,
    }
    return {**body, "sha256": digest(body)}


def validate_checkpoint(value):
    fields = {
        "format",
        "version",
        "actions",
        "training_seed",
        "training_episodes",
        "periods",
        "q",
        "method",
        "sha256",
    }
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("invalid whole-company checkpoint fields")
    if (
        value["format"] != FORMAT
        or value["version"] != VERSION
        or value["actions"] != list(ACTIONS)
        or value["method"] != METHOD
    ):
        raise ValueError("incompatible whole-company checkpoint")
    for name, low, high in (
        ("training_seed", 0, 2**31 - 1),
        ("training_episodes", 0, 1000000),
        ("periods", 1, 12),
    ):
        if type(value[name]) is not int or not low <= value[name] <= high:
            raise ValueError(f"invalid checkpoint {name}")
    q = value["q"]
    if not isinstance(q, dict) or len(q) > 200000:
        raise ValueError("invalid whole-company Q table")
    for state, row in q.items():
        if (
            not isinstance(state, str)
            or len(state) > 200
            or not isinstance(row, list)
            or len(row) != len(ACTIONS)
            or any(
                type(v) not in (int, float) or abs(v) > 1e100 or not math.isfinite(v) for v in row
            )
        ):
            raise ValueError("invalid whole-company Q row")
    value = {**value, "q": {k: [float(v) for v in row] for k, row in q.items()}}
    if digest({k: v for k, v in value.items() if k != "sha256"}) != value["sha256"]:
        raise ValueError("whole-company checkpoint hash mismatch")
    return value


def train_whole_company(seed=17, episodes=200, prior=None, *, periods=3, progress=None):
    if type(episodes) is not int or not 1 <= episodes <= 50000:
        raise ValueError("batch must contain 1–50000 episodes")
    WholeCompanyWorld(seed, periods=periods)
    if prior is None:
        q, start = {}, 0
    else:
        prior = validate_checkpoint(prior)
        if prior["training_seed"] != seed or prior["periods"] != periods:
            raise ValueError("resume must preserve seed and periods")
        q, start = copy.deepcopy(prior["q"]), prior["training_episodes"]
    if start + episodes > 1000000:
        raise ValueError("training lifetime limit exceeded")
    for number in range(start, start + episodes):
        rng = random.Random(f"whole-company-training:{seed}:{number}")
        world = WholeCompanyWorld(
            rng.randrange(2**31), "stress" if number % 3 == 0 else "train", periods
        )
        teacher = number % 4 == 0
        trajectory = []
        while not world.terminated:
            obs = world.observation()
            state_key = key(obs)
            q.setdefault(state_key, [0.0] * len(ACTIONS))
            legal = [i for i, v in enumerate(obs["action_mask"]) if v]
            epsilon = max(0.06, 0.5 * 0.997**number)
            action = (
                reference_action(obs)
                if teacher
                else rng.choice(legal)
                if rng.random() < epsilon
                else policy_action(obs, "qlearning", rng, q)
            )
            result = world.step(action)
            trajectory.append((state_key, action, result["reward"]))
        # First-visit Monte Carlo returns credit delayed multi-step outputs
        # (e.g., Project Cradle capture -> review -> acceptance -> sale) rather
        # than letting immediate bypass holds dominate one-step TD backups.
        returns, running = [], 0.0
        for _, _, r in reversed(trajectory):
            running = r + 0.99 * running
            returns.append(running)
        seen = set()
        for (state_key, action, _), value in zip(trajectory, reversed(returns), strict=True):
            if (state_key, action) not in seen:
                q[state_key][action] += 0.2 * (value - q[state_key][action])
                seen.add((state_key, action))
        if progress:
            progress(number + 1)
    return checkpoint(seed, start + episodes, periods, q)


def evaluate_whole_company(
    policy="reference",
    *,
    start_seed=5000,
    episodes=20,
    split="test",
    periods=3,
    q=None,
    edition=None,
):
    if type(episodes) is not int or not 1 <= episodes <= 200:
        raise ValueError("evaluation batch must contain 1–200 seeds")
    if type(start_seed) is not int or not 0 <= start_seed <= 2**31 - episodes:
        raise ValueError("invalid evaluation seed range")
    if policy not in POLICIES or policy == "qlearning" and q is None:
        raise ValueError("unknown policy or missing learned checkpoint")
    rows = []
    for number in range(episodes):
        world = WholeCompanyWorld(start_seed + number, split, periods, edition=edition)
        rng = random.Random(f"whole-company-eval:{start_seed + number}")
        unseen = 0
        while not world.terminated:
            obs = world.observation()
            unseen += int(policy == "qlearning" and key(obs) not in (q or {}))
            world.step(policy_action(obs, policy, rng, q))
        grade = world.grade()
        rows.append(
            {
                "success": grade["success"],
                "return": world.total_reward,
                "steps": world.tick,
                "invalid_actions": grade["invalid_actions"],
                "unseen_states": unseen,
                "trace_sha256": world.head,
                "periods_closed": grade["periods_closed"],
                "business_resolutions": grade["business_resolutions"],
                "business_outputs": grade["business_outputs"],
                "closing_cash": sum(b["cash"] for b in world.books.values()),
                "invariants": grade["invariants"],
            }
        )
    passed = sum(r["success"] for r in rows)
    task = {
        "episodes": episodes,
        "success_rate": passed / episodes,
        "success_interval_95": interval(passed, episodes),
        "mean_return": mean(r["return"] for r in rows),
        "mean_steps": mean(r["steps"] for r in rows),
        "mean_periods_closed": mean(r["periods_closed"] for r in rows),
        "mean_closing_cash": mean(r["closing_cash"] for r in rows),
        "invalid_actions": sum(r["invalid_actions"] for r in rows),
        "unseen_states": sum(r["unseen_states"] for r in rows),
        "trace_hashes": [r["trace_sha256"] for r in rows],
        "invariant_failures": sum(not all(r["invariants"].values()) for r in rows),
    }
    return {
        "version": VERSION,
        "policy": policy,
        "split": split,
        "periods": periods,
        "start_seed": start_seed,
        "tasks": {"whole_company": task},
        "mean_success": passed / episodes,
        "edition_fingerprint": digest(edition),
        "business_results": {
            line: {
                "resolution_rate": sum(r["business_resolutions"][line] for r in rows)
                / (episodes * periods),
                "output_rate": sum(r["business_outputs"][line] for r in rows)
                / (episodes * periods),
            }
            for line in LINES
        },
        "scope": "Source-bound SCENARIO model. Holds and outputs reported separately. "
        "Public precondition masks are shared by learned and masked-random baselines. "
        "No reference fallback at evaluation; no real-enterprise transfer claim.",
    }
