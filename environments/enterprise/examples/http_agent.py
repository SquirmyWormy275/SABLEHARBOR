"""Trusted demonstration harness: create an episode, then act with its scoped token.

For an untrusted agent, put creation in a separate orchestrator and pass only the
episode ID and episode token into the agent's process. Never mount the manager file.
"""

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

from sable_harbor_env.learning import evidence_policy


def call(url, token, body=None):
    request = Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8790)
    args = parser.parse_args()
    root = f"http://127.0.0.1:{args.port}"
    manager_token = args.token_file.read_text().strip()
    episode = call(root + "/v1/episodes", manager_token, {"seed": 42, "split": "test"})
    episode_id, agent_token = episode["episode_id"], episode["agent_token"]
    while not (episode.get("terminated") or episode.get("truncated")):
        episode = call(
            root + f"/v1/episodes/{episode_id}/step",
            agent_token,
            {
                "action": evidence_policy(episode["observation"]),
                "expected_step": episode["step"],
                "request_id": f"demo_step_{episode['step']}",
            },
        )
    record = call(root + f"/v1/manage/episodes/{episode_id}", manager_token)
    print(
        json.dumps(
            {"episode_id": episode_id, "grade": record["grade"], "head": record["head"]}, indent=2
        )
    )


if __name__ == "__main__":
    main()
