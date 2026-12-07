"""Standalone CLI. All outputs go to explicitly chosen paths or standard output."""

from __future__ import annotations

import argparse
import json
import secrets
from pathlib import Path

from .engine import ACTIONS, ENVIRONMENT_ID, VERSION, replay
from .learning import evaluate, load_checkpoint, run_episode, train


def write(value, path):
    text = json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"
    if path:
        Path(path).write_text(text)
    else:
        print(text, end="")


def main(argv=None):
    parser = argparse.ArgumentParser(description="SABLE HARBOR public agent environment")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("catalog")
    run = sub.add_parser("run")
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--split", choices=("train", "validation", "test", "stress"), default="test")
    run.add_argument(
        "--policy", choices=("random", "evidence", "wait", "qlearning"), default="evidence"
    )
    run.add_argument("--checkpoint")
    run.add_argument("--output")
    verification = sub.add_parser("replay")
    verification.add_argument("record")
    training = sub.add_parser("train")
    training.add_argument("--seed", type=int, default=0)
    training.add_argument("--episodes", type=int, default=12000)
    training.add_argument("--output", required=True)
    evaluation = sub.add_parser("evaluate")
    evaluation.add_argument(
        "--policy", choices=("random", "evidence", "wait", "qlearning"), default="evidence"
    )
    evaluation.add_argument("--split", choices=("validation", "test", "stress"), default="test")
    evaluation.add_argument("--start-seed", type=int, default=0)
    evaluation.add_argument("--episodes", type=int, default=100)
    evaluation.add_argument("--checkpoint")
    evaluation.add_argument("--output")
    server = sub.add_parser("serve")
    server.add_argument("--state", type=Path, required=True)
    server.add_argument("--port", type=int, default=8790)
    args = parser.parse_args(argv)
    try:
        if args.command == "catalog":
            write(
                {
                    "id": ENVIRONMENT_ID,
                    "version": VERSION,
                    "actions": ACTIONS,
                    "license": "Apache-2.0",
                    "scope": "Public synthetic training scenarios",
                },
                None,
            )
        elif args.command == "train":
            write(train(seed=args.seed, episodes=args.episodes), args.output)
        elif args.command in ("run", "evaluate"):
            q = (
                load_checkpoint(json.loads(Path(args.checkpoint).read_text()))
                if args.checkpoint
                else None
            )
            if args.policy == "qlearning" and q is None:
                raise ValueError("qlearning requires --checkpoint")
            if args.command == "run":
                write(run_episode(args.seed, args.split, args.policy, q).export(), args.output)
            else:
                write(
                    evaluate(
                        policy=args.policy,
                        split=args.split,
                        start_seed=args.start_seed,
                        episodes=args.episodes,
                        q=q,
                    ),
                    args.output,
                )
        elif args.command == "replay":
            episode = replay(json.loads(Path(args.record).read_text()))
            write({"matches": True, "head": episode.head, "grade": episode.grade}, None)
        elif args.command == "serve":
            import uvicorn

            from .server import create_app

            args.state.mkdir(parents=True, exist_ok=True, mode=0o700)
            token_path = args.state / "manager-token"
            if not token_path.exists():
                import os

                fd = os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w") as handle:
                    handle.write(secrets.token_urlsafe(32) + "\n")
            token = token_path.read_text().strip()
            print(f"Manager token file: {token_path.resolve()}")
            uvicorn.run(create_app(args.state, token), host="127.0.0.1", port=args.port)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"sable-env: {exc}\n")


if __name__ == "__main__":
    main()
