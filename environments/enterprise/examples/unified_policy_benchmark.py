"""Compare unified learners on matched populations without changing evaluation policy.

Validation uses operating seeds 7000–7009. Final evaluation uses seeds 9000–9029
only after an explicit source/configuration freeze. Diagnostic checkpoint Q hashes
are reproduced before final evaluation; other training seeds need no tuning run.
All amounts labeled cash are USD. Strategic proposals remain the authored input.

Freeze without training or evaluation (repeat --diagnostic-checkpoint as needed):
  python examples/unified_policy_benchmark.py --mode freeze --output freeze.json
    --methods online_q first_visit_mc --baseline-method online_q --episodes 200
    --diagnostic-checkpoint first_visit_mc=/path/to/seed17.json
    --selection-note "Candidate selected using training seed 17, validation only."
Then run the frozen comparison once:
  python examples/unified_policy_benchmark.py --mode final --freeze-from freeze.json
    --output results.json --checkpoint-dir checkpoints --episodes 200
    --methods online_q first_visit_mc --baseline-method online_q
Join each illustrated command's lines when invoking it. --mode validation runs
the same comparison on the development population and never uses final seeds.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import platform
import random
import re
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from sable_harbor_env.learning import interval
from sable_harbor_env.strategic import unified as U

FORMAT = "sable-unified-policy-benchmark-1"
FREEZE_FORMAT = "sable-unified-policy-freeze-1"
PERIODS = 4
TRAINING_SEEDS = (0, 17, 42)
SOURCE_MODULES = (
    "engine",
    "learning",
    "whole_company",
    "whole_company_learning",
    "strategic.engine",
    "strategic.ledger",
    "strategic.schema",
    "strategic.rl",
    "strategic.example",
    "strategic.unified",
    "strategic.integration_transitions",
)


def source_hashes():
    return {
        name: hashlib.sha256(
            Path(importlib.import_module("sable_harbor_env." + name).__file__).read_bytes()
        ).hexdigest()
        for name in SOURCE_MODULES
    }


def population(mode):
    if mode == "validation":
        return {"start_seed": 7000, "episodes": 10, "splits": ["validation", "stress"]}
    if mode == "final":
        return {"start_seed": 9000, "episodes": 30, "splits": ["test", "stress"]}
    raise ValueError("mode must be validation or final")


def configuration(methods, baseline_method, episodes):
    if (
        len(methods) < 2
        or len(set(methods)) != len(methods)
        or baseline_method not in methods
        or any(not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", method) for method in methods)
    ):
        raise ValueError("provide distinct learner methods including the baseline method")
    if type(episodes) is not int or not 1 <= episodes <= 20000:
        raise ValueError("training budget must contain 1–20000 episodes per method and seed")
    return {
        "methods": list(methods),
        "baseline_method": baseline_method,
        "training_episodes": episodes,
        "training_seeds": list(TRAINING_SEEDS),
        "periods": PERIODS,
    }


def train_checkpoint(body, *, method, seed, episodes):
    """Use the runtime's continuation API; do not maintain a second learner."""
    checkpoint = None
    remaining = episodes
    while remaining:
        batch = min(200, remaining)
        checkpoint = U.train(
            body,
            seed=seed,
            episodes=batch,
            periods=PERIODS,
            checkpoint=checkpoint,
            method=method,
        )
        remaining -= batch
    if (
        checkpoint["training_episodes"] != episodes
        or checkpoint["training_seed"] != seed
        or checkpoint.get("method") != method
    ):
        raise ValueError("runtime returned a mismatched training method, seed or budget")
    return checkpoint


def checkpoint_artifact(checkpoint, directory, *, method, seed, episodes):
    payload_hash = U.E.digest({key: value for key, value in checkpoint.items() if key != "sha256"})
    if checkpoint["sha256"] != payload_hash:
        raise ValueError("runtime checkpoint canonical payload hash mismatch")
    data = (json.dumps(checkpoint, indent=2, allow_nan=False) + "\n").encode()
    filename = f"{method}-seed{seed}-episodes{episodes}.json"
    if directory is not None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / filename
        if target.exists() and target.read_bytes() != data:
            raise ValueError(f"refusing to overwrite a different checkpoint: {target}")
        target.write_bytes(data)
    return {
        "checkpoint_sha256": payload_hash,
        "checkpoint_payload_sha256": payload_hash,
        "checkpoint_file_sha256": hashlib.sha256(data).hexdigest(),
        "checkpoint_file": filename if directory is not None else None,
        "q_sha256": U.E.digest(checkpoint["q"]),
    }


def evaluate_policy(body, policy, *, start_seed, episodes, split, checkpoint=None):
    """Retain diagnostics while using the runtime's unchanged action selector."""
    if policy == "qlearning" and checkpoint is None:
        raise ValueError("learned evaluation requires a checkpoint")
    if checkpoint is not None:
        checkpoint = U.validate_checkpoint(checkpoint, body)
    rows = []
    for seed in range(start_seed, start_seed + episodes):
        world = U.Episode(body, periods=PERIODS, seed=seed, split=split)
        if checkpoint is not None and checkpoint["binding"] != world.binding:
            raise ValueError("policy and evaluation binding mismatch")
        rng = random.Random(f"{U.VERSION}:evaluation:{seed}")
        unseen = Counter({"decisions": 0, "operations": 0})
        zero_rows = tied_best = 0
        decisions = []
        q = checkpoint["q"] if checkpoint is not None else None
        while not world.terminated:
            observation, options = world.observation(), world.available()
            if policy == "qlearning":
                key = U.qkey(observation)
                unseen[world.phase] += int(key not in q)
                values = q.get(key)
                legal_values = [values[action] if values else 0.0 for action in options]
                zero_rows += int(all(value == 0 for value in legal_values))
                tied_best += int(legal_values.count(max(legal_values)) > 1)
            action = U.action_for(world, policy, rng, q)
            if world.phase == "decisions":
                decisions.append(
                    {
                        "month": world.month,
                        "available_proposals": [p["event_id"] for p in observation["proposals"]],
                        "action": action,
                        "selected_proposal": (
                            world.candidates[action - U.BEGIN - 1].event_id
                            if action > U.BEGIN
                            else None
                        ),
                    }
                )
            world.step(action)
        grade = world.grade()
        rows.append(
            {
                "seed": seed,
                "split": split,
                "success": grade["success"],
                "return": world.total_reward,
                "closing_cash_usd": grade["cash"],
                "cash_by_book_usd": {book: world._cash(book) / 100 for book in U.W.BOOKS},
                "invalid_actions": grade["invalid_actions"],
                "steps": len(world.steps),
                "operating_steps": world.operating.tick,
                "periods_closed": grade["periods_closed"],
                "failure": grade["failure"],
                "proposals_selected": [world.candidates[i].event_id for i in world.selected],
                "proposal_decisions": decisions,
                "unseen_decision_states": sum(unseen.values()),
                "unseen_by_phase": dict(unseen),
                "zero_legal_value_states": zero_rows,
                "tied_best_action_states": tied_best,
                "trace_sha256": world.head,
                "grade": grade,
            }
        )
    passed = sum(row["success"] for row in rows)
    return {
        "policy": "masked_random" if policy == "random" else policy,
        "runtime_policy": policy,
        "split": split,
        "start_seed": start_seed,
        "aggregate": {
            "episodes": episodes,
            "successes": passed,
            "success_rate": passed / episodes,
            "success_interval_95": interval(passed, episodes),
            "mean_return": mean(row["return"] for row in rows),
            "mean_closing_cash_usd": mean(row["closing_cash_usd"] for row in rows),
            "mean_steps": mean(row["steps"] for row in rows),
            "invalid_actions": sum(row["invalid_actions"] for row in rows),
            "unseen_decision_states": sum(row["unseen_decision_states"] for row in rows),
            "failures": dict(Counter(row["failure"] for row in rows if row["failure"])),
            "proposal_selections": dict(
                Counter(event for row in rows for event in row["proposals_selected"])
            ),
            "trace_set_sha256": U.E.digest([row["trace_sha256"] for row in rows]),
        },
        "episodes": rows,
    }


def paired_deltas(baseline, candidate):
    """Descriptive paired differences; shared seeds are not independent datasets."""
    before = {(row["seed"], row["split"]): row for row in baseline["episodes"]}
    after = {(row["seed"], row["split"]): row for row in candidate["episodes"]}
    if (
        not before
        or before.keys() != after.keys()
        or len(before) != len(baseline["episodes"])
        or len(after) != len(candidate["episodes"])
    ):
        raise ValueError("paired comparisons require identical unique seed/split populations")
    fields = ("success", "return", "closing_cash_usd", "steps", "invalid_actions")
    rows = [
        {
            "seed": seed,
            "split": split,
            **{
                name + "_delta": after[seed, split][name] - before[seed, split][name]
                for name in fields
            },
        }
        for seed, split in sorted(before)
    ]
    return {
        "episodes": rows,
        "mean_deltas": {
            name: mean(row[name] for row in rows) for name in rows[0] if name.endswith("_delta")
        },
        "success_improvements": sum(row["success_delta"] > 0 for row in rows),
        "success_regressions": sum(row["success_delta"] < 0 for row in rows),
        "scope": "Paired descriptive deltas, candidate minus baseline; no significance claim.",
    }


def run_identity(body):
    return {
        "source_sha256": source_hashes(),
        "benchmark_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "input_sha256": U.E.digest(body),
        "binding": U.Episode(body, periods=PERIODS).binding,
    }


def make_freeze(*, methods, baseline_method, episodes, selection_note, diagnostic_checkpoints=()):
    """Record the chosen protocol without visiting an evaluation population."""
    config = configuration(methods, baseline_method, episodes)
    if not selection_note.strip():
        raise ValueError("freeze requires a transparent candidate-selection note")
    body = U.unified_example()
    identity = run_identity(body)
    diagnostics = []
    for method, path in diagnostic_checkpoints:
        raw = Path(path).read_bytes()
        checkpoint = json.loads(raw)
        if (
            method not in methods
            or checkpoint["training_seed"] not in TRAINING_SEEDS
            or checkpoint["training_episodes"] != episodes
            or checkpoint["periods"] != PERIODS
            or checkpoint.get("method", method) != method
        ):
            raise ValueError("diagnostic checkpoint method, seed, budget or horizon mismatch")
        metadata = checkpoint_artifact(
            checkpoint, None, method=method, seed=checkpoint["training_seed"], episodes=episodes
        )
        diagnostics.append(
            {
                "method": method,
                "seed": checkpoint["training_seed"],
                "episodes": episodes,
                "q_sha256": metadata["q_sha256"],
                "checkpoint_payload_sha256": metadata["checkpoint_payload_sha256"],
                "checkpoint_file_sha256": hashlib.sha256(raw).hexdigest(),
                "checkpoint_format": checkpoint["format"],
                "binding_sha256": U.E.digest(checkpoint["binding"]),
            }
        )
    if len({(row["method"], row["seed"]) for row in diagnostics}) != len(diagnostics):
        raise ValueError("duplicate diagnostic checkpoint method/seed")
    if not unchanged(identity, body):
        raise RuntimeError("source/input changed while freezing the protocol")
    result = {
        "format": FREEZE_FORMAT,
        "created_utc": datetime.now(UTC).isoformat(),
        "configuration": config,
        "final_population": population("final"),
        "selection": {
            "note": selection_note,
            "development_population": population("validation"),
            "diagnostic_training_seeds": sorted({row["seed"] for row in diagnostics}),
        },
        "diagnostic_checkpoints": diagnostics,
        **identity,
    }
    return {**result, "sha256": U.E.digest(result)}


def check_freeze(frozen, identity, config):
    if (
        not isinstance(frozen, dict)
        or frozen.get("format") != FREEZE_FORMAT
        or frozen.get("configuration") != config
        or frozen.get("final_population") != population("final")
        or any(frozen.get(name) != value for name, value in identity.items())
        or frozen.get("sha256")
        != U.E.digest({key: value for key, value in frozen.items() if key != "sha256"})
    ):
        raise ValueError(
            "final evaluation requires a matching frozen source/configuration manifest"
        )
    rows = frozen.get("diagnostic_checkpoints", [])
    if len({(row["method"], row["seed"]) for row in rows}) != len(rows) or any(
        row["method"] not in config["methods"]
        or row["seed"] not in TRAINING_SEEDS
        or row["episodes"] != config["training_episodes"]
        for row in rows
    ):
        raise ValueError("frozen diagnostic checkpoint configuration mismatch")


def unchanged(identity, body):
    return (
        source_hashes() == identity["source_sha256"]
        and U.E.digest(body) == identity["input_sha256"]
        and hashlib.sha256(Path(__file__).read_bytes()).hexdigest() == identity["benchmark_sha256"]
    )


def run_benchmark(
    *,
    methods,
    baseline_method,
    episodes,
    mode="validation",
    frozen=None,
    freeze_file_sha256=None,
    checkpoint_dir=None,
):
    config = configuration(methods, baseline_method, episodes)
    selected = population(mode)
    if mode == "final" and frozen is None:
        raise ValueError("final evaluation requires --freeze-from a frozen protocol manifest")
    if mode == "validation" and frozen is not None:
        raise ValueError("--freeze-from is only valid for a final evaluation")
    started = time.perf_counter()
    started_utc = datetime.now(UTC).isoformat()
    body = U.unified_example()
    identity = run_identity(body)
    if frozen is not None:
        check_freeze(frozen, identity, config)
    checkpoints, training = {}, []
    for method in methods:
        for seed in TRAINING_SEEDS:
            train_started = time.perf_counter()
            checkpoint = train_checkpoint(body, method=method, seed=seed, episodes=episodes)
            checkpoints[method, seed] = checkpoint
            training.append(
                {
                    "method": method,
                    "seed": seed,
                    "episodes": episodes,
                    **checkpoint_artifact(
                        checkpoint, checkpoint_dir, method=method, seed=seed, episodes=episodes
                    ),
                    "learned_states": len(checkpoint["q"]),
                    "training_seconds": round(time.perf_counter() - train_started, 3),
                    "evaluations": {},
                }
            )
            print(json.dumps({"trained": method, "seed": seed, "episodes": episodes}), flush=True)
    if frozen is not None:
        if any(
            U.E.digest(checkpoints[row["method"], row["seed"]]["q"]) != row["q_sha256"]
            for row in frozen["diagnostic_checkpoints"]
        ):
            raise ValueError("reproduced Q tables differ from frozen diagnostics; final not run")
    if not unchanged(identity, body):
        raise RuntimeError("source changed during training; evaluation not run")
    for row in training:
        for split in selected["splits"]:
            row["evaluations"][split] = evaluate_policy(
                body,
                "qlearning",
                start_seed=selected["start_seed"],
                episodes=selected["episodes"],
                split=split,
                checkpoint=checkpoints[row["method"], row["seed"]],
            )
    baselines = {
        split: {
            "masked_random" if policy == "random" else policy: evaluate_policy(
                body,
                policy,
                start_seed=selected["start_seed"],
                episodes=selected["episodes"],
                split=split,
            )
            for policy in ("reference", "random", "wait")
        }
        for split in selected["splits"]
    }
    by_run = {(row["method"], row["seed"]): row for row in training}
    paired = [
        {
            "baseline_method": baseline_method,
            "candidate_method": method,
            "training_seed": seed,
            "split": split,
            **paired_deltas(
                by_run[baseline_method, seed]["evaluations"][split],
                by_run[method, seed]["evaluations"][split],
            ),
        }
        for method in methods
        if method != baseline_method
        for seed in TRAINING_SEEDS
        for split in selected["splits"]
    ]
    if not unchanged(identity, body):
        raise RuntimeError("source/input changed during benchmark; report refused")
    return {
        "format": FORMAT,
        "mode": mode,
        "version": U.VERSION,
        "python": platform.python_version(),
        "started_utc": started_utc,
        "configuration": config,
        "population": selected,
        **identity,
        "frozen_manifest_payload_sha256": frozen["sha256"] if frozen is not None else None,
        "frozen_manifest_file_sha256": freeze_file_sha256,
        "candidate_selection": frozen["selection"] if frozen is not None else None,
        "checkpoint_directory": Path(checkpoint_dir).name if checkpoint_dir is not None else None,
        "training": training,
        "baselines": baselines,
        "paired_comparisons": paired,
        "duration_seconds": round(time.perf_counter() - started, 3),
        "units": {"cash": "USD", "return": "dimensionless unchanged environment reward"},
        "scope": "All methods receive the same episode budget and training seeds. All policies "
        "share each operating evaluation population and the exact authored strategic input. "
        "Learned evaluation uses the runtime selector without reference fallback. Random is "
        "masked random. Unseen counts include every action decision, split by phase. "
        "Intervals describe episodes, not independent training-seed populations. "
        "Paired deltas do not establish significance, strategic transfer or enterprise skill.",
    }


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--methods", required=True, nargs="+")
    parser.add_argument("--baseline-method", required=True)
    parser.add_argument("--episodes", type=int, default=200)
    parser.add_argument("--mode", choices=("validation", "freeze", "final"), default="validation")
    parser.add_argument("--freeze-from", type=Path)
    parser.add_argument("--checkpoint-dir", type=Path, help="save every trained checkpoint here")
    parser.add_argument("--selection-note", help="describe validation-only candidate selection")
    parser.add_argument(
        "--diagnostic-checkpoint",
        action="append",
        default=[],
        metavar="METHOD=PATH",
        help="freeze a previously trained diagnostic Q hash; repeat for each available checkpoint",
    )
    args = parser.parse_args()
    if args.mode == "freeze":
        if not args.selection_note or args.freeze_from or args.checkpoint_dir:
            parser.error(
                "freeze needs --selection-note and no evaluation/checkpoint output options"
            )
        diagnostics = [value.split("=", 1) for value in args.diagnostic_checkpoint]
        if any(len(pair) != 2 or not pair[1] for pair in diagnostics):
            parser.error("--diagnostic-checkpoint must be METHOD=PATH")
        report = make_freeze(
            methods=args.methods,
            baseline_method=args.baseline_method,
            episodes=args.episodes,
            selection_note=args.selection_note,
            diagnostic_checkpoints=diagnostics,
        )
    else:
        if args.checkpoint_dir is None:
            parser.error("evaluation runs require --checkpoint-dir to retain trained policies")
        if args.selection_note or args.diagnostic_checkpoint:
            parser.error("candidate-selection options belong to --mode freeze")
        freeze_bytes = args.freeze_from.read_bytes() if args.freeze_from else None
        report = run_benchmark(
            methods=args.methods,
            baseline_method=args.baseline_method,
            episodes=args.episodes,
            mode=args.mode,
            frozen=json.loads(freeze_bytes) if freeze_bytes else None,
            freeze_file_sha256=hashlib.sha256(freeze_bytes).hexdigest() if freeze_bytes else None,
            checkpoint_dir=args.checkpoint_dir,
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
