"""Run, train, evaluate and replay a shared operating/strategic company episode."""

import argparse
import json
import random
from pathlib import Path

from . import unified as U
from .engine import canonical


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["example", "catalog", "run", "train", "evaluate", "replay"])
    p.add_argument("--input", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--trace", type=Path)
    p.add_argument("--checkpoint", type=Path)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--periods", type=int, default=3)
    p.add_argument("--episodes", type=int, default=20)
    p.add_argument(
        "--method", choices=U.METHODS, help="training method; resume preserves its method"
    )
    p.add_argument(
        "--split", choices=["test", "validation", "stress"], default="test", help="evaluation split"
    )
    p.add_argument(
        "--policy", choices=["reference", "wait", "random", "qlearning"], default="reference"
    )
    a = p.parse_args()
    body = json.loads(a.input.read_text()) if a.input else U.unified_example()
    cp = json.loads(a.checkpoint.read_text()) if a.checkpoint else None
    if a.command == "example":
        result = body
    elif a.command == "catalog":
        result = U.catalog(body, periods=a.periods)
    elif a.command == "run":
        w, rng = U.Episode(body, periods=a.periods, seed=a.seed), random.Random(a.seed)
        if a.policy == "qlearning":
            cp = U.validate_checkpoint(cp, body)
            if cp["binding"] != w.binding:
                p.error("checkpoint and run bindings differ")
        while not w.terminated:
            w.step(U.action_for(w, a.policy, rng, cp["q"] if cp else None))
        result = w.export()
    elif a.command == "train":
        result = U.train(
            body,
            seed=a.seed,
            episodes=a.episodes,
            periods=a.periods,
            checkpoint=cp,
            method=a.method,
        )
    elif a.command == "evaluate":
        result = U.evaluate(
            body,
            policy=a.policy,
            start_seed=a.seed,
            episodes=a.episodes,
            periods=a.periods,
            checkpoint=cp,
            split=a.split,
        )
    else:
        if a.trace is None:
            p.error("replay requires --trace")
        result = U.replay(body, json.loads(a.trace.read_text()))
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_bytes(canonical(result) + b"\n")
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
