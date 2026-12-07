"""Verify the reviewed public mechanism inventory against repository source bytes."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def verify(root=ROOT):
    audit = json.loads((root / "environments/enterprise/SOURCE_AUDIT.json").read_text())
    records = audit["records"]
    if len({r["path"] for r in records}) != len(records):
        raise ValueError("duplicate source audit paths")
    for record in records:
        path = (root / record["path"]).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("source audit path escapes repository")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError(f"source audit drift: {record['path']}")
        interfaces = [
            n.name
            for n in ast.parse(data).body
            if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        if interfaces != record["top_level_interfaces"]:
            raise ValueError(f"source interface drift: {record['path']}")
    return {"verified_sources": len(records), "inspected_base": audit["inspected_base"]}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
