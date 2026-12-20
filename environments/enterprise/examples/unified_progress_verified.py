"""Verify every retained checkpoint before an identical frozen evaluation rerun.

The first runner checked the diagnostic Q table after seed-0 evaluation. This
wrapper repairs verification ordering without editing the frozen policy, training,
runner or populations. The prior run remains disclosed; this is a repeated
regression comparison, not a new holdout or post-evaluation candidate selection.

``--rerun-artifacts`` writes the regenerated checkpoints and journals to a
separate directory so the retained archive is never compared byte-for-byte with
locally recompressed gzip output (gzip headers differ across Python versions).
Regenerated checkpoints are matched by payload and Q identity instead. When it is
omitted, the original single-directory behaviour is kept.
"""

import argparse
import gzip
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import unified_progress_benchmark as R


def preflight(frozen, previous, artifacts):
    if (
        frozen.get("sha256") != R.U.E.digest({k: v for k, v in frozen.items() if k != "sha256"})
        or frozen.get("identity") != R.identity()
        or frozen.get("configuration") != R.CONFIG
        or previous.get("identity") != frozen["identity"]
        or previous.get("configuration") != R.CONFIG
        or previous.get("freeze_sha256") != frozen["sha256"]
        or [row["seed"] for row in previous["training"]] != R.CONFIG["training_seeds"]
    ):
        raise ValueError("preflight requires the same frozen source and complete prior training")
    checked = []
    body = R.U.unified_example()
    for row in previous["training"]:
        filename = f"first_visit_mc-seed{row['seed']}-episodes200.json.gz"
        raw = (artifacts / filename).read_bytes()
        if hashlib.sha256(raw).hexdigest() != row["checkpoint_file_sha256"]:
            raise ValueError("retained checkpoint file hash changed")
        checkpoint = R.U.validate_checkpoint(json.loads(gzip.decompress(raw)), body)
        q_hash = R.U.E.digest(checkpoint["q"])
        if (
            checkpoint["training_seed"] != row["seed"]
            or checkpoint["training_episodes"] != R.CONFIG["episodes"]
            or checkpoint["periods"] != R.CONFIG["periods"]
            or checkpoint["method"] != R.CONFIG["method"]
            or q_hash != row["q_sha256"]
            or row["seed"] == 17
            and q_hash != frozen["development_q_sha256"]
            or row["training_operating_seeds"] != R.training_seeds(row["seed"])
        ):
            raise ValueError("checkpoint training identity or frozen diagnostic Q differs")
        checked.append(
            {
                "seed": row["seed"],
                "checkpoint_file_sha256": row["checkpoint_file_sha256"],
                "checkpoint_payload_sha256": checkpoint["sha256"],
                "q_sha256": q_hash,
            }
        )
    return {
        "format": "unified-progress-preflight-1",
        "verified_utc": datetime.now(UTC).isoformat(),
        "freeze_sha256": frozen["sha256"],
        "identity": R.identity(),
        "checkpoints": checked,
        "verifier_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "prior_report_sha256": R.U.E.digest(previous),
        "scope": "All three already-trained checkpoints, their reserved-seed exclusion and the "
        "frozen seed-17 diagnostic Q are verified before any repeated final evaluation. "
        "No policy, training, population or candidate-selection changes.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze-from", type=Path, required=True)
    parser.add_argument("--previous-report", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument(
        "--rerun-artifacts",
        type=Path,
        help="fresh directory for regenerated checkpoints and journals (recommended)",
    )
    parser.add_argument("--preflight-output", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    frozen = json.loads(args.freeze_from.read_text())
    previous = json.loads(args.previous_report.read_text())
    receipt = preflight(frozen, previous, args.artifacts)
    receipt_sha256 = R.save_json(args.preflight_output, receipt)
    print(
        json.dumps(
            {
                "preflight_verified": True,
                "checkpoint_count": len(receipt["checkpoints"]),
                "preflight_file_sha256": receipt_sha256,
            }
        ),
        flush=True,
    )
    rerun = args.rerun_artifacts or args.artifacts
    if args.rerun_artifacts and args.rerun_artifacts.resolve() == args.artifacts.resolve():
        raise ValueError("--rerun-artifacts must differ from the retained --artifacts directory")
    result = R.run("final", rerun, frozen)
    for new, old in zip(result["training"], receipt["checkpoints"], strict=True):
        regenerated = json.loads(gzip.decompress((rerun / new["checkpoint_file"]).read_bytes()))
        if (
            new["seed"] != old["seed"]
            or new["q_sha256"] != old["q_sha256"]
            or regenerated["sha256"] != old["checkpoint_payload_sha256"]
        ):
            raise ValueError("repeated training differs from verified checkpoints")
    result["preflight_file_sha256"] = receipt_sha256
    result["verification_order_repair"] = (
        "Prior report retained; policy and frozen source unchanged."
    )
    R.save_json(args.output, result)


if __name__ == "__main__":
    main()
