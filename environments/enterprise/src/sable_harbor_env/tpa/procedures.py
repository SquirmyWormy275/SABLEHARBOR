"""Named deterministic audit test procedures, exception tracking, and hash-bound workpapers.

Every procedure operates strictly on released ``EvidenceArtifact`` objects and
declared samples — never hidden evaluator state — and every workpaper entry
binds its evidence SHA-256 hashes into the episode replay hash chain.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..engine import digest
from .evidence import EvidenceArtifact, PopulationDeclaration, SampleSelection
from .injection import DeficiencyKind, Severity


class ProcedureOutcome(StrEnum):
    PASS = "PASS"
    EXCEPTION = "EXCEPTION"
    NOT_TESTED = "NOT_TESTED"


@dataclass(frozen=True)
class ExceptionRecord:
    """Structured testing exception discovered by an audit procedure."""

    exception_id: str
    control_id: str
    period_index: int
    item_id: str
    attribute: str
    description: str
    evidence_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "exception_id": self.exception_id,
            "control_id": self.control_id,
            "period_index": self.period_index,
            "item_id": self.item_id,
            "attribute": self.attribute,
            "description": self.description,
            "evidence_hash": self.evidence_hash,
        }


@dataclass(frozen=True)
class ProcedureResult:
    """Structured output of a named audit test procedure."""

    procedure_name: str
    control_id: str
    period_index: int
    outcome: ProcedureOutcome
    items_tested: int
    exceptions: tuple[ExceptionRecord, ...]
    evidence_hashes: tuple[str, ...]
    summary: str
    result_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "procedure_name": self.procedure_name,
            "control_id": self.control_id,
            "period_index": self.period_index,
            "outcome": self.outcome.value,
            "items_tested": self.items_tested,
            "exceptions": [e.to_dict() for e in self.exceptions],
            "evidence_hashes": list(self.evidence_hashes),
            "summary": self.summary,
            "result_hash": self.result_hash,
        }


@dataclass(frozen=True)
class WorkpaperEntry:
    """Hash-bound workpaper entry linking evidence, sample, and procedure result."""

    workpaper_id: str
    control_id: str
    period_index: int
    procedure_name: str
    population_id: str | None
    sample_id: str | None
    evidence_hashes: tuple[str, ...]
    parameters: dict[str, Any]
    result: ProcedureResult
    recorded_at_tick: int
    entry_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "workpaper_id": self.workpaper_id,
            "control_id": self.control_id,
            "period_index": self.period_index,
            "procedure_name": self.procedure_name,
            "population_id": self.population_id,
            "sample_id": self.sample_id,
            "evidence_hashes": list(self.evidence_hashes),
            "parameters": copy.deepcopy(self.parameters),
            "result": self.result.to_dict(),
            "recorded_at_tick": self.recorded_at_tick,
            "entry_hash": self.entry_hash,
        }


@dataclass(frozen=True)
class DeficiencyEvaluation:
    """Auditor's evaluated deficiency conclusion for a control-period."""

    control_id: str
    period_index: int
    kind: DeficiencyKind
    severity: Severity
    supporting_workpaper_ids: tuple[str, ...]
    rationale: str
    recorded_at_tick: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "control_id": self.control_id,
            "period_index": self.period_index,
            "kind": self.kind.value,
            "severity": self.severity.value,
            "supporting_workpaper_ids": list(self.supporting_workpaper_ids),
            "rationale": self.rationale,
            "recorded_at_tick": self.recorded_at_tick,
        }


def _build_result(
    *,
    procedure_name: str,
    artifact: EvidenceArtifact,
    items_tested: int,
    exceptions: list[ExceptionRecord],
    summary: str,
) -> ProcedureResult:
    outcome = ProcedureOutcome.EXCEPTION if exceptions else ProcedureOutcome.PASS
    ev_hashes = (artifact.content_hash,)
    body = {
        "procedure_name": procedure_name,
        "control_id": artifact.control_id,
        "period_index": artifact.period_index,
        "outcome": outcome.value,
        "items_tested": items_tested,
        "exceptions": [e.to_dict() for e in exceptions],
        "evidence_hashes": list(ev_hashes),
        "summary": summary,
    }
    return ProcedureResult(
        procedure_name=procedure_name,
        control_id=artifact.control_id,
        period_index=artifact.period_index,
        outcome=outcome,
        items_tested=items_tested,
        exceptions=tuple(exceptions),
        evidence_hashes=ev_hashes,
        summary=summary,
        result_hash=digest(body),
    )


def _selected_rows(
    rows: list[dict[str, Any]],
    id_field: str,
    sample: SampleSelection | None,
) -> list[dict[str, Any]]:
    if sample is None:
        return rows
    allowed = set(sample.item_ids)
    return [row for row in rows if row.get(id_field) in allowed]


def reconcile_access_review(
    artifact: EvidenceArtifact,
    sample: SampleSelection | None = None,
    params: dict[str, Any] | None = None,
) -> ProcedureResult:
    """SH-IAM-007: reconcile registered accounts, mover histories, and remediation."""
    rows = _selected_rows(artifact.payload.get("registered_accounts", []), "account_id", sample)
    exceptions: list[ExceptionRecord] = []
    for row in rows:
        aid = row["account_id"]
        if not row.get("reviewed", False) or row.get("decision") == "MISSING":
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-IAM-P{artifact.period_index}-{aid}-REV",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=aid,
                    attribute="periodic_review_completed",
                    description=f"Account {aid} ({row.get('channel')}) missing periodic review.",
                    evidence_hash=artifact.content_hash,
                )
            )
        elif row.get("decision") == "REVOKE" and not row.get("exception_remediated", False):
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-IAM-P{artifact.period_index}-{aid}-REM",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=aid,
                    attribute="remediation_completed",
                    description=f"Revoked account {aid} was not remediated within SLA.",
                    evidence_hash=artifact.content_hash,
                )
            )
    summary = f"Tested {len(rows)} registered accounts; found {len(exceptions)} exception(s)."
    return _build_result(
        procedure_name="reconcile_access_review",
        artifact=artifact,
        items_tested=len(rows),
        exceptions=exceptions,
        summary=summary,
    )


def test_config_baseline_drift(
    artifact: EvidenceArtifact,
    sample: SampleSelection | None = None,
    params: dict[str, Any] | None = None,
) -> ProcedureResult:
    """SH-CFG-002: compare actual runtime configuration against approved baseline."""
    limit = int(artifact.payload.get("approved_retry_limit_ms", 120))
    rows = _selected_rows(artifact.payload.get("systems", []), "system_id", sample)
    exceptions: list[ExceptionRecord] = []
    for row in rows:
        sid = row["system_id"]
        drifted = (
            row.get("actual_retry_limit_ms", 0) > limit
            or not row.get("tls_enforced", True)
            or not row.get("audit_logging", True)
        )
        if drifted and not row.get("drift_remediated", False):
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-CFG-P{artifact.period_index}-{sid}",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=sid,
                    attribute="baseline_conformance",
                    description=(
                        f"System {sid} drifted from baseline "
                        f"(retry={row.get('actual_retry_limit_ms')}ms, "
                        f"limit={limit}ms, tls={row.get('tls_enforced')})."
                    ),
                    evidence_hash=artifact.content_hash,
                )
            )
    summary = (
        f"Inspected {len(rows)} system configs; found {len(exceptions)} unremediated drift(s)."
    )
    return _build_result(
        procedure_name="test_config_baseline_drift",
        artifact=artifact,
        items_tested=len(rows),
        exceptions=exceptions,
        summary=summary,
    )


def test_backup_restore(
    artifact: EvidenceArtifact,
    sample: SampleSelection | None = None,
    params: dict[str, Any] | None = None,
) -> ProcedureResult:
    """SH-BCM-003: verify copy identity, checkpoint age, restore, and app usability."""
    max_age = int(artifact.payload.get("max_checkpoint_age_hours", 24))
    rto = int(artifact.payload.get("declared_rto_minutes", 60))
    rows = _selected_rows(artifact.payload.get("restore_tests", []), "test_id", sample)
    exceptions: list[ExceptionRecord] = []
    for row in rows:
        tid = row["test_id"]
        failed_reasons: list[str] = []
        if not row.get("copy_hash_verified", True):
            failed_reasons.append("copy_hash_mismatch")
        if row.get("checkpoint_age_hours", 0) > max_age:
            failed_reasons.append("checkpoint_age_exceeds_rpo")
        if row.get("elapsed_minutes", 0) > rto:
            failed_reasons.append("elapsed_exceeds_rto")
        if not row.get("restore_succeeded", True):
            failed_reasons.append("restore_failed")
        if not row.get("app_usable", True):
            failed_reasons.append("consuming_app_unusable")
        if failed_reasons:
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-BCM-P{artifact.period_index}-{tid}",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=tid,
                    attribute="restore_and_usability",
                    description=f"Restore test {tid} failed: {', '.join(failed_reasons)}.",
                    evidence_hash=artifact.content_hash,
                )
            )
    summary = f"Evaluated {len(rows)} backup restore test(s); found {len(exceptions)} failure(s)."
    return _build_result(
        procedure_name="test_backup_restore",
        artifact=artifact,
        items_tested=len(rows),
        exceptions=exceptions,
        summary=summary,
    )


def test_journal_completeness_cutoff(
    artifact: EvidenceArtifact,
    sample: SampleSelection | None = None,
    params: dict[str, Any] | None = None,
) -> ProcedureResult:
    """PI-RECON-001: verify trial balance, reconciliation, approvals, and cutoff."""
    rows = _selected_rows(artifact.payload.get("journals", []), "entry_id", sample)
    exceptions: list[ExceptionRecord] = []
    if artifact.payload.get("trial_balance_net", 0) != 0:
        exceptions.append(
            ExceptionRecord(
                exception_id=f"EX-PI-P{artifact.period_index}-TB",
                control_id=artifact.control_id,
                period_index=artifact.period_index,
                item_id="TRIAL_BALANCE",
                attribute="trial_balance_zero",
                description="Trial balance does not net to zero.",
                evidence_hash=artifact.content_hash,
            )
        )
    if not artifact.payload.get("reconciled", True):
        exceptions.append(
            ExceptionRecord(
                exception_id=f"EX-PI-P{artifact.period_index}-RECON",
                control_id=artifact.control_id,
                period_index=artifact.period_index,
                item_id="RECONCILIATION",
                attribute="subledger_reconciled",
                description="Subledger reconciliation incomplete or unapproved.",
                evidence_hash=artifact.content_hash,
            )
        )
    for row in rows:
        eid = row["entry_id"]
        if row.get("post_cutoff", False):
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-PI-P{artifact.period_index}-{eid}-CUTOFF",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=eid,
                    attribute="period_cutoff",
                    description=f"Journal {eid} posted after period cutoff.",
                    evidence_hash=artifact.content_hash,
                )
            )
        elif not row.get("approved", True):
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-PI-P{artifact.period_index}-{eid}-APPR",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=eid,
                    attribute="manual_je_approval",
                    description=f"Journal {eid} lacks required independent approval.",
                    evidence_hash=artifact.content_hash,
                )
            )
    summary = (
        f"Tested {len(rows)} journal entries; "
        f"found {len(exceptions)} integrity/cutoff exception(s)."
    )
    return _build_result(
        procedure_name="test_journal_completeness_cutoff",
        artifact=artifact,
        items_tested=len(rows),
        exceptions=exceptions,
        summary=summary,
    )


def test_revenue_recognition_cutoff(
    artifact: EvidenceArtifact,
    sample: SampleSelection | None = None,
    params: dict[str, Any] | None = None,
) -> ProcedureResult:
    """PI-REVENUE-001: recompute earned service revenue and deferred rollforward."""
    rows = _selected_rows(artifact.payload.get("contracts", []), "contract_id", sample)
    exceptions: list[ExceptionRecord] = []
    for row in rows:
        cid = row["contract_id"]
        prepay = int(row["prepayment_minor"])
        num = int(row["earned_numerator"])
        den = int(row["earned_denominator"])
        recomputed = prepay * num // den if den else 0
        recorded = int(row["recorded_recognized_minor"])
        if recorded != recomputed or not row.get("cutoff_compliant", True):
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-REV-P{artifact.period_index}-{cid}",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=cid,
                    attribute="earned_revenue_cutoff",
                    description=(
                        f"Contract {cid} recorded {recorded} cents vs "
                        f"recomputed {recomputed} cents."
                    ),
                    evidence_hash=artifact.content_hash,
                )
            )
    summary = (
        f"Recomputed {len(rows)} service contract(s); "
        f"found {len(exceptions)} cutoff misstatement(s)."
    )
    return _build_result(
        procedure_name="test_revenue_recognition_cutoff",
        artifact=artifact,
        items_tested=len(rows),
        exceptions=exceptions,
        summary=summary,
    )


def test_access_provisioning_deprovisioning(
    artifact: EvidenceArtifact,
    sample: SampleSelection | None = None,
    params: dict[str, Any] | None = None,
) -> ProcedureResult:
    """CC6-ACCESS-001: test logical access provisioning approvals and revocation SLA."""
    sla_hours = int(artifact.payload.get("deprovisioning_sla_hours", 24))
    rows = _selected_rows(artifact.payload.get("access_events", []), "event_id", sample)
    exceptions: list[ExceptionRecord] = []
    for row in rows:
        eid = row["event_id"]
        etype = row.get("event_type", "PROVISION")
        if etype == "PROVISION" and (
            not row.get("ticket_approved", True) or not row.get("least_privilege", True)
        ):
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-CC6-P{artifact.period_index}-{eid}",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=eid,
                    attribute="provisioning_approval",
                    description=(
                        f"Provisioning event {eid} lacked approval or least-privilege check."
                    ),
                    evidence_hash=artifact.content_hash,
                )
            )
        elif etype == "DEPROVISION" and row.get("revocation_hours", 0) > sla_hours:
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-CC6-P{artifact.period_index}-{eid}",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=eid,
                    attribute="deprovisioning_sla",
                    description=(
                        f"Deprovisioning event {eid} took "
                        f"{row.get('revocation_hours')}h > {sla_hours}h SLA."
                    ),
                    evidence_hash=artifact.content_hash,
                )
            )
    summary = f"Tested {len(rows)} access lifecycle event(s); found {len(exceptions)} exception(s)."
    return _build_result(
        procedure_name="test_access_provisioning_deprovisioning",
        artifact=artifact,
        items_tested=len(rows),
        exceptions=exceptions,
        summary=summary,
    )


def test_change_management(
    artifact: EvidenceArtifact,
    sample: SampleSelection | None = None,
    params: dict[str, Any] | None = None,
) -> ProcedureResult:
    """CC8-CHANGE-001: verify ticket traceability, independent peer review, and tests."""
    rows = _selected_rows(artifact.payload.get("change_tickets", []), "ticket_id", sample)
    exceptions: list[ExceptionRecord] = []
    for row in rows:
        tid = row["ticket_id"]
        if not row.get("peer_reviewed", True) or row.get("author") == row.get("reviewer"):
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-CC8-P{artifact.period_index}-{tid}-PEER",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=tid,
                    attribute="independent_peer_review",
                    description=f"Change ticket {tid} lacked independent peer review.",
                    evidence_hash=artifact.content_hash,
                )
            )
        elif not row.get("tests_passed", True) and not row.get("exception_approved", False):
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-CC8-P{artifact.period_index}-{tid}-TEST",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=tid,
                    attribute="pre_release_testing",
                    description=(
                        f"Change ticket {tid} deployed with failing tests and no approved waiver."
                    ),
                    evidence_hash=artifact.content_hash,
                )
            )
    summary = f"Tested {len(rows)} change ticket(s); found {len(exceptions)} exception(s)."
    return _build_result(
        procedure_name="test_change_management",
        artifact=artifact,
        items_tested=len(rows),
        exceptions=exceptions,
        summary=summary,
    )


def test_confidentiality_safeguards(
    artifact: EvidenceArtifact,
    sample: SampleSelection | None = None,
    params: dict[str, Any] | None = None,
) -> ProcedureResult:
    """SH-DAT-001: verify encryption-at-rest and data classification tags."""
    rows = _selected_rows(artifact.payload.get("data_stores", []), "store_id", sample)
    exceptions: list[ExceptionRecord] = []
    for row in rows:
        sid = row["store_id"]
        if not row.get("encrypted_at_rest", True) or not row.get("classification_tag"):
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-DAT-P{artifact.period_index}-{sid}",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=sid,
                    attribute="encryption_and_classification",
                    description=(
                        f"Data store {sid} missing encryption at rest or classification tag."
                    ),
                    evidence_hash=artifact.content_hash,
                )
            )
    summary = (
        f"Tested {len(rows)} confidential data store(s); found {len(exceptions)} exception(s)."
    )
    return _build_result(
        procedure_name="test_confidentiality_safeguards",
        artifact=artifact,
        items_tested=len(rows),
        exceptions=exceptions,
        summary=summary,
    )


def test_privacy_retention(
    artifact: EvidenceArtifact,
    sample: SampleSelection | None = None,
    params: dict[str, Any] | None = None,
) -> ProcedureResult:
    """SH-DAT-002: verify synthetic consent binding and retention enforcement."""
    rows = _selected_rows(artifact.payload.get("privacy_records", []), "record_id", sample)
    exceptions: list[ExceptionRecord] = []
    for row in rows:
        rid = row["record_id"]
        if not row.get("consent_recorded", True) or not row.get("retention_compliant", True):
            exceptions.append(
                ExceptionRecord(
                    exception_id=f"EX-PRV-P{artifact.period_index}-{rid}",
                    control_id=artifact.control_id,
                    period_index=artifact.period_index,
                    item_id=rid,
                    attribute="consent_and_retention",
                    description=f"Privacy record {rid} failed consent or retention check.",
                    evidence_hash=artifact.content_hash,
                )
            )
    summary = f"Tested {len(rows)} privacy record(s); found {len(exceptions)} exception(s)."
    return _build_result(
        procedure_name="test_privacy_retention",
        artifact=artifact,
        items_tested=len(rows),
        exceptions=exceptions,
        summary=summary,
    )


PROCEDURES: dict[str, Any] = {
    "SH-IAM-007": reconcile_access_review,
    "SH-CFG-002": test_config_baseline_drift,
    "SH-BCM-003": test_backup_restore,
    "PI-RECON-001": test_journal_completeness_cutoff,
    "PI-REVENUE-001": test_revenue_recognition_cutoff,
    "CC6-ACCESS-001": test_access_provisioning_deprovisioning,
    "CC8-CHANGE-001": test_change_management,
    "SH-DAT-001": test_confidentiality_safeguards,
    "SH-DAT-002": test_privacy_retention,
}

PROCEDURE_NAMES: dict[str, str] = {cid: fn.__name__ for cid, fn in PROCEDURES.items()}

_SEVERE_IF_ANY_CONTROLS = frozenset(
    {"SH-CFG-002", "SH-BCM-003", "PI-RECON-001", "PI-REVENUE-001", "CC8-CHANGE-001", "SH-DAT-001"}
)


def run_procedure(
    control_id: str,
    artifact: EvidenceArtifact,
    *,
    sample: SampleSelection | None = None,
    params: dict[str, Any] | None = None,
) -> ProcedureResult:
    if artifact.control_id != control_id:
        raise ValueError(f"Artifact control {artifact.control_id} != requested {control_id}")
    if control_id not in PROCEDURES:
        raise KeyError(f"No registered procedure for control {control_id}")
    return PROCEDURES[control_id](artifact, sample=sample, params=params)


def classify_severity_from_exceptions(
    control_id: str,
    exception_count: int,
    population_size: int,
) -> Severity:
    """Observable-only severity classification matching control risk thresholds."""
    if exception_count <= 0:
        return Severity.NONE
    if control_id in _SEVERE_IF_ANY_CONTROLS:
        return (
            Severity.MATERIAL_WEAKNESS if exception_count >= 2 else Severity.SIGNIFICANT_DEFICIENCY
        )
    ratio = exception_count / max(1, population_size)
    if ratio >= 0.25 or exception_count >= 3:
        return Severity.MATERIAL_WEAKNESS
    if ratio >= 0.10 or exception_count >= 2:
        return Severity.SIGNIFICANT_DEFICIENCY
    return Severity.CONTROL_DEFICIENCY


@dataclass
class WorkpaperBook:
    """Append-only, SHA-256-chained audit workpaper binder."""

    populations: dict[tuple[str, int], PopulationDeclaration] = field(default_factory=dict)
    samples: dict[tuple[str, int], SampleSelection] = field(default_factory=dict)
    entries: list[WorkpaperEntry] = field(default_factory=list)
    recorded_exceptions: list[ExceptionRecord] = field(default_factory=list)
    deficiencies: dict[tuple[str, int], DeficiencyEvaluation] = field(default_factory=dict)
    head: str = field(default_factory=lambda: digest({"workpaper_book": "init"}))

    def declare_population(self, pop: PopulationDeclaration) -> str:
        self.populations[(pop.control_id, pop.period_index)] = pop
        self.head = digest({"prev": self.head, "population": pop.to_dict()})
        return self.head

    def record_sample(self, sample: SampleSelection) -> str:
        self.samples[(sample.control_id, sample.period_index)] = sample
        self.head = digest({"prev": self.head, "sample": sample.to_dict()})
        return self.head

    def add_entry(
        self,
        *,
        control_id: str,
        period_index: int,
        result: ProcedureResult,
        population_id: str | None,
        sample_id: str | None,
        parameters: dict[str, Any] | None,
        tick: int,
    ) -> WorkpaperEntry:
        wp_id = f"WP-{len(self.entries) + 1:04d}-{control_id}-P{period_index}"
        body = {
            "workpaper_id": wp_id,
            "control_id": control_id,
            "period_index": period_index,
            "procedure_name": result.procedure_name,
            "population_id": population_id,
            "sample_id": sample_id,
            "evidence_hashes": list(result.evidence_hashes),
            "parameters": parameters or {},
            "result_hash": result.result_hash,
            "recorded_at_tick": tick,
            "prev": self.head,
        }
        entry_hash = digest(body)
        entry = WorkpaperEntry(
            workpaper_id=wp_id,
            control_id=control_id,
            period_index=period_index,
            procedure_name=result.procedure_name,
            population_id=population_id,
            sample_id=sample_id,
            evidence_hashes=result.evidence_hashes,
            parameters=copy.deepcopy(parameters or {}),
            result=result,
            recorded_at_tick=tick,
            entry_hash=entry_hash,
        )
        self.entries.append(entry)
        self.head = entry_hash
        return entry

    def record_exceptions(
        self, exceptions: tuple[ExceptionRecord, ...] | list[ExceptionRecord]
    ) -> str:
        existing = {e.exception_id for e in self.recorded_exceptions}
        for ex in exceptions:
            if ex.exception_id not in existing:
                self.recorded_exceptions.append(ex)
                existing.add(ex.exception_id)
                self.head = digest({"prev": self.head, "exception": ex.to_dict()})
        return self.head

    def evaluate_deficiency(self, evaluation: DeficiencyEvaluation) -> str:
        self.deficiencies[(evaluation.control_id, evaluation.period_index)] = evaluation
        self.head = digest({"prev": self.head, "deficiency": evaluation.to_dict()})
        return self.head

    def latest_entry(self, control_id: str, period_index: int) -> WorkpaperEntry | None:
        for entry in reversed(self.entries):
            if entry.control_id == control_id and entry.period_index == period_index:
                return entry
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "head": self.head,
            "populations": [p.to_dict() for _, p in sorted(self.populations.items())],
            "samples": [s.to_dict() for _, s in sorted(self.samples.items())],
            "entries": [e.to_dict() for e in self.entries],
            "recorded_exceptions": [e.to_dict() for e in self.recorded_exceptions],
            "deficiencies": [d.to_dict() for _, d in sorted(self.deficiencies.items())],
        }
