"""Select on new development cases, freeze, then evaluate untouched operating cases.

Original first-visit MC versus pooled strategic-decision MC. Both use the original
training RNG seeds, 200-episode budget, observation/reward/mask and demonstrations.
No previously published operating evaluation case is used in this experiment.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import platform
import random
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

import unified_policy_benchmark as B

from sable_harbor_env.strategic import pooled_mc as P
from sable_harbor_env.strategic import unified as U

METHODS = ("first_visit_mc", P.METHOD)
CONFIG = {
    "methods": list(METHODS),
    "training_seeds": [0, 17, 42],
    "episodes": 200,
    "periods": 4,
    "baseline_method": "first_visit_mc",
}
POPULATIONS = {
    "development": {"start_seed": 1600000000, "episodes": 10, "splits": ["validation", "stress"]},
    "final": {"start_seed": 1800000000, "episodes": 30, "splits": ["test", "stress"]},
}
RESERVED = (
    set(range(5000, 5030))
    | set(range(7000, 7010))
    | set(range(9000, 9030))
    | {
        seed
        for pop in POPULATIONS.values()
        for seed in range(pop["start_seed"], pop["start_seed"] + pop["episodes"])
    }
)


def digest_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def identity():
    return {
        **B.run_identity(U.unified_example()),
        "pooled_mc_sha256": digest_file(P.__file__),
        "runner_sha256": digest_file(__file__),
    }


def save(path, body):
    raw = (json.dumps(body, indent=2, allow_nan=False) + "\n").encode()
    if path.suffix == ".gz":
        raw = gzip.compress(raw, mtime=0)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() != raw:
        raise ValueError(f"refusing to overwrite different evidence: {path}")
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def operating_training_seeds(seed):
    seeds = [
        random.Random(f"{U.VERSION}:{seed}:{i}").randrange(2**31) for i in range(CONFIG["episodes"])
    ]
    if RESERVED.intersection(seeds):
        raise ValueError("training seed generator intersects a reserved evaluation case")
    return seeds


def evaluate(body, method, checkpoint, split, population, artifacts):
    if checkpoint is not None:
        validator = P.validate_checkpoint if method == P.METHOD else U.validate_checkpoint
        checkpoint = validator(checkpoint, body)
    rows = []
    training_seed = checkpoint["training_seed"] if checkpoint else "baseline"
    for seed in range(population["start_seed"], population["start_seed"] + population["episodes"]):
        world = U.Episode(body, seed=seed, split=split, periods=4)
        rng = random.Random(f"{U.VERSION}:evaluation:{seed}")
        unseen = Counter({"decisions": 0, "operations": 0})
        if checkpoint is not None and world.binding != checkpoint["binding"]:
            raise ValueError("checkpoint and evaluation source differ")
        while not world.terminated:
            obs = world.observation()
            if checkpoint is not None:
                state_key = P.key(obs) if method == P.METHOD else U.qkey(obs)
                unseen[world.phase] += int(state_key not in checkpoint["q"])
                action = (
                    P.action_for(obs, rng, checkpoint["q"])
                    if method == P.METHOD
                    else U.action_for(world, "qlearning", rng, checkpoint["q"])
                )
            else:
                action = U.action_for(world, method, rng)
            world.step(action)
        record, grade = world.export(), world.grade()
        replay = U.replay(body, record)
        filename = f"journals/{method}-train{training_seed}-{split}-{seed}.json.gz"
        rows.append(
            {
                "seed": seed,
                "split": split,
                "success": grade["success"],
                "return": world.total_reward,
                "closing_cash_usd": grade["cash"],
                "steps": len(world.steps),
                "invalid_actions": grade["invalid_actions"],
                "unseen_by_phase": dict(unseen),
                "grade": grade,
                "selected_proposals": [world.candidates[i].event_id for i in world.selected],
                "trace_sha256": world.head,
                "journal_file": filename,
                "journal_file_sha256": save(artifacts / filename, record),
                "replay_verified": replay["verified"],
            }
        )
    return {
        "episodes": rows,
        "aggregate": {
            "episodes": len(rows),
            "successes": sum(r["success"] for r in rows),
            "mean_return": mean(r["return"] for r in rows),
            "mean_steps": mean(r["steps"] for r in rows),
            "invalid_actions": sum(r["invalid_actions"] for r in rows),
            "unseen_decisions": sum(r["unseen_by_phase"]["decisions"] for r in rows),
            "unseen_operations": sum(r["unseen_by_phase"]["operations"] for r in rows),
            "proposal_selections": sum(len(r["selected_proposals"]) for r in rows),
            "failures": dict(Counter(r["grade"]["failure"] for r in rows if r["grade"]["failure"])),
            "strategic_invariant_failures": sum(
                len(r["grade"]["strategic_invariant_failures"]) for r in rows
            ),
            "operating_invariant_failures": sum(
                not all(r["grade"]["operating"]["invariants"].values()) for r in rows
            ),
            "reconciliation_failures": sum(
                not r["grade"]["cash_reconciled"]
                or not all(r["grade"]["subledger_reconciled"].values())
                for r in rows
            ),
            "journals_replayed": sum(r["replay_verified"] for r in rows),
        },
    }


def make_freeze(development, selection_note):
    if (
        development.get("mode") != "development"
        or development.get("configuration") != CONFIG
        or development.get("population") != POPULATIONS["development"]
        or development.get("identity") != identity()
        or [(r["method"], r["seed"]) for r in development["training"]]
        != [(method, 17) for method in METHODS]
    ):
        raise ValueError("freeze requires exact current development evidence")
    if not selection_note.strip():
        raise ValueError("candidate selection must be disclosed")
    body = {
        "format": "unified-state-pool-freeze-1",
        "created_utc": datetime.now(UTC).isoformat(),
        "identity": identity(),
        "configuration": CONFIG,
        "populations": POPULATIONS,
        "selection_note": selection_note,
        "development_report_sha256": U.E.digest(development),
        "diagnostics": [
            {"method": r["method"], "seed": r["seed"], "q_sha256": r["q_sha256"]}
            for r in development["training"]
        ],
    }
    return {**body, "sha256": U.E.digest(body)}


def check_freeze(frozen):
    if (
        not frozen
        or frozen.get("format") != "unified-state-pool-freeze-1"
        or frozen.get("configuration") != CONFIG
        or frozen.get("identity") != identity()
        or frozen.get("populations") != POPULATIONS
        or frozen.get("sha256") != U.E.digest({k: v for k, v in frozen.items() if k != "sha256"})
        or [(r["method"], r["seed"]) for r in frozen.get("diagnostics", [])]
        != [(method, 17) for method in METHODS]
    ):
        raise ValueError(
            "final evaluation requires the unchanged source and complete frozen protocol"
        )


def run(mode, artifacts, frozen=None):
    started_utc, started, source = datetime.now(UTC).isoformat(), time.perf_counter(), identity()
    if mode not in POPULATIONS:
        raise ValueError("unknown evaluation mode")
    if mode == "final":
        check_freeze(frozen)
    elif frozen is not None:
        raise ValueError("development must not use a final freeze")
    body, training, checkpoints = U.unified_example(), [], {}
    seeds = CONFIG["training_seeds"] if mode == "final" else [17]
    population = POPULATIONS[mode]
    # Train and verify EVERY checkpoint before observing ANY evaluation case.
    for method in METHODS:
        for seed in seeds:
            actual_seeds = operating_training_seeds(seed)
            checkpoint = (
                P.train(body, seed=seed, episodes=200, periods=4)
                if method == P.METHOD
                else B.train_checkpoint(body, method=method, seed=seed, episodes=200)
            )
            validator = P.validate_checkpoint if method == P.METHOD else U.validate_checkpoint
            checkpoint = validator(checkpoint, body)
            checkpoints[method, seed] = checkpoint
            filename = f"{method}-seed{seed}-episodes200.json.gz"
            training.append(
                {
                    "method": method,
                    "seed": seed,
                    "q_sha256": U.E.digest(checkpoint["q"]),
                    "learned_states": len(checkpoint["q"]),
                    "checkpoint_file": filename,
                    "checkpoint_file_sha256": save(artifacts / filename, checkpoint),
                    "training_operating_seeds": actual_seeds,
                    "reserved_seed_overlap": [],
                    "evaluations": {},
                }
            )
            print(json.dumps({"trained": method, "seed": seed}), flush=True)
    if frozen:
        for diagnostic in frozen["diagnostics"]:
            cp = checkpoints[diagnostic["method"], diagnostic["seed"]]
            if U.E.digest(cp["q"]) != diagnostic["q_sha256"]:
                raise ValueError(
                    "development checkpoint did not reproduce; no final cases evaluated"
                )
    if identity() != source:
        raise ValueError("source changed before evaluation")
    preflight = {
        "verified_utc": datetime.now(UTC).isoformat(),
        "checkpoints_verified_before_evaluation": len(checkpoints),
        "diagnostics_verified": len(frozen["diagnostics"]) if frozen else 0,
    }
    for row in training:
        for split in population["splits"]:
            result = evaluate(
                body,
                row["method"],
                checkpoints[row["method"], row["seed"]],
                split,
                population,
                artifacts,
            )
            row["evaluations"][split] = result
            print(
                json.dumps(
                    {
                        "method": row["method"],
                        "seed": row["seed"],
                        "split": split,
                        "aggregate": result["aggregate"],
                    }
                ),
                flush=True,
            )
    baselines = {
        split: {
            policy: evaluate(body, policy, None, split, population, artifacts)
            for policy in ("reference", "random")
        }
        for split in population["splits"]
    }
    by_run = {(r["method"], r["seed"]): r for r in training}
    paired = [
        {
            "training_seed": seed,
            "split": split,
            **B.paired_deltas(
                by_run[METHODS[0], seed]["evaluations"][split],
                by_run[METHODS[1], seed]["evaluations"][split],
            ),
        }
        for seed in seeds
        for split in population["splits"]
    ]
    if identity() != source:
        raise ValueError("source changed during evaluation")
    return {
        "format": "unified-state-pool-benchmark-1",
        "mode": mode,
        "started_utc": started_utc,
        "finished_utc": datetime.now(UTC).isoformat(),
        "python": platform.python_version(),
        "configuration": CONFIG,
        "identity": source,
        "population": population,
        "preflight": preflight,
        "freeze_sha256": frozen["sha256"] if frozen else None,
        "training": training,
        "baselines": baselines,
        "paired_comparisons": paired,
        "duration_seconds": round(time.perf_counter() - started, 3),
        "scope": "Fresh synthetic operating holdout, with the same authored strategic input. "
        "Training RNG seeds are not operating evaluation seeds. All policies share cases; "
        "three training seeds do not provide three independent evaluation populations. "
        "No reference fallback, strategic generalization or enterprise-transfer claim.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("development", "freeze", "final"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--development-report", type=Path)
    parser.add_argument("--selection-note")
    parser.add_argument("--freeze-from", type=Path)
    args = parser.parse_args()
    if args.mode == "freeze":
        if not args.development_report or not args.selection_note:
            parser.error("freeze requires --development-report and --selection-note")
        result = make_freeze(json.loads(args.development_report.read_text()), args.selection_note)
    else:
        if not args.artifacts:
            parser.error("evaluation requires --artifacts")
        result = run(
            args.mode,
            args.artifacts,
            json.loads(args.freeze_from.read_text()) if args.freeze_from else None,
        )
    save(args.output, result)


if __name__ == "__main__":
    main()
