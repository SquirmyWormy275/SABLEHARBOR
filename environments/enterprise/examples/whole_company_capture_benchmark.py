"""One frozen comparison of an opt-in Cradle rule; never trains or changes a table."""

import argparse
import gzip
import hashlib
import json
import platform
import random
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

from sable_harbor_env import whole_company as W
from sable_harbor_env import whole_company_capture_policy as C
from sable_harbor_env import whole_company_learning as L
from sable_harbor_env.engine import digest

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "results/whole-company-capture-v1"
EXPECTED = {
    "0": "2d95658c7ede33cf2642762585ff76b2a27fceb29cb13f7813891c583c79e386",
    "17": "e18025a58d07d6221f7bbec0811ee65136f42fad8d2b22702cbfac1e954638bb",
    "42": "ab23d58076146c9cc87d570a79b9dbec41d4c5e85be4d00ace92c7759999fc46",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    raw = (json.dumps(value, indent=2, allow_nan=False) + "\n").encode()
    if path.suffix == ".gz":
        raw = gzip.compress(raw, mtime=0)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise ValueError(f"Refusing to overwrite retained evidence: {path}")
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def source_identity():
    return {
        name: sha(Path(module.__file__))
        for name, module in (("world", W), ("learner", L), ("candidate", C))
    } | {
        "runner": sha(Path(__file__)),
        "published_results": sha(ROOT / "results/whole-company-v2.json"),
        "card": sha(ROOT / "benchmarks/multi-business-operating-output.md"),
    }


def checkpoint_preflight(directory):
    loaded, identities = {}, {}
    for seed, expected in EXPECTED.items():
        path = directory / "checkpoints" / f"checkpoint-{seed}.json.gz"
        cp = L.validate_checkpoint(json.loads(gzip.decompress(path.read_bytes())))
        if (cp["sha256"], cp["training_seed"], cp["training_episodes"], cp["periods"]) != (
            expected,
            int(seed),
            400,
            3,
        ):
            raise ValueError("Checkpoint differs from original published identity")
        loaded[seed] = cp
        identities[seed] = {
            "file_sha256": sha(path),
            "checkpoint_sha256": cp["sha256"],
            "q_sha256": digest(cp["q"]),
            "learned_states": len(cp["q"]),
        }
    return loaded, identities


def freeze(directory):
    selection = json.loads((directory / "development-selection.json").read_text())
    if (
        not selection["decision"]["development_gate_passed"]
        or selection["decision"]["holdout_evaluated"]
    ):
        raise ValueError("Development did not authorize one untouched final comparison")
    _, checkpoints = checkpoint_preflight(directory)
    training = {
        str(seed): [
            random.Random(f"whole-company-training:{seed}:{i}").randrange(2**31) for i in range(400)
        ]
        for seed in (0, 17, 42)
    }
    if training != selection["population"]["training_operating_seeds"]:
        raise ValueError("Original training provenance changed")
    final = {
        "published": list(range(5000, 5030)),
        "fresh_holdout": list(range(2110000000, 2110000030)),
    }
    if final["fresh_holdout"] != selection["population"]["reserved_holdout"]:
        raise ValueError("Selected untouched holdout changed")
    sets = (
        [set(v) for v in training.values()]
        + [set(selection["population"]["development"])]
        + [set(v) for v in final.values()]
    )
    if any(left & right for i, left in enumerate(sets) for right in sets[i + 1 :]):
        raise ValueError("Training/development/final population overlap")
    body = {
        "format": "sable-whole-company-capture-freeze-1",
        "created_utc": datetime.now(UTC).isoformat(),
        "source": source_identity(),
        "checkpoints": checkpoints,
        "development_selection_sha256": sha(directory / "development-selection.json"),
        "training_operating_seeds": training,
        "final_operating_seeds": final,
        "splits": ["test", "stress"],
        "periods": 3,
        "learned_policies": ["qlearning", "qlearning_capture"],
        "baselines": ["reference", "masked_random", "random", "wait"],
        "population_overlap": [],
        "rule": "Preserve original learned selection and RNG draw. Replace only a chosen "
        "cradle_bypass with capture when released cradle_available and capture legal. "
        "No other override, reference fallback or hidden information.",
        "evaluation_rule": "One unchanged preregistered policy, all three original checkpoints, "
        "both published and fresh populations, all four original baselines. Report every "
        "metric and regression; no post-final tuning or selection. Published cases are a "
        "regression comparison, not independent validation.",
        "reporting": "Public evaluator tasks.whole_company/business_results shape; exact "
        "means, all seven rates, steps, completion, unseen states, trace-set/checkpoint/source "
        "hashes, and every replayable journal. Final results are descriptive, not statistical "
        "or enterprise-transfer evidence.",
    }
    return {**body, "sha256": digest(body)}


def preflight(protocol, directory):
    if protocol["sha256"] != digest({k: v for k, v in protocol.items() if k != "sha256"}):
        raise ValueError("Freeze digest mismatch")
    expected = freeze(directory)
    expected["created_utc"] = protocol["created_utc"]
    expected["sha256"] = digest({k: v for k, v in expected.items() if k != "sha256"})
    if expected != protocol:
        raise ValueError("Frozen source, checkpoint, selection or population changed")
    return checkpoint_preflight(directory)[0]


def aggregate(rows):
    count = len(rows)
    passed = sum(r["grade"]["success"] for r in rows)
    return {
        "tasks": {
            "whole_company": {
                "episodes": count,
                "success_rate": passed / count,
                "success_interval_95": L.interval(passed, count),
                "mean_return": mean(r["return"] for r in rows),
                "mean_steps": mean(r["steps"] for r in rows),
                "mean_periods_closed": mean(r["grade"]["periods_closed"] for r in rows),
                "mean_closing_cash": mean(r["closing_cash"] for r in rows),
                "invalid_actions": sum(r["grade"]["invalid_actions"] for r in rows),
                "unseen_states": sum(r["unseen_states"] for r in rows),
                "trace_set_sha256": digest([r["trace_sha256"] for r in rows]),
                "invariant_failures": sum(not all(r["grade"]["invariants"].values()) for r in rows),
            }
        },
        "business_results": {
            line: {
                "resolution_rate": sum(r["grade"]["business_resolutions"][line] for r in rows)
                / (count * 3),
                "output_rate": sum(r["grade"]["business_outputs"][line] for r in rows)
                / (count * 3),
            }
            for line in W.LINES
        },
        "overrides": sum(r["overrides"] for r in rows),
    }


def evaluate(policy, seeds, split, q, directory, prefix):
    rows = []
    for case in seeds:
        world = W.WholeCompanyWorld(case, split, 3)
        rng = random.Random(f"whole-company-eval:{case}")
        unseen = overrides = 0
        while not world.terminated:
            obs = world.observation()
            unseen += int(policy.startswith("qlearning") and L.key(obs) not in (q or {}))
            if policy == "qlearning_capture":
                shadow = random.Random()
                shadow.setstate(rng.getstate())
                original = L.policy_action(obs, "qlearning", shadow, q)
                chosen = C.capture_action(obs, rng, q)
                if shadow.getstate() != rng.getstate():
                    raise ValueError("Original RNG draw changed")
                overrides += int(chosen != original)
            else:
                chosen = L.policy_action(obs, policy, rng, q)
            world.step(chosen)
        record = world.export()
        if W.replay(record).export() != record:
            raise ValueError("Full journal replay mismatch")
        name = f"journals/{prefix}/{case}.json.gz"
        rows.append(
            {
                "seed": case,
                "grade": world.grade(),
                "return": world.total_reward,
                "steps": world.tick,
                "unseen_states": unseen,
                "overrides": overrides,
                "closing_cash": sum(b["cash"] for b in world.books.values()),
                "trace_sha256": world.head,
                "journal_file": name,
                "journal_sha256": save(directory / name, record),
                "replay_verified": True,
            }
        )
    return {
        "version": W.VERSION,
        "policy": policy,
        "split": split,
        "periods": 3,
        "start_seed": seeds[0],
        "edition_fingerprint": digest(None),
        **aggregate(rows),
        "episodes": rows,
    }


def compare(original, candidate):
    before, after = original["tasks"]["whole_company"], candidate["tasks"]["whole_company"]
    return {
        "mean_return_delta": after["mean_return"] - before["mean_return"],
        "mean_steps_delta": after["mean_steps"] - before["mean_steps"],
        "seven_line_output_rate_delta": mean(
            candidate["business_results"][line]["output_rate"]
            - original["business_results"][line]["output_rate"]
            for line in W.LINES
        ),
        "business_output_rate_deltas": {
            line: candidate["business_results"][line]["output_rate"]
            - original["business_results"][line]["output_rate"]
            for line in W.LINES
        },
        "paired_success_losses": sum(
            a["grade"]["success"] and not b["grade"]["success"]
            for a, b in zip(original["episodes"], candidate["episodes"], strict=True)
        ),
    }


def run(protocol, directory, output):
    checkpoints = preflight(protocol, directory)  # ALL identities before ANY final case.
    output.mkdir(parents=True, exist_ok=False)
    save(
        output / "preflight.json",
        {
            "completed_utc": datetime.now(UTC).isoformat(),
            "freeze_sha256": protocol["sha256"],
            "checkpoints": protocol["checkpoints"],
            "all_checkpoints_validated_before_final": True,
            "population_overlap": [],
        },
    )
    historical = json.loads((ROOT / "results/whole-company-v2.json").read_text())
    report = {
        "freeze_sha256": protocol["sha256"],
        "python": platform.python_version(),
        "started_utc": datetime.now(UTC).isoformat(),
        "learned": [],
        "baselines": [],
        "original_published_cells_identical": True,
    }
    for population, seeds in protocol["final_operating_seeds"].items():
        for seed, cp in checkpoints.items():
            for split in protocol["splits"]:
                cell = {
                    "population": population,
                    "training_seed": int(seed),
                    "split": split,
                    "checkpoint_sha256": cp["sha256"],
                }
                for policy in protocol["learned_policies"]:
                    cell[policy] = evaluate(
                        policy,
                        seeds,
                        split,
                        cp["q"],
                        output,
                        f"{population}-seed{seed}-{split}-{policy}",
                    )
                if population == "published":
                    expected = next(r for r in historical["training"] if r["seed"] == int(seed))[
                        split
                    ]
                    for field in ("tasks", "business_results"):
                        if cell["qlearning"][field] != expected[field]:
                            raise ValueError("Original published metric or trace-set regression")
                cell["comparison"] = compare(cell["qlearning"], cell["qlearning_capture"])
                report["learned"].append(cell)
                print(
                    json.dumps(
                        {k: v for k, v in cell.items() if k not in protocol["learned_policies"]}
                    ),
                    flush=True,
                )
        for split in protocol["splits"]:
            for policy in protocol["baselines"]:
                result = evaluate(
                    policy, seeds, split, None, output, f"{population}-{split}-{policy}"
                )
                if population == "published":
                    for field in ("tasks", "business_results"):
                        if result[field] != historical["baselines"][split][policy][field]:
                            raise ValueError("Original published baseline regression")
                report["baselines"].append({"population": population, "result": result})
    report["completed_utc"] = datetime.now(UTC).isoformat()
    save(output / "report.json", report)
    print(
        json.dumps(
            {
                "completed": True,
                "learned_pairs": len(report["learned"]),
                "baseline_batches": len(report["baselines"]),
                "journals": 1200,
                "original_published_cells_identical": True,
            }
        ),
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT)
    parser.add_argument("--freeze", type=Path)
    parser.add_argument("--protocol", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.freeze:
        save(args.freeze, freeze(args.directory))
    else:
        run(json.loads(args.protocol.read_text()), args.directory, args.output)


if __name__ == "__main__":
    main()
