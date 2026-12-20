"""Verify frozen identities and every retained action/journal without opening new cases."""

import argparse
import gzip
import hashlib
import io
import json
import random
import tarfile
from pathlib import Path

import whole_company_capture_benchmark as B

from sable_harbor_env import whole_company as W
from sable_harbor_env import whole_company_learning as L
from sable_harbor_env.engine import digest


def batches(report):
    for cell in report["learned"]:
        for policy in ("qlearning", "qlearning_capture"):
            yield cell["population"], str(cell["training_seed"]), cell[policy]
    for entry in report["baselines"]:
        yield entry["population"], "baselines", entry["result"]


def package(directory):
    final = directory / "final"
    report = json.loads((final / "report.json").read_text())
    groups = {}
    for population, seed, batch in batches(report):
        groups.setdefault(f"{population}-{seed}", []).extend(batch["episodes"])
    manifest = {
        "report_sha256": B.sha(final / "report.json"),
        "preflight_sha256": B.sha(final / "preflight.json"),
        "archives": {},
    }
    for group, rows in groups.items():
        archive = directory / "artifacts" / f"{group}.tar.gz"
        archive.parent.mkdir(exist_ok=True)
        with archive.open("xb") as raw:
            with gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as zipped:
                with tarfile.open(fileobj=zipped, mode="w") as tar:
                    for row in sorted(rows, key=lambda r: r["journal_file"]):
                        payload = (final / row["journal_file"]).read_bytes()
                        assert hashlib.sha256(payload).hexdigest() == row["journal_sha256"]
                        member = tarfile.TarInfo(row["journal_file"])
                        member.size, member.mode, member.mtime = len(payload), 0o444, 0
                        tar.addfile(member, io.BytesIO(payload))
        assert archive.stat().st_size < 10 * 1024 * 1024
        manifest["archives"][str(archive.relative_to(directory))] = {
            "sha256": B.sha(archive),
            "members": sorted(r["journal_file"] for r in rows),
        }
    B.save(directory / "artifacts.json", manifest)


def verify(directory):
    protocol = json.loads((directory / "freeze.json").read_text())
    checkpoints = B.preflight(protocol, directory)
    manifest = json.loads((directory / "artifacts.json").read_text())
    final = directory / "final"
    assert B.sha(final / "report.json") == manifest["report_sha256"]
    assert B.sha(final / "preflight.json") == manifest["preflight_sha256"]
    preflight = json.loads((final / "preflight.json").read_text())
    assert preflight["all_checkpoints_validated_before_final"] is True
    assert preflight["checkpoints"] == protocol["checkpoints"]
    assert preflight["freeze_sha256"] == protocol["sha256"]
    assert preflight["population_overlap"] == []
    report = json.loads((final / "report.json").read_text())
    assert report["freeze_sha256"] == protocol["sha256"]
    assert (
        protocol["created_utc"]
        < preflight["completed_utc"]
        <= report["started_utc"]
        < report["completed_utc"]
    )
    expected_cells = [
        (population, int(seed), split)
        for population in protocol["final_operating_seeds"]
        for seed in B.EXPECTED
        for split in protocol["splits"]
    ]
    assert [
        (c["population"], c["training_seed"], c["split"]) for c in report["learned"]
    ] == expected_cells
    assert [
        (e["population"], e["result"]["split"], e["result"]["policy"]) for e in report["baselines"]
    ] == [
        (population, split, policy)
        for population in protocol["final_operating_seeds"]
        for split in protocol["splits"]
        for policy in protocol["baselines"]
    ]
    payloads = {}
    for name, metadata in manifest["archives"].items():
        path = directory / name
        assert B.sha(path) == metadata["sha256"]
        with tarfile.open(path, "r:gz") as tar:
            members = tar.getmembers()
            assert sorted(m.name for m in members) == metadata["members"]
            for member in members:
                assert member.isfile() and member.name not in payloads
                payloads[member.name] = tar.extractfile(member).read()
    used = set()
    decisions = overrides = 0
    for population, seed, batch in batches(report):
        q = checkpoints[seed]["q"] if seed in checkpoints else None
        assert batch["periods"] == 3 and batch["version"] == W.VERSION
        assert batch["edition_fingerprint"] == digest(None)
        assert [r["seed"] for r in batch["episodes"]] == protocol["final_operating_seeds"][
            population
        ]
        for row in batch["episodes"]:
            name = row["journal_file"]
            assert name not in used
            used.add(name)
            raw = payloads[name]
            assert hashlib.sha256(raw).hexdigest() == row["journal_sha256"]
            record = json.loads(gzip.decompress(raw))
            assert (record["seed"], record["split"], record["periods"], record["edition"]) == (
                row["seed"],
                batch["split"],
                3,
                {},
            )
            world = W.WholeCompanyWorld(record["seed"], record["split"], 3)
            rng = random.Random(f"whole-company-eval:{record['seed']}")
            unseen = changed = 0
            policy = batch["policy"]
            for event in record["events"]:
                observation = world.observation()
                unseen += int(
                    policy.startswith("qlearning") and L.key(observation) not in (q or {})
                )
                chosen = L.policy_action(
                    observation, "qlearning" if policy == "qlearning_capture" else policy, rng, q
                )
                if (
                    policy == "qlearning_capture"
                    and W.ACTIONS[chosen] == "cradle_bypass"
                    and observation["evidence"]
                    and observation["evidence"]["payload"]["cradle_available"]
                    and observation["action_mask"][W.ACTIONS.index("capture")]
                ):
                    chosen = W.ACTIONS.index("capture")
                    changed += 1
                assert chosen == event["action"]
                world.step(event["action"], actor=event["actor"])
                decisions += 1
            assert world.export() == record and world.grade() == row["grade"]
            assert (world.total_reward, world.tick, world.head, unseen, changed) == (
                row["return"],
                row["steps"],
                row["trace_sha256"],
                row["unseen_states"],
                row["overrides"],
            )
            assert sum(book["cash"] for book in world.books.values()) == row["closing_cash"]
            assert row["replay_verified"] is True
            overrides += changed
        aggregate = B.aggregate(batch["episodes"])
        assert all(batch[key] == value for key, value in aggregate.items())
    assert len(used) == len(payloads) == 1200
    historical = json.loads((B.ROOT / "results/whole-company-v2.json").read_text())
    for cell in report["learned"]:
        assert cell["comparison"] == B.compare(cell["qlearning"], cell["qlearning_capture"])
        assert cell["checkpoint_sha256"] == checkpoints[str(cell["training_seed"])]["sha256"]
        if cell["population"] == "published":
            expected = next(
                r for r in historical["training"] if r["seed"] == cell["training_seed"]
            )[cell["split"]]
            assert all(
                cell["qlearning"][field] == expected[field]
                for field in ("tasks", "business_results")
            )
    for entry in report["baselines"]:
        batch = entry["result"]
        if entry["population"] == "published":
            expected = historical["baselines"][batch["split"]][batch["policy"]]
            assert all(batch[field] == expected[field] for field in ("tasks", "business_results"))
    assert report["original_published_cells_identical"] is True
    print(
        json.dumps(
            {
                "checkpoint_identities_verified": 3,
                "full_journals_and_policy_actions_verified": len(used),
                "decisions": decisions,
                "overrides": overrides,
                "all_original_published_metrics_and_trace_sets_identical": True,
                "new_evaluations_or_training": 0,
            }
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=B.DEFAULT)
    parser.add_argument("--package", action="store_true")
    args = parser.parse_args()
    if args.package:
        package(args.directory)
    verify(args.directory)


if __name__ == "__main__":
    main()
