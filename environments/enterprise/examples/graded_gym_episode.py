"""Run a short, independently graded company close through Gymnasium."""

import argparse
import json
from pathlib import Path

from sable_harbor_env.company import reference_action
from sable_harbor_env.company_gym import CompanyWorkflowEnv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--output", type=Path, default=Path("var/environment/graded-gym-episode.json")
    )
    args = parser.parse_args()
    with CompanyWorkflowEnv(task="company_close", split="test") as env:
        _, info = env.reset(seed=args.seed)
        terminated = truncated = False
        while not (terminated or truncated):
            # The existing scheduler reads released actor evidence, not latent scenario inputs.
            action = reference_action(env.unwrapped.world.observation())
            assert info["action_mask"][action]
            _, _, terminated, truncated, info = env.step(action)
        record = env.unwrapped.world.export()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2) + "\n")
    print("Grade:")
    print(json.dumps(record["grade"], indent=2))
    print("First journal posting (amount_minor is integer cents):")
    print(json.dumps(record["journals"][0], sort_keys=True))
    print(f"Full episode and journal: {args.output}")
    print(f"Replay: sable-company replay {args.output}")
    print("Benchmark cards (from the repository root):")
    for name in (
        "transactional-integrity",
        "liquidity-delayed-obligation",
        "multi-business-operating-output",
    ):
        print(f"  environments/enterprise/benchmarks/{name}.md")


if __name__ == "__main__":
    main()
