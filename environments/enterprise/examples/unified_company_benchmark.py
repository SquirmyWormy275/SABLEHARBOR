"""Reproduce a small shared-company benchmark on one explicit public scenario."""

import argparse
import hashlib
import importlib
import json
import platform
import time
from pathlib import Path

from sable_harbor_env.learning import interval
from sable_harbor_env.strategic import unified as U

SOURCE_MODULES = (
    "engine",
    "learning",
    "whole_company",
    "whole_company_learning",
    "strategic.engine",
    "strategic.ledger",
    "strategic.schema",
    "strategic.rl",
    "strategic.example",
    "strategic.unified",
    "strategic.integration_transitions",
)


def source_hashes():
    return {
        name: hashlib.sha256(
            Path(importlib.import_module("sable_harbor_env." + name).__file__).read_bytes()
        ).hexdigest()
        for name in SOURCE_MODULES
    }


def compact(report):
    for task in report["tasks"].values():
        task["trace_set_sha256"] = U.E.digest(task.pop("trace_hashes"))
        task["success_interval_95"] = interval(
            round(task["success_rate"] * task["episodes"]), task["episodes"]
        )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--episodes", type=int, default=40)
    parser.add_argument("--evaluation-episodes", type=int, default=10)
    parser.add_argument("--periods", type=int, default=3)
    parser.add_argument("--method", choices=U.METHODS, default="online_q")
    args = parser.parse_args()
    hashes = source_hashes()
    body = U.unified_example()
    started = time.perf_counter()
    training = []
    for seed in (0, 17, 42):
        checkpoint = U.train(
            body, seed=seed, episodes=args.episodes, periods=args.periods, method=args.method
        )
        row = {
            "seed": seed,
            "episodes": args.episodes,
            "method": args.method,
            "checkpoint_sha256": checkpoint["sha256"],
            "learned_states": len(checkpoint["q"]),
        }
        for split in ("test", "stress"):
            row[split] = compact(
                U.evaluate(
                    body,
                    "qlearning",
                    checkpoint=checkpoint,
                    episodes=args.evaluation_episodes,
                    periods=args.periods,
                    split=split,
                )
            )
        training.append(row)
        print(
            json.dumps(
                {
                    "seed": seed,
                    "test_success": row["test"]["mean_success"],
                    "stress_success": row["stress"]["mean_success"],
                }
            ),
            flush=True,
        )
    baselines = {
        split: {
            policy: compact(
                U.evaluate(
                    body,
                    policy,
                    episodes=args.evaluation_episodes,
                    periods=args.periods,
                    split=split,
                )
            )
            for policy in ("reference", "random", "wait")
        }
        for split in ("test", "stress")
    }
    if hashes != source_hashes():
        raise RuntimeError("Shared-company source changed during benchmark; rerun stable files")
    report = {
        "version": U.VERSION,
        "python": platform.python_version(),
        "periods": args.periods,
        "training": training,
        "baselines": baselines,
        "duration_seconds": round(time.perf_counter() - started, 3),
        "source_sha256": hashes,
        "input_sha256": U.E.digest(body),
        "method": f"Masked tabular learner ({args.method}); 25% reference exploration; "
        "mixed train/stress. "
        "Every policy sees the same authored public strategic input and operating seeds 5000+. "
        "The native random policy samples currently available actions, so it is a masked-random "
        "baseline. Evaluation uses no reference fallback. Operating seeds are held out; strategic "
        "proposals, their declared rules and economic terms are not unseen test scenarios. "
        "No optimal investment, enterprise transfer or language model claim.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
