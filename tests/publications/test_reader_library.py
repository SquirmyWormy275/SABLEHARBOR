"""Discovery must preserve history without inventing publication pairs."""

import importlib.util
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "reader_library", ROOT / "tools/documents/reader_library.py"
)
library = importlib.util.module_from_spec(spec)
spec.loader.exec_module(library)


class ReaderLibraryTests(unittest.TestCase):
    def test_inventory_pairing_and_rebuild(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "docs/wiki").mkdir(parents=True)
            (root / "docs/example.md").write_text("# A source\n\nState: OPEN\n")
            (root / "docs/example.pdf").write_bytes(b"test publication bytes")
            (root / "docs/unpaired.md").write_text("# No declared counterpart\n")
            artifacts = [{"source": "docs/example.md", "publication": "docs/example.pdf"}]
            subprocess.run(["git", "-C", str(root), "add", "docs"], check=True)
            (root / "scratch.md").write_text("# Untracked scratch must stay out")
            snapshots = []
            for _ in range(2):
                db = sqlite3.connect(":memory:")
                coverage = library.populate(root, db, artifacts)
                self.assertEqual(coverage["files"], 3)
                self.assertEqual(coverage["verified_pairs"], 1)
                self.assertEqual(
                    db.execute(
                        "SELECT count(*) FROM reader_publication_pair "
                        "WHERE source_path='docs/unpaired.md'"
                    ).fetchone()[0],
                    0,
                )
                self.assertEqual(
                    db.execute(
                        "SELECT count(*) FROM reader_search WHERE reader_search MATCH 'OPEN'"
                    ).fetchone()[0],
                    1,
                )
                snapshots.append(
                    (
                        db.execute("SELECT * FROM reader_file ORDER BY path").fetchall(),
                        (root / "docs/wiki/Library.md").read_bytes(),
                    )
                )
                db.close()
            self.assertEqual(*snapshots)
            self.assertNotIn("docs/wiki/Library.md", library.inputs(root))
            entries = (root / "docs/wiki/library/technical.md").read_text().splitlines()
            unpaired = next(line for line in entries if "../../unpaired.md" in line)
            # An unpaired record stays discoverable without an invented PDF link.
            self.assertEqual(unpaired.count("]("), 1)

    def test_environment_software_docs_are_not_company_publications(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "environments/enterprise").mkdir(parents=True)
            (root / "environments/enterprise/CONTRACT.md").write_text("# Agent API")
            (root / "LICENSE.md").write_text("# Software and content licensing")
            (root / "corporate.md").write_text("# Company instrument")
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            with sqlite3.connect(":memory:") as db:
                library.populate(root, db, [])
                states = dict(
                    db.execute("SELECT source_path,review_state FROM reader_format_review")
                )
            self.assertEqual(
                states["environments/enterprise/CONTRACT.md"], "READER_OR_MAINTENANCE_PAGE"
            )
            self.assertEqual(states["LICENSE.md"], "READER_OR_MAINTENANCE_PAGE")
            self.assertEqual(states["corporate.md"], "COUNTERPART_REVIEW_REQUIRED")

    def test_missing_manifest_target_fails(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            (root / "source.md").write_text("# Source")
            subprocess.run(["git", "-C", str(root), "add", "source.md"], check=True)
            db = sqlite3.connect(":memory:")
            with self.assertRaisesRegex(ValueError, "missing controlled pair"):
                library.populate(root, db, [{"source": "source.md", "publication": "missing.pdf"}])
            db.close()


if __name__ == "__main__":
    unittest.main()


class EvidenceLinkTests(unittest.TestCase):
    def test_packet_discovery_preserves_draft_and_paths(self):
        records = library.evidence_records(ROOT)
        selected = next(row for row in records if row[0] == "SH-FIN-HUMAN-001")
        self.assertEqual(selected[1], "OWNER_ACCEPTED_EXACT_PACKET")
        self.assertEqual(selected[2], "INV-base-FF-003-TERM-0")
        self.assertEqual(selected[3:5], ("base", "foundry-field"))
        self.assertTrue(selected[11].endswith("/PACKET.md"))
        self.assertTrue(selected[12].endswith("/packet.pdf"))
        self.assertTrue(selected[13].endswith("/reconciliation.xlsx"))

    def test_changed_evidence_and_broken_link_rejected(self):
        import json
        import shutil

        source = ROOT / "docs/finance/evidence/SH-FIN-HUMAN-001"
        for change in ("bytes", "missing", "scope", "database"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                dest = root / "docs/finance/evidence/SH-FIN-HUMAN-001"
                shutil.copytree(source, dest)
                if change == "bytes":
                    (dest / "packet.pdf").write_bytes(b"changed")
                elif change == "missing":
                    (dest / "reconciliation.xlsx").unlink()
                else:
                    catalog = json.loads((dest / "catalog.json").read_text())
                    catalog["scenario" if change == "scope" else "native_database"] = "wrong"
                    (dest / "catalog.json").write_text(json.dumps(catalog))
                    import hashlib

                    manifest = json.loads((dest / "manifest.json").read_text())
                    manifest["files"]["catalog.json"] = hashlib.sha256(
                        (dest / "catalog.json").read_bytes()
                    ).hexdigest()
                    (dest / "manifest.json").write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):
                    library.evidence_records(root)


class CounterpartAuditTests(unittest.TestCase):
    def test_changed_source_returns_to_review_and_changed_artifact_fails(self):
        import hashlib
        import json

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            audit = root / "docs/reader/reconciliation"
            audit.mkdir(parents=True)
            source = root / "source.md"
            source.write_text("# Source")
            artifact = root / "artifact.pdf"
            artifact.write_bytes(b"approved original")
            record = {
                "source": "source.md",
                "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "verified_evidence": [
                    {
                        "artifacts": [
                            {
                                "path": "artifact.pdf",
                                "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
                            }
                        ]
                    }
                ],
            }
            (audit / "records.json").write_text(json.dumps({"records": [record]}))
            self.assertIn("source.md", library.counterpart_records(root))
            source.write_text("# Changed source")
            self.assertEqual(library.counterpart_records(root), {})
            source.write_text("# Source")
            artifact.write_bytes(b"unreviewed replacement")
            with self.assertRaisesRegex(ValueError, "Stale counterpart artifact"):
                library.counterpart_records(root)
