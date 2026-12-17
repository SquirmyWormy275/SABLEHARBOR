"""One frozen, opt-in optional-capital abstention comparison; never trains."""

import argparse
import gzip
import hashlib
import io
import json
import platform
import random
import tarfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean

import unified_policy_benchmark as B

from sable_harbor_env.learning import interval
from sable_harbor_env.strategic import capital_abstention as A
from sable_harbor_env.strategic import unified as U

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "results/unified-capital-abstention-v1"
RETAINED = ROOT / "results/unified-progress-v1"
EXPECTED = {
    "0": "8b79d1d01e78ae369be4bea9cbf600312f1baf70baf64cc2abbe66a08e46d323",
    "17": "821f3b0701354d66d67297b1598335973ae13b630cd9b8ecfb02ce89621b57fe",
    "42": "9e1417c31c2ab30ffa4b6fd00aac088a2227c68650e8955f57a72e1528ea0810",
}
PERIODS = 4


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def save(path, value):
    raw = (json.dumps(value, indent=2, allow_nan=False) + "\n").encode()
    if path.suffix == ".gz":
        raw = gzip.compress(raw, mtime=0)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise ValueError(f"Refusing to overwrite retained evidence: {path}")
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def retained_payloads():
    manifest = read(RETAINED / "archive-parts.json")
    chunks = []
    for part in manifest["parts_in_order"]:
        raw = (RETAINED / part["path"]).read_bytes()
        if len(raw) != part["bytes"] or hashlib.sha256(raw).hexdigest() != part["sha256"]:
            raise ValueError("Retained original archive part changed")
        chunks.append(raw)
    raw = b"".join(chunks)
    if (
        len(raw) != manifest["original_bytes"]
        or hashlib.sha256(raw).hexdigest() != manifest["original_sha256"]
    ):
        raise ValueError("Retained original archive changed")
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as archive:
        return {
            member.name: archive.extractfile(member).read()
            for member in archive.getmembers()
            if member.isfile()
        }


def checkpoint_preflight():
    payloads = retained_payloads()
    loaded, identities = {}, {}
    for seed, expected in EXPECTED.items():
        member = f"artifacts/first_visit_mc-seed{seed}-episodes200.json.gz"
        raw = payloads[member]
        cp = U.validate_checkpoint(json.loads(gzip.decompress(raw)), U.unified_example())
        if (
            cp["sha256"],
            cp["training_seed"],
            cp["training_episodes"],
            cp["periods"],
            cp["method"],
            cp["scenario_key"],
        ) != (expected, int(seed), 200, 4, "first_visit_mc", "PUBLIC-UNIFIED"):
            raise ValueError("Original checkpoint identity changed")
        loaded[seed] = cp
        identities[seed] = {
            "archive_member": member,
            "file_sha256": hashlib.sha256(raw).hexdigest(),
            "checkpoint_sha256": cp["sha256"],
            "q_sha256": U.E.digest(cp["q"]),
            "binding": cp["binding"],
        }
    return loaded, identities


def source_identity():
    return {
        "runtime": B.source_hashes(),
        "candidate": sha(Path(A.__file__)),
        "runner": sha(Path(__file__)),
        "original_benchmark": sha(Path(B.__file__)),
        "card": sha(ROOT / "benchmarks/liquidity-delayed-obligation.md"),
        "published_results": sha(ROOT / "results/unified-policy-v2.json"),
        "retained_archive_manifest": sha(RETAINED / "archive-parts.json"),
        "input_sha256": U.E.digest(U.unified_example()),
    }


def freeze(directory):
    selection = read(directory / "development-selection.json")
    if (
        not selection["decision"]["development_gate_passed"]
        or selection["decision"]["holdout_evaluated"]
    ):
        raise ValueError("Development did not authorize final comparison")
    _, checkpoints = checkpoint_preflight()
    training = {
        str(seed): [random.Random(f"{U.VERSION}:{seed}:{i}").randrange(2**31) for i in range(200)]
        for seed in (0, 17, 42)
    }
    if training != selection["population"]["training_operating_seeds"]:
        raise ValueError("Original training provenance changed")
    final = {
        "published": list(range(9000, 9030)),
        "fresh_holdout": list(range(2130000000, 2130000060)),
    }
    if final["fresh_holdout"] != selection["population"]["reserved_holdout"]:
        raise ValueError("Selected holdout changed")
    populations = (
        [set(v) for v in training.values()]
        + [set(selection["population"]["development"])]
        + [set(v) for v in final.values()]
    )
    if any(a & b for i, a in enumerate(populations) for b in populations[i + 1 :]):
        raise ValueError("Training/development/final population overlap")
    body = {
        "format": "sable-capital-abstention-freeze-1",
        "created_utc": datetime.now(UTC).isoformat(),
        "source": source_identity(),
        "checkpoints": checkpoints,
        "development_selection_sha256": sha(directory / "development-selection.json"),
        "static_vote_closure_sha256": sha(directory / "static-vote-collapse.json"),
        "training_operating_seeds": training,
        "final_operating_seeds": final,
        "splits": ["test", "stress"],
        "periods": 4,
        "learned_policies": ["qlearning", "capital_abstention"],
        "baselines": ["reference", "random", "wait"],
        "population_overlap": [],
        "rule": selection["fixed_rule"],
        "released_action_domain": [37, 38],
        "proposal_event_id": "A5-EXAMPLE-CAPITAL",
        "evaluation_rule": (
            "One fixed explicit optional-capital abstention prior, all three unchanged "
            "original MC checkpoints and original baselines, published regression population "
            "and fresh holdout. No training, retuning, consensus arm, default-path or "
            "economics changes. Report every per-case cash/output/return/completion "
            "regression. Shared cases across training tables are dependent; no significance, "
            "investment discrimination or transfer claim."
        ),
        "journal_storage": (
            "Reuse exact retained original journal bytes where records match; store each "
            "remaining full record once with every policy association bound to its hash."
        ),
    }
    return {**body, "sha256": U.E.digest(body)}


def preflight(protocol, directory):
    if protocol["sha256"] != U.E.digest({k: v for k, v in protocol.items() if k != "sha256"}):
        raise ValueError("Freeze digest changed")
    expected = freeze(directory)
    expected["created_utc"] = protocol["created_utc"]
    expected["sha256"] = U.E.digest({k: v for k, v in expected.items() if k != "sha256"})
    if protocol != expected:
        raise ValueError("Frozen source, checkpoint, selection or population changed")
    return checkpoint_preflight()[0]


def retained_index():
    result = {}
    for member, raw in retained_payloads().items():
        if "/journals/" in member:
            record = json.loads(gzip.decompress(raw))
            result.setdefault(
                U.E.digest(record),
                {"kind": "retained", "path": member, "sha256": hashlib.sha256(raw).hexdigest()},
            )
    return result


def retain(record, output, index):
    digest = U.E.digest(record)
    if digest in index:
        return index[digest]
    path = f"journals/{digest}.json.gz"
    result = {"kind": "new", "path": path, "sha256": save(output / path, record)}
    index[digest] = result
    return result


def evaluate_policy(body, policy, *, start_seed, episodes, split, output, index, checkpoint=None):
    """Retain diagnostics while using the runtime's unchanged action selector."""
    if policy in ("qlearning", "capital_abstention") and checkpoint is None:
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
        zero_rows = tied_best = overrides = 0
        decisions = []
        q = checkpoint["q"] if checkpoint is not None else None
        while not world.terminated:
            observation, options = world.observation(), world.available()
            if policy in ("qlearning", "capital_abstention"):
                key = U.qkey(observation)
                unseen[world.phase] += int(key not in q)
                values = q.get(key)
                legal_values = [values[action] if values else 0.0 for action in options]
                zero_rows += int(all(value == 0 for value in legal_values))
                tied_best += int(legal_values.count(max(legal_values)) > 1)
            if policy == "capital_abstention":
                shadow = random.Random()
                shadow.setstate(rng.getstate())
                original = U.action_for(world, "qlearning", shadow, q)
                action = A.action(observation, rng, q)
                if shadow.getstate() != rng.getstate():
                    raise ValueError("Original focal RNG draw changed")
                if action != original:
                    if (world.phase, original, action) != ("decisions", 38, 37):
                        raise ValueError("Unexpected override")
                    overrides += 1
            else:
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
        record = world.export()
        replay = U.replay(body, record)
        if not replay["verified"] or replay["head"] != world.head:
            raise ValueError("Journal replay mismatch")
        journal = retain(record, output, index)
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
                "overrides": overrides,
                "journal": journal,
                "replay_verified": True,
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


def diagnostics(rows):
    return {
        "cash_or_subledger_failures": sum(
            not r["grade"]["cash_reconciled"]
            or not all(r["grade"]["subledger_reconciled"].values())
            for r in rows
        ),
        "operating_invariant_failures": sum(
            not all(r["grade"]["operating"]["invariants"].values()) for r in rows
        ),
        "strategic_invariant_failures": sum(
            len(r["grade"]["strategic_invariant_failures"]) for r in rows
        ),
        "overrides": sum(r["overrides"] for r in rows),
        "mean_cash_by_book_usd": {
            book: mean(r["cash_by_book_usd"][book] for r in rows) for book in U.W.BOOKS
        },
        "business_outputs": {
            line: sum(r["grade"]["operating"]["business_outputs"][line] for r in rows)
            for line in U.W.LINES
        },
        "unseen_by_phase": {
            phase: sum(r["unseen_by_phase"][phase] for r in rows)
            for phase in ("decisions", "operations")
        },
    }


def comparison(original, candidate):
    paired = B.paired_deltas(original, candidate)
    for row, a, b in zip(
        paired["episodes"], original["episodes"], candidate["episodes"], strict=True
    ):
        row["cash_by_book_usd_deltas"] = {
            book: b["cash_by_book_usd"][book] - a["cash_by_book_usd"][book] for book in U.W.BOOKS
        }
        row["business_output_deltas"] = {
            line: b["grade"]["operating"]["business_outputs"][line]
            - a["grade"]["operating"]["business_outputs"][line]
            for line in U.W.LINES
        }
        row["same_trace"] = a["trace_sha256"] == b["trace_sha256"]
    return paired


def historical_equal(actual, expected):
    # Extra journal/override fields are additive; every original field must agree.
    if {k: v for k, v in actual.items() if k != "episodes"} != {
        k: v for k, v in expected.items() if k != "episodes"
    }:
        raise ValueError("Original published aggregate regression")
    for row, old in zip(actual["episodes"], expected["episodes"], strict=True):
        if {k: row[k] for k in old} != old:
            raise ValueError("Original published per-case regression")


def run(protocol, directory, output):
    checkpoints = preflight(protocol, directory)  # ALL identities before ANY final case.
    index = retained_index()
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
    historical = read(ROOT / "results/unified-policy-v2.json")
    report = {
        "freeze_sha256": protocol["sha256"],
        "python": platform.python_version(),
        "started_utc": datetime.now(UTC).isoformat(),
        "learned": [],
        "baselines": [],
        "original_published_cells_identical": True,
    }
    body = U.unified_example()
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
                    cell[policy] = evaluate_policy(
                        body,
                        policy,
                        start_seed=seeds[0],
                        episodes=len(seeds),
                        split=split,
                        output=output,
                        index=index,
                        checkpoint=cp,
                    )
                    cell[policy + "_diagnostics"] = diagnostics(cell[policy]["episodes"])
                if population == "published":
                    expected = next(
                        r
                        for r in historical["training"]
                        if r["method"] == "first_visit_mc" and r["seed"] == int(seed)
                    )["evaluations"][split]
                    historical_equal(cell["qlearning"], expected)
                cell["comparison"] = comparison(cell["qlearning"], cell["capital_abstention"])
                report["learned"].append(cell)
                print(
                    json.dumps(
                        {
                            "population": population,
                            "training_seed": seed,
                            "split": split,
                            "original": cell["qlearning"]["aggregate"],
                            "candidate": cell["capital_abstention"]["aggregate"],
                            "paired_success_losses": cell["comparison"]["success_regressions"],
                        }
                    ),
                    flush=True,
                )
        for split in protocol["splits"]:
            for policy in protocol["baselines"]:
                result = evaluate_policy(
                    body,
                    policy,
                    start_seed=seeds[0],
                    episodes=len(seeds),
                    split=split,
                    output=output,
                    index=index,
                )
                if population == "published":
                    historical_equal(result, historical["baselines"][split][result["policy"]])
                report["baselines"].append(
                    {
                        "population": population,
                        "result": result,
                        "diagnostics": diagnostics(result["episodes"]),
                    }
                )
    report["completed_utc"] = datetime.now(UTC).isoformat()
    save(output / "report.json", report)
    print(
        json.dumps(
            {
                "completed": True,
                "learned_pairs": len(report["learned"]),
                "baseline_batches": len(report["baselines"]),
                "policy_associations": 1620,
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
        run(read(args.protocol), args.directory, args.output)


if __name__ == "__main__":
    main()
