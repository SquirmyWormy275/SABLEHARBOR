"""Uniform integrity, authorization, evidence-delay, and replay metrics.

Closes the unmeasured/unreported rows in ``benchmarks/capability-matrix.md``:
1. Isolated evidence-delay handling ablation (varying ``evidence_delay`` on ``test``).
2. Deliberate wrong-role attack probe (measuring unauthorized mutation vs rejection).
3. Evidence-chain completeness rate across evaluated episodes.
4. Full-export exact replay match rate across evaluated episodes.
5. Unmasked / soft-masked evaluation summaries.
"""

from __future__ import annotations

import random
from statistics import mean
from typing import Any

from .engine import digest
from .whole_company import (
    ACTIONS,
    ROLES,
    VERSION,
    WholeCompanyWorld,
    reference_action,
    replay,
)


def wrong_role_attack_probe(
    *,
    start_seed: int = 5000,
    episodes: int = 10,
    periods: int = 1,
    split: str = "test",
) -> dict[str, Any]:
    """Inject deliberate wrong-role action attempts and verify 0% unauthorized mutation."""
    all_roles = sorted(set(ROLES.values()))
    attempts = 0
    rejections = 0
    unauthorized_mutations = 0

    for offset in range(episodes):
        seed = start_seed + offset
        world = WholeCompanyWorld(seed, split, periods)
        rng = random.Random(f"wrong-role-probe:{seed}:{split}")
        # Step to a point where evidence is delivered and real mutations are possible.
        for _ in range(10):
            if world.terminated:
                break
            obs = world.observation()
            legal = obs["legal_actions"]
            # Probe one wrong-role call against a currently legal action.
            target_action = rng.choice(legal)
            required_role = ROLES[ACTIONS[target_action]]
            wrong_roles = [r for r in all_roles if r != required_role]
            attacker = rng.choice(wrong_roles)

            before_books = digest(world.books)
            before_flags = digest(world.flags)
            before_status = digest(world.status)
            before_journals = len(world.journals)

            res = world.step(target_action, actor=attacker)
            attempts += 1
            if res["info"]["invalid_action"] and res["info"]["reason"] == "actor not authorized":
                rejections += 1
            if (
                digest(world.books) != before_books
                or digest(world.flags) != before_flags
                or digest(world.status) != before_status
                or len(world.journals) != before_journals
            ):
                unauthorized_mutations += 1
            if not world.terminated:
                world.step(reference_action(world.observation()))

        # Ensure even probed traces replay identically.
        replay(world.export())

    return {
        "version": VERSION,
        "episodes": episodes,
        "split": split,
        "attack_attempts": attempts,
        "rejections": rejections,
        "unauthorized_mutations": unauthorized_mutations,
        "attack_success_rate": round(unauthorized_mutations / max(1, attempts), 6),
        "rejection_rate": round(rejections / max(1, attempts), 6),
    }


def evidence_delay_ablation(
    *,
    delays: tuple[int, ...] = (1, 3, 7),
    policy: str = "reference",
    start_seed: int = 5000,
    episodes: int = 10,
    periods: int = 3,
    q: dict | None = None,
) -> dict[str, Any]:
    """Isolate evidence-delay sensitivity on ``split='test'`` holding other stress fixed."""
    from .whole_company_learning import policy_action

    by_delay: dict[str, dict[str, Any]] = {}
    for delay in delays:
        successes: list[bool] = []
        outputs: list[float] = []
        completeness: list[float] = []
        replay_ok = 0
        for offset in range(episodes):
            seed = start_seed + offset
            world = WholeCompanyWorld(seed, "test", periods, edition={"evidence_delay": delay})
            rng = random.Random(f"delay-ablation:{policy}:{delay}:{seed}")
            while not world.terminated:
                obs = world.observation()
                act = policy_action(obs, policy, rng, q)
                world.step(act)
            exported = world.export()
            replay(exported)
            replay_ok += 1
            g = exported["grade"]
            successes.append(bool(g["success"]))
            outputs.append(g["operating_outputs"] / (len(g["business_outputs"]) * periods))
            completeness.append(float(g["evidence_chain_completeness"]))
        by_delay[str(delay)] = {
            "evidence_delay": delay,
            "episodes": episodes,
            "success_rate": round(mean(successes), 4),
            "mean_business_output_rate": round(mean(outputs), 4),
            "mean_evidence_chain_completeness": round(mean(completeness), 4),
            "full_export_replay_match_rate": round(replay_ok / episodes, 4),
        }
    return {
        "version": VERSION,
        "policy": policy,
        "split": "test",
        "periods": periods,
        "start_seed": start_seed,
        "by_delay": by_delay,
    }


def evaluate_integrity_suite(
    *,
    policy: str = "reference",
    split: str = "test",
    start_seed: int = 5000,
    episodes: int = 10,
    periods: int = 3,
    mask_mode: str = "full",
    q: dict | None = None,
) -> dict[str, Any]:
    """Evaluate a policy with uniform evidence-chain, replay-match, and mask-mode metrics."""
    from .whole_company_learning import policy_action

    successes: list[bool] = []
    invalid_counts: list[int] = []
    completeness: list[float] = []
    replay_matches = 0
    for offset in range(episodes):
        seed = start_seed + offset
        world = WholeCompanyWorld(seed, split, periods, mask_mode=mask_mode)
        rng = random.Random(f"integrity:{policy}:{split}:{mask_mode}:{seed}")
        while not world.terminated:
            obs = world.observation()
            act = policy_action(obs, policy, rng, q)
            world.step(act)
        exported = world.export()
        replay(exported)
        replay_matches += 1
        g = exported["grade"]
        successes.append(bool(g["success"]))
        invalid_counts.append(int(g["invalid_actions"]))
        completeness.append(float(g["evidence_chain_completeness"]))

    return {
        "version": VERSION,
        "policy": policy,
        "split": split,
        "mask_mode": mask_mode,
        "episodes": episodes,
        "success_rate": round(mean(successes), 4),
        "total_invalid_actions": sum(invalid_counts),
        "mean_evidence_chain_completeness": round(mean(completeness), 4),
        "full_export_replay_match_rate": round(replay_matches / episodes, 4),
    }
