"""Standalone CLI for the Sable Harbor TPA / SOC evaluation suite."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from .controls import CONTROLS, tsc_coverage_summary
from .gym_env import (
    TPA_VERSION,
    TPAExaminationEpisode,
    evaluate_tpa_policy,
    masked_random_auditor_action,
    reference_auditor_action,
    replay_tpa,
)
from .scenarios import SUITES, TPAScenarioConfig


def _write(value: object, path: Path | None) -> None:
    text = json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    else:
        print(text, end="")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="SABLE HARBOR TPA / SOC evaluation suite CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("catalog", help="Print available TPA suites, controls, and TSC coverage")

    run_p = sub.add_parser("run", help="Run one TPA examination episode and export its trace")
    run_p.add_argument("--suite", choices=sorted(SUITES), default="processing_integrity")
    run_p.add_argument("--variant", choices=("clean", "messy", "CLEAN", "MESSY"), default="CLEAN")
    run_p.add_argument("--seed", type=int, default=42)
    run_p.add_argument("--periods", type=int, default=3)
    run_p.add_argument("--mode", choices=("auditor", "dual"), default="auditor")
    run_p.add_argument(
        "--client-mode", choices=("COOPERATIVE", "DELAYED", "PARTIAL"), default="COOPERATIVE"
    )
    run_p.add_argument(
        "--operating-policy", choices=("reference", "adversarial"), default="reference"
    )
    run_p.add_argument("--mask-mode", choices=("full", "role_only", "none"), default="full")
    run_p.add_argument("--policy", choices=("reference", "masked_random"), default="reference")
    run_p.add_argument("--output", type=Path)

    replay_p = sub.add_parser("replay", help="Re-execute and verify a saved TPA trace JSON")
    replay_p.add_argument("trace", type=Path)

    report_p = sub.add_parser("report", help="Extract the structured SOC JSON report from a trace")
    report_p.add_argument("trace", type=Path)
    report_p.add_argument("--output", type=Path)

    eval_p = sub.add_parser("evaluate", help="Evaluate a policy across seeded TPA episodes")
    eval_p.add_argument("--suite", choices=sorted(SUITES), default="processing_integrity")
    eval_p.add_argument("--variant", choices=("clean", "messy", "CLEAN", "MESSY"), default="CLEAN")
    eval_p.add_argument("--policy", choices=("reference", "masked_random"), default="reference")
    eval_p.add_argument("--start-seed", type=int, default=5000)
    eval_p.add_argument("--episodes", type=int, default=10)
    eval_p.add_argument("--periods", type=int, default=3)
    eval_p.add_argument("--mode", choices=("auditor", "dual"), default="auditor")
    eval_p.add_argument(
        "--client-mode", choices=("COOPERATIVE", "DELAYED", "PARTIAL"), default="COOPERATIVE"
    )
    eval_p.add_argument(
        "--operating-policy", choices=("reference", "adversarial"), default="reference"
    )
    eval_p.add_argument("--mask-mode", choices=("full", "role_only", "none"), default="full")
    eval_p.add_argument("--output", type=Path)

    args = parser.parse_args(argv)
    try:
        if args.command == "catalog":
            _write(
                {
                    "version": TPA_VERSION,
                    "suites": {k: list(v) for k, v in SUITES.items()},
                    "controls": {k: v.to_dict() for k, v in CONTROLS.items()},
                    "tsc_coverage": tsc_coverage_summary(),
                    "license": "Apache-2.0",
                    "classification": "SCENARIO_NOT_COMPANY_CANON",
                },
                None,
            )
        elif args.command == "run":
            cfg = TPAScenarioConfig(
                suite_name=args.suite,
                variant=args.variant.upper(),
                seed=args.seed,
                periods=args.periods,
                mode=args.mode,
                client_mode=args.client_mode,
                operating_policy=args.operating_policy,
                mask_mode=args.mask_mode,
            )
            ep = TPAExaminationEpisode(cfg)
            rng = random.Random(f"sable-tpa-run:{args.suite}:{args.variant}:{args.seed}")
            while not ep.terminated:
                obs = ep.observation()
                act = (
                    reference_auditor_action(obs)
                    if args.policy == "reference"
                    else masked_random_auditor_action(obs, rng)
                )
                ep.step(act)
            _write(ep.export(), args.output)
        elif args.command == "replay":
            record = json.loads(args.trace.read_text())
            ep = replay_tpa(record)
            _write(
                {
                    "matches": True,
                    "head": ep.head,
                    "grade": ep.grade(),
                },
                None,
            )
        elif args.command == "report":
            record = json.loads(args.trace.read_text())
            ep = replay_tpa(record)
            _write(ep.report(), args.output)
        elif args.command == "evaluate":
            result = evaluate_tpa_policy(
                suite_name=args.suite,
                variant=args.variant.upper(),
                policy=args.policy,
                start_seed=args.start_seed,
                episodes=args.episodes,
                periods=args.periods,
                mode=args.mode,
                client_mode=args.client_mode,
                operating_policy=args.operating_policy,
                mask_mode=args.mask_mode,
            )
            _write(result, args.output)
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(2, f"sable-tpa: {exc}\n")


if __name__ == "__main__":
    main()
