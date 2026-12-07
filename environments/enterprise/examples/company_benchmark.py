"""Reproduce five workflows, three training seeds, standard and stress evaluation."""

import argparse
import hashlib
import json
import platform
from pathlib import Path

from sable_harbor_env import company, company_learning


def compact(report):
    for result in report["tasks"].values():
        hashes = result.pop("trace_hashes")
        result["trace_set_sha256"] = company.digest(hashes)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    runs = []
    for seed in (0, 17, 42):
        policy = company_learning.train_company(seed, 4000)
        runs.append(
            {
                "seed": seed,
                "episodes": 4000,
                "checkpoint_sha256": policy["sha256"],
                "test": compact(
                    company_learning.evaluate_company("qlearning", q=policy["q"], episodes=100)
                ),
                "stress": compact(
                    company_learning.evaluate_company(
                        "qlearning", q=policy["q"], episodes=100, split="stress"
                    )
                ),
            }
        )
    result = {
        "version": company.COMPANY_VERSION,
        "python": platform.python_version(),
        "training": runs,
        "baselines": {
            p: compact(company_learning.evaluate_company(p, episodes=100))
            for p in ("reference", "random", "wait")
        },
        "stress_baselines": {
            p: compact(company_learning.evaluate_company(p, episodes=100, split="stress"))
            for p in ("reference", "random", "wait")
        },
        "source_sha256": {
            Path(m.__file__).name: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
            for m in (company, company_learning)
        },
        "method": (
            "Tabular Q-learning with 25% reference-policy exploration. "
            "Same 100 evaluation seeds per workflow for each policy. "
            "Stress seeds differ from training; stress mechanisms are in the curriculum. "
            "No expert review or external transfer claim."
        ),
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {
                str(r["seed"]): {
                    "test": r["test"]["mean_success"],
                    "stress": r["stress"]["mean_success"],
                }
                for r in runs
            }
        )
    )


if __name__ == "__main__":
    main()
