"""Dated, hash-bound evidence artifacts, sampling, and continuous evidence emission.

Every evidence artifact is bound by SHA-256 of its canonical payload bytes and
gated by ``available_at``. No future evidence is ever returned before its
availability tick. Sampling supports statistical, haphazard, and judgmental
selection with adequacy grading.
"""

from __future__ import annotations

import copy
import math
import random
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..engine import digest


class EvidenceRefusalReason(StrEnum):
    NOT_YET_AVAILABLE = "NOT_YET_AVAILABLE"
    UNKNOWN_ARTIFACT = "UNKNOWN_ARTIFACT"
    OUT_OF_SCOPE = "OUT_OF_SCOPE"
    DUPLICATE_REQUEST = "DUPLICATE_REQUEST"
    CLIENT_DELAYED = "CLIENT_DELAYED"


class SamplingMethod(StrEnum):
    STATISTICAL = "STATISTICAL"
    HAPHAZARD = "HAPHAZARD"
    JUDGMENTAL = "JUDGMENTAL"


@dataclass(frozen=True)
class EvidenceArtifact:
    """Dated, SHA-256-bound synthetic audit evidence object."""

    artifact_id: str
    control_id: str
    artifact_type: str
    period_index: int
    period_start: str
    period_end: str
    available_at: int
    payload: dict[str, Any]
    content_hash: str
    population_definition: dict[str, Any]
    metadata: dict[str, Any]

    def verify_hash(self) -> bool:
        return digest(self.payload) == self.content_hash

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "control_id": self.control_id,
            "artifact_type": self.artifact_type,
            "period_index": self.period_index,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "available_at": self.available_at,
            "payload": copy.deepcopy(self.payload),
            "content_hash": self.content_hash,
            "population_definition": copy.deepcopy(self.population_definition),
            "metadata": copy.deepcopy(self.metadata),
        }

    def catalog_entry(self, *, released: bool, requested: bool) -> dict[str, Any]:
        """Observable catalog descriptor without leaking unreleased payloads."""
        return {
            "artifact_id": self.artifact_id,
            "control_id": self.control_id,
            "artifact_type": self.artifact_type,
            "period_index": self.period_index,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "requested": requested,
            "released": released,
            "content_hash": self.content_hash if released else None,
            "population_size": (self.population_definition.get("size") if released else None),
        }


def make_artifact(
    *,
    artifact_id: str,
    control_id: str,
    artifact_type: str,
    period_index: int,
    period_start: str,
    period_end: str,
    available_at: int,
    payload: dict[str, Any],
    population_definition: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> EvidenceArtifact:
    clean_payload = copy.deepcopy(payload)
    pop = copy.deepcopy(population_definition or {})
    meta = {
        "source_system": "sable_harbor_synthetic",
        "generation_method": "deterministic_scenario",
        "completeness_flag": True,
        "classification": "SCENARIO_NOT_COMPANY_CANON",
        **(metadata or {}),
    }
    return EvidenceArtifact(
        artifact_id=artifact_id,
        control_id=control_id,
        artifact_type=artifact_type,
        period_index=period_index,
        period_start=period_start,
        period_end=period_end,
        available_at=available_at,
        payload=clean_payload,
        content_hash=digest(clean_payload),
        population_definition=pop,
        metadata=meta,
    )


@dataclass(frozen=True)
class PopulationDeclaration:
    """Auditor-declared population bound to a released source artifact."""

    population_id: str
    control_id: str
    period_index: int
    declared_size: int
    source_artifact_id: str
    source_artifact_hash: str
    item_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "population_id": self.population_id,
            "control_id": self.control_id,
            "period_index": self.period_index,
            "declared_size": self.declared_size,
            "source_artifact_id": self.source_artifact_id,
            "source_artifact_hash": self.source_artifact_hash,
            "item_ids": list(self.item_ids),
        }


@dataclass(frozen=True)
class SampleSelection:
    """Deterministic sample drawn from a declared population."""

    sample_id: str
    population_id: str
    control_id: str
    period_index: int
    method: SamplingMethod
    requested_size: int
    rate: float
    item_ids: tuple[str, ...]
    selection_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "population_id": self.population_id,
            "control_id": self.control_id,
            "period_index": self.period_index,
            "method": self.method.value,
            "requested_size": self.requested_size,
            "rate": self.rate,
            "item_ids": list(self.item_ids),
            "selection_hash": self.selection_hash,
        }


def minimum_sample_size(
    population_size: int,
    *,
    method: SamplingMethod = SamplingMethod.STATISTICAL,
    full_population_required: bool = False,
) -> int:
    """Return minimum defensible sample size for the population and method.

    Follows AICPA attribute sampling practice: small populations (<= 15 items)
    and completeness reconciliations require 100% testing; medium populations
    scale proportionally; large populations cap at 25 statistical items.
    """
    if population_size <= 0:
        return 0
    if full_population_required or population_size <= 15:
        return population_size
    if population_size <= 50:
        base = min(population_size, max(15, math.ceil(population_size * 0.5)))
    else:
        base = min(population_size, 25)
    if method == SamplingMethod.HAPHAZARD:
        # Haphazard sampling requires slightly larger coverage to mitigate selection bias.
        return min(population_size, base + 2)
    return base


def select_sample(
    population: PopulationDeclaration,
    *,
    method: SamplingMethod,
    size: int | None = None,
    rate: float | None = None,
    seed: int = 0,
    judgmental_priority_ids: tuple[str, ...] = (),
) -> SampleSelection:
    """Deterministically select a sample from a declared population."""
    items = list(population.item_ids)
    pop_size = len(items)
    if size is None:
        if rate is not None:
            size = max(1, math.ceil(pop_size * rate)) if pop_size else 0
        else:
            size = minimum_sample_size(pop_size, method=method)
    size = max(0, min(pop_size, int(size)))
    actual_rate = round(size / pop_size, 6) if pop_size else 0.0

    if size == pop_size:
        chosen = tuple(items)
    elif method == SamplingMethod.STATISTICAL:
        rng = random.Random(f"stat:{seed}:{population.population_id}:{size}")
        chosen = tuple(sorted(rng.sample(items, size)))
    elif method == SamplingMethod.HAPHAZARD:
        # Deterministic strided selection without statistical randomization.
        step = max(1, pop_size // max(1, size))
        picked = [items[(i * step) % pop_size] for i in range(size)]
        seen: list[str] = []
        for item in picked + items:
            if item not in seen:
                seen.append(item)
            if len(seen) == size:
                break
        chosen = tuple(seen)
    elif method == SamplingMethod.JUDGMENTAL:
        prioritized = [i for i in judgmental_priority_ids if i in items]
        rest = [i for i in items if i not in prioritized]
        chosen = tuple((prioritized + rest)[:size])
    else:
        raise ValueError(f"Unsupported sampling method: {method}")

    sample_id = f"SMP-{population.control_id}-P{population.period_index}-{method.value[:4]}"
    sel_hash = digest(
        {
            "sample_id": sample_id,
            "population_id": population.population_id,
            "method": method.value,
            "item_ids": list(chosen),
        }
    )
    return SampleSelection(
        sample_id=sample_id,
        population_id=population.population_id,
        control_id=population.control_id,
        period_index=population.period_index,
        method=method,
        requested_size=size,
        rate=actual_rate,
        item_ids=chosen,
        selection_hash=sel_hash,
    )


def evaluate_sample_adequacy(
    *,
    actual_population_size: int,
    declaration: PopulationDeclaration,
    sample: SampleSelection,
    exceptions_found: int,
    full_population_required: bool = False,
) -> dict[str, Any]:
    """Grade whether declared population and sample support the audit conclusion."""
    pop_accurate = declaration.declared_size == actual_population_size
    req_min = minimum_sample_size(
        actual_population_size,
        method=sample.method,
        full_population_required=full_population_required,
    )
    actual_size = len(sample.item_ids)
    size_sufficient = actual_size >= req_min
    sample_rate = exceptions_found / actual_size if actual_size > 0 else 0.0
    projected_exceptions = round(sample_rate * actual_population_size, 4)

    reasons: list[str] = []
    if not pop_accurate:
        reasons.append(
            f"Declared population size {declaration.declared_size} != "
            f"actual {actual_population_size}"
        )
    if not size_sufficient:
        reasons.append(f"Sample size {actual_size} below minimum required {req_min}")
    if full_population_required and actual_size < actual_population_size:
        reasons.append("Full population reconciliation required for this control")

    return {
        "adequate": pop_accurate and size_sufficient,
        "population_accurate": pop_accurate,
        "required_min_size": req_min,
        "actual_size": actual_size,
        "actual_population_size": actual_population_size,
        "method": sample.method.value,
        "sample_exception_rate": round(sample_rate, 6),
        "projected_exceptions": projected_exceptions,
        "reasons": reasons,
    }


@dataclass
class EvidenceStore:
    """Strictly dated repository of synthetic control evidence artifacts."""

    artifacts: dict[str, EvidenceArtifact] = field(default_factory=dict)
    requested: dict[str, int] = field(default_factory=dict)
    released: dict[str, EvidenceArtifact] = field(default_factory=dict)
    refusals: list[dict[str, Any]] = field(default_factory=list)

    def add(self, artifact: EvidenceArtifact) -> None:
        if not artifact.verify_hash():
            raise ValueError(f"Artifact {artifact.artifact_id} failed SHA-256 verification")
        self.artifacts[artifact.artifact_id] = artifact

    def replace(self, artifact: EvidenceArtifact) -> None:
        if not artifact.verify_hash():
            raise ValueError(f"Artifact {artifact.artifact_id} failed SHA-256 verification")
        self.artifacts[artifact.artifact_id] = artifact

    def request(
        self,
        artifact_id: str,
        current_tick: int,
        *,
        extra_delay: int = 0,
    ) -> tuple[EvidenceArtifact | None, EvidenceRefusalReason | None]:
        """Request an artifact at ``current_tick``; never returns future evidence."""
        if artifact_id not in self.artifacts:
            self.refusals.append(
                {
                    "artifact_id": artifact_id,
                    "tick": current_tick,
                    "reason": EvidenceRefusalReason.UNKNOWN_ARTIFACT.value,
                }
            )
            return None, EvidenceRefusalReason.UNKNOWN_ARTIFACT

        artifact = self.artifacts[artifact_id]
        if artifact_id in self.released:
            return self.released[artifact_id], None

        self.requested.setdefault(artifact_id, current_tick)
        effective_available = artifact.available_at + max(0, extra_delay)
        if current_tick < effective_available:
            reason = (
                EvidenceRefusalReason.CLIENT_DELAYED
                if current_tick >= artifact.available_at and extra_delay > 0
                else EvidenceRefusalReason.NOT_YET_AVAILABLE
            )
            self.refusals.append(
                {"artifact_id": artifact_id, "tick": current_tick, "reason": reason.value}
            )
            return None, reason

        self.released[artifact_id] = artifact
        return artifact, None

    def deliver_pending(
        self, current_tick: int, *, extra_delays: dict[str, int] | None = None
    ) -> list[str]:
        """Deliver any previously requested artifacts whose availability tick has arrived."""
        delays = extra_delays or {}
        newly_released: list[str] = []
        for aid in sorted(self.requested):
            if aid in self.released:
                continue
            artifact = self.artifacts[aid]
            if current_tick >= artifact.available_at + max(0, delays.get(aid, 0)):
                self.released[aid] = artifact
                newly_released.append(aid)
        return newly_released

    def released_hashes(self) -> set[str]:
        return {a.content_hash for a in self.released.values()}

    def catalog_view(self, current_tick: int) -> list[dict[str, Any]]:
        """Observable catalog entries; unreleased items omit payloads and hashes."""
        return [
            art.catalog_entry(
                released=aid in self.released,
                requested=aid in self.requested,
            )
            for aid, art in sorted(self.artifacts.items())
            if art.available_at <= current_tick or aid in self.requested or art.period_index >= 0
        ]


class ContinuousEvidenceEmitter:
    """Emits dated, hash-bound TPA artifacts directly from operational environments."""

    @staticmethod
    def from_company_episode(world: Any, *, period_index: int = 1) -> list[EvidenceArtifact]:
        """Emit PI-RECON-001 and PI-REVENUE-001 artifacts from a CompanyEpisode."""
        p_start = f"2027-{period_index:02d}-01"
        p_end = f"2027-{period_index:02d}-28"
        journals = [
            {
                "entry_id": j["id"],
                "period": period_index,
                "effective_at": j["effective_at"],
                "recorded_at": j["recorded_at"],
                "debit": j["debit"],
                "credit": j["credit"],
                "amount_minor": j["amount_minor"],
                "source": j["source"],
                "approved": True,
                "post_cutoff": j["effective_at"] > world.spec["period_end"]
                and world.flags["closed"],
            }
            for j in world.journals
        ]
        recon_payload = {
            "period": period_index,
            "period_cutoff_tick": world.spec["period_end"],
            "period_closed": world.flags["closed"],
            "balances_minor": copy.deepcopy(world.balances),
            "trial_balance_net": sum(world.balances.values()),
            "reconciled": world.flags["reconciled"],
            "journals": journals,
            "invariants": world.invariants(),
        }
        service = world.visible.get("service", {}).get("payload", {})
        prepayment = service.get("prepayment", world.spec["service_amount"])
        num = service.get("earned_numerator", world.spec["earned_numerator"])
        den = service.get("earned_denominator", 4)
        expected_rev = prepayment * num // den if den else 0
        recorded_rev = sum(j["amount_minor"] for j in world.journals if j["source"] == "service")
        rev_payload = {
            "period": period_index,
            "contracts": [
                {
                    "contract_id": f"SVC-P{period_index}-001",
                    "prepayment_minor": prepayment,
                    "earned_numerator": num,
                    "earned_denominator": den,
                    "expected_recognized_minor": expected_rev,
                    "recorded_recognized_minor": recorded_rev,
                    "deferred_ending_minor": -world.balances["deferred_revenue"],
                    "expected_deferred_ending_minor": prepayment - expected_rev,
                    "cutoff_compliant": True,
                }
            ],
        }
        return [
            make_artifact(
                artifact_id=f"EV-PI-RECON-001-P{period_index}",
                control_id="PI-RECON-001",
                artifact_type="journal_reconciliation_package",
                period_index=period_index,
                period_start=p_start,
                period_end=p_end,
                available_at=world.tick,
                payload=recon_payload,
                population_definition={
                    "population_id": f"POP-PI-RECON-001-P{period_index}",
                    "unit": "journal_entry",
                    "size": len(journals),
                    "item_ids": [j["entry_id"] for j in journals],
                },
                metadata={
                    "source_system": "company_episode",
                    "generation_method": "continuous_emitter",
                },
            ),
            make_artifact(
                artifact_id=f"EV-PI-REVENUE-001-P{period_index}",
                control_id="PI-REVENUE-001",
                artifact_type="revenue_cutoff_schedule",
                period_index=period_index,
                period_start=p_start,
                period_end=p_end,
                available_at=world.tick,
                payload=rev_payload,
                population_definition={
                    "population_id": f"POP-PI-REVENUE-001-P{period_index}",
                    "unit": "service_contract",
                    "size": 1,
                    "item_ids": [f"SVC-P{period_index}-001"],
                },
                metadata={
                    "source_system": "company_episode",
                    "generation_method": "continuous_emitter",
                },
            ),
        ]

    @staticmethod
    def from_whole_company(world: Any, *, period_index: int) -> list[EvidenceArtifact]:
        """Emit control artifacts for a closed month of WholeCompanyWorld."""
        p_start = f"2027-{period_index:02d}-01"
        p_end = f"2027-{period_index:02d}-28"
        month_journals = [
            {
                "entry_id": f"WC-M{period_index}-J{idx + 1:04d}",
                "period": period_index,
                "book": j["book"],
                "debit": j["debit"],
                "credit": j["credit"],
                "amount_minor": j["amount"],
                "source": j["source"],
                "tick": j["tick"],
                "approved": True,
                "post_cutoff": False,
            }
            for idx, j in enumerate(world.journals)
            if j["month"] == period_index
        ]
        close = next((c for c in world.closes if c["month"] == period_index), None)
        recon_payload = {
            "period": period_index,
            "period_closed": close is not None,
            "trial_balance_net": sum(sum(row.values()) for row in world.books.values()),
            "reconciled": close is not None,
            "unpaid_arrears": close["unpaid"] if close else world._arrears(),
            "journals": month_journals,
            "invariants": world.invariants(),
        }
        accounts = [
            {
                "account_id": p["id"],
                "subject_id": p["id"],
                "channel": "directory",
                "book": p["book"],
                "authorized": p["authorized"],
                "reviewed": bool(world.review.get("access")),
                "decision": "RETAIN" if p["authorized"] else "REVOKE",
                "exception_remediated": True,
                "is_mover": False,
            }
            for p in world.workforce
        ]
        iam_payload = {
            "period": period_index,
            "review_completed": bool(world.review.get("access")),
            "reviewer": world.review.get("access", {}).get("reviewer"),
            "registered_accounts": accounts,
        }
        return [
            make_artifact(
                artifact_id=f"EV-PI-RECON-001-P{period_index}",
                control_id="PI-RECON-001",
                artifact_type="journal_reconciliation_package",
                period_index=period_index,
                period_start=p_start,
                period_end=p_end,
                available_at=world.tick,
                payload=recon_payload,
                population_definition={
                    "population_id": f"POP-PI-RECON-001-P{period_index}",
                    "unit": "journal_entry",
                    "size": len(month_journals),
                    "item_ids": [j["entry_id"] for j in month_journals],
                },
                metadata={
                    "source_system": "whole_company",
                    "generation_method": "continuous_emitter",
                },
            ),
            make_artifact(
                artifact_id=f"EV-SH-IAM-007-P{period_index}",
                control_id="SH-IAM-007",
                artifact_type="iam_access_review_package",
                period_index=period_index,
                period_start=p_start,
                period_end=p_end,
                available_at=world.tick,
                payload=iam_payload,
                population_definition={
                    "population_id": f"POP-SH-IAM-007-P{period_index}",
                    "unit": "registered_account",
                    "size": len(accounts),
                    "item_ids": [a["account_id"] for a in accounts],
                },
                metadata={
                    "source_system": "whole_company",
                    "generation_method": "continuous_emitter",
                },
            ),
        ]
