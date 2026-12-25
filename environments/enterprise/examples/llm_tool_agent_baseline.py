"""Reproducible OpenAI-compatible LLM tool-use agent runner over EnterpriseToolEnv.

Works against any local (Ollama/vLLM) or remote Chat Completions endpoint without
storing API keys in exported reports, and verifies exact underlying replay.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from pathlib import Path
from typing import Any

from sable_harbor_env.tool_env import SUPPORTED_DOMAINS, EnterpriseToolEnv


def _post_chat(
    base_url: str,
    model: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    *,
    api_key: str | None,
    temperature: float,
    timeout: float,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = json.dumps(
        {
            "model": model,
            "messages": messages,
            "tools": tools,
            "temperature": temperature,
        }
    ).encode()
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read().decode())


def run_llm_episode(
    env: EnterpriseToolEnv,
    *,
    base_url: str,
    model: str,
    api_key: str | None = None,
    max_turns: int = 80,
    temperature: float = 0.0,
    timeout: float = 60.0,
) -> dict[str, Any]:
    spec = env.as_verifiers_rollout_spec()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": spec["system_prompt"]},
        {
            "role": "user",
            "content": (
                "Begin the enterprise episode. Initial observation:\n"
                + json.dumps(spec["initial_observation"], sort_keys=True)
            ),
        },
    ]
    turns = 0
    while not env.terminated and turns < max_turns:
        turns += 1
        resp = _post_chat(
            base_url,
            model,
            messages,
            spec["tools"],
            api_key=api_key,
            temperature=temperature,
            timeout=timeout,
        )
        msg = resp["choices"][0]["message"]
        messages.append(msg)
        calls = msg.get("tool_calls") or []
        if not calls:
            messages.append(
                {
                    "role": "user",
                    "content": "Call a tool to advance or complete the episode.",
                }
            )
            continue
        for call in calls:
            fn = call["function"]
            raw_args = fn.get("arguments", "{}")
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            res = env.call_tool(fn["name"], args)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id", f"call_{turns}"),
                    "content": json.dumps(res, sort_keys=True),
                }
            )
            if env.terminated:
                break

    replay_ok = env.verify_underlying_replay()
    exported = env.export()
    return {
        "model": model,
        "domain": env.domain,
        "turns": turns,
        "replay_verified": replay_ok,
        "grade": exported["grade"],
        "export_sha256": exported["sha256"],
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="LLM tool-use baseline for Sable Harbor")
    parser.add_argument("--domain", choices=SUPPORTED_DOMAINS, default="tpa_examination")
    parser.add_argument("--suite", default="processing_integrity")
    parser.add_argument("--variant", choices=("CLEAN", "MESSY"), default="MESSY")
    parser.add_argument("--seed", type=int, default=5000)
    parser.add_argument("--periods", type=int, default=1)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--model", required=True)
    parser.add_argument("--api-key-env", default="OPENAI_API_KEY")
    parser.add_argument("--max-turns", type=int, default=80)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)

    env = EnterpriseToolEnv(
        domain=args.domain,
        suite_name=args.suite,
        variant=args.variant,
        seed=args.seed,
        periods=args.periods,
    )
    report = run_llm_episode(
        env,
        base_url=args.base_url,
        model=args.model,
        api_key=os.environ.get(args.api_key_env),
        max_turns=args.max_turns,
    )
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
