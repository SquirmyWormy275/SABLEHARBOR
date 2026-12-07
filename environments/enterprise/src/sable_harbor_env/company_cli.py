"""Run, train, evaluate, fork and replay the standalone company environment."""

import argparse
import json
import random
from pathlib import Path

from .cli import write
from .company import COMPANY_VERSION, OPS, TASKS, CompanyEpisode, fork_company, replay_company
from .company_learning import evaluate_company, policy_action, train_company, validate_checkpoint


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("catalog")
    for name in ("run", "train", "evaluate"):
        p = sub.add_parser(name)
        p.add_argument("--seed", type=int, default=17)
        p.add_argument("--output")
        p.add_argument("--checkpoint", type=Path)
        if name == "train":
            p.add_argument("--episodes", type=int, default=2000)
        else:
            p.add_argument(
                "--policy",
                choices=("reference", "random", "wait", "qlearning"),
                default="reference",
            )
            p.add_argument(
                "--split", choices=("train", "validation", "test", "stress"), default="test"
            )
            if name == "run":
                p.add_argument("--task", choices=tuple(TASKS), default="company_close")
            else:
                p.add_argument("--episodes", type=int, default=20)
    for name in ("replay", "fork"):
        p = sub.add_parser(name)
        p.add_argument("record", type=Path)
        if name == "fork":
            p.add_argument("--step", type=int, required=True)
            p.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "catalog":
            result = {"version": COMPANY_VERSION, "tasks": TASKS, "actions": OPS}
        elif args.command in ("replay", "fork"):
            record = json.loads(args.record.read_text())
            if args.command == "replay":
                result = {"matches": True, "head": replay_company(record).head}
            else:
                result = fork_company(record, args.step).export()
        else:
            cp = (
                validate_checkpoint(json.loads(args.checkpoint.read_text()))
                if args.checkpoint
                else None
            )
            if args.command == "train":
                result = train_company(args.seed, args.episodes, cp)
            else:
                if args.policy == "qlearning" and cp is None:
                    raise ValueError("learned policy requires checkpoint")
                q = cp["q"] if cp else None
                if args.command == "evaluate":
                    result = evaluate_company(
                        args.policy,
                        start_seed=args.seed,
                        episodes=args.episodes,
                        split=args.split,
                        q=q,
                    )
                else:
                    world = CompanyEpisode(args.seed, args.split, args.task)
                    rng = random.Random(args.seed)
                    while not world.terminated:
                        world.step(policy_action(world.observation(), args.policy, rng, q))
                    result = world.export()
        write(result, getattr(args, "output", None))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"sable-company: {exc}\n")


if __name__ == "__main__":
    main()
