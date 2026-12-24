"""Reproducible frozen-protocol benchmark runner for the Sable Harbor TPA / SOC suite.

Evaluates Reference Auditor and Masked-Random baselines across all four TPA
benchmark suites (CLEAN and MESSY variants) with 100% full-trace replay
verification, Wilson 95% intervals, and exact source-module SHA-256 bindings.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import time
from pathlib import Path
from typing import Any

from sable_harbor_env.engine import digest
from sable_harbor_env.learning import interval
from sable_harbor_env.tpa import (
    TPA_VERSION,
    controls,
    evidence,
    grading,
    gym_env,
    injection,
    multiagent,
    procedures,
    report,
    scenarios,
)

TPA_MODULES = (
    controls,
    evidence,
    injection,
    procedures,
    report,
    grading,
    scenarios,
    multiagent,
    gym_env,
)
SUITES_ORDER = (
    "processing_integrity",
    "access_review",
    "config_and_restore",
    "multi_criterion",
)
VARIANTS = ("CLEAN", "MESSY")
POLICIES = ("reference", "masked_random")


def source_hashes() -> dict[str, str]:
    return {
        Path(mod.__file__).name: hashlib.sha256(Path(mod.__file__).read_bytes()).hexdigest()
        for mod in TPA_MODULES
    }


def make_protocol_freeze(
    *,
    start_seed: int = 5000,
    episodes: int = 10,
    periods: int = 3,
    suites: tuple[str, ...] = SUITES_ORDER,
) -> dict[str, Any]:
    body = {
        "protocol_schema": "SH-TPA-PROTOCOL-FREEZE-V1",
        "version": TPA_VERSION,
        "suites": {s: list(scenarios.SUITES[s]) for s in suites},
        "variants": list(VARIANTS),
        "policies": list(POLICIES),
        "start_seed": start_seed,
        "episodes": episodes,
        "periods": periods,
        "default_messy_params": {s: scenarios.DEFAULT_MESSY_PARAMS[s] for s in suites},
        "source_sha256": source_hashes(),
        "classification": "PUBLIC_SYNTHETIC_EVALUATION_PROTOCOL_NOT_COMPANY_CANON",
    }
    return {**body, "sha256": digest(body)}


def verify_freeze(frozen: dict[str, Any]) -> None:
    body = {k: v for k, v in frozen.items() if k != "sha256"}
    if digest(body) != frozen.get("sha256"):
        raise ValueError("TPA protocol freeze SHA-256 mismatch")
    if frozen.get("source_sha256") != source_hashes():
        raise ValueError("TPA source modules differ from frozen protocol")


def run_benchmark(
    *,
    start_seed: int = 5000,
    episodes: int = 10,
    periods: int = 3,
    suites: tuple[str, ...] = SUITES_ORDER,
    frozen: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if frozen is not None:
        verify_freeze(frozen)
        start_seed = frozen["start_seed"]
        episodes = frozen["episodes"]
        periods = frozen["periods"]
        suites = tuple(frozen["suites"].keys())

    started = time.perf_counter()
    before_hashes = source_hashes()
    results: dict[str, dict[str, dict[str, Any]]] = {}

    for suite in suites:
        results[suite] = {}
        for variant in VARIANTS:
            results[suite][variant] = {}
            for policy in POLICIES:
                ev = gym_env.evaluate_tpa_policy(
                    suite_name=suite,
                    variant=variant,
                    policy=policy,
                    start_seed=start_seed,
                    episodes=episodes,
                    periods=periods,
                    verify_replay=True,
                )
                passed = sum(1 for row in ev["episodes_detail"] if row["success"])
                ev["success_interval_95"] = interval(passed, episodes)
                results[suite][variant][policy] = ev

    if source_hashes() != before_hashes:
        raise RuntimeError("TPA source modules changed during benchmark execution")

    elapsed = round(time.perf_counter() - started, 3)
    report_body = {
        "benchmark_schema": "SH-TPA-BENCHMARK-V1",
        "version": TPA_VERSION,
        "python_version": platform.python_version(),
        "protocol_freeze_sha256": frozen["sha256"] if frozen else None,
        "start_seed": start_seed,
        "episodes": episodes,
        "periods": periods,
        "elapsed_seconds": elapsed,
        "source_sha256": before_hashes,
        "results": results,
        "scope_notice": (
            "Synthetic public TPA / SOC evaluation populations. No real-world AICPA "
            "attestation claim, no private Alexandria inputs, and no composite score."
        ),
    }
    return {**report_body, "sha256": digest(report_body)}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-seed", type=int, default=5000)
    parser.add_argument("--episodes", type=int, default=10)
    parser.add_argument("--periods", type=int, default=3)
    parser.add_argument("--write-freeze", type=Path)
    parser.add_argument("--freeze-from", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    if args.write_freeze:
        freeze = make_protocol_freeze(
            start_seed=args.start_seed,
            episodes=args.episodes,
            periods=args.periods,
        )
        args.write_freeze.parent.mkdir(parents=True, exist_ok=True)
        args.write_freeze.write_text(json.dumps(freeze, indent=2, sort_keys=True) + "\n")
        if not args.output:
            return

    frozen = json.loads(args.freeze_from.read_text()) if args.freeze_from else None
    result = run_benchmark(
        start_seed=args.start_seed,
        episodes=args.episodes,
        periods=args.periods,
        frozen=frozen,
    )
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
