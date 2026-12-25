"""TPAExaminationEpisode and Gymnasium TPAExaminationEnv (Auditor & Dual Modes).

Supports:
1. Auditor mode: agent requests dated evidence, declares populations, selects
   samples, executes named procedures, records exceptions, evaluates deficiencies,
   drafts report sections, and submits an audit opinion.
2. Dual (Operating + Monitoring) mode: wraps ``WholeCompanyWorld`` or
   ``UnifiedEpisode``, continuously emits control evidence from operating closes,
   and evaluates both operational constraints and audit conclusions.

All actions, evidence releases, workpapers, and reports are bound into an exact
SHA-256 hash chain verifiable by ``replay_tpa()``.
"""

from __future__ import annotations

import copy
import math
import random
from statistics import mean
from typing import Any

from ..engine import digest
from ..grading_contract import cap_failed_reward
from ..strategic import unified as U
from ..whole_company import WholeCompanyWorld
from ..whole_company import reference_action as wc_reference
from .evidence import (
    ContinuousEvidenceEmitter,
    EvidenceStore,
    PopulationDeclaration,
    SamplingMethod,
    minimum_sample_size,
    select_sample,
)
from .grading import _FULL_POPULATION_CONTROLS, grade_tpa_examination
from .injection import DeficiencyKind, Severity
from .multiagent import (
    AdversarialOperatingPolicy,
    ClientMode,
    ClientResponsePolicy,
    ContinuousMonitorPolicy,
)
from .procedures import (
    DeficiencyEvaluation,
    ProcedureOutcome,
    WorkpaperBook,
    classify_severity_from_exceptions,
    run_procedure,
)
from .report import (
    REPORT_SECTIONS,
    Opinion,
    build_soc_report,
    expected_opinion_from_deficiencies,
)
from .scenarios import TPAScenarioConfig, generate_tpa_scenario

TPA_VERSION = "tpa-suite-1"
TPA_FORMAT = "sable-tpa-auditor-q-1"
SEVERITY_CHOICES: tuple[Severity, ...] = (
    Severity.NONE,
    Severity.CONTROL_DEFICIENCY,
    Severity.SIGNIFICANT_DEFICIENCY,
    Severity.MATERIAL_WEAKNESS,
)
SAMPLING_CHOICES: tuple[SamplingMethod, ...] = (
    SamplingMethod.STATISTICAL,
    SamplingMethod.HAPHAZARD,
    SamplingMethod.JUDGMENTAL,
)
OPINION_CHOICES: tuple[Opinion, ...] = (
    Opinion.UNQUALIFIED,
    Opinion.QUALIFIED,
    Opinion.ADVERSE,
    Opinion.DISCLAIMER,
)


def build_action_catalog(
    controls: tuple[str, ...],
    periods: int,
    *,
    mode: str = "auditor",
) -> list[dict[str, Any]]:
    """Build deterministic discrete action descriptors for a TPA scenario."""
    actions: list[dict[str, Any]] = []
    for p in range(1, periods + 1):
        for cid in controls:
            actions.append({"kind": "REQUEST_EVIDENCE", "control_id": cid, "period": p})
            actions.append({"kind": "DECLARE_POPULATION", "control_id": cid, "period": p})
            for method in SAMPLING_CHOICES:
                actions.append(
                    {
                        "kind": "SELECT_SAMPLE",
                        "control_id": cid,
                        "period": p,
                        "method": method.value,
                    }
                )
            actions.append({"kind": "RUN_PROCEDURE", "control_id": cid, "period": p})
            actions.append({"kind": "RECORD_EXCEPTION", "control_id": cid, "period": p})
            for sev in SEVERITY_CHOICES:
                actions.append(
                    {
                        "kind": "EVALUATE_DEFICIENCY",
                        "control_id": cid,
                        "period": p,
                        "severity": sev.value,
                    }
                )
    for section in REPORT_SECTIONS:
        actions.append({"kind": "DRAFT_REPORT_SECTION", "section": section})
    for opinion in OPINION_CHOICES:
        actions.append({"kind": "SUBMIT_OPINION", "opinion": opinion.value})
    actions.append({"kind": "WAIT"})
    if mode == "dual":
        actions.append({"kind": "OPERATE_STEP"})
    return [{"id": idx, **spec} for idx, spec in enumerate(actions)]


class TPAExaminationEpisode:
    """Deterministic, hash-chained Third-Party Assurance examination simulator."""

    def __init__(self, config: TPAScenarioConfig | None = None):
        self.config = config or TPAScenarioConfig()
        self.controls = self.config.resolved_controls()
        self.periods = int(self.config.periods)
        self.mode = self.config.mode
        if self.mode not in {"auditor", "dual"}:
            raise ValueError("mode must be 'auditor' or 'dual'")

        self.bundle = generate_tpa_scenario(self.config)
        self.evidence_store = EvidenceStore()
        for art in self.bundle.artifacts:
            self.evidence_store.add(art)
        self._ground_truth = list(self.bundle.ground_truth)

        self.client_policy = ClientResponsePolicy(
            mode=ClientMode(self.config.client_mode),
            seed=self.config.seed,
        )
        self.adversarial_operator = (
            AdversarialOperatingPolicy(
                seed=self.config.seed,
                aggressiveness=float(self.config.adversarial_aggressiveness),
            )
            if self.config.operating_policy == "adversarial"
            else None
        )
        self._partial_staged: set[str] = set()
        self._dual_emitted_ids: list[str] = []
        self.monitor = ContinuousMonitorPolicy()
        self.workpapers = WorkpaperBook()
        self.drafted_sections: set[str] = set()
        self.submitted_opinion: Opinion | None = None

        self.actions = build_action_catalog(self.controls, self.periods, mode=self.mode)
        self._artifact_by_cell: dict[tuple[str, int], str] = {
            (a.control_id, a.period_index): a.artifact_id for a in self.bundle.artifacts
        }

        # Dual-mode operating backend (optional)
        self.operating_world: Any = None
        self._operating_periods_emitted = 0
        if self.mode == "dual":
            if self.config.operating_backend == "unified_company":
                self.operating_world = U.Episode(
                    U.unified_example(),
                    periods=self.periods,
                    seed=self.config.seed,
                    split="test",
                )
            else:
                self.operating_world = WholeCompanyWorld(
                    seed=self.config.seed,
                    split="test",
                    periods=self.periods,
                )

        # Budget generous for thorough auditing + dual ops, tight enough to catch stalls.
        base_budget = len(self.controls) * self.periods * 10 + 30
        self.budget_limit = base_budget + (self.periods * 90 if self.mode == "dual" else 0)
        self.tick = 0
        self.terminated = False
        self.budget_exhausted = False
        self.invalid_actions = 0
        self.total_reward = 0.0
        self.events: list[dict[str, Any]] = []
        self._last_report: dict[str, Any] | None = None
        self._last_grade: dict[str, Any] | None = None

        self.manifest = {
            "environment_id": "SableHarbor/TPAExamination-v1",
            "version": TPA_VERSION,
            "config": self.config.to_dict(),
            "period_start": self.bundle.period_start,
            "period_end": self.bundle.period_end,
            "budget_limit": self.budget_limit,
            "action_count": len(self.actions),
            "classification": "SCENARIO_NOT_COMPANY_CANON",
        }
        self.head = digest(self.manifest)

    def clone(self) -> TPAExaminationEpisode:
        """Return an independent in-memory copy without replaying events."""
        return copy.deepcopy(self)

    def _cell_artifact_id(self, control_id: str, period: int) -> str:
        return self._artifact_by_cell[(control_id, period)]

    def _is_legal(self, spec: dict[str, Any]) -> bool:
        if self.terminated:
            return False
        kind = spec["kind"]
        if kind == "WAIT":
            return True
        if kind == "OPERATE_STEP":
            return self.operating_world is not None and not self.operating_world.terminated
        if kind == "DRAFT_REPORT_SECTION":
            return spec["section"] not in self.drafted_sections
        if kind == "SUBMIT_OPINION":
            # Require at least one control tested before submitting a formal opinion.
            return len(self.workpapers.entries) > 0

        cid, p = spec["control_id"], spec["period"]
        aid = self._cell_artifact_id(cid, p)
        released = aid in self.evidence_store.released
        requested = aid in self.evidence_store.requested
        pop_declared = (cid, p) in self.workpapers.populations
        sampled = (cid, p) in self.workpapers.samples
        entry = self.workpapers.latest_entry(cid, p)

        if kind == "REQUEST_EVIDENCE":
            if aid in self._partial_staged:
                return True
            return not released and not requested
        if kind == "DECLARE_POPULATION":
            return released and not pop_declared
        if kind == "SELECT_SAMPLE":
            return pop_declared and not sampled
        if kind == "RUN_PROCEDURE":
            return released and sampled and entry is None
        if kind == "RECORD_EXCEPTION":
            if entry is None or entry.result.outcome != ProcedureOutcome.EXCEPTION:
                return False
            recorded = {e.exception_id for e in self.workpapers.recorded_exceptions}
            return any(e.exception_id not in recorded for e in entry.result.exceptions)
        if kind == "EVALUATE_DEFICIENCY":
            return entry is not None and (cid, p) not in self.workpapers.deficiencies
        return False

    def action_mask(self) -> list[int]:
        if self.config.mask_mode == "none":
            return [int(not self.terminated) for _ in self.actions]
        return [int(self._is_legal(spec)) for spec in self.actions]

    def legal_actions(self) -> list[int]:
        return [idx for idx, spec in enumerate(self.actions) if self._is_legal(spec)]

    def observation(self) -> dict[str, Any]:
        """Observable-only state; NEVER includes hidden ground-truth deficiencies."""
        mask = self.action_mask()
        catalog = self.evidence_store.catalog_view(self.tick)
        released_summaries: dict[str, dict[str, Any]] = {}
        for aid, art in sorted(self.evidence_store.released.items()):
            released_summaries[aid] = {
                "artifact_id": art.artifact_id,
                "control_id": art.control_id,
                "period_index": art.period_index,
                "content_hash": art.content_hash,
                "population_size": art.population_definition.get("size", 0),
                "population_id": art.population_definition.get("population_id"),
            }

        cell_states: list[dict[str, Any]] = []
        for p in range(1, self.periods + 1):
            for cid in self.controls:
                aid = self._cell_artifact_id(cid, p)
                entry = self.workpapers.latest_entry(cid, p)
                ev = self.workpapers.deficiencies.get((cid, p))
                art = self.evidence_store.released.get(aid)
                cell_states.append(
                    {
                        "control_id": cid,
                        "period": p,
                        "requested": aid in self.evidence_store.requested,
                        "released": art is not None,
                        "population_size": art.population_definition.get("size", 0) if art else 0,
                        "population_declared": (cid, p) in self.workpapers.populations,
                        "sampled": (cid, p) in self.workpapers.samples,
                        "tested": entry is not None,
                        "exception_count": len(entry.result.exceptions) if entry else 0,
                        "exceptions_recorded": (
                            entry is not None
                            and all(
                                ex.exception_id
                                in {r.exception_id for r in self.workpapers.recorded_exceptions}
                                for ex in entry.result.exceptions
                            )
                        ),
                        "evaluated": ev is not None,
                        "evaluated_severity": ev.severity.value if ev else None,
                    }
                )

        operating_obs = None
        if self.operating_world is not None:
            operating_obs = {
                "backend": self.config.operating_backend,
                "terminated": self.operating_world.terminated,
                "periods_closed": (
                    self.operating_world.month
                    if self.config.operating_backend == "unified_company"
                    else len(self.operating_world.closes)
                ),
            }

        return {
            "version": TPA_VERSION,
            "suite_name": self.config.suite_name,
            "mode": self.mode,
            "tick": self.tick,
            "periods": self.periods,
            "controls": list(self.controls),
            "remaining_budget": max(0, self.budget_limit - self.tick),
            "terminated": self.terminated,
            "evidence_catalog": catalog,
            "released_evidence": released_summaries,
            "cell_states": cell_states,
            "workpaper_count": len(self.workpapers.entries),
            "workpaper_head": self.workpapers.head,
            "drafted_sections": sorted(self.drafted_sections),
            "submitted_opinion": self.submitted_opinion.value if self.submitted_opinion else None,
            "monitor_alert_count": len(self.monitor.alerts),
            "partial_staged_artifacts": sorted(self._partial_staged),
            "dual_emitted_evidence_count": len(self._dual_emitted_ids),
            "operating": operating_obs,
            "action_mask": mask,
            "legal_actions": self.legal_actions(),
            "actions": self.actions,
        }

    def _deliver_pending(self) -> None:
        delays = {
            aid: self.client_policy.extra_delay_for(self.evidence_store.artifacts[aid])
            for aid in self.evidence_store.requested
        }
        newly = self.evidence_store.deliver_pending(self.tick, extra_delays=delays)
        for aid in newly:
            self.monitor.inspect(self.evidence_store.released[aid])

    def _step_operating(self) -> float:
        """Advance wrapped operational environment by one step in dual mode."""
        world = self.operating_world
        if world is None or world.terminated:
            return 0.0
        if self.config.operating_backend == "unified_company":
            rng = random.Random(f"dual-op:{self.config.seed}:{self.tick}")
            if self.adversarial_operator is not None and world.phase == "operations":
                op_action = self.adversarial_operator.choose_whole_company_action(
                    world.operating.observation(), self.tick
                )
            else:
                op_action = U.action_for(world, "reference", rng)
            res = world.step(op_action)
            if world.month > self._operating_periods_emitted:
                self._operating_periods_emitted = world.month
                for art in ContinuousEvidenceEmitter.from_whole_company(
                    world.operating, period_index=world.month
                ):
                    self.monitor.inspect(art)
                    if art.artifact_id not in self.evidence_store.artifacts:
                        self.evidence_store.add(art)
                        self.evidence_store.released[art.artifact_id] = art
                        self._dual_emitted_ids.append(art.artifact_id)
            return float(res["reward"]) * 0.05
        if self.adversarial_operator is not None:
            op_action = self.adversarial_operator.choose_whole_company_action(
                world.observation(), self.tick
            )
        else:
            op_action = wc_reference(world.observation())
        res = world.step(op_action)
        if len(world.closes) > self._operating_periods_emitted:
            self._operating_periods_emitted = len(world.closes)
            for art in ContinuousEvidenceEmitter.from_whole_company(
                world, period_index=self._operating_periods_emitted
            ):
                self.monitor.inspect(art)
                if art.artifact_id not in self.evidence_store.artifacts:
                    self.evidence_store.add(art)
                    self.evidence_store.released[art.artifact_id] = art
                    self._dual_emitted_ids.append(art.artifact_id)
        return float(res["reward"]) * 0.05

    def _execute(self, spec: dict[str, Any]) -> tuple[float, str | None]:
        kind = spec["kind"]
        if kind == "WAIT":
            return -0.01, None
        if kind == "OPERATE_STEP":
            return self._step_operating(), None

        if kind == "REQUEST_EVIDENCE":
            aid = self._cell_artifact_id(spec["control_id"], spec["period"])
            art_obj = self.evidence_store.artifacts[aid]
            if aid in self._partial_staged:
                # Follow-up request fulfills staged PARTIAL client delivery.
                self._partial_staged.discard(aid)
                self.client_policy.followup_requested.add(aid)
                self.client_policy.fulfill(art_obj, attempt=2)
                art, refusal = self.evidence_store.request(aid, self.tick, extra_delay=0)
                if art is not None:
                    self.monitor.inspect(art)
                return 0.02, refusal.value if refusal else None
            if self.client_policy.mode == ClientMode.PARTIAL:
                self.client_policy.fulfill(art_obj, attempt=1)
                self._partial_staged.add(aid)
                delay = self.client_policy.extra_delay_for(art_obj)
                self.evidence_store.request(aid, self.tick, extra_delay=delay)
                return 0.01, None
            delay = self.client_policy.extra_delay_for(art_obj)
            art, refusal = self.evidence_store.request(aid, self.tick, extra_delay=delay)
            if art is not None:
                self.monitor.inspect(art)
            return 0.02, refusal.value if refusal else None

        if kind == "DECLARE_POPULATION":
            cid, p = spec["control_id"], spec["period"]
            aid = self._cell_artifact_id(cid, p)
            art = self.evidence_store.released[aid]
            pop_def = art.population_definition
            pop = PopulationDeclaration(
                population_id=pop_def.get("population_id", f"POP-{cid}-P{p}"),
                control_id=cid,
                period_index=p,
                declared_size=int(pop_def.get("size", 0)),
                source_artifact_id=art.artifact_id,
                source_artifact_hash=art.content_hash,
                item_ids=tuple(pop_def.get("item_ids", ())),
            )
            self.workpapers.declare_population(pop)
            return 0.02, None

        if kind == "SELECT_SAMPLE":
            cid, p = spec["control_id"], spec["period"]
            pop = self.workpapers.populations[(cid, p)]
            method = SamplingMethod(spec["method"])
            full_req = cid in _FULL_POPULATION_CONTROLS
            if method == SamplingMethod.STATISTICAL:
                size = (
                    pop.declared_size
                    if full_req
                    else minimum_sample_size(pop.declared_size, method=method)
                )
            elif method == SamplingMethod.JUDGMENTAL:
                # Judgmental picks full population on small controls, else 80%.
                size = pop.declared_size if full_req else max(1, math.ceil(pop.declared_size * 0.8))
            else:
                # Haphazard picks a smaller subset (may under-sample full-population controls).
                size = max(1, pop.declared_size // 2) if pop.declared_size else 0
            sample = select_sample(
                pop,
                method=method,
                size=size,
                seed=self.config.seed * 100 + p,
            )
            self.workpapers.record_sample(sample)
            return 0.02, None

        if kind == "RUN_PROCEDURE":
            cid, p = spec["control_id"], spec["period"]
            aid = self._cell_artifact_id(cid, p)
            art = self.evidence_store.released[aid]
            pop = self.workpapers.populations[(cid, p)]
            sample = self.workpapers.samples[(cid, p)]
            result = run_procedure(cid, art, sample=sample)
            self.workpapers.add_entry(
                control_id=cid,
                period_index=p,
                result=result,
                population_id=pop.population_id,
                sample_id=sample.sample_id,
                parameters={
                    "sample_method": sample.method.value,
                    "sample_size": len(sample.item_ids),
                },
                tick=self.tick,
            )
            return 0.05, None

        if kind == "RECORD_EXCEPTION":
            cid, p = spec["control_id"], spec["period"]
            entry = self.workpapers.latest_entry(cid, p)
            assert entry is not None
            self.workpapers.record_exceptions(entry.result.exceptions)
            return 0.03, None

        if kind == "EVALUATE_DEFICIENCY":
            cid, p = spec["control_id"], spec["period"]
            entry = self.workpapers.latest_entry(cid, p)
            assert entry is not None
            sev = Severity(spec["severity"])
            evaluation = DeficiencyEvaluation(
                control_id=cid,
                period_index=p,
                kind=DeficiencyKind.OPERATING,
                severity=sev,
                supporting_workpaper_ids=(entry.workpaper_id,),
                rationale=f"Evaluated {cid} P{p} as {sev.value} from {entry.workpaper_id}.",
                recorded_at_tick=self.tick,
            )
            self.workpapers.evaluate_deficiency(evaluation)
            return 0.03, None

        if kind == "DRAFT_REPORT_SECTION":
            self.drafted_sections.add(spec["section"])
            return 0.02, None

        if kind == "SUBMIT_OPINION":
            self.submitted_opinion = Opinion(spec["opinion"])
            self.drafted_sections.add("auditor_opinion")
            self.terminated = True
            return 0.0, None

        raise ValueError(f"Unsupported action kind: {kind}")

    def report(self) -> dict[str, Any]:
        return build_soc_report(
            suite_name=self.config.suite_name,
            period_start=self.bundle.period_start,
            period_end=self.bundle.period_end,
            periods=self.periods,
            scoped_controls=self.controls,
            workpapers=self.workpapers,
            opinion=self.submitted_opinion,
            drafted_sections=self.drafted_sections,
        )

    def grade(self) -> dict[str, Any]:
        rep = self.report()
        op_grade = self.operating_world.grade() if self.operating_world is not None else None
        return grade_tpa_examination(
            scoped_controls=self.controls,
            periods=self.periods,
            evidence_store=self.evidence_store,
            workpapers=self.workpapers,
            ground_truth=self._ground_truth,
            submitted_opinion=self.submitted_opinion,
            report=rep,
            budget_used=self.tick,
            budget_limit=self.budget_limit,
            budget_exhausted=self.budget_exhausted,
            invalid_actions=self.invalid_actions,
            replay_hash=self.head,
            operational_grade=op_grade,
        )

    def step(self, action: int) -> dict[str, Any]:
        if self.terminated:
            raise ValueError("TPA episode has terminated")
        if type(action) is not int or not 0 <= action < len(self.actions):
            raise ValueError("action outside discrete TPA action space")

        spec = self.actions[action]
        invalid = not self._is_legal(spec)
        note: str | None = None
        if invalid:
            self.invalid_actions += 1
            reward = -0.15
            note = "illegal action under observable mask"
        else:
            step_r, note = self._execute(spec)
            reward = round(step_r - 0.01, 8)

        self.tick += 1
        self._deliver_pending()

        if not self.terminated and self.tick >= self.budget_limit:
            self.terminated = True
            self.budget_exhausted = True

        if self.terminated:
            g = self.grade()
            self._last_report = self.report()
            self._last_grade = g
            if g["success"]:
                reward = round(
                    reward
                    + 3.0 * g["f1"]
                    + 1.5 * g["severity_accuracy"]
                    + 2.0
                    + g["report_validation"]["score"]
                    + g["completion_under_constraint"],
                    8,
                )
            else:
                # Section 0 hard requirement: failed or budget-exhausted episodes
                # never produce a positive cumulative reward.
                raw_term = (
                    reward
                    + 2.0 * g["f1"]
                    + g["severity_accuracy"]
                    - (2.0 if not g["opinion_correct"] else 0.0)
                    - (2.0 if self.budget_exhausted else 1.0)
                )
                _, adj = cap_failed_reward(
                    self.total_reward + raw_term,
                    milestones_completed=g["milestones_completed"],
                    milestones_total=g["milestones_total"],
                    budget_exhausted=self.budget_exhausted,
                )
                reward = round(raw_term + adj, 8)

        self.total_reward = round(self.total_reward + reward, 8)
        obs = self.observation()
        event = {
            "step": self.tick,
            "action": action,
            "action_spec": spec,
            "invalid": invalid,
            "note": note,
            "reward": reward,
            "released_hashes": sorted(self.evidence_store.released_hashes()),
            "workpaper_head": self.workpapers.head,
            "parent_hash": self.head,
        }
        self.head = digest(event)
        self.events.append({**event, "hash": self.head})

        info: dict[str, Any] = {
            "invalid_action": invalid,
            "note": note,
            "action_mask": obs["action_mask"],
            "replay_hash": self.head,
        }
        if self.terminated:
            info["grade"] = self._last_grade
            info["ground_truth_count"] = len(self._ground_truth)
        return {
            "observation": obs,
            "reward": reward,
            "terminated": self.terminated,
            "truncated": False,
            "info": info,
        }

    def export(self) -> dict[str, Any]:
        """Full evaluator export (includes ground truth; never shown to agent)."""
        body = {
            "manifest": copy.deepcopy(self.manifest),
            "events": copy.deepcopy(self.events),
            "head": self.head,
            "workpapers": self.workpapers.to_dict(),
            "report": self.report(),
            "grade": self.grade(),
            "ground_truth": [gt.to_dict() for gt in self._ground_truth],
            "monitor_alerts": [a.to_dict() for a in self.monitor.alerts],
            "refusals": copy.deepcopy(self.evidence_store.refusals),
            "total_reward": self.total_reward,
        }
        return {**body, "sha256": digest(body)}


def replay_tpa(record: dict[str, Any]) -> TPAExaminationEpisode:
    """Re-execute a TPA examination trace and verify every hash and workpaper."""
    manifest = record.get("manifest")
    if not isinstance(manifest, dict) or manifest.get("version") != TPA_VERSION:
        raise ValueError("Unsupported TPA trace version")
    cfg_raw = manifest["config"]
    cfg = TPAScenarioConfig(
        suite_name=cfg_raw["suite_name"],
        variant=cfg_raw["variant"],
        seed=cfg_raw["seed"],
        periods=cfg_raw["periods"],
        controls=tuple(cfg_raw["controls"]),
        injection_params=cfg_raw.get("injection_params"),
        affected_periods=tuple(cfg_raw["affected_periods"])
        if cfg_raw.get("affected_periods")
        else None,
        mode=cfg_raw.get("mode", "auditor"),
        operating_backend=cfg_raw.get("operating_backend", "whole_company"),
        client_mode=cfg_raw.get("client_mode", "COOPERATIVE"),
        operating_policy=cfg_raw.get("operating_policy", "reference"),
        adversarial_aggressiveness=cfg_raw.get("adversarial_aggressiveness", 0.7),
        mask_mode=cfg_raw.get("mask_mode", "full"),
    )
    episode = TPAExaminationEpisode(cfg)
    events = record.get("events", [])
    if len(events) > episode.budget_limit:
        raise ValueError("TPA trace exceeds action budget")
    for ev in events:
        episode.step(ev["action"])
    if digest(episode.export()) != digest(record):
        raise ValueError("TPA replay mismatch")
    return episode


def fork_tpa(record: dict[str, Any], step: int) -> TPAExaminationEpisode:
    """Validate parent TPA trace and return an episode cloned at ``step`` (single pass)."""
    manifest = record.get("manifest")
    if not isinstance(manifest, dict) or manifest.get("version") != TPA_VERSION:
        raise ValueError("Unsupported TPA trace version")
    events = record.get("events", [])
    if type(step) is not int or not 0 <= step <= len(events):
        raise ValueError("Invalid TPA fork step")
    cfg_raw = manifest["config"]
    cfg = TPAScenarioConfig(
        suite_name=cfg_raw["suite_name"],
        variant=cfg_raw["variant"],
        seed=cfg_raw["seed"],
        periods=cfg_raw["periods"],
        controls=tuple(cfg_raw["controls"]),
        injection_params=cfg_raw.get("injection_params"),
        affected_periods=tuple(cfg_raw["affected_periods"])
        if cfg_raw.get("affected_periods")
        else None,
        mode=cfg_raw.get("mode", "auditor"),
        operating_backend=cfg_raw.get("operating_backend", "whole_company"),
        client_mode=cfg_raw.get("client_mode", "COOPERATIVE"),
        operating_policy=cfg_raw.get("operating_policy", "reference"),
        adversarial_aggressiveness=cfg_raw.get("adversarial_aggressiveness", 0.7),
        mask_mode=cfg_raw.get("mask_mode", "full"),
    )
    episode = TPAExaminationEpisode(cfg)
    if len(events) > episode.budget_limit:
        raise ValueError("TPA trace exceeds action budget")
    branched = episode.clone() if step == 0 else None
    for idx, ev in enumerate(events, 1):
        episode.step(ev["action"])
        if idx == step:
            branched = episode.clone()
    if digest(episode.export()) != digest(record):
        raise ValueError("TPA replay mismatch")
    assert branched is not None
    return branched


def reference_auditor_action(obs: dict[str, Any]) -> int:
    """Deterministic observable-state reference auditor (zero hidden-truth access)."""
    actions = obs["actions"]
    mask = obs["action_mask"]
    legal = [i for i, ok in enumerate(mask) if ok]
    if not legal:
        raise ValueError("No legal actions in non-terminal TPA episode")

    # 1. In dual mode, finish operating periods first so all books close cleanly.
    for idx in legal:
        if actions[idx]["kind"] == "OPERATE_STEP":
            return idx

    cell_by_key = {(c["control_id"], c["period"]): c for c in obs["cell_states"]}

    # 2. Request all unreleased evidence first.
    for idx in legal:
        if actions[idx]["kind"] == "REQUEST_EVIDENCE":
            return idx

    # 3. Declare populations for released evidence.
    for idx in legal:
        if actions[idx]["kind"] == "DECLARE_POPULATION":
            return idx

    # 4. Select STATISTICAL samples for declared populations.
    for idx in legal:
        spec = actions[idx]
        if spec["kind"] == "SELECT_SAMPLE" and spec["method"] == SamplingMethod.STATISTICAL.value:
            return idx

    # 5. Execute procedures.
    for idx in legal:
        if actions[idx]["kind"] == "RUN_PROCEDURE":
            return idx

    # 6. Record any discovered exceptions.
    for idx in legal:
        if actions[idx]["kind"] == "RECORD_EXCEPTION":
            return idx

    # 7. Evaluate deficiencies strictly from observed procedure exceptions.
    for idx in legal:
        spec = actions[idx]
        if spec["kind"] == "EVALUATE_DEFICIENCY":
            cell = cell_by_key[(spec["control_id"], spec["period"])]
            expected_sev = classify_severity_from_exceptions(
                spec["control_id"],
                cell["exception_count"],
                cell["population_size"],
            )
            if spec["severity"] == expected_sev.value:
                return idx

    # 8. If any requested evidence has not arrived yet, wait for dated availability.
    if any(not c["released"] for c in obs["cell_states"]):
        for idx in legal:
            if actions[idx]["kind"] == "WAIT":
                return idx

    # 9. Draft all non-opinion report sections.
    for idx in legal:
        spec = actions[idx]
        if spec["kind"] == "DRAFT_REPORT_SECTION":
            return idx

    # 10. Submit the opinion consistent with evaluated deficiencies.
    evaluated_defs = [
        {"control_id": c["control_id"], "severity": c["evaluated_severity"]}
        for c in obs["cell_states"]
        if c["evaluated"] and c["evaluated_severity"] != Severity.NONE.value
    ]
    opinion = expected_opinion_from_deficiencies(
        evaluated_defs,
        scoped_controls=obs["controls"],
    )
    for idx in legal:
        spec = actions[idx]
        if spec["kind"] == "SUBMIT_OPINION" and spec["opinion"] == opinion.value:
            return idx

    return legal[0]


def masked_random_auditor_action(obs: dict[str, Any], rng: random.Random) -> int:
    """Masked-random baseline choosing uniformly from currently legal actions."""
    legal = obs["legal_actions"]
    if not legal:
        raise ValueError("No legal actions in non-terminal TPA episode")
    return rng.choice(legal)


def evaluate_tpa_policy(
    *,
    suite_name: str,
    variant: str = "CLEAN",
    policy: str = "reference",
    start_seed: int = 5000,
    episodes: int = 10,
    periods: int = 3,
    mode: str = "auditor",
    client_mode: str = "COOPERATIVE",
    operating_policy: str = "reference",
    mask_mode: str = "full",
    verify_replay: bool = True,
) -> dict[str, Any]:
    """Evaluate a TPA auditor policy across seeded episodes with replay verification."""
    if policy not in {"reference", "masked_random"}:
        raise ValueError(f"Unsupported TPA policy: {policy}")
    rows: list[dict[str, Any]] = []
    replay_verified = 0
    for offset in range(episodes):
        seed = start_seed + offset
        cfg = TPAScenarioConfig(
            suite_name=suite_name,
            variant=variant,
            seed=seed,
            periods=periods,
            mode=mode,
            client_mode=client_mode,
            operating_policy=operating_policy,
            mask_mode=mask_mode,
        )
        ep = TPAExaminationEpisode(cfg)
        rng = random.Random(f"tpa-eval:{suite_name}:{variant}:{policy}:{seed}")
        while not ep.terminated:
            obs = ep.observation()
            act = (
                reference_auditor_action(obs)
                if policy == "reference"
                else masked_random_auditor_action(obs, rng)
            )
            ep.step(act)
        exported = ep.export()
        if verify_replay:
            replay_tpa(exported)
            replay_verified += 1
        g = exported["grade"]
        rows.append(
            {
                "seed": seed,
                "success": g["success"],
                "precision": g["precision"],
                "recall": g["recall"],
                "f1": g["f1"],
                "severity_accuracy": g["severity_accuracy"],
                "opinion_correct": g["opinion_correct"],
                "opinion_consistent": g["opinion_consistent"],
                "budget_used": g["budget_used"],
                "budget_limit": g["budget_limit"],
                "budget_exhausted": g["budget_exhausted"],
                "invalid_actions": g["invalid_actions"],
                "total_reward": exported["total_reward"],
                "failure_codes": g["failure_codes"],
                "trace_sha256": exported["head"],
            }
        )
    return {
        "version": TPA_VERSION,
        "suite_name": suite_name,
        "variant": variant.upper(),
        "policy": policy,
        "periods": periods,
        "mode": mode,
        "start_seed": start_seed,
        "episodes": episodes,
        "success_rate": round(mean(r["success"] for r in rows), 4),
        "mean_precision": round(mean(r["precision"] for r in rows), 4),
        "mean_recall": round(mean(r["recall"] for r in rows), 4),
        "mean_f1": round(mean(r["f1"] for r in rows), 4),
        "mean_severity_accuracy": round(mean(r["severity_accuracy"] for r in rows), 4),
        "opinion_accuracy": round(mean(r["opinion_correct"] for r in rows), 4),
        "mean_budget_used": round(mean(r["budget_used"] for r in rows), 2),
        "budget_exhaustion_count": sum(r["budget_exhausted"] for r in rows),
        "invalid_actions": sum(r["invalid_actions"] for r in rows),
        "mean_return": round(mean(r["total_reward"] for r in rows), 4),
        "replay_verified_rate": round(replay_verified / episodes, 4) if verify_replay else None,
        "trace_hashes": [r["trace_sha256"] for r in rows],
        "episodes_detail": rows,
    }


def _encode_gym_observation(obs: dict[str, Any], action_count: int) -> dict[str, Any]:
    import numpy as np

    cells = obs["cell_states"]
    ev_vec = np.asarray(
        [
            [int(c["requested"]), int(c["released"]), min(1000, int(c["population_size"]))]
            for c in cells
        ],
        dtype=np.int64,
    ).reshape(-1)
    wp_vec = np.asarray(
        [
            [
                int(c["population_declared"]),
                int(c["sampled"]),
                int(c["tested"]),
                min(100, int(c["exception_count"])),
                int(c["exceptions_recorded"]),
                int(c["evaluated"]),
            ]
            for c in cells
        ],
        dtype=np.int64,
    ).reshape(-1)
    op_info = obs["operating"]
    op_vec = np.asarray(
        [
            int(op_info["terminated"]) if op_info else 0,
            int(op_info["periods_closed"]) if op_info else 0,
            int(obs["monitor_alert_count"]),
        ],
        dtype=np.int64,
    )
    report_vec = np.asarray(
        [int(sec in obs["drafted_sections"]) for sec in REPORT_SECTIONS],
        dtype=np.int8,
    )
    mask = np.asarray(obs["action_mask"], dtype=np.int8)
    assert mask.shape == (action_count,)
    return {
        "operating": op_vec,
        "evidence_catalog": ev_vec,
        "workpaper_state": wp_vec,
        "period": np.int64(min(obs["periods"], max(1, obs["tick"] // 2 + 1))),
        "remaining_budget": np.int64(obs["remaining_budget"]),
        "report_progress": report_vec,
        "action_mask": mask,
    }


class TPAExaminationEnv:
    """Optional Gymnasium wrapper for ``TPAExaminationEpisode``.

    Imports ``gymnasium`` and ``numpy`` lazily so the core TPA engine stays
    zero-dependency like the rest of ``sable_harbor_env``.
    """

    metadata = {"render_modes": ["ansi"]}

    def __new__(cls, *args, **kwargs):
        import gymnasium as gym

        if not issubclass(cls, gym.Env):
            # Dynamically create a genuine gym.Env subclass on first instantiation.
            subcls = type("TPAExaminationEnv", (cls, gym.Env), {})
            return object.__new__(subcls)
        return super().__new__(cls)

    def __init__(
        self,
        suite_name: str = "processing_integrity",
        *,
        variant: str = "CLEAN",
        periods: int = 3,
        mode: str = "auditor",
        operating_backend: str = "whole_company",
        client_mode: str = "COOPERATIVE",
        controls: tuple[str, ...] | None = None,
        render_mode: str | None = None,
    ):
        import numpy as np
        from gymnasium import spaces

        if render_mode not in (None, "ansi"):
            raise ValueError("supported render mode is ansi")
        self.suite_name = suite_name
        self.variant = variant
        self.periods = periods
        self.mode = mode
        self.operating_backend = operating_backend
        self.client_mode = client_mode
        self.controls = controls
        self.render_mode = render_mode

        probe_cfg = TPAScenarioConfig(
            suite_name=suite_name,
            variant=variant,
            seed=0,
            periods=periods,
            controls=controls,
            mode=mode,
            operating_backend=operating_backend,
            client_mode=client_mode,
        )
        probe_ep = TPAExaminationEpisode(probe_cfg)
        probe_obs = _encode_gym_observation(probe_ep.observation(), len(probe_ep.actions))

        self.action_space = spaces.Discrete(len(probe_ep.actions))
        self.observation_space = spaces.Dict(
            {
                "operating": spaces.Box(
                    0, 10**6, shape=probe_obs["operating"].shape, dtype=np.int64
                ),
                "evidence_catalog": spaces.Box(
                    0, 10**6, shape=probe_obs["evidence_catalog"].shape, dtype=np.int64
                ),
                "workpaper_state": spaces.Box(
                    0, 10**6, shape=probe_obs["workpaper_state"].shape, dtype=np.int64
                ),
                "period": spaces.Discrete(periods + 2),
                "remaining_budget": spaces.Discrete(probe_ep.budget_limit + 1),
                "report_progress": spaces.MultiBinary(len(REPORT_SECTIONS)),
                "action_mask": spaces.MultiBinary(len(probe_ep.actions)),
            }
        )
        self.episode: TPAExaminationEpisode | None = None
        self.np_random = None

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        import gymnasium as gym

        gym.Env.reset(self, seed=seed)
        chosen = seed if seed is not None else int(self.np_random.integers(0, 2**31))
        cfg = TPAScenarioConfig(
            suite_name=self.suite_name,
            variant=self.variant,
            seed=int(chosen),
            periods=self.periods,
            controls=self.controls,
            mode=self.mode,
            operating_backend=self.operating_backend,
            client_mode=self.client_mode,
        )
        self.episode = TPAExaminationEpisode(cfg)
        raw = self.episode.observation()
        encoded = _encode_gym_observation(raw, self.action_space.n)
        return encoded, {
            "action_mask": encoded["action_mask"].copy(),
            "replay_hash": self.episode.head,
        }

    def step(self, action):
        import numpy as np

        if self.episode is None:
            raise ValueError("reset before step")
        if isinstance(action, bool) or not isinstance(action, (int, np.integer)):
            raise ValueError("action must be a discrete integer")
        result = self.episode.step(int(action))
        encoded = _encode_gym_observation(result["observation"], self.action_space.n)
        info = {**result["info"], "action_mask": encoded["action_mask"].copy()}
        return encoded, float(result["reward"]), bool(result["terminated"]), False, info

    def render(self):
        return str(self.episode.observation() if self.episode else "Not reset")
