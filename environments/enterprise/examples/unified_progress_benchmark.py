"""Freeze and evaluate an opt-in tie policy against the same learned checkpoint.

Development: seed-17 training, operating seeds 7000–7009. Final: training seeds
0/17/42, unchanged published operating seeds 9000–9029. No training uses these
operating evaluation seeds. Final requires a source/configuration freeze.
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

from sable_harbor_env.strategic import progress_policy as P
from sable_harbor_env.strategic import unified as U

CONFIG = {
    "method": "first_visit_mc",
    "episodes": 200,
    "periods": 4,
    "training_seeds": [0, 17, 42],
    "policies": ["qlearning", P.VERSION],
}
RESERVED = set(range(5000, 5030)) | set(range(7000, 7010)) | set(range(9000, 9030))


def identity():
    return {
        **B.run_identity(U.unified_example()),
        "progress_policy_sha256": hashlib.sha256(Path(P.__file__).read_bytes()).hexdigest(),
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def training_seeds(seed):
    values = [
        random.Random(f"{U.VERSION}:{seed}:{i}").randrange(2**31) for i in range(CONFIG["episodes"])
    ]
    if RESERVED.intersection(values):
        raise ValueError("training collided with a reserved operating evaluation seed")
    return values


def save_json(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(body, indent=2, allow_nan=False) + "\n").encode()
    if path.suffix == ".gz":
        payload = gzip.compress(payload, mtime=0)
    if path.exists() and path.read_bytes() != payload:
        raise ValueError(f"refusing to replace different evidence: {path}")
    path.write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def evaluate(body, checkpoint, *, policy, start_seed, episodes, split, artifacts):
    U.validate_checkpoint(checkpoint, body)
    rows = []
    for seed in range(start_seed, start_seed + episodes):
        world = U.Episode(body, periods=4, seed=seed, split=split)
        if world.binding != checkpoint["binding"]:
            raise ValueError("checkpoint/evaluation binding mismatch")
        rng = random.Random(f"{U.VERSION}:evaluation:{seed}")
        unseen = Counter({"decisions": 0, "operations": 0})
        while not world.terminated:
            obs = world.observation()
            unseen[world.phase] += int(U.qkey(obs) not in checkpoint["q"])
            action = (
                P.action_for(obs, rng, checkpoint["q"])
                if policy == P.VERSION
                else U.action_for(world, "qlearning", rng, checkpoint["q"])
            )
            world.step(action)
        record, grade = world.export(), world.grade()
        replay = U.replay(body, record)
        filename = f"journals/{policy}-train{checkpoint['training_seed']}-{split}-{seed}.json.gz"
        journal_sha = save_json(artifacts / filename, record)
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
                "proposals_selected": [world.candidates[i].event_id for i in world.selected],
                "trace_sha256": world.head,
                "journal_file": filename,
                "journal_file_sha256": journal_sha,
                "replay_verified": replay["verified"],
            }
        )
    return {
        "episodes": rows,
        "aggregate": {
            "episodes": episodes,
            "successes": sum(r["success"] for r in rows),
            "mean_return": mean(r["return"] for r in rows),
            "mean_steps": mean(r["steps"] for r in rows),
            "invalid_actions": sum(r["invalid_actions"] for r in rows),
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


def freeze(diagnostic, note):
    if diagnostic["mode"] != "development" or diagnostic["configuration"] != CONFIG:
        raise ValueError("freeze requires matching development evidence")
    source = identity()
    if diagnostic["identity"] != source:
        raise ValueError("source changed after development")
    body = {
        "format": "unified-progress-freeze-1",
        "created_utc": datetime.now(UTC).isoformat(),
        "configuration": CONFIG,
        "identity": source,
        "population": B.population("final"),
        "selection_note": note,
        "development_report_sha256": U.E.digest(diagnostic),
        "development_q_sha256": diagnostic["training"][0]["q_sha256"],
    }
    return {**body, "sha256": U.E.digest(body)}


def run(mode, artifacts, frozen=None):
    source, started = identity(), time.perf_counter()
    if mode == "final" and (
        not frozen
        or frozen.get("format") != "unified-progress-freeze-1"
        or frozen.get("configuration") != CONFIG
        or frozen.get("identity") != source
        or frozen.get("population") != B.population("final")
        or frozen.get("sha256") != U.E.digest({k: v for k, v in frozen.items() if k != "sha256"})
    ):
        raise ValueError("final evaluation requires the unchanged frozen source and configuration")
    population = B.population("final" if mode == "final" else "validation")
    body, training, paired = U.unified_example(), [], []
    seeds = CONFIG["training_seeds"] if mode == "final" else [17]
    for seed in seeds:
        generated = training_seeds(seed)
        checkpoint = B.train_checkpoint(
            body, method=CONFIG["method"], seed=seed, episodes=CONFIG["episodes"]
        )
        q_hash = U.E.digest(checkpoint["q"])
        if frozen and seed == 17 and q_hash != frozen["development_q_sha256"]:
            raise ValueError("development Q table did not reproduce")
        if identity() != source:
            raise ValueError("source changed during training")
        filename = f"first_visit_mc-seed{seed}-episodes200.json.gz"
        entry = {
            "seed": seed,
            "q_sha256": q_hash,
            "checkpoint_file": filename,
            "checkpoint_file_sha256": save_json(artifacts / filename, checkpoint),
            "training_operating_seeds": generated,
            "reserved_seed_overlap": sorted(RESERVED.intersection(generated)),
            "evaluations": {},
        }
        print(json.dumps({"trained": seed, "q_sha256": q_hash}), flush=True)
        for split in population["splits"]:
            reports = {
                policy: evaluate(
                    body,
                    checkpoint,
                    policy=policy,
                    start_seed=population["start_seed"],
                    episodes=population["episodes"],
                    split=split,
                    artifacts=artifacts,
                )
                for policy in CONFIG["policies"]
            }
            entry["evaluations"][split] = reports
            paired.append(
                {
                    "training_seed": seed,
                    "split": split,
                    **B.paired_deltas(reports["qlearning"], reports[P.VERSION]),
                }
            )
            print(
                json.dumps(
                    {
                        "training_seed": seed,
                        "split": split,
                        "results": {p: r["aggregate"] for p, r in reports.items()},
                    }
                ),
                flush=True,
            )
        training.append(entry)
    if source != identity():
        raise ValueError("source changed during evaluation")
    return {
        "format": "unified-progress-benchmark-1",
        "mode": mode,
        "started_utc": datetime.now(UTC).isoformat(),
        "python": platform.python_version(),
        "configuration": CONFIG,
        "identity": source,
        "population": population,
        "freeze_sha256": frozen["sha256"] if frozen else None,
        "training": training,
        "paired_comparisons": paired,
        "duration_seconds": round(time.perf_counter() - started, 3),
        "scope": "Same MC checkpoint and public population; only tie policy differs. "
        "Published seeds are regression populations, not a fresh independent holdout. "
        "No reference fallback, significance, strategic transfer or enterprise claim. "
        "Private Alexandria interventions are separate from this public comparison.",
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
        report = freeze(json.loads(args.development_report.read_text()), args.selection_note)
    else:
        if not args.artifacts:
            parser.error("evaluation requires --artifacts for checkpoints and replayed journals")
        report = run(
            args.mode,
            args.artifacts,
            json.loads(args.freeze_from.read_text()) if args.freeze_from else None,
        )
    save_json(args.output, report)


if __name__ == "__main__":
    main()
