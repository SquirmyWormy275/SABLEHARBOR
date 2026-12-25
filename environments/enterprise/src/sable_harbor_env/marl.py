"""Role-partitioned multi-agent enterprise environment (PettingZoo AEC compatible).

Splits ``WholeCompanyWorld`` into distinct enterprise seats with role-scoped
partial observability, segregation-of-duties (SoD) enforcement, and audited
inter-role handoff requests—without requiring PettingZoo at import time.
"""

from __future__ import annotations

import copy
from typing import Any

from .engine import digest
from .whole_company import ACTIONS, ROLES, WholeCompanyWorld, legal_actions

DEFAULT_SEAT_ROLES: dict[str, tuple[str, ...]] = {
    "operations": (
        "coordinator",
        "people",
        "procurement",
        "freight",
        "mine",
        "willow",
        "foundry",
        "atlas",
        "cradle",
        "advisory",
    ),
    "treasury": ("treasury",),
    "finance": ("finance",),
    "compliance_reviewer": ("compliance", "it", "reviewer"),
    "controller": ("controller",),
}


class RolePartitionedWholeCompanyEnv:
    """Decentralized multi-agent wrapper around ``WholeCompanyWorld``.

    Each seat sees only observations authorized for its role scope plus an
    explicit audited handoff queue. Attempting an action belonging to another
    seat is rejected atomically and increments ``wrong_role_attempts``.
    """

    def __init__(
        self,
        seed: int = 0,
        split: str = "train",
        periods: int = 3,
        *,
        edition: dict | None = None,
        mask_mode: str = "full",
        seat_roles: dict[str, tuple[str, ...]] | None = None,
    ):
        self.seat_roles = dict(seat_roles or DEFAULT_SEAT_ROLES)
        self.agents = list(self.seat_roles)
        self.possible_agents = list(self.seat_roles)
        self._role_to_seat: dict[str, str] = {}
        for seat, roles in self.seat_roles.items():
            for role in roles:
                if role in self._role_to_seat:
                    raise ValueError(f"Duplicate role assignment: {role}")
                self._role_to_seat[role] = seat
        missing = set(ROLES.values()) - set(self._role_to_seat)
        if missing:
            raise ValueError(f"Unassigned whole-company roles: {sorted(missing)}")

        self.seed, self.split, self.periods = seed, split, periods
        self.edition, self.mask_mode = edition, mask_mode
        self.world = WholeCompanyWorld(seed, split, periods, edition=edition, mask_mode=mask_mode)
        self.handoffs: list[dict[str, Any]] = []
        self.rewards: dict[str, float] = dict.fromkeys(self.agents, 0.0)
        self.cumulative_rewards: dict[str, float] = dict.fromkeys(self.agents, 0.0)
        self.terminations: dict[str, bool] = dict.fromkeys(self.agents, False)
        self.truncations: dict[str, bool] = dict.fromkeys(self.agents, False)
        self.infos: dict[str, dict[str, Any]] = {a: {} for a in self.agents}
        self._agent_idx = 0
        self.agent_selection = self.agents[0]

    def reset(self, *, seed: int | None = None) -> dict[str, dict[str, Any]]:
        if seed is not None:
            self.seed = seed
        self.world = WholeCompanyWorld(
            self.seed,
            self.split,
            self.periods,
            edition=self.edition,
            mask_mode=self.mask_mode,
        )
        self.handoffs = []
        self.rewards = dict.fromkeys(self.agents, 0.0)
        self.cumulative_rewards = dict.fromkeys(self.agents, 0.0)
        self.terminations = dict.fromkeys(self.agents, False)
        self.truncations = dict.fromkeys(self.agents, False)
        self.infos = {a: {} for a in self.agents}
        self._select_next_agent(start=0)
        return {seat: self.observe(seat) for seat in self.agents}

    def clone(self) -> RolePartitionedWholeCompanyEnv:
        return copy.deepcopy(self)

    def seat_actions(self, seat: str) -> list[int]:
        allowed_roles = set(self.seat_roles[seat])
        return [i for i, op in enumerate(ACTIONS) if ROLES[op] in allowed_roles]

    def _select_next_agent(self, *, start: int | None = None) -> None:
        if self.world.terminated:
            self.agent_selection = self.agents[0]
            return
        full_obs = self.world.observation()
        all_legal = set(legal_actions(full_obs))
        base = self._agent_idx if start is None else start
        # Prefer next seat with a non-wait legal action so turn-taking does not stall.
        wait_idx = ACTIONS.index("wait")
        for offset in range(len(self.agents)):
            idx = (base + offset) % len(self.agents)
            seat = self.agents[idx]
            owned = set(self.seat_actions(seat))
            if (owned & all_legal) - {wait_idx}:
                self._agent_idx = idx
                self.agent_selection = seat
                return
        # Fall back to the seat that owns ``wait`` (operations/coordinator).
        wait_seat = self._role_to_seat[ROLES["wait"]]
        self._agent_idx = self.agents.index(wait_seat)
        self.agent_selection = wait_seat

    def record_handoff(
        self, from_seat: str, to_seat: str, subject: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Record an audited inter-seat handoff request in the episode trace."""
        if from_seat not in self.seat_roles or to_seat not in self.seat_roles:
            raise ValueError("unknown seat in handoff")
        entry = {
            "id": f"HO-{len(self.handoffs) + 1:04d}",
            "tick": self.world.tick,
            "month": self.world.month,
            "from_seat": from_seat,
            "to_seat": to_seat,
            "subject": subject,
            "payload": copy.deepcopy(payload),
        }
        entry["sha256"] = digest(entry)
        self.handoffs.append(entry)
        return entry

    def observe(self, seat: str) -> dict[str, Any]:
        """Return strictly role-scoped partial observation for ``seat``."""
        if seat not in self.seat_roles:
            raise ValueError(f"Unknown seat: {seat}")
        full = self.world.observation()
        owned = set(self.seat_actions(seat))
        legal = [i for i in full["legal_actions"] if i in owned]
        if self.mask_mode == "full":
            mask = [int(i in legal) for i in range(len(ACTIONS))]
        elif self.mask_mode == "role_only":
            mask = [int(i in owned and not self.world.terminated) for i in range(len(ACTIONS))]
        else:
            mask = [int(not self.world.terminated) for _ in range(len(ACTIONS))]

        scoped: dict[str, Any] = {
            "seat": seat,
            "roles": list(self.seat_roles[seat]),
            "month": full["month"],
            "periods": full["periods"],
            "tick": full["tick"],
            "remaining_in_month": full["remaining_in_month"],
            "terminal": full["terminal"],
            "evidence_available": full["evidence"] is not None,
            "status": dict(full["status"]),
            "flags": {k: full["flags"][k] for k in ACTIONS if ROLES[k] in self.seat_roles[seat]},
            "handoff_inbox": [h for h in self.handoffs if h["to_seat"] == seat],
            "authorized_actions": sorted(owned),
            "legal_actions": legal,
            "action_mask": mask,
            "features": list(full["features"]),
        }
        if seat in {"treasury", "finance", "controller"}:
            scoped["books"] = full["books"]
            scoped["cash_headroom_by_book"] = full["cash_headroom_by_book"]
            scoped["cash_sufficient_by_book"] = full["cash_sufficient_by_book"]
            scoped["known_obligations_by_book"] = full["known_obligations_by_book"]
            scoped["due_claims"] = full["due_claims"]
            scoped["host_due"] = full["host_due"]
            scoped["spending"] = full["spending"]
        if seat in {"operations", "controller"}:
            scoped["supply_units"] = full["supply_units"]
            scoped["service"] = full["service"]
            scoped["research"] = full["research"]
            scoped["batch"] = full["batch"]
        if seat in {"compliance_reviewer", "controller"}:
            scoped["permissions"] = full["permissions"]
            scoped["emitted_evidence_count"] = full["emitted_evidence_count"]
        return scoped

    def step(self, action: int | None, *, seat: str | None = None) -> dict[str, Any]:
        """Execute ``action`` as ``seat`` (defaults to ``agent_selection``)."""
        active = self.agent_selection if seat is None else seat
        if active not in self.seat_roles:
            raise ValueError(f"Unknown seat: {active}")
        if self.world.terminated:
            self.terminations = dict.fromkeys(self.agents, True)
            return {
                "seat": active,
                "observation": self.observe(active),
                "reward": 0.0,
                "terminated": True,
                "info": {"reason": "world terminated"},
            }
        if type(action) is not int or not 0 <= action < len(ACTIONS):
            raise ValueError("action must be a valid discrete integer")

        op = ACTIONS[action]
        required_role = ROLES[op]
        # Pass the seat's matching role if authorized, else a mismatching seat role so SoD fires.
        if required_role in self.seat_roles[active]:
            actor_role = required_role
        else:
            actor_role = self.seat_roles[active][0]

        res = self.world.step(action, actor=actor_role)
        reward = float(res["reward"])

        # Credit acting seat with step reward; distribute terminal/close bonus across all seats.
        self.rewards = dict.fromkeys(self.agents, 0.0)
        if op == "close" and not res["info"]["invalid_action"]:
            share = round(reward / len(self.agents), 8)
            for a in self.agents:
                self.rewards[a] = share
        else:
            self.rewards[active] = reward
        for a, r in self.rewards.items():
            self.cumulative_rewards[a] = round(self.cumulative_rewards[a] + r, 8)

        # Record automatic audited handoff when a cross-seat dependency unlocks.
        if not res["info"]["invalid_action"] and op in {
            "roster",
            "buy",
            "access",
            "reconcile",
            "close_review",
        }:
            target = (
                "treasury"
                if op in {"roster", "buy"}
                else "compliance_reviewer"
                if op in {"access", "reconcile"}
                else "controller"
            )
            if target != active:
                self.record_handoff(active, target, f"ready_after_{op}", {"action": op})

        self.infos[active] = {
            **res["info"],
            "seat": active,
            "sod_violation": actor_role != required_role,
        }
        if self.world.terminated:
            self.terminations = dict.fromkeys(self.agents, True)
        else:
            self._select_next_agent(start=(self.agents.index(active) + 1) % len(self.agents))

        return {
            "seat": active,
            "observation": self.observe(active),
            "reward": reward,
            "terminated": self.world.terminated,
            "info": self.infos[active],
        }

    def grade(self) -> dict[str, Any]:
        return {
            **self.world.grade(),
            "seat_cumulative_rewards": dict(self.cumulative_rewards),
            "handoff_count": len(self.handoffs),
            "seats": list(self.agents),
        }

    def export(self) -> dict[str, Any]:
        return {
            "marl_version": "whole-company-marl-1",
            "seat_roles": {k: list(v) for k, v in self.seat_roles.items()},
            "handoffs": list(self.handoffs),
            "seat_cumulative_rewards": dict(self.cumulative_rewards),
            "world": self.world.export(),
        }


def pettingzoo_aec_env(**kwargs: Any):
    """Return a PettingZoo ``AECEnv`` wrapping ``RolePartitionedWholeCompanyEnv``."""
    import numpy as np
    from gymnasium import spaces
    from pettingzoo import AECEnv

    class _SableHarborAECEnv(AECEnv):
        metadata = {"name": "sable_harbor_whole_company_marl_v1", "render_modes": ["ansi"]}

        def __init__(self, **inner_kwargs: Any):
            super().__init__()
            self._env = RolePartitionedWholeCompanyEnv(**inner_kwargs)
            self.possible_agents = list(self._env.possible_agents)
            self.agents = list(self._env.agents)
            probe = self._env.observe(self.agents[0])
            feat_len = len(probe["features"])
            self._obs_space = spaces.Dict(
                {
                    "features": spaces.Box(
                        low=-(10**9), high=10**9, shape=(feat_len,), dtype=np.int64
                    ),
                    "action_mask": spaces.MultiBinary(len(ACTIONS)),
                }
            )
            self._act_space = spaces.Discrete(len(ACTIONS))
            self.observation_spaces = {a: self._obs_space for a in self.possible_agents}
            self.action_spaces = {a: self._act_space for a in self.possible_agents}

        def observation_space(self, agent: str):
            return self._obs_space

        def action_space(self, agent: str):
            return self._act_space

        def reset(self, seed: int | None = None, options: dict | None = None):
            self._env.reset(seed=seed)
            self.agents = list(self._env.possible_agents)
            self.rewards = dict.fromkeys(self.agents, 0.0)
            self._cumulative_rewards = dict.fromkeys(self.agents, 0.0)
            self.terminations = dict.fromkeys(self.agents, False)
            self.truncations = dict.fromkeys(self.agents, False)
            self.infos = {a: {} for a in self.agents}
            self.agent_selection = self._env.agent_selection

        def observe(self, agent: str):
            obs = self._env.observe(agent)
            return {
                "features": np.asarray(obs["features"], dtype=np.int64),
                "action_mask": np.asarray(obs["action_mask"], dtype=np.int8),
            }

        def step(self, action: int | None):
            agent = self.agent_selection
            if self.terminations[agent] or self.truncations[agent]:
                self._was_dead_step(action)
                return
            self._env.step(int(action), seat=agent)
            self.rewards = dict(self._env.rewards)
            self._accumulate_rewards()
            self.terminations = dict(self._env.terminations)
            self.truncations = dict(self._env.truncations)
            self.infos = {a: dict(v) for a, v in self._env.infos.items()}
            self.agent_selection = self._env.agent_selection

        def render(self):
            return str(self._env.world.observation())

    return _SableHarborAECEnv(**kwargs)
