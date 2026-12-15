"""Standalone authored strategic episodes, training, evaluation and replay."""

import argparse
import json
from pathlib import Path

from .engine import canonical
from .example import example
from .rl import Episode, catalog, evaluate, replay, train


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=["example", "catalog", "run", "train", "evaluate", "replay"]
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="Authored scenario/forks JSON; omitted uses the new public example",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument(
        "--policy", choices=["reference", "random", "wait", "qlearning"], default="reference"
    )
    parser.add_argument("--episodes", type=int, default=20)
    parser.add_argument("--periods", type=int, default=3)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument(
        "--actions", help="Comma-separated action indices; unspecified decisions advance one month"
    )
    args = parser.parse_args()
    body = json.loads(args.input.read_text()) if args.input else example()
    checkpoint = json.loads(args.checkpoint.read_text()) if args.checkpoint else None
    if args.command == "example":
        result = body
    elif args.command == "catalog":
        result = catalog(body, "authored", args.periods)
    elif args.command == "run":
        world = Episode(body, "authored", args.periods, args.seed)
        for action in args.actions.split(",") if args.actions else []:
            world.step(int(action))
        while not world.terminated:
            world.step(0)
        result = world.export()
    elif args.command == "train":
        result = train(
            body,
            seed=args.seed,
            episodes=args.episodes,
            periods=args.periods,
            checkpoint=checkpoint,
        )
    elif args.command == "evaluate":
        result = evaluate(
            body,
            policy=args.policy,
            start_seed=args.seed,
            episodes=args.episodes,
            periods=args.periods,
            checkpoint=checkpoint,
        )
    else:
        if args.trace is None:
            parser.error("replay requires --trace")
        result = replay(body, json.loads(args.trace.read_text()))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(canonical(result) + b"\n")
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
