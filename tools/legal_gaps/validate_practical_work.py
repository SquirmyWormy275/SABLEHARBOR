"""Validate exact reviewed practical-work inputs and retained visual evidence."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "docs/legal/gap-instruments"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate():
    receipt = json.loads((BASE / "review-support/qa/v3/REVIEW.json").read_text())
    assert receipt["status"] == "MANUAL_REVIEW_COMPLETE_DRAFT_DESIGNS"
    assert receipt["owner_acceptance"] == "PENDING"
    successor_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-09-15.json"
    successor = json.loads(successor_path.read_text())
    assert sha(BASE / "review-support/qa/v3/REVIEW.json") == successor["historical_receipt_sha256"]
    updates = {r["path"]: r for r in successor["records"]}
    assert set(updates) == {
        "docs/reader/transactions/README.md",
        "docs/reader/transactions/build.py",
        "tools/legal_gaps/validate_practical_work.py",
        "docs/reader/usability/RESULTS.json",
    }
    # The legal design review remains historical. Later editorial work has its
    # own exact navigation pins rather than rewriting the manual-review receipt.
    editorial_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-10-07.json"
    editorial = json.loads(editorial_path.read_text())
    assert editorial["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert editorial["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert editorial["previous_successor_sha256"] == sha(successor_path)
    refreshed = {r["path"]: r for r in editorial["records"]}
    assert set(refreshed) == {
        "docs/wiki/Start-Here.md",
        "tools/legal_gaps/validate_practical_work.py",
        "tools/reader/check_journeys.py",
        "docs/reader/usability/RESULTS.json",
    }
    for relative, update in refreshed.items():
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(refreshed)
    # Preserve the original legal review and verify the current reading routes.
    latest_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-10-09.json"
    latest = json.loads(latest_path.read_text())
    assert latest["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert latest["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert latest["previous_successor_sha256"] == sha(editorial_path)
    current = {r["path"]: r for r in latest["records"]}
    assert set(current) == {
        "docs/wiki/Start-Here.md",
        "tools/legal_gaps/validate_practical_work.py",
        "docs/reader/usability/RESULTS.json",
    }
    for relative, update in current.items():
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(current)
    # A README link update refreshes reader hashes without changing the legal
    # review. Retain every earlier receipt and bind the navigation successor.
    delivery_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-10-13.json"
    delivery = json.loads(delivery_path.read_text())
    assert delivery["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert delivery["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert delivery["previous_successor_sha256"] == sha(latest_path)
    delivered = {r["path"]: r for r in delivery["records"]}
    assert len(delivery["records"]) == len(delivered) == 2
    assert set(delivered) == {
        "tools/legal_gaps/validate_practical_work.py",
        "docs/reader/usability/RESULTS.json",
    }
    for relative, update in delivered.items():
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
        assert update["previous_current_sha256"] == current[relative]["current_sha256"]
    updates.update(delivered)
    # Publishing retained company data updates the reading routes only. Keep
    # prior navigation receipts and bind this refresh to their exact hashes.
    publication_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-10-18.json"
    publication = json.loads(publication_path.read_text())
    assert publication["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert publication["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert publication["previous_successor_sha256"] == sha(delivery_path)
    published = {r["path"]: r for r in publication["records"]}
    assert len(publication["records"]) == len(published) == 2
    assert set(published) == {
        "tools/legal_gaps/validate_practical_work.py",
        "docs/reader/usability/RESULTS.json",
    }
    for relative, update in published.items():
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
        assert update["previous_current_sha256"] == delivered[relative]["current_sha256"]
    updates.update(published)
    # The CLEAN/MESSY intake link changes the README-derived route receipt.
    # Keep the previous publication pin and bind this dated navigation refresh.
    intake_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-10-20.json"
    intake = json.loads(intake_path.read_text())
    assert intake["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert intake["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert intake["previous_successor_sha256"] == sha(publication_path)
    intake_records = {r["path"]: r for r in intake["records"]}
    assert len(intake["records"]) == len(intake_records) == 2
    assert set(intake_records) == {
        "tools/legal_gaps/validate_practical_work.py",
        "docs/reader/usability/RESULTS.json",
    }
    for relative, update in intake_records.items():
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
        assert update["previous_current_sha256"] == published[relative]["current_sha256"]
    updates.update(intake_records)
    # The company-record edition count in README.md changes the README-derived route
    # receipt again. Keep the intake pin and bind this dated navigation refresh.
    edition_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-11-06.json"
    edition = json.loads(edition_path.read_text())
    assert edition["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert edition["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert edition["previous_successor_sha256"] == sha(intake_path)
    edition_records = {r["path"]: r for r in edition["records"]}
    assert len(edition["records"]) == len(edition_records) == 2
    assert set(edition_records) == {
        "tools/legal_gaps/validate_practical_work.py",
        "docs/reader/usability/RESULTS.json",
    }
    for relative, update in edition_records.items():
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
        assert update["previous_current_sha256"] == intake_records[relative]["current_sha256"]
    updates.update(edition_records)
    # The 2027 operating-record bundle makes the README company-library line count-free.
    bundle_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-11-06-02.json"
    bundle = json.loads(bundle_path.read_text())
    assert bundle["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert bundle["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert bundle["previous_successor_sha256"] == sha(edition_path)
    bundle_records = {r["path"]: r for r in bundle["records"]}
    assert len(bundle["records"]) == len(bundle_records) == 2
    assert set(bundle_records) == {
        "tools/legal_gaps/validate_practical_work.py",
        "docs/reader/usability/RESULTS.json",
    }
    for relative, update in bundle_records.items():
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
        assert update["previous_current_sha256"] == edition_records[relative]["current_sha256"]
    updates.update(bundle_records)
    # The 9 November README rewrite for employer and portal readers changes the
    # README-derived route receipt again; routes and promised contents are unchanged.
    audience_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-11-09.json"
    audience = json.loads(audience_path.read_text())
    assert audience["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert audience["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert audience["previous_successor_sha256"] == sha(bundle_path)
    audience_records = {r["path"]: r for r in audience["records"]}
    assert len(audience["records"]) == len(audience_records) == 2
    assert set(audience_records) == {
        "tools/legal_gaps/validate_practical_work.py",
        "docs/reader/usability/RESULTS.json",
    }
    for relative, update in audience_records.items():
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
        assert update["previous_current_sha256"] == bundle_records[relative]["current_sha256"]
    updates.update(audience_records)
    freight_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-11-30.json"
    freight = json.loads(freight_path.read_text())
    assert freight["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert freight["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert freight["previous_successor_sha256"] == sha(audience_path)
    freight_records = {record["path"]: record for record in freight["records"]}
    assert len(freight["records"]) == len(freight_records) == 3
    assert set(freight_records) == {
        "docs/wiki/Start-Here.md",
        "docs/reader/usability/RESULTS.json",
        "tools/legal_gaps/validate_practical_work.py",
    }
    for relative, update in freight_records.items():
        assert update["previous_current_sha256"] == updates[relative]["current_sha256"]
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(freight_records)
    # Public environment navigation and software licensing refresh the README-derived
    # receipt; historical legal-design evidence remains pinned to its reviewed bytes.
    environment_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-12-06.json"
    environment = json.loads(environment_path.read_text())
    assert environment["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert environment["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert environment["previous_successor_sha256"] == sha(freight_path)
    environment_records = {record["path"]: record for record in environment["records"]}
    assert len(environment["records"]) == len(environment_records) == 2
    assert set(environment_records) == {
        "docs/reader/usability/RESULTS.json",
        "tools/legal_gaps/validate_practical_work.py",
    }
    for relative, update in environment_records.items():
        assert update["previous_current_sha256"] == updates[relative]["current_sha256"]
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(environment_records)
    # Whole-company release navigation changes only the README hashes in the
    # replayed routes; retain the preceding automated and legal-design receipts.
    whole_company_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-12-15.json"
    whole_company = json.loads(whole_company_path.read_text())
    assert whole_company["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert whole_company["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert whole_company["previous_successor_sha256"] == sha(environment_path)
    whole_company_records = {record["path"]: record for record in whole_company["records"]}
    assert len(whole_company["records"]) == len(whole_company_records) == 2
    assert set(whole_company_records) == {
        "docs/reader/usability/RESULTS.json",
        "tools/legal_gaps/validate_practical_work.py",
    }
    for relative, update in whole_company_records.items():
        assert update["previous_current_sha256"] == updates[relative]["current_sha256"]
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(whole_company_records)
    # Benchmark entry points refresh the same README-derived reader hashes;
    # retain the earlier same-day navigation and historical legal-design receipts.
    benchmark_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-12-15-02.json"
    benchmark = json.loads(benchmark_path.read_text())
    assert benchmark["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert benchmark["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert benchmark["previous_successor_sha256"] == sha(whole_company_path)
    benchmark_records = {record["path"]: record for record in benchmark["records"]}
    assert len(benchmark["records"]) == len(benchmark_records) == 2
    assert set(benchmark_records) == {
        "docs/reader/usability/RESULTS.json",
        "tools/legal_gaps/validate_practical_work.py",
    }
    for relative, update in benchmark_records.items():
        assert update["previous_current_sha256"] == updates[relative]["current_sha256"]
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(benchmark_records)
    # The archive map changes README and Wiki Home hashes on the same six routes.
    archive_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-12-16.json"
    archive = json.loads(archive_path.read_text())
    assert archive["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert archive["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert archive["previous_successor_sha256"] == sha(benchmark_path)
    archive_records = {record["path"]: record for record in archive["records"]}
    assert len(archive["records"]) == len(archive_records) == 2
    assert set(archive_records) == {
        "docs/reader/usability/RESULTS.json",
        "tools/legal_gaps/validate_practical_work.py",
    }
    for relative, update in archive_records.items():
        assert update["previous_current_sha256"] == updates[relative]["current_sha256"]
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(archive_records)
    # The opt-in policy guide updates README-derived route hashes, without a
    # new legal-design review or owner acceptance. Preserve the earlier chain.
    policy_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-12-17.json"
    policy = json.loads(policy_path.read_text())
    assert policy["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert policy["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert policy["previous_successor_sha256"] == sha(archive_path)
    policy_records = {record["path"]: record for record in policy["records"]}
    assert len(policy["records"]) == len(policy_records) == 2
    assert set(policy_records) == {
        "docs/reader/usability/RESULTS.json",
        "tools/legal_gaps/validate_practical_work.py",
    }
    for relative, update in policy_records.items():
        assert update["previous_current_sha256"] == updates[relative]["current_sha256"]
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(policy_records)
    # The fresh operating holdout adds a README learning route only; preserve
    # every prior navigation pin and the pending legal owner acceptance.
    pooling_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-12-17-02.json"
    pooling = json.loads(pooling_path.read_text())
    assert pooling["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert pooling["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert pooling["previous_successor_sha256"] == sha(policy_path)
    pooling_records = {record["path"]: record for record in pooling["records"]}
    assert len(pooling["records"]) == len(pooling_records) == 2
    assert set(pooling_records) == {
        "docs/reader/usability/RESULTS.json",
        "tools/legal_gaps/validate_practical_work.py",
    }
    for relative, update in pooling_records.items():
        assert update["previous_current_sha256"] == updates[relative]["current_sha256"]
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(pooling_records)
    # The opt-in Cradle study refreshes navigation only. Historical legal
    # review and pending human owner acceptance remain unchanged.
    capture_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-12-17-03.json"
    capture = json.loads(capture_path.read_text())
    assert capture["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert capture["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert capture["previous_successor_sha256"] == sha(pooling_path)
    capture_records = {record["path"]: record for record in capture["records"]}
    assert len(capture["records"]) == len(capture_records) == 2
    assert set(capture_records) == {
        "docs/reader/usability/RESULTS.json",
        "tools/legal_gaps/validate_practical_work.py",
    }
    for relative, update in capture_records.items():
        assert update["previous_current_sha256"] == updates[relative]["current_sha256"]
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(capture_records)
    # The explicit abstention guide refreshes navigation only; historical legal
    # review and pending human owner acceptance remain unchanged.
    abstention_path = BASE / "review-support/qa/v3/NAVIGATION_SUCCESSOR_2026-12-17-04.json"
    abstention = json.loads(abstention_path.read_text())
    assert abstention["state"] == "AUTOMATED_NAVIGATION_REVIEW"
    assert abstention["historical_receipt_sha256"] == successor["historical_receipt_sha256"]
    assert abstention["previous_successor_sha256"] == sha(capture_path)
    abstention_records = {record["path"]: record for record in abstention["records"]}
    assert len(abstention["records"]) == len(abstention_records) == 2
    assert set(abstention_records) == {
        "docs/reader/usability/RESULTS.json",
        "tools/legal_gaps/validate_practical_work.py",
    }
    for relative, update in abstention_records.items():
        assert update["previous_current_sha256"] == updates[relative]["current_sha256"]
        assert update["historical_sha256"] == receipt["input_hashes"][relative]
    updates.update(abstention_records)
    for group in ("input_hashes", "evidence_hashes"):
        assert receipt[group], "Empty review coverage"
        for relative, digest in receipt[group].items():
            path = (ROOT / relative).resolve()
            assert path.is_relative_to(ROOT)
            if relative in updates:
                update = updates[relative]
                original = subprocess.check_output(
                    ["git", "show", f"{update['historical_revision']}:{relative}"], cwd=ROOT
                )
                assert hashlib.sha256(original).hexdigest() == digest == update["historical_sha256"]
                assert sha(path) == update["current_sha256"], (
                    "Stale navigation successor",
                    relative,
                )
            else:
                assert sha(path) == digest, ("Stale review", relative)
    walk = json.loads((BASE / "walkthroughs/qa/REVIEW.json").read_text())
    assert walk["status"] == "MANUAL_REVIEW_PASS_DRAFT_DESIGN"
    assert sha(BASE / "walkthroughs/walkthroughs.xlsx") == walk["workbook_sha256"]
    for item in walk["evidence"]:
        assert sha(BASE / "walkthroughs" / item["path"]) == item["sha256"]
    recon = json.loads((BASE / "reconciliations/qa/REVIEW.json").read_text())
    assert recon["status"] == "MANUAL_REVIEW_PASS_DRAFT_DESIGN"
    for item in recon["records"]:
        assert sha(BASE / "reconciliations" / (item["mode"] + ".xlsx")) == item["workbook_sha256"]
        for page in item["pages"]:
            assert sha(ROOT / page["path"]) == page["sha256"]
    assert receipt["new_workbooks"] == 3 and receipt["new_worksheets"] == 23
    print(
        f"PASS: {len(receipt['input_hashes'])} practical-work inputs; "
        "all 23 new worksheets and retained visual evidence"
    )


if __name__ == "__main__":
    validate()
