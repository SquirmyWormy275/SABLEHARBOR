"""Source grounding must fail visibly when reviewed files or paths change."""

import hashlib
import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
VERIFIER = runpy.run_path(
    str(ROOT / "environments/enterprise/examples/verify_whole_company_source_audit.py")
)
verify = VERIFIER["verify"]
MANIFEST = VERIFIER["MANIFEST"]


def fixture_inventory(root):
    sources = {"source.md": b"# Public mechanism\n", "source.py": b"def public(): pass\n"}
    records = []
    for name, data in sources.items():
        (root / name).write_bytes(data)
        record = {"path": name, "sha256": hashlib.sha256(data).hexdigest()}
        if name.endswith(".py"):
            record["top_level_interfaces"] = ["public"]
        records.append(record)
    audit = {"records": records, "inspected_base": "fixture", "engine_version": "fixture"}
    save(root, audit)
    return audit


def save(root, audit):
    manifest = root / MANIFEST
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(audit))


def test_reviewed_public_inventory_matches_sources():
    assert verify()["verified_sources"] == 14
    assert verify()["engine_version"] == "whole-company-world-2"


def test_markdown_and_python_are_verified(tmp_path):
    fixture_inventory(tmp_path)
    assert verify(tmp_path)["verified_sources"] == 2


def test_source_bytes_drift_fails(tmp_path):
    fixture_inventory(tmp_path)
    (tmp_path / "source.md").write_text("Changed mechanism\n")
    with pytest.raises(ValueError, match="source audit drift"):
        verify(tmp_path)


def test_interface_drift_fails_even_with_current_digest(tmp_path):
    audit = fixture_inventory(tmp_path)
    audit["records"][1]["top_level_interfaces"] = ["different"]
    save(tmp_path, audit)
    with pytest.raises(ValueError, match="source interface drift"):
        verify(tmp_path)


def test_path_escape_and_duplicate_records_fail(tmp_path):
    audit = fixture_inventory(tmp_path)
    audit["records"][0]["path"] = "../outside.md"
    save(tmp_path, audit)
    with pytest.raises(ValueError, match="path escapes repository"):
        verify(tmp_path)
    audit = fixture_inventory(tmp_path)
    audit["records"].append(audit["records"][0])
    save(tmp_path, audit)
    with pytest.raises(ValueError, match="duplicate"):
        verify(tmp_path)
