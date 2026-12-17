"""Opt-in MC control with pooled strategic decision states.

Monthly proposal choices pool the released month, proposal identity and earlier
commitments across operating cash fluctuations; retain the exact original
operating state key. This intentionally aliases liquidity and is only evaluated
on the bound authored scenario, not as a general cash-management policy.
Training keeps the original 200-episode budget,
mixed train/stress curriculum, reference demonstrations and first-visit returns.
This separate checkpoint format cannot be mistaken for the default Q selector.
"""

from __future__ import annotations

import copy
import json
import random

from . import unified as U
from .schema import ScenarioError

FORMAT = "sable-unified-pooled-mc-1"
METHOD = "first_visit_mc_pooled_decisions"
KEY_VERSION = "public-strategic-context-2"


def key(observation):
    if observation["phase"] == "operations":
        return U.qkey(observation)
    # No seed, latent fact, future payment, grade or reference action is used.
    # Cash is intentionally pooled: learned returns credit the same authored
    # proposal across the training population's operating liquidity variations.
    context = [
        KEY_VERSION,
        observation["month"],
        observation["features"][3:],
        [
            [p["action"], p["event_id"], p["kind"], p["effective_at"]]
            for p in observation["proposals"]
        ],
    ]
    return json.dumps(context, separators=(",", ":"))


def action_for(observation, rng, q):
    options = observation["available_actions"]
    if not options:
        raise ScenarioError("Pooled policy requires a nonterminal observation")
    row = q.get(key(observation))
    values = {a: row[a] if row is not None else 0.0 for a in options}
    best = max(values.values())
    return rng.choice([a for a in options if values[a] == best])


def validate_checkpoint(value, state):
    if (
        not isinstance(value, dict)
        or value.get("format") != FORMAT
        or value.get("method") != METHOD
        or value.get("key_version") != KEY_VERSION
        or value.get("sha256") != U.E.digest({k: v for k, v in value.items() if k != "sha256"})
    ):
        raise ScenarioError("Invalid pooled MC checkpoint identity or checksum")
    # Reuse the runtime's exact source/shape/finite-value checks, without making
    # this checkpoint importable by its different default selector. Only this
    # local validation view has the old format; the stored identity stays new.
    view = {k: v for k, v in value.items() if k != "key_version"}
    view.update(format=U.FORMAT, method="first_visit_mc")
    view["sha256"] = U.E.digest({k: v for k, v in view.items() if k != "sha256"})
    checked = U.validate_checkpoint(view, state)
    result = {**value, "q": checked["q"], "binding": checked["binding"]}
    if U.E.digest({k: v for k, v in result.items() if k != "sha256"}) != value["sha256"]:
        raise ScenarioError("Pooled MC normalized checkpoint checksum differs")
    return result


def train(
    state, *, seed=17, episodes=200, periods=4, checkpoint=None, scenario_key="PUBLIC-UNIFIED"
):
    first = U.Episode(state, scenario_key, periods, seed)
    if type(episodes) is not int or not 1 <= episodes <= 200:
        raise ScenarioError("Pooled MC training batches permit 1–200 episodes")
    start, q = 0, {}
    if checkpoint is not None:
        checkpoint = validate_checkpoint(checkpoint, state)
        if checkpoint["binding"] != first.binding or checkpoint["training_seed"] != seed:
            raise ScenarioError("Resume must preserve seed and exact binding")
        start, q = checkpoint["training_episodes"], copy.deepcopy(checkpoint["q"])
    if start + episodes > 20000:
        raise ScenarioError("Pooled MC training lifetime exceeded")
    width = U.BEGIN + 1 + len(first.candidates)
    for number in range(start, start + episodes):
        rng = random.Random(f"{U.VERSION}:{seed}:{number}")
        world = U.Episode(
            state,
            scenario_key,
            periods,
            rng.randrange(2**31),
            "stress" if number % 3 == 0 else "train",
        )
        trajectory = []
        while not world.terminated:
            obs = world.observation()
            state_key = key(obs)
            q.setdefault(state_key, [0.0] * width)
            action = (
                U.action_for(world, "reference", rng)
                if number % 4 == 0
                else rng.choice(world.available())
                if rng.random() < max(0.06, 0.5 * 0.997**number)
                else action_for(obs, rng, q)
            )
            result = world.step(action)
            trajectory.append((state_key, action, result["reward"]))
        U._episode_returns(q, trajectory)
    body = {
        "format": FORMAT,
        "version": U.VERSION,
        "scenario_key": scenario_key,
        "periods": periods,
        "binding": first.binding,
        "training_seed": seed,
        "training_episodes": start + episodes,
        "method": METHOD,
        "key_version": KEY_VERSION,
        "q": q,
    }
    return {**body, "sha256": U.E.digest(body)}
