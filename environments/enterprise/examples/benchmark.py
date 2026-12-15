"""Reproduce the published reference experiment using three training seeds."""

import argparse
import hashlib
import json
import platform
from pathlib import Path

import sable_harbor_env.engine as engine
import sable_harbor_env.learning as learning


def compact(report):
    return {k: v for k, v in report.items() if k not in ("scenario_hashes", "trajectory_hashes")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    runs = []
    for seed in (0, 17, 42):
        checkpoint = learning.train(seed=seed, episodes=12000)
        q = learning.load_checkpoint(checkpoint)
        runs.append(
            {
                "training_seed": seed,
                "training_episodes": 12000,
                "checkpoint_sha256": checkpoint["sha256"],
                "test": compact(
                    learning.evaluate(policy="qlearning", q=q, start_seed=5000, episodes=200)
                ),
                "stress": compact(
                    learning.evaluate(
                        policy="qlearning", q=q, split="stress", start_seed=5000, episodes=200
                    )
                ),
            }
        )
    result = {
        "environment_id": engine.ENVIRONMENT_ID,
        "engine_version": engine.VERSION,
        "python": platform.python_version(),
        "training_runs": runs,
        "baselines": {
            name: compact(learning.evaluate(policy=name, start_seed=5000, episodes=200))
            for name in ("random", "wait", "evidence")
        },
        "source_sha256": {
            Path(module.__file__).name: hashlib.sha256(
                Path(module.__file__).read_bytes()
            ).hexdigest()
            for module in (engine, learning)
        },
        "interpretation": "A small public symbolic benchmark. Separate test inputs, same core "
        "mechanisms. Stress adds missing evidence and delayed responses. "
        "No private holdout, expert-review, or real-world transfer claim.",
    }
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                "test_success": [x["test"]["success_rate"] for x in runs],
                "stress_success": [x["stress"]["success_rate"] for x in runs],
                "baseline_success": {k: v["success_rate"] for k, v in result["baselines"].items()},
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
