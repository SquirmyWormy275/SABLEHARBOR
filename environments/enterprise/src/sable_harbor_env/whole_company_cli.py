"""Run, learn, evaluate and replay the complete company operating world."""

import argparse
import json
import random
from pathlib import Path

from .cli import write
from .whole_company import ACTIONS, LINES, VERSION, WholeCompanyWorld, fork, replay
from .whole_company_learning import (
    POLICIES,
    evaluate_whole_company,
    policy_action,
    train_whole_company,
    validate_checkpoint,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("catalog")
    for name in ("run", "train", "evaluate"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--seed", type=int, default=17)
        cmd.add_argument("--periods", type=int, default=3)
        cmd.add_argument("--output")
        cmd.add_argument("--checkpoint", type=Path)
        if name == "train":
            cmd.add_argument("--episodes", type=int, default=200)
        else:
            cmd.add_argument("--policy", choices=POLICIES, default="reference")
            cmd.add_argument(
                "--split", choices=("train", "validation", "test", "stress"), default="test"
            )
            cmd.add_argument("--edition", type=Path)
            if name == "evaluate":
                cmd.add_argument("--episodes", type=int, default=20)
    for name in ("replay", "fork"):
        cmd = commands.add_parser(name)
        cmd.add_argument("record", type=Path)
        if name == "fork":
            cmd.add_argument("--step", type=int, required=True)
            cmd.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "catalog":
            result = {
                "version": VERSION,
                "businesses": LINES,
                "actions": ACTIONS,
                "periods": [1, 12],
                "classification": "SCENARIO_NOT_COMPANY_CANON",
            }
        elif args.command in ("replay", "fork"):
            record = json.loads(args.record.read_text())
            result = (
                {"matches": True, "head": replay(record).head}
                if args.command == "replay"
                else fork(record, args.step).export()
            )
        else:
            cp = (
                validate_checkpoint(json.loads(args.checkpoint.read_text()))
                if args.checkpoint
                else None
            )
            if cp and cp["periods"] != args.periods:
                raise ValueError("checkpoint and requested periods differ")
            if args.command == "train":
                result = train_whole_company(args.seed, args.episodes, cp, periods=args.periods)
            else:
                edition = json.loads(args.edition.read_text()) if args.edition else None
                if args.policy == "qlearning" and cp is None:
                    raise ValueError("learned policy requires checkpoint")
                q = cp["q"] if cp else None
                if args.command == "evaluate":
                    result = evaluate_whole_company(
                        args.policy,
                        start_seed=args.seed,
                        episodes=args.episodes,
                        split=args.split,
                        periods=args.periods,
                        q=q,
                        edition=edition,
                    )
                else:
                    world = WholeCompanyWorld(args.seed, args.split, args.periods, edition=edition)
                    rng = random.Random(args.seed)
                    while not world.terminated:
                        world.step(policy_action(world.observation(), args.policy, rng, q))
                    result = world.export()
        write(result, getattr(args, "output", None))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"sable-world: {exc}\n")


if __name__ == "__main__":
    main()
