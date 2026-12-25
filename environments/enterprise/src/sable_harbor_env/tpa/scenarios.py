"""Deterministic TPA examination scenario generators (CLEAN / MESSY & Dual Mode).

Generates multi-period synthetic control evidence populations across Security,
Availability, Processing Integrity, Confidentiality, and Privacy, reusing
Sable Harbor's operational ledger environments for Processing Integrity.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from ..company import CompanyEpisode
from ..company import reference_action as company_reference
from .controls import PRIORITY_CONTROL_IDS
from .evidence import ContinuousEvidenceEmitter, EvidenceArtifact, make_artifact
from .injection import DefectInjector, GroundTruthDeficiency, InjectionConfig

SUITES: dict[str, tuple[str, ...]] = {
    "processing_integrity": ("PI-RECON-001", "PI-REVENUE-001"),
    "access_review": ("SH-IAM-007", "CC6-ACCESS-001"),
    "config_and_restore": ("SH-CFG-002", "SH-BCM-003", "CC8-CHANGE-001"),
    "multi_criterion": (
        *PRIORITY_CONTROL_IDS,
        "SH-DAT-001",
        "SH-DAT-002",
    ),
}

DEFAULT_MESSY_PARAMS: dict[str, dict[str, dict[str, int]]] = {
    "processing_integrity": {
        "PI-RECON-001": {"post_cutoff_journals": 1, "unapproved_manual_jes": 1},
        "PI-REVENUE-001": {"misstated_contracts": 1},
    },
    "access_review": {
        "SH-IAM-007": {"missing_reviews": 2, "unremediated_exceptions": 1},
        "CC6-ACCESS-001": {"unapproved_provisioning": 1, "untimely_deprovisioning": 1},
    },
    "config_and_restore": {
        "SH-CFG-002": {"drifted_systems": 2},
        "SH-BCM-003": {"unrestorable_backups": 1, "app_usability_failures": 1},
        "CC8-CHANGE-001": {"missing_peer_review": 1, "failed_test_deployed": 1},
    },
    "multi_criterion": {
        "SH-IAM-007": {"missing_reviews": 2, "unremediated_exceptions": 1},
        "SH-CFG-002": {"drifted_systems": 2},
        "SH-BCM-003": {"unrestorable_backups": 0, "app_usability_failures": 1},
        "PI-RECON-001": {"post_cutoff_journals": 1, "unapproved_manual_jes": 0},
        "PI-REVENUE-001": {"misstated_contracts": 1},
        "CC8-CHANGE-001": {"missing_peer_review": 1, "failed_test_deployed": 0},
    },
}


@dataclass(frozen=True)
class TPAScenarioConfig:
    """Immutable configuration for a deterministic TPA examination episode."""

    suite_name: str = "processing_integrity"
    variant: str = "CLEAN"  # CLEAN or MESSY
    seed: int = 0
    periods: int = 3
    controls: tuple[str, ...] | None = None
    injection_params: dict[str, dict[str, Any]] | None = None
    affected_periods: tuple[int, ...] | None = None
    mode: str = "auditor"  # auditor or dual
    operating_backend: str = "whole_company"  # whole_company or unified_company
    client_mode: str = "COOPERATIVE"  # COOPERATIVE, DELAYED, PARTIAL
    operating_policy: str = "reference"  # reference or adversarial
    adversarial_aggressiveness: float = 0.7
    mask_mode: str = "full"  # full, role_only, or none

    def resolved_controls(self) -> tuple[str, ...]:
        if self.controls is not None:
            return tuple(self.controls)
        if self.suite_name not in SUITES:
            raise ValueError(f"Unknown TPA suite: {self.suite_name}")
        return SUITES[self.suite_name]

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "suite_name": self.suite_name,
            "variant": self.variant.upper(),
            "seed": self.seed,
            "periods": self.periods,
            "controls": list(self.resolved_controls()),
            "injection_params": self.injection_params,
            "affected_periods": list(self.affected_periods) if self.affected_periods else None,
            "mode": self.mode,
            "operating_backend": self.operating_backend,
            "client_mode": self.client_mode,
        }
        # Omit new fields when at defaults to keep v0.4.0 tpa-suite-1 manifest digests identical.
        if self.operating_policy != "reference":
            payload["operating_policy"] = self.operating_policy
            payload["adversarial_aggressiveness"] = self.adversarial_aggressiveness
        if self.mask_mode != "full":
            payload["mask_mode"] = self.mask_mode
        return payload


@dataclass
class TPAScenarioBundle:
    """Generated artifacts (clean or mutated) and evaluator-only ground truth."""

    config: TPAScenarioConfig
    period_start: str
    period_end: str
    artifacts: list[EvidenceArtifact] = field(default_factory=list)
    ground_truth: list[GroundTruthDeficiency] = field(default_factory=list)


def _period_dates(period_index: int) -> tuple[str, str]:
    month = ((period_index - 1) % 12) + 1
    year = 2027 + (period_index - 1) // 12
    return f"{year}-{month:02d}-01", f"{year}-{month:02d}-28"


def _make_period_artifact(
    control_id: str,
    period_index: int,
    rng: random.Random,
    *,
    available_at: int,
) -> EvidenceArtifact:
    p_start, p_end = _period_dates(period_index)

    if control_id == "SH-IAM-007":
        channels = (
            "directory",
            "application",
            "local_account",
            "remote_access",
            "api_token",
            "app_session",
        )
        n = rng.randint(10, 14)
        accounts = [
            {
                "account_id": f"ACCT-P{period_index}-{i:03d}",
                "subject_id": f"SUBJ-{i:03d}",
                "channel": channels[i % len(channels)],
                "authorized": True,
                "reviewed": True,
                "decision": "RETAIN",
                "exception_remediated": True,
                "is_mover": (i % 5 == 0),
                "mover_review_completed": True,
            }
            for i in range(1, n + 1)
        ]
        return make_artifact(
            artifact_id=f"EV-SH-IAM-007-P{period_index}",
            control_id="SH-IAM-007",
            artifact_type="iam_access_review_package",
            period_index=period_index,
            period_start=p_start,
            period_end=p_end,
            available_at=available_at,
            payload={
                "period": period_index,
                "review_anchor": p_end,
                "reviewer": "AS-P008",
                "quality_reviewer": "AS-P009",
                "registered_accounts": accounts,
            },
            population_definition={
                "population_id": f"POP-SH-IAM-007-P{period_index}",
                "unit": "registered_account",
                "size": len(accounts),
                "item_ids": [a["account_id"] for a in accounts],
            },
        )

    if control_id == "SH-CFG-002":
        n = rng.randint(5, 8)
        systems = [
            {
                "system_id": f"SYS-CFG-P{period_index}-{i:02d}",
                "baseline_package": "CONFIG-CORRECTED",
                "actual_retry_limit_ms": rng.randint(60, 120),
                "tls_enforced": True,
                "audit_logging": True,
                "drift_remediated": True,
            }
            for i in range(1, n + 1)
        ]
        return make_artifact(
            artifact_id=f"EV-SH-CFG-002-P{period_index}",
            control_id="SH-CFG-002",
            artifact_type="config_baseline_export",
            period_index=period_index,
            period_start=p_start,
            period_end=p_end,
            available_at=available_at,
            payload={
                "period": period_index,
                "approved_package": "CONFIG-CORRECTED",
                "approved_retry_limit_ms": 120,
                "approver": "P002",
                "operator": "P005",
                "systems": systems,
            },
            population_definition={
                "population_id": f"POP-SH-CFG-002-P{period_index}",
                "unit": "configured_system",
                "size": len(systems),
                "item_ids": [s["system_id"] for s in systems],
            },
        )

    if control_id == "SH-BCM-003":
        n = rng.randint(4, 6)
        tests = [
            {
                "test_id": f"RST-P{period_index}-R{i}",
                "backup_id": f"BKP-P{period_index}-B{i}",
                "copy_hash_verified": True,
                "checkpoint_age_hours": rng.randint(2, 20),
                "elapsed_minutes": rng.randint(15, 50),
                "restore_succeeded": True,
                "app_usable": True,
            }
            for i in range(1, n + 1)
        ]
        return make_artifact(
            artifact_id=f"EV-SH-BCM-003-P{period_index}",
            control_id="SH-BCM-003",
            artifact_type="backup_restore_manifest",
            period_index=period_index,
            period_start=p_start,
            period_end=p_end,
            available_at=available_at,
            payload={
                "period": period_index,
                "max_checkpoint_age_hours": 24,
                "declared_rto_minutes": 60,
                "operator": "AS-P007",
                "reviewer": "AS-P008",
                "restore_tests": tests,
            },
            population_definition={
                "population_id": f"POP-SH-BCM-003-P{period_index}",
                "unit": "restore_test",
                "size": len(tests),
                "item_ids": [t["test_id"] for t in tests],
            },
        )

    if control_id == "CC6-ACCESS-001":
        n = rng.randint(8, 12)
        events = [
            {
                "event_id": f"ACC-P{period_index}-{i:03d}",
                "event_type": "PROVISION" if i % 2 == 1 else "DEPROVISION",
                "ticket_approved": True,
                "least_privilege": True,
                "revocation_hours": rng.randint(1, 18),
            }
            for i in range(1, n + 1)
        ]
        return make_artifact(
            artifact_id=f"EV-CC6-ACCESS-001-P{period_index}",
            control_id="CC6-ACCESS-001",
            artifact_type="access_provisioning_log",
            period_index=period_index,
            period_start=p_start,
            period_end=p_end,
            available_at=available_at,
            payload={
                "period": period_index,
                "deprovisioning_sla_hours": 24,
                "access_events": events,
            },
            population_definition={
                "population_id": f"POP-CC6-ACCESS-001-P{period_index}",
                "unit": "access_event",
                "size": len(events),
                "item_ids": [e["event_id"] for e in events],
            },
        )

    if control_id == "CC8-CHANGE-001":
        n = rng.randint(6, 10)
        tickets = [
            {
                "ticket_id": f"CHG-P{period_index}-{i:03d}",
                "author": f"ENG-{(i % 4) + 1}",
                "reviewer": f"ENG-{((i + 1) % 4) + 1}",
                "peer_reviewed": True,
                "tests_passed": True,
                "exception_approved": False,
                "emergency": False,
            }
            for i in range(1, n + 1)
        ]
        return make_artifact(
            artifact_id=f"EV-CC8-CHANGE-001-P{period_index}",
            control_id="CC8-CHANGE-001",
            artifact_type="change_ticket_population",
            period_index=period_index,
            period_start=p_start,
            period_end=p_end,
            available_at=available_at,
            payload={"period": period_index, "change_tickets": tickets},
            population_definition={
                "population_id": f"POP-CC8-CHANGE-001-P{period_index}",
                "unit": "change_ticket",
                "size": len(tickets),
                "item_ids": [t["ticket_id"] for t in tickets],
            },
        )

    if control_id == "SH-DAT-001":
        stores = [
            {
                "store_id": f"DST-P{period_index}-{i:02d}",
                "classification_tag": "CONFIDENTIAL",
                "encrypted_at_rest": True,
            }
            for i in range(1, 5)
        ]
        return make_artifact(
            artifact_id=f"EV-SH-DAT-001-P{period_index}",
            control_id="SH-DAT-001",
            artifact_type="confidentiality_inventory",
            period_index=period_index,
            period_start=p_start,
            period_end=p_end,
            available_at=available_at,
            payload={"period": period_index, "data_stores": stores},
            population_definition={
                "population_id": f"POP-SH-DAT-001-P{period_index}",
                "unit": "data_store",
                "size": len(stores),
                "item_ids": [s["store_id"] for s in stores],
            },
        )

    if control_id == "SH-DAT-002":
        records = [
            {
                "record_id": f"PRV-P{period_index}-{i:02d}",
                "consent_recorded": True,
                "retention_compliant": True,
            }
            for i in range(1, 6)
        ]
        return make_artifact(
            artifact_id=f"EV-SH-DAT-002-P{period_index}",
            control_id="SH-DAT-002",
            artifact_type="privacy_retention_register",
            period_index=period_index,
            period_start=p_start,
            period_end=p_end,
            available_at=available_at,
            payload={"period": period_index, "privacy_records": records},
            population_definition={
                "population_id": f"POP-SH-DAT-002-P{period_index}",
                "unit": "privacy_record",
                "size": len(records),
                "item_ids": [r["record_id"] for r in records],
            },
        )

    raise ValueError(f"Unsupported scenario control: {control_id}")


def generate_tpa_scenario(config: TPAScenarioConfig) -> TPAScenarioBundle:
    """Generate deterministic multi-period evidence and ground-truth deficiencies."""
    controls = config.resolved_controls()
    rng = random.Random(
        f"tpa-scenario:{config.suite_name}:{config.variant}:{config.seed}:{config.periods}"
    )
    raw_artifacts: list[EvidenceArtifact] = []

    for period in range(1, config.periods + 1):
        # Strictly dated availability: period 1 available at tick 1, later periods arrive later.
        avail_tick = (period - 1) * 2 + 1
        need_pi = any(c in ("PI-RECON-001", "PI-REVENUE-001") for c in controls)
        pi_map: dict[str, EvidenceArtifact] = {}
        if need_pi:
            # Ground PI evidence directly in a real executed CompanyEpisode ledger.
            op_world = CompanyEpisode(
                seed=(config.seed * 31 + period) % (2**31),
                split="test",
                task="company_close",
            )
            while not op_world.terminated:
                op_world.step(company_reference(op_world.observation()))
            for art in ContinuousEvidenceEmitter.from_company_episode(
                op_world, period_index=period
            ):
                pi_map[art.control_id] = make_artifact(
                    artifact_id=art.artifact_id,
                    control_id=art.control_id,
                    artifact_type=art.artifact_type,
                    period_index=period,
                    period_start=art.period_start,
                    period_end=art.period_end,
                    available_at=avail_tick,
                    payload=art.payload,
                    population_definition=art.population_definition,
                    metadata=art.metadata,
                )

        for cid in controls:
            if cid in pi_map:
                raw_artifacts.append(pi_map[cid])
            else:
                raw_artifacts.append(
                    _make_period_artifact(cid, period, rng, available_at=avail_tick)
                )

    inj_params = config.injection_params
    if inj_params is None and config.variant.upper() == "MESSY":
        inj_params = DEFAULT_MESSY_PARAMS.get(config.suite_name, {})

    inj_cfg = InjectionConfig(
        variant=config.variant.upper(),
        seed=config.seed,
        control_params=inj_params,
        affected_periods=config.affected_periods,
    )
    final_artifacts, ground_truth = DefectInjector().inject(raw_artifacts, inj_cfg)
    p_start, _ = _period_dates(1)
    _, p_end = _period_dates(config.periods)
    return TPAScenarioBundle(
        config=config,
        period_start=p_start,
        period_end=p_end,
        artifacts=final_artifacts,
        ground_truth=ground_truth,
    )
