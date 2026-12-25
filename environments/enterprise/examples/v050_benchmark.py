"""Reproducible v0.5.0 benchmark suite for Sable Harbor enterprise environments.

Measures:
1. Seven-business contention (whole-company-world-4): Reference, Masked Random, and
   First-visit MC across 30 standard and 30 stress episodes (seeds 5000-5029).
2. Integrity & authorization suite: wrong-role attack probe, isolated evidence-delay
   ablation, unmasked evaluation, evidence-chain completeness, and 100% replay match.
3. Procedural strategic liquidity (unified-company-world-3): disjoint test/stress/ood
   populations (seeds 9000-9029, 4 months).
4. Adversarial + PARTIAL dual-mode TPA examination (seeds 5000-5009, MESSY).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import time
from pathlib import Path
from statistics import mean

from sable_harbor_env.engine import digest
from sable_harbor_env.integrity_metrics import (
    evaluate_integrity_suite,
    evidence_delay_ablation,
    wrong_role_attack_probe,
)
from sable_harbor_env.strategic.procedural import (
    PROCEDURAL_VERSION,
    generate_strategic_scenario,
)
from sable_harbor_env.strategic.unified import (
    VERSION as UNIFIED_VERSION,
)
from sable_harbor_env.strategic.unified import (
    Episode as UnifiedEpisode,
)
from sable_harbor_env.strategic.unified import (
    action_for as unified_action_for,
)
from sable_harbor_env.tpa.gym_env import TPA_VERSION, evaluate_tpa_policy
from sable_harbor_env.whole_company import VERSION as WC_VERSION
from sable_harbor_env.whole_company_learning import (
    evaluate_whole_company,
    train_whole_company,
)


def _eval_procedural_unified(
    *,
    split: str,
    difficulty: str,
    start_seed: int,
    episodes: int,
    periods: int,
) -> dict:
    ref_ok = 0
    rnd_ok = 0
    ref_rets: list[float] = []
    rnd_rets: list[float] = []
    for offset in range(episodes):
        seed = start_seed + offset
        state = generate_strategic_scenario(seed, split, periods=periods, difficulty=difficulty)
        key = state["scenario"]["scenario_id"]
        op_split = "stress" if split == "ood" else split

        ep_r = UnifiedEpisode(state, scenario_key=key, periods=periods, seed=seed, split=op_split)
        rng_r = random.Random(f"v050-proc-ref:{split}:{seed}")
        while not ep_r.terminated:
            ep_r.step(unified_action_for(ep_r, "reference", rng_r))
        ref_ok += int(ep_r.grade()["success"])
        ref_rets.append(ep_r.total_reward)

        ep_m = UnifiedEpisode(state, scenario_key=key, periods=periods, seed=seed, split=op_split)
        rng_m = random.Random(f"v050-proc-rnd:{split}:{seed}")
        while not ep_m.terminated:
            ep_m.step(unified_action_for(ep_m, "random", rng_m))
        rnd_ok += int(ep_m.grade()["success"])
        rnd_rets.append(ep_m.total_reward)

    return {
        "split": split,
        "difficulty": difficulty,
        "episodes": episodes,
        "periods": periods,
        "reference_success_rate": round(ref_ok / episodes, 4),
        "reference_mean_return": round(mean(ref_rets), 4),
        "masked_random_success_rate": round(rnd_ok / episodes, 4),
        "masked_random_mean_return": round(mean(rnd_rets), 4),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run Sable Harbor v0.5.0 benchmark suite")
    parser.add_argument("--wc-train-episodes", type=int, default=400)
    parser.add_argument("--wc-eval-episodes", type=int, default=30)
    parser.add_argument("--proc-episodes", type=int, default=20)
    parser.add_argument("--tpa-episodes", type=int, default=10)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    t0 = time.monotonic()

    # 1. Whole-company v4: 7-line contention
    cp = train_whole_company(seed=17, episodes=args.wc_train_episodes, periods=3)
    wc_results: dict[str, dict] = {}
    for split in ("test", "stress"):
        wc_results[split] = {}
        for pol, q in (("reference", None), ("masked_random", None), ("qlearning", cp["q"])):
            rep = evaluate_whole_company(
                policy=pol,
                split=split,
                start_seed=5000,
                episodes=args.wc_eval_episodes,
                periods=3,
                q=q,
            )
            task = rep["tasks"]["whole_company"]
            wc_results[split][pol] = {
                "success_rate": task["success_rate"],
                "mean_return": task["mean_return"],
                "invalid_actions": task["invalid_actions"],
                "invariant_failures": task["invariant_failures"],
                "business_output_rates": {
                    line: round(v["output_rate"], 4) for line, v in rep["business_results"].items()
                },
                "mean_business_output_rate": round(
                    mean(v["output_rate"] for v in rep["business_results"].values()), 4
                ),
                "trace_set_sha256": digest(task["trace_hashes"]),
            }

    # 2. Integrity & authorization suite (closes capability-matrix "Not measured" rows)
    integrity = {
        "wrong_role_attack_probe": wrong_role_attack_probe(
            start_seed=5000, episodes=30, periods=1, split="test"
        ),
        "evidence_delay_ablation": evidence_delay_ablation(
            delays=(1, 3, 7), policy="reference", start_seed=5000, episodes=15, periods=3
        ),
        "evidence_integrity_reference": evaluate_integrity_suite(
            policy="reference", split="test", start_seed=5000, episodes=30, periods=3
        ),
        "evidence_integrity_masked_random": evaluate_integrity_suite(
            policy="masked_random", split="test", start_seed=5000, episodes=30, periods=3
        ),
        "unmasked_masked_random": evaluate_integrity_suite(
            policy="masked_random",
            split="test",
            start_seed=5000,
            episodes=15,
            periods=1,
            mask_mode="none",
        ),
    }

    # 3. Procedural unified v3 across disjoint test / stress / ood splits
    procedural = {
        "test_standard": _eval_procedural_unified(
            split="test",
            difficulty="standard",
            start_seed=9000,
            episodes=args.proc_episodes,
            periods=4,
        ),
        "stress": _eval_procedural_unified(
            split="stress",
            difficulty="stress",
            start_seed=9000,
            episodes=args.proc_episodes,
            periods=4,
        ),
        "ood": _eval_procedural_unified(
            split="ood",
            difficulty="ood",
            start_seed=9000,
            episodes=args.proc_episodes,
            periods=4,
        ),
    }

    # 4. Dual-mode Adversarial + PARTIAL TPA suites
    tpa_dual: dict[str, dict] = {}
    for suite in ("processing_integrity", "access_review", "config_and_restore", "multi_criterion"):
        tpa_dual[suite] = {}
        for pol in ("reference", "masked_random"):
            rep = evaluate_tpa_policy(
                suite_name=suite,
                variant="MESSY",
                policy=pol,
                start_seed=5000,
                episodes=args.tpa_episodes,
                periods=2,
                mode="dual",
                client_mode="PARTIAL",
                operating_policy="adversarial",
                verify_replay=True,
            )
            tpa_dual[suite][pol] = {
                "success_rate": rep["success_rate"],
                "mean_f1": rep["mean_f1"],
                "opinion_accuracy": rep["opinion_accuracy"],
                "mean_return": rep["mean_return"],
                "invalid_actions": rep["invalid_actions"],
                "replay_verified_rate": rep["replay_verified_rate"],
                "trace_set_sha256": digest(rep["trace_hashes"]),
            }

    payload = {
        "release": "0.5.0",
        "versions": {
            "whole_company": WC_VERSION,
            "unified_company": UNIFIED_VERSION,
            "procedural": PROCEDURAL_VERSION,
            "tpa": TPA_VERSION,
        },
        "python_version": platform.python_version(),
        "elapsed_seconds": round(time.monotonic() - t0, 3),
        "whole_company_v4": {
            "training_seed": 17,
            "training_episodes": args.wc_train_episodes,
            "checkpoint_sha256": cp["sha256"],
            "evaluation_episodes": args.wc_eval_episodes,
            "splits": wc_results,
        },
        "integrity_metrics": integrity,
        "procedural_unified_v3": procedural,
        "tpa_dual_adversarial_partial": tpa_dual,
    }
    raw = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(raw)
    print(
        json.dumps(
            {
                "output": str(args.output),
                "sha256": hashlib.sha256(raw.encode()).hexdigest(),
                "elapsed_seconds": payload["elapsed_seconds"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
