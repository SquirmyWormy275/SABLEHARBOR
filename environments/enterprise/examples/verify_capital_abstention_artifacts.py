"""Verify retained journals and every policy association without opening new cases."""

import argparse
import gzip
import hashlib
import io
import json
import random
import tarfile
from collections import Counter, defaultdict
from statistics import mean

import capital_abstention_benchmark as C

from sable_harbor_env.learning import interval
from sable_harbor_env.strategic import unified as U


def batches(report):
    for cell in report["learned"]:
        for policy in ("qlearning", "capital_abstention"):
            yield cell["population"], str(cell["training_seed"]), cell[policy]
    for cell in report["baselines"]:
        yield cell["population"], None, cell["result"]


def package(directory):
    final = directory / "final"
    names = sorted(
        {
            row["journal"]["path"]
            for _, _, batch in batches(C.read(final / "report.json"))
            for row in batch["episodes"]
            if row["journal"]["kind"] == "new"
        }
    )
    manifest = {
        "report_sha256": C.sha(final / "report.json"),
        "preflight_sha256": C.sha(final / "preflight.json"),
        "archives": {},
    }
    for index in range(0, len(names), 120):
        group = names[index : index + 120]
        path = directory / "artifacts" / f"journals-{index // 120 + 1:02d}.tar.gz"
        path.parent.mkdir(exist_ok=True)
        with path.open("xb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped:
                with tarfile.open(fileobj=zipped, mode="w") as tar:
                    for name in group:
                        payload = (final / name).read_bytes()
                        member = tarfile.TarInfo(name)
                        member.size, member.mode, member.mtime = len(payload), 0o444, 0
                        tar.addfile(member, io.BytesIO(payload))
        assert path.stat().st_size < 10 * 1024 * 1024
        manifest["archives"][str(path.relative_to(directory))] = {
            "sha256": C.sha(path),
            "members": group,
        }
    C.save(directory / "artifacts.json", manifest)


def aggregate(rows):
    passed = sum(r["success"] for r in rows)
    return {
        "episodes": len(rows),
        "successes": passed,
        "success_rate": passed / len(rows),
        "success_interval_95": interval(passed, len(rows)),
        "mean_return": mean(r["return"] for r in rows),
        "mean_closing_cash_usd": mean(r["closing_cash_usd"] for r in rows),
        "mean_steps": mean(r["steps"] for r in rows),
        "invalid_actions": sum(r["invalid_actions"] for r in rows),
        "unseen_decision_states": sum(r["unseen_decision_states"] for r in rows),
        "failures": dict(Counter(r["failure"] for r in rows if r["failure"])),
        "proposal_selections": dict(Counter(p for r in rows for p in r["proposals_selected"])),
        "trace_set_sha256": U.E.digest([r["trace_sha256"] for r in rows]),
    }


def verify(directory):
    protocol = C.read(directory / "freeze.json")
    checkpoints = C.preflight(protocol, directory)
    final = directory / "final"
    preflight = C.read(final / "preflight.json")
    report = C.read(final / "report.json")
    assert preflight["freeze_sha256"] == report["freeze_sha256"] == protocol["sha256"]
    assert preflight["checkpoints"] == protocol["checkpoints"]
    assert preflight["all_checkpoints_validated_before_final"] is True
    assert preflight["population_overlap"] == []
    assert (
        protocol["created_utc"]
        < preflight["completed_utc"]
        <= report["started_utc"]
        < report["completed_utc"]
    )
    assert [(r["population"], str(r["training_seed"]), r["split"]) for r in report["learned"]] == [
        (p, s, split)
        for p in protocol["final_operating_seeds"]
        for s in C.EXPECTED
        for split in protocol["splits"]
    ]
    assert [
        (r["population"], r["result"]["split"], r["result"]["runtime_policy"])
        for r in report["baselines"]
    ] == [
        (p, split, policy)
        for p in protocol["final_operating_seeds"]
        for split in protocol["splits"]
        for policy in protocol["baselines"]
    ]
    payloads = {}
    if (directory / "artifacts.json").exists():
        manifest = C.read(directory / "artifacts.json")
        assert C.sha(final / "report.json") == manifest["report_sha256"]
        assert C.sha(final / "preflight.json") == manifest["preflight_sha256"]
        for name, metadata in manifest["archives"].items():
            assert C.sha(directory / name) == metadata["sha256"]
            with tarfile.open(directory / name, "r:gz") as tar:
                members = tar.getmembers()
                assert sorted(m.name for m in members) == metadata["members"]
                for member in members:
                    assert member.isfile() and member.name not in payloads
                    payloads[member.name] = tar.extractfile(member).read()
    else:
        payloads = {
            str(path.relative_to(final)): path.read_bytes()
            for path in (final / "journals").glob("*.json.gz")
        }
    retained = C.retained_payloads()
    associations = defaultdict(list)
    for population, seed, batch in batches(report):
        assert [r["seed"] for r in batch["episodes"]] == protocol["final_operating_seeds"][
            population
        ]
        assert batch["start_seed"] == protocol["final_operating_seeds"][population][0]
        assert batch["aggregate"] == aggregate(batch["episodes"])
        for row in batch["episodes"]:
            assert row["split"] == batch["split"]
            reference = row["journal"]
            associations[(reference["kind"], reference["path"])].append(
                (seed, batch["runtime_policy"], row)
            )
    assert {name for kind, name in associations if kind == "new"} == set(payloads)
    decisions = trajectories = overrides = 0
    body = U.unified_example()
    for (kind, name), uses in associations.items():
        assert kind in ("new", "retained")
        raw = (payloads if kind == "new" else retained)[name]
        file_sha = hashlib.sha256(raw).hexdigest()
        record = json.loads(gzip.decompress(raw))
        if kind == "new":
            assert name == f"journals/{U.E.digest(record)}.json.gz"
        world = U.Episode(body, "PUBLIC-UNIFIED", 4, record["seed"], record["split"])
        assert world.binding == record["binding"]
        states = []
        for seed, policy, row in uses:
            assert row["journal"]["sha256"] == file_sha
            assert (row["seed"], row["split"]) == (record["seed"], record["split"])
            cp = checkpoints[seed] if seed is not None else None
            if cp:
                assert cp["binding"] == world.binding
            states.append(
                {
                    "row": row,
                    "policy": policy,
                    "q": cp["q"] if cp else None,
                    "rng": random.Random(f"{U.VERSION}:evaluation:{row['seed']}"),
                    "unseen": Counter({"decisions": 0, "operations": 0}),
                    "zero": 0,
                    "ties": 0,
                    "overrides": 0,
                    "proposals": [],
                }
            )
        for event in record["steps"]:
            obs = world.observation()
            for state in states:
                q = state["q"]
                if q is not None:
                    key = U.qkey(obs)
                    state["unseen"][world.phase] += int(key not in q)
                    values = q.get(key)
                    legal = [values[a] if values else 0.0 for a in obs["available_actions"]]
                    state["zero"] += int(all(v == 0 for v in legal))
                    state["ties"] += int(legal.count(max(legal)) > 1)
                policy = state["policy"]
                chosen = U.action_for(
                    world,
                    "qlearning" if policy == "capital_abstention" else policy,
                    state["rng"],
                    q,
                )
                if policy == "capital_abstention" and world.phase == "decisions" and chosen == 38:
                    assert 37 in obs["available_actions"] and set(obs["available_actions"]) <= {
                        37,
                        38,
                    }
                    assert all(
                        p["action"] == 38 and p["event_id"] == "A5-EXAMPLE-CAPITAL"
                        for p in obs["proposals"]
                    )
                    chosen = 37
                    state["overrides"] += 1
                assert chosen == event["action"]
                if world.phase == "decisions":
                    state["proposals"].append(
                        {
                            "month": world.month,
                            "available_proposals": [p["event_id"] for p in obs["proposals"]],
                            "action": chosen,
                            "selected_proposal": world.candidates[chosen - U.BEGIN - 1].event_id
                            if chosen > U.BEGIN
                            else None,
                        }
                    )
                decisions += 1
            world.step(event["action"])
        assert world.export() == record
        grade = world.grade()
        for state in states:
            row = state["row"]
            computed = {
                "seed": world.seed,
                "split": world.split,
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
                "proposal_decisions": state["proposals"],
                "unseen_decision_states": sum(state["unseen"].values()),
                "unseen_by_phase": dict(state["unseen"]),
                "zero_legal_value_states": state["zero"],
                "tied_best_action_states": state["ties"],
                "trace_sha256": world.head,
                "grade": grade,
                "overrides": state["overrides"],
                "replay_verified": True,
            }
            assert {k: v for k, v in row.items() if k != "journal"} == computed
            overrides += state["overrides"]
            trajectories += 1
    assert trajectories == 1620
    historical = C.read(C.ROOT / "results/unified-policy-v2.json")
    for cell in report["learned"]:
        assert cell["checkpoint_sha256"] == checkpoints[str(cell["training_seed"])]["sha256"]
        assert cell["comparison"] == C.comparison(cell["qlearning"], cell["capital_abstention"])
        for policy in protocol["learned_policies"]:
            assert cell[policy + "_diagnostics"] == C.diagnostics(cell[policy]["episodes"])
        if cell["population"] == "published":
            expected = next(
                r
                for r in historical["training"]
                if r["method"] == "first_visit_mc" and r["seed"] == cell["training_seed"]
            )["evaluations"][cell["split"]]
            C.historical_equal(cell["qlearning"], expected)
    for cell in report["baselines"]:
        batch = cell["result"]
        assert cell["diagnostics"] == C.diagnostics(batch["episodes"])
        if cell["population"] == "published":
            C.historical_equal(batch, historical["baselines"][batch["split"]][batch["policy"]])
    assert report["original_published_cells_identical"] is True
    print(
        json.dumps(
            {
                "checkpoint_identities_verified": 3,
                "unique_journals_replayed": len(associations),
                "new_unique_journal_files": len(payloads),
                "bound_policy_trajectories_verified": trajectories,
                "policy_decisions_checked": decisions,
                "capital_nominations_deferred": overrides,
                "all_original_published_metrics_and_traces_identical": True,
                "new_evaluations_or_training": 0,
            }
        ),
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=C.Path, default=C.DEFAULT)
    parser.add_argument("--package", action="store_true")
    args = parser.parse_args()
    if args.package:
        package(args.directory)
    verify(args.directory)


if __name__ == "__main__":
    main()
