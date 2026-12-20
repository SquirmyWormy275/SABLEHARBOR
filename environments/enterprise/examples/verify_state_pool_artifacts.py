"""Verify retained pooled-MC archives and replay every recorded development/final journal."""

import argparse
import gzip
import hashlib
import json
import tarfile
from pathlib import Path

import unified_state_pool_benchmark as B

from sable_harbor_env.strategic import pooled_mc as P
from sable_harbor_env.strategic import unified as U


def verify(directory):
    manifest = json.loads((directory / "archive-manifest.json").read_text())
    if manifest.get("format") != "unified-state-pool-artifacts-1":
        raise ValueError("Unknown artifact manifest")
    frozen = json.loads((directory / "freeze.json").read_text())
    B.check_freeze(frozen)
    records = {"development": {}, "final": {}}
    for archive in manifest["archives"]:
        path = directory / archive["file"]
        if path.parent != directory or path.stat().st_size != archive["bytes"]:
            raise ValueError("Archive path or size differs")
        if B.digest_file(path) != archive["sha256"]:
            raise ValueError("Archive checksum differs")
        with tarfile.open(path, "r:gz") as tar:
            members = tar.getmembers()
            if len(members) != len(archive["members"]) or {m.name for m in members} != set(
                archive["members"]
            ):
                raise ValueError("Archive inventory differs")
            for member in members:
                if not member.isfile() or member.name in records[archive["mode"]]:
                    raise ValueError("Archive contains a non-file or duplicate member")
                raw = tar.extractfile(member).read()
                sha = hashlib.sha256(raw).hexdigest()
                if sha != archive["members"][member.name]:
                    raise ValueError("Member checksum differs")
                records[archive["mode"]][member.name] = (sha, json.loads(gzip.decompress(raw)))
    summary = {}
    body = U.unified_example()
    for mode, stored in records.items():
        report = json.loads((directory / f"{mode}.json").read_text())
        if (
            report["identity"] != B.identity()
            or report["population"] != B.POPULATIONS[mode]
            or report["configuration"] != B.CONFIG
        ):
            raise ValueError("Report source or population differs")
        if mode == "development" and U.E.digest(report) != frozen["development_report_sha256"]:
            raise ValueError("Development report differs from freeze")
        if mode == "final" and report["freeze_sha256"] != frozen["sha256"]:
            raise ValueError("Final report differs from freeze")
        checkpoints, episodes, seen = 0, [], set()
        for row in report["training"]:
            filename = row["checkpoint_file"]
            sha, checkpoint = stored[filename]
            if (
                sha != row["checkpoint_file_sha256"]
                or U.E.digest(checkpoint["q"]) != row["q_sha256"]
            ):
                raise ValueError("Checkpoint file or Q hash differs")
            validator = (
                P.validate_checkpoint if row["method"] == P.METHOD else U.validate_checkpoint
            )
            validator(checkpoint, body)
            if row["training_operating_seeds"] != B.operating_training_seeds(row["seed"]):
                raise ValueError("Training population differs")
            if row["reserved_seed_overlap"]:
                raise ValueError("Training population intersects reserved evaluation cases")
            for diagnostic in frozen["diagnostics"]:
                if (row["method"], row["seed"]) == (diagnostic["method"], diagnostic["seed"]):
                    if row["q_sha256"] != diagnostic["q_sha256"]:
                        raise ValueError("Frozen diagnostic differs")
            seen.add(filename)
            checkpoints += 1
            for result in row["evaluations"].values():
                episodes.extend(result["episodes"])
        for baselines in report["baselines"].values():
            for result in baselines.values():
                episodes.extend(result["episodes"])
        for row in episodes:
            filename = row["journal_file"]
            sha, journal = stored[filename]
            if sha != row["journal_file_sha256"]:
                raise ValueError("Journal checksum differs")
            replay = U.replay(body, journal)
            if (
                not replay["verified"]
                or journal["grade"] != row["grade"]
                or journal["return"] != row["return"]
            ):
                raise ValueError("Journal replay or grade differs")
            if journal["head"] != row["trace_sha256"]:
                raise ValueError("Journal trace differs")
            seen.add(filename)
        if seen != set(stored):
            raise ValueError("Unreferenced archive member")
        summary[mode] = {
            "checkpoints_verified": checkpoints,
            "full_journals_replayed": len(episodes),
        }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    print(json.dumps(verify(parser.parse_args().directory), indent=2))


if __name__ == "__main__":
    main()
