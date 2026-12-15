"""Verify the public operating-world mechanism and documentation inventory."""

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = "environments/enterprise/WHOLE_COMPANY_SOURCE_AUDIT.json"


def verify(root=ROOT):
    root = Path(root).resolve()
    audit = json.loads((root / MANIFEST).read_text())
    records = audit["records"]
    if not records or len({record["path"] for record in records}) != len(records):
        raise ValueError("empty or duplicate operating source audit paths")
    for record in records:
        path = (root / record["path"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("operating source audit path escapes repository")
        if path.suffix not in {".py", ".md"}:
            raise ValueError(f"unsupported operating source type: {record['path']}")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise ValueError(f"operating source audit drift: {record['path']}")
        if path.suffix == ".py":
            interfaces = [
                node.name
                for node in ast.parse(data).body
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            if interfaces != record["top_level_interfaces"]:
                raise ValueError(f"operating source interface drift: {record['path']}")
    return {
        "verified_sources": len(records),
        "inspected_base": audit["inspected_base"],
        "engine_version": audit["engine_version"],
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
