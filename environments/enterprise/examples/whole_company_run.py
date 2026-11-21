"""Run the experimental whole-company reference policy; no network dependencies."""

import argparse
import json
from pathlib import Path

from sable_harbor_env.whole_company import WholeCompanyWorld, reference_action, replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--periods", type=int, default=3)
    parser.add_argument(
        "--split", choices=("train", "validation", "test", "stress"), default="test"
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    world = WholeCompanyWorld(args.seed, args.split, args.periods)
    while not world.terminated:
        world.step(reference_action(world.observation()))
    record = world.export()
    replay(record)
    args.output.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record["grade"], indent=2))


if __name__ == "__main__":
    main()
