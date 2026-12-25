"""MCP (Model Context Protocol) bridge over ``EnterpriseToolEnv``.

Provides a zero-dependency JSON-RPC session handler (``MCPToolSession``) plus
an optional stdio MCP server CLI (``sable-mcp``) when ``[mcp]`` is installed.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .tool_env import SUPPORTED_DOMAINS, TOOL_ENV_VERSION, EnterpriseToolEnv


class MCPToolSession:
    """Protocol-level MCP tool dispatcher with zero third-party dependencies."""

    def __init__(self, env: EnterpriseToolEnv):
        self.env = env

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t["function"]["name"],
                "description": t["function"]["description"],
                "inputSchema": t["function"]["parameters"],
            }
            for t in self.env.tool_schemas()
        ]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        result = self.env.call_tool(name, arguments or {})
        return {
            "content": [{"type": "text", "text": json.dumps(result, sort_keys=True)}],
            "isError": not bool(result["output"].get("ok", True)),
            "structuredContent": result,
        }

    def handle_jsonrpc(self, request: dict[str, Any]) -> dict[str, Any]:
        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") or {}
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "sable-harbor-mcp", "version": TOOL_ENV_VERSION},
                    "capabilities": {"tools": {}},
                },
            }
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": self.list_tools()}}
        if method == "tools/call":
            res = self.call_tool(str(params.get("name", "")), params.get("arguments") or {})
            return {"jsonrpc": "2.0", "id": req_id, "result": res}
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="SABLE HARBOR MCP stdio server")
    parser.add_argument("--domain", choices=SUPPORTED_DOMAINS, default="tpa_examination")
    parser.add_argument("--suite", default="processing_integrity")
    parser.add_argument("--variant", choices=("CLEAN", "MESSY"), default="MESSY")
    parser.add_argument("--seed", type=int, default=5000)
    parser.add_argument("--periods", type=int, default=3)
    parser.add_argument("--procedural", action="store_true")
    args = parser.parse_args(argv)

    env = EnterpriseToolEnv(
        domain=args.domain,
        suite_name=args.suite,
        variant=args.variant,
        seed=args.seed,
        periods=args.periods,
        procedural=args.procedural,
    )
    session = MCPToolSession(env)
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        response = session.handle_jsonrpc(json.loads(text))
        sys.stdout.write(json.dumps(response, sort_keys=True) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
