"""Reproduce learned and unlearned whole-company policies on identical held-out seeds."""

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

from sable_harbor_env import whole_company as engine
from sable_harbor_env import whole_company_learning as learn


def compact(report):
    for task in report["tasks"].values():
        task["trace_set_sha256"] = engine.digest(task.pop("trace_hashes"))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--episodes", type=int, default=400)
    p.add_argument("--evaluation-episodes", type=int, default=20)
    p.add_argument("--periods", type=int, default=3)
    args = p.parse_args()
    source_hashes = {
        Path(m.__file__).name: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
        for m in (engine, learn)
    }
    started = time.perf_counter()
    runs = []
    for seed in (0, 17, 42):
        cp = learn.train_whole_company(seed, args.episodes, periods=args.periods)
        result = {
            "seed": seed,
            "episodes": args.episodes,
            "checkpoint_sha256": cp["sha256"],
            "learned_states": len(cp["q"]),
        }
        for split in ("test", "stress"):
            result[split] = compact(
                learn.evaluate_whole_company(
                    "qlearning",
                    q=cp["q"],
                    periods=args.periods,
                    episodes=args.evaluation_episodes,
                    split=split,
                )
            )
        runs.append(result)
        print(
            json.dumps(
                {
                    "seed": seed,
                    "test_success": result["test"]["mean_success"],
                    "stress_success": result["stress"]["mean_success"],
                }
            ),
            flush=True,
        )
    baselines = {
        split: {
            policy: compact(
                learn.evaluate_whole_company(
                    policy, periods=args.periods, episodes=args.evaluation_episodes, split=split
                )
            )
            for policy in ("reference", "masked_random", "random", "wait")
        }
        for split in ("test", "stress")
    }
    if source_hashes != {
        Path(m.__file__).name: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
        for m in (engine, learn)
    }:
        raise RuntimeError("Source changed while the benchmark ran; rerun against stable files")
    report = {
        "version": engine.VERSION,
        "python": platform.python_version(),
        "periods": args.periods,
        "training": runs,
        "baselines": baselines,
        "duration_seconds": round(time.perf_counter() - started, 3),
        "source_sha256": source_hashes,
        "method": learn.METHOD + ". Each baseline receives identical evaluation seeds. "
        "Masked-random controls for the public action precondition mask. "
        "Success is evidence-supported company completion, not profit optimality. "
        "No trained language model or external transfer is claimed.",
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
