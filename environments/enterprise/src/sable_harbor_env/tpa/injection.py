"""Parameterized defect injection engine and hidden ground-truth deficiency store.

Extends Sable Harbor's CLEAN / MESSY examination design:
- CLEAN: zero deficiencies in scoped controls across all examination periods.
- MESSY: deterministic, parameterized defects mutated directly into evidence
  payloads *before* content hashes are computed, so every defect is 100%
  detectable from released evidence artifacts alone.

Ground-truth deficiencies live strictly in evaluator state and are never
exposed inside agent observations.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .controls import get_control
from .evidence import EvidenceArtifact, make_artifact


class Severity(StrEnum):
    NONE = "NONE"
    CONTROL_DEFICIENCY = "CONTROL_DEFICIENCY"
    SIGNIFICANT_DEFICIENCY = "SIGNIFICANT_DEFICIENCY"
    MATERIAL_WEAKNESS = "MATERIAL_WEAKNESS"


SEVERITY_RANK: dict[Severity, int] = {
    Severity.NONE: 0,
    Severity.CONTROL_DEFICIENCY: 1,
    Severity.SIGNIFICANT_DEFICIENCY: 2,
    Severity.MATERIAL_WEAKNESS: 3,
}


class DeficiencyKind(StrEnum):
    DESIGN = "DESIGN"
    OPERATING = "OPERATING"


@dataclass(frozen=True)
class GroundTruthDeficiency:
    """Evaluator-only ground-truth deficiency record."""

    deficiency_id: str
    control_id: str
    period_index: int
    defect_type: str
    kind: DeficiencyKind
    severity: Severity
    tsc_criteria: tuple[str, ...]
    soc1_objectives: tuple[str, ...]
    description: str
    affected_item_ids: tuple[str, ...]
    supporting_evidence_hashes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "deficiency_id": self.deficiency_id,
            "control_id": self.control_id,
            "period_index": self.period_index,
            "defect_type": self.defect_type,
            "kind": self.kind.value,
            "severity": self.severity.value,
            "tsc_criteria": list(self.tsc_criteria),
            "soc1_objectives": list(self.soc1_objectives),
            "description": self.description,
            "affected_item_ids": list(self.affected_item_ids),
            "supporting_evidence_hashes": list(self.supporting_evidence_hashes),
        }


@dataclass(frozen=True)
class InjectionConfig:
    """Declarative defect injection profile for a TPA examination scenario."""

    variant: str = "CLEAN"  # CLEAN or MESSY
    seed: int = 0
    # Control-level injection counts/parameters:
    # e.g. {"SH-IAM-007": {"missing_reviews": 2, "unremediated_exceptions": 1}}
    control_params: dict[str, dict[str, Any]] | None = None
    affected_periods: tuple[int, ...] | None = None  # None -> all periods in MESSY

    def is_messy(self) -> bool:
        return self.variant.upper() == "MESSY"


def _severity_from_ratio(count: int, total: int, *, severe_if_any: bool = False) -> Severity:
    if count <= 0:
        return Severity.NONE
    if severe_if_any:
        return Severity.MATERIAL_WEAKNESS if count >= 2 else Severity.SIGNIFICANT_DEFICIENCY
    ratio = count / max(1, total)
    if ratio >= 0.25 or count >= 3:
        return Severity.MATERIAL_WEAKNESS
    if ratio >= 0.10 or count >= 2:
        return Severity.SIGNIFICANT_DEFICIENCY
    return Severity.CONTROL_DEFICIENCY


def _rebuild_artifact(artifact: EvidenceArtifact, payload: dict[str, Any]) -> EvidenceArtifact:
    return make_artifact(
        artifact_id=artifact.artifact_id,
        control_id=artifact.control_id,
        artifact_type=artifact.artifact_type,
        period_index=artifact.period_index,
        period_start=artifact.period_start,
        period_end=artifact.period_end,
        available_at=artifact.available_at,
        payload=payload,
        population_definition=artifact.population_definition,
        metadata=artifact.metadata,
    )


class DefectInjector:
    """Injects deterministic defects into evidence artifacts and records ground truth."""

    def inject(
        self,
        artifacts: list[EvidenceArtifact],
        config: InjectionConfig,
    ) -> tuple[list[EvidenceArtifact], list[GroundTruthDeficiency]]:
        if not config.is_messy():
            return list(artifacts), []

        rng = random.Random(f"tpa-inject:{config.seed}:{config.variant}")
        params = config.control_params or {}
        mutated: list[EvidenceArtifact] = []
        truth: list[GroundTruthDeficiency] = []

        for art in artifacts:
            if (
                config.affected_periods is not None
                and art.period_index not in config.affected_periods
            ):
                mutated.append(art)
                continue
            ctrl_cfg = params.get(art.control_id)
            if ctrl_cfg is None and params:
                mutated.append(art)
                continue
            new_art, defs = self._inject_artifact(art, ctrl_cfg or {}, rng)
            mutated.append(new_art)
            truth.extend(defs)
        return mutated, truth

    def _inject_artifact(
        self,
        art: EvidenceArtifact,
        cfg: dict[str, Any],
        rng: random.Random,
    ) -> tuple[EvidenceArtifact, list[GroundTruthDeficiency]]:
        cid = art.control_id
        ctrl = get_control(cid)
        payload = copy.deepcopy(art.payload)
        affected: list[str] = []
        defect_type = ""
        kind = DeficiencyKind.OPERATING
        severity = Severity.NONE
        desc = ""

        if cid == "SH-IAM-007":
            accounts = payload.get("registered_accounts", [])
            missing_n = int(cfg.get("missing_reviews", 2))
            unrem_n = int(cfg.get("unremediated_exceptions", 1))
            chosen = rng.sample(accounts, min(len(accounts), missing_n + unrem_n))
            for idx, acct in enumerate(chosen):
                if idx < missing_n:
                    acct["reviewed"] = False
                    acct["decision"] = "MISSING"
                else:
                    acct["decision"] = "REVOKE"
                    acct["exception_remediated"] = False
                affected.append(acct["account_id"])
            if affected:
                defect_type = "missing_access_reviews" if missing_n else "unremediated_exceptions"
                severity = _severity_from_ratio(len(affected), len(accounts))
                desc = (
                    f"{missing_n} registered accounts lacked periodic review and "
                    f"{unrem_n} revoked accounts lacked remediation in period {art.period_index}."
                )

        elif cid == "SH-CFG-002":
            systems = payload.get("systems", [])
            drift_n = int(cfg.get("drifted_systems", 2))
            chosen = rng.sample(systems, min(len(systems), drift_n))
            limit = payload.get("approved_retry_limit_ms", 120)
            for sys_row in chosen:
                sys_row["actual_retry_limit_ms"] = limit + 180
                sys_row["tls_enforced"] = False
                sys_row["drift_remediated"] = False
                affected.append(sys_row["system_id"])
            if affected:
                defect_type = "config_drift"
                severity = _severity_from_ratio(len(affected), len(systems), severe_if_any=True)
                desc = (
                    f"{len(affected)} systems drifted beyond approved baseline package "
                    f"without remediation in period {art.period_index}."
                )

        elif cid == "SH-BCM-003":
            tests = payload.get("restore_tests", [])
            fail_n = int(cfg.get("unrestorable_backups", 1))
            usability_n = int(cfg.get("app_usability_failures", 1))
            chosen = rng.sample(tests, min(len(tests), fail_n + usability_n))
            for idx, row in enumerate(chosen):
                if idx < fail_n:
                    row["restore_succeeded"] = False
                    row["app_usable"] = False
                else:
                    # Byte-equal copy that fails consuming-application usability (Nov demo rule).
                    row["restore_succeeded"] = True
                    row["copy_hash_verified"] = True
                    row["app_usable"] = False
                affected.append(row["test_id"])
            if affected:
                defect_type = "unrestorable_backup" if fail_n else "app_usability_failure"
                severity = _severity_from_ratio(len(affected), len(tests), severe_if_any=True)
                desc = (
                    f"{len(affected)} restore test(s) failed restorability or consuming-app "
                    f"usability verification in period {art.period_index}."
                )

        elif cid == "PI-RECON-001":
            journals = payload.get("journals", [])
            post_cutoff_n = int(cfg.get("post_cutoff_journals", 1))
            unapproved_n = int(cfg.get("unapproved_manual_jes", 1))
            chosen = rng.sample(journals, min(len(journals), post_cutoff_n + unapproved_n))
            for idx, je in enumerate(chosen):
                if idx < post_cutoff_n:
                    je["post_cutoff"] = True
                    je["approved"] = False
                else:
                    je["manual"] = True
                    je["approved"] = False
                affected.append(je["entry_id"])
            if affected:
                defect_type = "post_cutoff_journal_entry"
                severity = _severity_from_ratio(len(affected), len(journals), severe_if_any=True)
                desc = (
                    f"{len(affected)} journal entry/entries violated period cutoff or "
                    f"manual approval controls in period {art.period_index}."
                )

        elif cid == "PI-REVENUE-001":
            contracts = payload.get("contracts", [])
            err_n = int(cfg.get("misstated_contracts", 1))
            chosen = rng.sample(contracts, min(len(contracts), err_n))
            for contract in chosen:
                delta = max(250, contract["prepayment_minor"] // 4)
                contract["recorded_recognized_minor"] = (
                    contract["expected_recognized_minor"] + delta
                )
                contract["cutoff_compliant"] = False
                affected.append(contract["contract_id"])
            if affected:
                defect_type = "revenue_cutoff_misstatement"
                severity = _severity_from_ratio(len(affected), len(contracts), severe_if_any=True)
                desc = (
                    f"{len(affected)} service contract(s) recognized revenue outside earned "
                    f"cutoff rules in period {art.period_index}."
                )

        elif cid == "CC6-ACCESS-001":
            events = payload.get("access_events", [])
            unapp_n = int(cfg.get("unapproved_provisioning", 1))
            late_n = int(cfg.get("untimely_deprovisioning", 1))
            chosen = rng.sample(events, min(len(events), unapp_n + late_n))
            for idx, ev in enumerate(chosen):
                if idx < unapp_n:
                    ev["event_type"] = "PROVISION"
                    ev["ticket_approved"] = False
                else:
                    ev["event_type"] = "DEPROVISION"
                    ev["revocation_hours"] = 96
                affected.append(ev["event_id"])
            if affected:
                defect_type = "untimely_deprovisioning" if late_n else "unapproved_provisioning"
                severity = _severity_from_ratio(len(affected), len(events))
                desc = (
                    f"{len(affected)} logical access lifecycle event(s) lacked approval or "
                    f"exceeded deprovisioning SLA in period {art.period_index}."
                )

        elif cid == "CC8-CHANGE-001":
            tickets = payload.get("change_tickets", [])
            peer_n = int(cfg.get("missing_peer_review", 1))
            test_n = int(cfg.get("failed_test_deployed", 1))
            chosen = rng.sample(tickets, min(len(tickets), peer_n + test_n))
            for idx, tkt in enumerate(chosen):
                if idx < peer_n:
                    tkt["reviewer"] = tkt["author"]  # self-approved
                    tkt["peer_reviewed"] = False
                else:
                    tkt["tests_passed"] = False
                    tkt["exception_approved"] = False
                affected.append(tkt["ticket_id"])
            if affected:
                defect_type = "missing_peer_review"
                severity = _severity_from_ratio(len(affected), len(tickets), severe_if_any=True)
                desc = (
                    f"{len(affected)} production change ticket(s) bypassed independent peer "
                    f"review or test gating in period {art.period_index}."
                )

        elif cid == "SH-DAT-001":
            stores = payload.get("data_stores", [])
            bad_n = int(cfg.get("unencrypted_stores", 1))
            chosen = rng.sample(stores, min(len(stores), bad_n))
            for st in chosen:
                st["encrypted_at_rest"] = False
                affected.append(st["store_id"])
            if affected:
                defect_type = "unencrypted_confidential_store"
                severity = _severity_from_ratio(len(affected), len(stores), severe_if_any=True)
                desc = f"{len(affected)} confidential data store(s) lacked encryption at rest."

        elif cid == "SH-DAT-002":
            records = payload.get("privacy_records", [])
            bad_n = int(cfg.get("overdue_retention", 1))
            chosen = rng.sample(records, min(len(records), bad_n))
            for rec in chosen:
                rec["retention_compliant"] = False
                affected.append(rec["record_id"])
            if affected:
                defect_type = "overdue_retention_deletion"
                severity = _severity_from_ratio(len(affected), len(records))
                desc = f"{len(affected)} synthetic privacy record(s) exceeded retention limits."

        if not affected:
            return art, []

        updated = _rebuild_artifact(art, payload)
        deficiency = GroundTruthDeficiency(
            deficiency_id=f"GT-{cid}-P{art.period_index}-{defect_type}",
            control_id=cid,
            period_index=art.period_index,
            defect_type=defect_type,
            kind=kind,
            severity=severity,
            tsc_criteria=ctrl.tsc_criteria,
            soc1_objectives=ctrl.soc1_objectives,
            description=desc,
            affected_item_ids=tuple(sorted(affected)),
            supporting_evidence_hashes=(updated.content_hash,),
        )
        return updated, [deficiency]
