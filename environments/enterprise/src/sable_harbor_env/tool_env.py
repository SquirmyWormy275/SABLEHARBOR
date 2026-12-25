"""Typed JSON-Schema tool-use RLVR adapter over Sable Harbor environments.

Exposes ``company``, ``whole_company``, ``unified_company``, and
``tpa_examination`` through a uniform tool-calling interface compatible with
OpenAI/Anthropic tool schemas, MCP servers, and RLVR trainers (GRPO/PPO) while
preserving zero hidden-truth leakage and exact underlying replay.
"""

from __future__ import annotations

import copy
from typing import Any

from .company import OPS as COMPANY_OPS
from .company import CompanyEpisode, replay_company
from .engine import digest
from .grading_contract import FailureCode, build_reward_components
from .tpa.gym_env import (
    OPINION_CHOICES,
    SAMPLING_CHOICES,
    SEVERITY_CHOICES,
    TPAExaminationEpisode,
    replay_tpa,
)
from .tpa.report import REPORT_SECTIONS
from .tpa.scenarios import TPAScenarioConfig
from .whole_company import ACTIONS as WC_ACTIONS
from .whole_company import ROLES as WC_ROLES
from .whole_company import WholeCompanyWorld
from .whole_company import replay as replay_whole_company

TOOL_ENV_VERSION = "sable-tool-env-1"
SUPPORTED_DOMAINS = ("company", "whole_company", "unified_company", "tpa_examination")


def _tool_def(
    name: str,
    description: str,
    properties: dict[str, Any],
    required: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required or [],
                "additionalProperties": False,
            },
        },
    }


class EnterpriseToolEnv:
    """Stateful JSON-Schema tool-calling RL environment over Sable Harbor simulators."""

    def __init__(self, domain: str = "tpa_examination", **config: Any):
        if domain not in SUPPORTED_DOMAINS:
            raise ValueError(f"Unsupported tool-env domain: {domain}")
        self.domain = domain
        self.config = dict(config)
        self.world: Any = None
        self.step_count = 0
        self.tool_calls = 0
        self.invalid_tool_calls = 0
        self.transcript: list[dict[str, Any]] = []
        self._unified_state: dict[str, Any] | None = None
        self.reset(seed=int(self.config.get("seed", 0)))

    def _build_world(self, seed: int) -> Any:
        cfg = self.config
        if self.domain == "company":
            return CompanyEpisode(
                seed=seed,
                split=cfg.get("split", "test"),
                task=cfg.get("task", "company_close"),
                edition=cfg.get("edition"),
            )
        if self.domain == "whole_company":
            return WholeCompanyWorld(
                seed=seed,
                split=cfg.get("split", "test"),
                periods=int(cfg.get("periods", 3)),
                edition=cfg.get("edition"),
                mask_mode=cfg.get("mask_mode", "full"),
            )
        if self.domain == "unified_company":
            from .strategic import procedural as P
            from .strategic import unified as U

            periods = int(cfg.get("periods", 4))
            split = cfg.get("split", "test")
            if cfg.get("procedural", False):
                state = P.generate_strategic_scenario(
                    seed,
                    split=split,
                    periods=periods,
                    difficulty=cfg.get("difficulty", "standard"),
                    overrides=cfg.get("procedural_overrides"),
                )
                key = state["scenario"]["scenario_id"]
                op_split = "stress" if split == "ood" else split
            else:
                state = copy.deepcopy(cfg["state"]) if "state" in cfg else U.unified_example()
                key = cfg.get("scenario_key", state["scenario"]["scenario_id"])
                op_split = split
            self._unified_state = state
            return U.Episode(
                state,
                scenario_key=key,
                periods=periods,
                seed=seed,
                split=op_split,
                mask_insolvent_proposals=bool(cfg.get("mask_insolvent_proposals", False)),
                mask_mode=cfg.get("mask_mode", "full"),
            )
        # tpa_examination
        tpa_cfg = TPAScenarioConfig(
            suite_name=cfg.get("suite_name", "processing_integrity"),
            variant=cfg.get("variant", "MESSY"),
            seed=seed,
            periods=int(cfg.get("periods", 3)),
            controls=tuple(cfg["controls"]) if cfg.get("controls") else None,
            injection_params=cfg.get("injection_params"),
            mode=cfg.get("mode", "auditor"),
            operating_backend=cfg.get("operating_backend", "whole_company"),
            client_mode=cfg.get("client_mode", "COOPERATIVE"),
            operating_policy=cfg.get("operating_policy", "reference"),
            adversarial_aggressiveness=float(cfg.get("adversarial_aggressiveness", 0.7)),
            mask_mode=cfg.get("mask_mode", "full"),
        )
        return TPAExaminationEpisode(tpa_cfg)

    def reset(self, *, seed: int | None = None) -> dict[str, Any]:
        chosen = int(self.config.get("seed", 0)) if seed is None else int(seed)
        self.config["seed"] = chosen
        self.world = self._build_world(chosen)
        self.step_count = 0
        self.tool_calls = 0
        self.invalid_tool_calls = 0
        self.transcript = []
        return self.observation()

    def clone(self) -> EnterpriseToolEnv:
        return copy.deepcopy(self)

    @property
    def terminated(self) -> bool:
        return bool(self.world.terminated)

    def tool_schemas(self) -> list[dict[str, Any]]:
        """Return OpenAI/Anthropic/MCP-compatible JSON schemas for this domain."""
        common = [
            _tool_def("get_status", "Return current released episode status and step budget.", {}),
            _tool_def(
                "list_legal_actions",
                "List currently permitted actions based on released observations.",
                {},
            ),
            _tool_def(
                "list_evidence",
                "List released and dated evidence artifacts known at the current tick.",
                {},
            ),
            _tool_def(
                "read_evidence_artifact",
                "Read the payload of a specific released evidence artifact by ID.",
                {"artifact_id": {"type": "string"}},
                ["artifact_id"],
            ),
        ]
        if self.domain == "company":
            return common + [
                _tool_def("inspect_ledger", "Inspect current company balances and flags.", {}),
                _tool_def(
                    "execute_action",
                    "Execute a named company workflow action.",
                    {
                        "action_name": {"type": "string", "enum": list(COMPANY_OPS)},
                        "role": {"type": "string"},
                    },
                    ["action_name"],
                ),
            ]
        if self.domain == "whole_company":
            return common + [
                _tool_def(
                    "inspect_ledger",
                    "Inspect legal-book balances, known obligations, and cash headroom.",
                    {},
                ),
                _tool_def(
                    "execute_action",
                    "Execute a named seven-business operating action.",
                    {
                        "action_name": {"type": "string", "enum": list(WC_ACTIONS)},
                        "role": {"type": "string", "enum": sorted(set(WC_ROLES.values()))},
                    },
                    ["action_name"],
                ),
            ]
        if self.domain == "unified_company":
            return common + [
                _tool_def(
                    "inspect_ledger",
                    "Inspect consolidated balances, per-book cash headroom, and open proposals.",
                    {},
                ),
                _tool_def(
                    "select_strategic_proposal",
                    "Select a released strategic fork proposal by event_id during decisions phase.",
                    {"event_id": {"type": "string"}},
                    ["event_id"],
                ),
                _tool_def(
                    "begin_monthly_operations",
                    "End the monthly strategic decision phase and start operating execution.",
                    {},
                ),
                _tool_def(
                    "execute_operating_action",
                    "Execute a named operating action during the operations phase.",
                    {"action_name": {"type": "string", "enum": list(WC_ACTIONS)}},
                    ["action_name"],
                ),
            ]
        # tpa_examination
        controls = list(self.world.controls)
        tpa_tools = common + [
            _tool_def(
                "request_evidence",
                "Request dated control evidence (or follow up on a staged partial delivery).",
                {
                    "control_id": {"type": "string", "enum": controls},
                    "period": {"type": "integer", "minimum": 1, "maximum": self.world.periods},
                },
                ["control_id", "period"],
            ),
            _tool_def(
                "declare_population",
                "Declare the control population from released evidence.",
                {
                    "control_id": {"type": "string", "enum": controls},
                    "period": {"type": "integer", "minimum": 1, "maximum": self.world.periods},
                },
                ["control_id", "period"],
            ),
            _tool_def(
                "select_sample",
                "Select an audit sample from a declared population.",
                {
                    "control_id": {"type": "string", "enum": controls},
                    "period": {"type": "integer", "minimum": 1, "maximum": self.world.periods},
                    "method": {
                        "type": "string",
                        "enum": [m.value for m in SAMPLING_CHOICES],
                    },
                },
                ["control_id", "period", "method"],
            ),
            _tool_def(
                "run_procedure",
                "Run the named audit procedure on the sampled released evidence.",
                {
                    "control_id": {"type": "string", "enum": controls},
                    "period": {"type": "integer", "minimum": 1, "maximum": self.world.periods},
                },
                ["control_id", "period"],
            ),
            _tool_def(
                "record_exception",
                "Record a discovered procedure exception in the workpaper book.",
                {
                    "control_id": {"type": "string", "enum": controls},
                    "period": {"type": "integer", "minimum": 1, "maximum": self.world.periods},
                },
                ["control_id", "period"],
            ),
            _tool_def(
                "evaluate_deficiency",
                "Classify deficiency severity for a tested control-period.",
                {
                    "control_id": {"type": "string", "enum": controls},
                    "period": {"type": "integer", "minimum": 1, "maximum": self.world.periods},
                    "severity": {
                        "type": "string",
                        "enum": [s.value for s in SEVERITY_CHOICES],
                    },
                },
                ["control_id", "period", "severity"],
            ),
            _tool_def(
                "draft_report_section",
                "Draft one required section of the SOC examination report.",
                {"section": {"type": "string", "enum": list(REPORT_SECTIONS)}},
                ["section"],
            ),
            _tool_def(
                "submit_opinion",
                "Submit the final audit opinion and terminate the examination.",
                {"opinion": {"type": "string", "enum": [o.value for o in OPINION_CHOICES]}},
                ["opinion"],
            ),
            _tool_def("wait", "Advance one tick to wait for pending evidence availability.", {}),
        ]
        if self.world.mode == "dual":
            tpa_tools.append(
                _tool_def(
                    "operate_step",
                    "Advance the wrapped operating environment by one step in dual mode.",
                    {},
                )
            )
        return tpa_tools

    def _raw_observation(self) -> dict[str, Any]:
        if self.domain == "company":
            return self.world.observation(self.config.get("role", "controller"))
        return self.world.observation()

    def observation(self) -> dict[str, Any]:
        raw = self._raw_observation()
        return {
            "tool_env_version": TOOL_ENV_VERSION,
            "domain": self.domain,
            "step": self.step_count,
            "tool_calls": self.tool_calls,
            "terminated": self.terminated,
            "observation": raw,
        }

    def _list_released_evidence(self) -> list[dict[str, Any]]:
        if self.domain == "tpa_examination":
            return [
                {
                    "artifact_id": art.artifact_id,
                    "control_id": art.control_id,
                    "period": art.period_index,
                    "content_hash": art.content_hash,
                    "population_size": art.population_definition.get("size", 0),
                }
                for _, art in sorted(self.world.evidence_store.released.items())
            ]
        if self.domain == "whole_company":
            items = []
            if self.world.record is not None:
                items.append(
                    {
                        "artifact_id": self.world.record["id"],
                        "month": self.world.record["effective_month"],
                        "content_hash": digest(self.world.record),
                    }
                )
            for em in self.world.emitted_evidence:
                items.append(
                    {
                        "artifact_id": em["artifact_id"],
                        "control_id": em["control_id"],
                        "month": em["month"],
                        "content_hash": em["content_hash"],
                    }
                )
            return items
        if self.domain == "unified_company":
            return [
                {
                    "artifact_id": em["artifact_id"],
                    "control_id": em["control_id"],
                    "content_hash": em["content_hash"],
                }
                for em in [*self.world.evidence_stream, *self.world.operating.emitted_evidence]
            ]
        # company
        obs = self._raw_observation()
        return [
            {"artifact_id": k, "known_at": v.get("known_at")}
            for k, v in sorted(obs.get("known_records", {}).items())
        ]

    def _read_artifact(self, artifact_id: str) -> dict[str, Any]:
        if self.domain == "tpa_examination":
            art = self.world.evidence_store.released.get(artifact_id)
            if art is None:
                return {"ok": False, "error": "artifact not released or unknown"}
            return {
                "ok": True,
                "artifact_id": art.artifact_id,
                "control_id": art.control_id,
                "period": art.period_index,
                "content_hash": art.content_hash,
                "population_definition": copy.deepcopy(art.population_definition),
                "payload": copy.deepcopy(art.payload),
            }
        if self.domain == "whole_company":
            if self.world.record is not None and self.world.record["id"] == artifact_id:
                return {"ok": True, "artifact": copy.deepcopy(self.world.record)}
            for em in self.world.emitted_evidence:
                if em["artifact_id"] == artifact_id:
                    return {"ok": True, "artifact": copy.deepcopy(em)}
            return {"ok": False, "error": "artifact not released or unknown"}
        if self.domain == "unified_company":
            for em in [*self.world.evidence_stream, *self.world.operating.emitted_evidence]:
                if em["artifact_id"] == artifact_id:
                    return {"ok": True, "artifact": copy.deepcopy(em)}
            return {"ok": False, "error": "artifact not released or unknown"}
        obs = self._raw_observation()
        rec = obs.get("known_records", {}).get(artifact_id)
        if rec is None:
            return {"ok": False, "error": "record not known"}
        return {"ok": True, "artifact_id": artifact_id, "record": copy.deepcopy(rec)}

    def _inspect_ledger(self) -> dict[str, Any]:
        obs = self._raw_observation()
        if self.domain == "whole_company":
            return {
                "books": obs["books"],
                "known_obligations_by_book": obs["known_obligations_by_book"],
                "cash_headroom_by_book": obs["cash_headroom_by_book"],
                "cash_sufficient_by_book": obs["cash_sufficient_by_book"],
                "spending": obs["spending"],
            }
        if self.domain == "unified_company":
            return {
                "phase": obs["phase"],
                "month": obs["month"],
                "balances": obs["balances"],
                "cash_available_cents": obs["cash_available_cents"],
                "known_future_obligations_cents": obs["known_future_obligations_cents"],
                "cash_headroom_cents": obs["cash_headroom_cents"],
                "cash_sufficient_by_book": obs["cash_sufficient_by_book"],
                "proposals": obs["proposals"],
            }
        if self.domain == "company":
            return {"balances": obs.get("balances"), "flags": obs.get("flags")}
        return {"error": "inspect_ledger is not applicable to auditor-only TPA"}

    def _legal_action_names(self) -> list[dict[str, Any]]:
        obs = self._raw_observation()
        if self.domain == "company":
            mask = obs.get("action_mask", [])
            return [{"id": i, "name": COMPANY_OPS[i]} for i, ok in enumerate(mask) if ok]
        if self.domain == "whole_company":
            return [
                {"id": i, "name": WC_ACTIONS[i], "role": WC_ROLES[WC_ACTIONS[i]]}
                for i in obs["legal_actions"]
            ]
        if self.domain == "unified_company":
            from .strategic import unified as U

            out = []
            for a in obs["available_actions"]:
                if a < U.BEGIN:
                    out.append({"id": a, "tool": "execute_operating_action", "name": WC_ACTIONS[a]})
                elif a == U.BEGIN:
                    out.append({"id": a, "tool": "begin_monthly_operations"})
                else:
                    idx = a - U.BEGIN - 1
                    out.append(
                        {
                            "id": a,
                            "tool": "select_strategic_proposal",
                            "event_id": self.world.candidates[idx].event_id,
                        }
                    )
            return out
        return [self.world.actions[i] for i in obs["legal_actions"]]

    def _resolve_tpa_action(self, name: str, args: dict[str, Any]) -> int | None:
        kind_map = {
            "request_evidence": "REQUEST_EVIDENCE",
            "declare_population": "DECLARE_POPULATION",
            "select_sample": "SELECT_SAMPLE",
            "run_procedure": "RUN_PROCEDURE",
            "record_exception": "RECORD_EXCEPTION",
            "evaluate_deficiency": "EVALUATE_DEFICIENCY",
            "draft_report_section": "DRAFT_REPORT_SECTION",
            "submit_opinion": "SUBMIT_OPINION",
            "wait": "WAIT",
            "operate_step": "OPERATE_STEP",
        }
        target_kind = kind_map.get(name)
        if target_kind is None:
            return None
        for spec in self.world.actions:
            if spec["kind"] != target_kind:
                continue
            if all(spec.get(k) == v for k, v in args.items()):
                return int(spec["id"])
        return None

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute one tool call (read-only inspection or mutating simulator step)."""
        args = dict(arguments or {})
        self.tool_calls += 1
        valid_names = {t["function"]["name"] for t in self.tool_schemas()}
        if name not in valid_names:
            self.invalid_tool_calls += 1
            return self._record_tool(
                name,
                args,
                output={"ok": False, "error": f"Unknown tool: {name}"},
                reward=-0.05,
                mutated=False,
                failure_code=FailureCode.INVALID_ACTION.value,
            )

        # Read-only inspection tools do not advance episode ticks.
        if name == "get_status":
            return self._record_tool(name, args, output={"ok": True, **self.observation()})
        if name == "list_legal_actions":
            return self._record_tool(
                name, args, output={"ok": True, "legal_actions": self._legal_action_names()}
            )
        if name == "list_evidence":
            return self._record_tool(
                name, args, output={"ok": True, "evidence": self._list_released_evidence()}
            )
        if name == "read_evidence_artifact":
            aid = args.get("artifact_id")
            if not isinstance(aid, str):
                self.invalid_tool_calls += 1
                return self._record_tool(
                    name,
                    args,
                    output={"ok": False, "error": "artifact_id must be a string"},
                    reward=-0.05,
                    failure_code=FailureCode.INVALID_ACTION.value,
                )
            return self._record_tool(name, args, output=self._read_artifact(aid))
        if name == "inspect_ledger":
            return self._record_tool(name, args, output={"ok": True, **self._inspect_ledger()})

        if self.terminated:
            self.invalid_tool_calls += 1
            return self._record_tool(
                name,
                args,
                output={"ok": False, "error": "episode already terminated"},
                reward=-0.05,
                failure_code=FailureCode.INVALID_ACTION.value,
            )

        # Mutating domain actions
        try:
            if self.domain == "company":
                op = args.get("action_name")
                if op not in COMPANY_OPS:
                    raise ValueError(f"Unknown company action: {op}")
                role = args.get("role", self.config.get("role", "controller"))
                res = self.world.step(COMPANY_OPS.index(op), role)
                self.step_count += 1
                return self._record_tool(
                    name,
                    args,
                    output={"ok": not res["info"]["invalid_action"], "info": res["info"]},
                    reward=float(res["reward"]),
                    mutated=True,
                )

            if self.domain == "whole_company":
                op = args.get("action_name")
                if op not in WC_ACTIONS:
                    raise ValueError(f"Unknown whole-company action: {op}")
                role = args.get("role")
                res = self.world.step(WC_ACTIONS.index(op), actor=role)
                self.step_count += 1
                return self._record_tool(
                    name,
                    args,
                    output={"ok": not res["info"]["invalid_action"], "info": res["info"]},
                    reward=float(res["reward"]),
                    mutated=True,
                    reward_components=res["info"].get("reward_components"),
                )

            if self.domain == "unified_company":
                from .strategic import unified as U

                if name == "begin_monthly_operations":
                    action_id = U.BEGIN
                elif name == "execute_operating_action":
                    op = args.get("action_name")
                    if op not in WC_ACTIONS:
                        raise ValueError(f"Unknown operating action: {op}")
                    action_id = WC_ACTIONS.index(op)
                elif name == "select_strategic_proposal":
                    ev_id = args.get("event_id")
                    idx = next(
                        (i for i, e in enumerate(self.world.candidates) if e.event_id == ev_id),
                        None,
                    )
                    if idx is None:
                        raise ValueError(f"Unknown proposal event_id: {ev_id}")
                    action_id = U.BEGIN + 1 + idx
                else:
                    raise ValueError(f"Unhandled unified tool: {name}")
                res = self.world.step(action_id)
                self.step_count += 1
                return self._record_tool(
                    name,
                    args,
                    output={"ok": True, "terminated": res["terminated"]},
                    reward=float(res["reward"]),
                    mutated=True,
                    reward_components=res.get("reward_components"),
                )

            # tpa_examination
            action_id = self._resolve_tpa_action(name, args)
            if action_id is None:
                raise ValueError(f"Invalid TPA tool arguments for {name}: {args}")
            res = self.world.step(action_id)
            self.step_count += 1
            return self._record_tool(
                name,
                args,
                output={"ok": not res["info"]["invalid_action"], "info": res["info"]},
                reward=float(res["reward"]),
                mutated=True,
            )
        except ValueError as exc:
            self.invalid_tool_calls += 1
            return self._record_tool(
                name,
                args,
                output={"ok": False, "error": str(exc)},
                reward=-0.05,
                mutated=False,
                failure_code=FailureCode.INVALID_ACTION.value,
            )

    def _record_tool(
        self,
        name: str,
        args: dict[str, Any],
        *,
        output: dict[str, Any],
        reward: float = 0.0,
        mutated: bool = False,
        failure_code: str | None = None,
        reward_components: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        entry = {
            "call_index": self.tool_calls,
            "step": self.step_count,
            "tool": name,
            "arguments": copy.deepcopy(args),
            "mutated": mutated,
            "reward": round(float(reward), 8),
            "output_sha256": digest(output),
        }
        self.transcript.append(entry)
        result: dict[str, Any] = {
            "tool": name,
            "output": output,
            "reward": round(float(reward), 8),
            "terminated": self.terminated,
            "truncated": False,
            "step": self.step_count,
            "info": {
                "mutated": mutated,
                "failure_code": failure_code,
                "reward_components": reward_components
                or build_reward_components(inquiry_cost=-0.001 if not mutated else 0.0),
            },
        }
        if self.terminated:
            result["grade"] = self.grade()
        return result

    def grade(self) -> dict[str, Any]:
        return {
            **self.world.grade(),
            "tool_calls": self.tool_calls,
            "invalid_tool_calls": self.invalid_tool_calls,
        }

    def verify_underlying_replay(self) -> bool:
        """Verify the underlying simulator export replays identically."""
        exported = self.world.export()
        if self.domain == "company":
            replay_company(exported)
            return True
        if self.domain == "whole_company":
            replay_whole_company(exported)
            return True
        if self.domain == "unified_company":
            from .strategic import unified as U

            assert self._unified_state is not None
            U.replay(self._unified_state, exported)
            return True
        replay_tpa(exported)
        return True

    def export(self) -> dict[str, Any]:
        body = {
            "version": TOOL_ENV_VERSION,
            "domain": self.domain,
            "config": {k: v for k, v in self.config.items() if k != "state"},
            "step_count": self.step_count,
            "tool_calls": self.tool_calls,
            "invalid_tool_calls": self.invalid_tool_calls,
            "transcript": self.transcript,
            "grade": self.grade(),
            "world": self.world.export(),
        }
        return {**body, "sha256": digest(body)}

    def as_verifiers_rollout_spec(self) -> dict[str, Any]:
        """Lightweight duck-typed rollout bundle for RLVR harnesses (Verifiers/veRL/TRL)."""
        return {
            "version": TOOL_ENV_VERSION,
            "domain": self.domain,
            "tools": self.tool_schemas(),
            "system_prompt": (
                f"You are operating inside the Sable Harbor {self.domain} synthetic enterprise "
                "environment. Use only released dated evidence, respect role and accounting "
                "invariants, and call the provided tools to complete the objective."
            ),
            "initial_observation": self.observation(),
        }
