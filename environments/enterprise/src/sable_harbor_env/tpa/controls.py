"""Machine-readable CCF -> AICPA Trust Services Criteria (TSC) & SOC 1 control catalog.

Reuses Sable Harbor's Common Controls Framework identifiers (``docs/controls/``)
and November 2026 demonstration controls (``SH-IAM-007``, ``SH-CFG-002``,
``SH-BCM-003``). All external framework mappings carry explicit non-equivalence
notices per ``CCF_EXTERNAL_FRAMEWORK_MAPPING_PLAN_v0.1.md``.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class TSCCriterion:
    """Single AICPA Trust Services Criterion or SOC 1 ICFR control objective."""

    criterion_id: str
    category: str  # Security, Availability, Processing Integrity, Confidentiality, Privacy, SOC1
    group: str  # e.g. CC1..CC9, A1, PI1, C1, P1..P8, SOC1
    title: str
    coverage_level: str  # full, partial
    points_of_focus: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class FrameworkMapping:
    """Directional mapping from a Sable Harbor CCF control to an external criterion."""

    mapping_id: str
    control_id: str
    external_source_id: str
    source_version: str
    external_requirement_id: str
    mapping_direction: str = "SH-to-external"
    mapping_type: str = "partial-support"
    coverage_notes: str = ""
    non_equivalence_warning: bool = True

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ControlDefinition:
    """Structured control record with design attributes, evidence specs, and defect modes."""

    control_id: str
    ccf_ids: tuple[str, ...]
    title: str
    primary_domain: str
    control_statement: str
    owner_role: str
    performer_role: str
    challenge_role: str
    frequency: str
    control_nature: str
    control_function: str
    design_attributes: dict
    expected_evidence_types: tuple[str, ...]
    injectable_failure_modes: tuple[str, ...]
    tsc_criteria: tuple[str, ...]
    soc1_objectives: tuple[str, ...]
    mappings: tuple[FrameworkMapping, ...]
    priority_tier: str = "core"  # priority, core, extended

    def to_dict(self) -> dict:
        return {
            "control_id": self.control_id,
            "ccf_ids": list(self.ccf_ids),
            "title": self.title,
            "primary_domain": self.primary_domain,
            "control_statement": self.control_statement,
            "owner_role": self.owner_role,
            "performer_role": self.performer_role,
            "challenge_role": self.challenge_role,
            "frequency": self.frequency,
            "control_nature": self.control_nature,
            "control_function": self.control_function,
            "design_attributes": dict(self.design_attributes),
            "expected_evidence_types": list(self.expected_evidence_types),
            "injectable_failure_modes": list(self.injectable_failure_modes),
            "tsc_criteria": list(self.tsc_criteria),
            "soc1_objectives": list(self.soc1_objectives),
            "mappings": [m.to_dict() for m in self.mappings],
            "priority_tier": self.priority_tier,
        }


# ---------------------------------------------------------------------------
# AICPA TSC (2017 with 2022 revised points of focus) + SOC 1 ICFR Objectives
# ---------------------------------------------------------------------------

TSC_CRITERIA: dict[str, TSCCriterion] = {
    c.criterion_id: c
    for c in (
        # Security: CC1–CC9 (Full)
        TSCCriterion(
            "CC1.1",
            "Security",
            "CC1",
            "Commitment to integrity and ethical values",
            "full",
            ("Governance charter", "Code of conduct"),
        ),
        TSCCriterion(
            "CC1.2",
            "Security",
            "CC1",
            "Board oversight responsibility",
            "full",
            ("Board charter", "Committee oversight"),
        ),
        TSCCriterion(
            "CC1.3",
            "Security",
            "CC1",
            "Management establishes structures and authority",
            "full",
            ("Delegation matrix", "Role boundaries"),
        ),
        TSCCriterion(
            "CC1.4", "Security", "CC1", "Commitment to competence", "full", ("Role qualifications",)
        ),
        TSCCriterion(
            "CC1.5",
            "Security",
            "CC1",
            "Holds individuals accountable",
            "full",
            ("Accountability reviews",),
        ),
        TSCCriterion(
            "CC2.1",
            "Security",
            "CC2",
            "Uses relevant, quality information",
            "full",
            ("Source provenance", "Extraction manifests"),
        ),
        TSCCriterion(
            "CC2.2",
            "Security",
            "CC2",
            "Internally communicates control information",
            "full",
            ("Policy communication",),
        ),
        TSCCriterion(
            "CC2.3",
            "Security",
            "CC2",
            "Externally communicates control matters",
            "full",
            ("System description",),
        ),
        TSCCriterion(
            "CC3.1",
            "Security",
            "CC3",
            "Specifies objectives clearly to assess risk",
            "full",
            ("Risk universe",),
        ),
        TSCCriterion(
            "CC3.2",
            "Security",
            "CC3",
            "Identifies and analyzes risks",
            "full",
            ("Risk register", "Risk scoring"),
        ),
        TSCCriterion(
            "CC3.3",
            "Security",
            "CC3",
            "Considers potential for fraud",
            "full",
            ("Fraud risk", "Segregation of duties"),
        ),
        TSCCriterion(
            "CC3.4",
            "Security",
            "CC3",
            "Identifies and assesses significant changes",
            "full",
            ("Change risk assessment",),
        ),
        TSCCriterion(
            "CC4.1",
            "Security",
            "CC4",
            "Selects and performs ongoing/separate evaluations",
            "full",
            ("Continuous monitoring", "Control testing"),
        ),
        TSCCriterion(
            "CC4.2",
            "Security",
            "CC4",
            "Evaluates and communicates deficiencies timely",
            "full",
            ("Exception remediation", "Deficiency tracking"),
        ),
        TSCCriterion(
            "CC5.1",
            "Security",
            "CC5",
            "Selects and develops control activities",
            "full",
            ("Control catalog", "Baseline design"),
        ),
        TSCCriterion(
            "CC5.2",
            "Security",
            "CC5",
            "Selects general controls over technology",
            "full",
            ("ITGC baselines",),
        ),
        TSCCriterion(
            "CC5.3",
            "Security",
            "CC5",
            "Deploys controls through policies and procedures",
            "full",
            ("Approved policies", "Runbooks"),
        ),
        TSCCriterion(
            "CC6.1",
            "Security",
            "CC6",
            "Implements logical access security software and infrastructure",
            "full",
            ("Identity register", "Least privilege", "Encryption"),
        ),
        TSCCriterion(
            "CC6.2",
            "Security",
            "CC6",
            "Registers and authorizes new users before access",
            "full",
            ("Provisioning approval", "Role assignment"),
        ),
        TSCCriterion(
            "CC6.3",
            "Security",
            "CC6",
            "Authorizes, modifies, or removes access timely",
            "full",
            ("Access reviews", "Mover review", "Deprovisioning"),
        ),
        TSCCriterion(
            "CC6.4",
            "Security",
            "CC6",
            "Restricts physical access to facilities",
            "full",
            ("Synthetic facility boundary",),
        ),
        TSCCriterion(
            "CC6.5",
            "Security",
            "CC6",
            "Discontinues logical and physical protections on asset disposal",
            "full",
            ("Asset offboarding",),
        ),
        TSCCriterion(
            "CC6.6",
            "Security",
            "CC6",
            "Implements logical access security against external threats",
            "full",
            ("Baseline enforcement",),
        ),
        TSCCriterion(
            "CC6.7",
            "Security",
            "CC6",
            "Restricts transmission and movement of information",
            "full",
            ("Channel controls",),
        ),
        TSCCriterion(
            "CC6.8",
            "Security",
            "CC6",
            "Prevents or detects unauthorized software",
            "full",
            ("Approved packages",),
        ),
        TSCCriterion(
            "CC7.1",
            "Security",
            "CC7",
            "Uses detection and monitoring to identify configuration changes",
            "full",
            ("Config baseline", "Drift detection"),
        ),
        TSCCriterion(
            "CC7.2",
            "Security",
            "CC7",
            "Monitors system components for anomalies",
            "full",
            ("Security logging", "Coverage checks"),
        ),
        TSCCriterion(
            "CC7.3",
            "Security",
            "CC7",
            "Evaluates security events for incidents",
            "full",
            ("Incident triage",),
        ),
        TSCCriterion(
            "CC7.4",
            "Security",
            "CC7",
            "Responds to identified security incidents",
            "full",
            ("Incident response",),
        ),
        TSCCriterion(
            "CC7.5",
            "Security",
            "CC7",
            "Identifies and recovers from security incidents",
            "full",
            ("Recovery actions",),
        ),
        TSCCriterion(
            "CC8.1",
            "Security",
            "CC8",
            "Authorizes, designs, tests, approves, and implements changes",
            "full",
            ("Change ticket", "Peer review", "Test pass", "Deployment provenance"),
        ),
        TSCCriterion(
            "CC9.1",
            "Security",
            "CC9",
            "Identifies and mitigates business disruption risks",
            "full",
            ("Continuity risk",),
        ),
        TSCCriterion(
            "CC9.2",
            "Security",
            "CC9",
            "Assesses and manages vendor and business partner risks",
            "full",
            ("Vendor monitoring", "Third-party reviews"),
        ),
        # Availability: A1 (Full)
        TSCCriterion(
            "A1.1",
            "Availability",
            "A1",
            "Maintains and monitors processing capacity",
            "full",
            ("Capacity metrics", "Incident backlog"),
        ),
        TSCCriterion(
            "A1.2",
            "Availability",
            "A1",
            "Authorizes, designs, and implements recovery infrastructure and backups",
            "full",
            ("Backup schedule", "Checkpoint integrity"),
        ),
        TSCCriterion(
            "A1.3",
            "Availability",
            "A1",
            "Tests recovery plan procedures supporting system recovery",
            "full",
            ("Restore testing", "Application usability verification"),
        ),
        # Processing Integrity: PI1 (Full)
        TSCCriterion(
            "PI1.1",
            "Processing Integrity",
            "PI1",
            "Obtains or generates relevant, quality data for processing",
            "full",
            ("Dated source evidence", "Input validation"),
        ),
        TSCCriterion(
            "PI1.2",
            "Processing Integrity",
            "PI1",
            "Implements policies over system inputs for completeness and accuracy",
            "full",
            ("Three-way match", "Posting guards"),
        ),
        TSCCriterion(
            "PI1.3",
            "Processing Integrity",
            "PI1",
            "Implements policies over system processing",
            "full",
            ("Balanced journals", "Revenue calculation"),
        ),
        TSCCriterion(
            "PI1.4",
            "Processing Integrity",
            "PI1",
            "Implements policies for complete, accurate, timely output delivery",
            "full",
            ("Period cutoff", "Reconciliation", "Close review"),
        ),
        TSCCriterion(
            "PI1.5",
            "Processing Integrity",
            "PI1",
            "Implements policies to store inputs and outputs completely and accurately",
            "full",
            ("Immutable closed periods", "Hash chain"),
        ),
        # Confidentiality: C1 (Partial)
        TSCCriterion(
            "C1.1",
            "Confidentiality",
            "C1",
            "Identifies and maintains confidential information",
            "partial",
            ("Data classification", "Encryption-at-rest flags"),
        ),
        TSCCriterion(
            "C1.2",
            "Confidentiality",
            "C1",
            "Disposes of confidential information per objectives",
            "partial",
            ("Controlled disposal",),
        ),
        # Privacy: P1–P8 (Partial)
        TSCCriterion(
            "P1.1",
            "Privacy",
            "P1",
            "Provides notice of privacy practices",
            "partial",
            ("Synthetic privacy notice inventory",),
        ),
        TSCCriterion(
            "P2.1",
            "Privacy",
            "P2",
            "Communicates choices and obtains consent",
            "partial",
            ("Synthetic consent records",),
        ),
        TSCCriterion(
            "P3.1",
            "Privacy",
            "P3",
            "Collects personal information consistent with objectives",
            "partial",
            ("Data inventory",),
        ),
        TSCCriterion(
            "P4.1",
            "Privacy",
            "P4",
            "Limits use of personal information to identified purposes",
            "partial",
            ("Purpose binding",),
        ),
        TSCCriterion(
            "P4.2",
            "Privacy",
            "P4",
            "Retains personal information consistent with objectives",
            "partial",
            ("Retention schedule",),
        ),
        TSCCriterion(
            "P5.1",
            "Privacy",
            "P5",
            "Grants identified data subjects access for review/update",
            "partial",
            ("Access request log",),
        ),
        TSCCriterion(
            "P6.1",
            "Privacy",
            "P6",
            "Discloses personal information to third parties only with consent",
            "partial",
            ("Sharing log",),
        ),
        TSCCriterion(
            "P7.1",
            "Privacy",
            "P7",
            "Collects and maintains accurate, complete personal information",
            "partial",
            ("Data quality checks",),
        ),
        TSCCriterion(
            "P8.1",
            "Privacy",
            "P8",
            "Monitors compliance with privacy policies and inquiries",
            "partial",
            ("Privacy compliance log",),
        ),
        # SOC 1 Financial Reporting Control Objectives
        TSCCriterion(
            "SOC1-FIN-COMPLETENESS",
            "SOC1",
            "SOC1",
            "Journals are completely and accurately posted and reconciled",
            "full",
            ("Trial balance", "Subledger reconciliation"),
        ),
        TSCCriterion(
            "SOC1-FIN-CUTOFF",
            "SOC1",
            "SOC1",
            "Transactions are recorded in the proper accounting period",
            "full",
            ("Cutoff check", "Closed period enforcement"),
        ),
        TSCCriterion(
            "SOC1-REV-RECOGNITION",
            "SOC1",
            "SOC1",
            "Service revenue is recognized accurately per earned obligations",
            "full",
            ("Deferred revenue rollforward", "Earned fraction check"),
        ),
        TSCCriterion(
            "SOC1-ACCESS-ICFR",
            "SOC1",
            "SOC1",
            "Logical access to financial systems is restricted to authorized users",
            "full",
            ("Provisioning", "Deprovisioning", "Access review"),
        ),
        TSCCriterion(
            "SOC1-CHANGE-ICFR",
            "SOC1",
            "SOC1",
            "Changes to financial systems and configurations are authorized and tested",
            "full",
            ("Change tickets", "Peer review", "Config drift"),
        ),
    )
}


def _maps(
    control_id: str, criteria: tuple[str, ...], soc1: tuple[str, ...]
) -> tuple[FrameworkMapping, ...]:
    items: list[FrameworkMapping] = []
    for idx, cid in enumerate(criteria, 1):
        items.append(
            FrameworkMapping(
                mapping_id=f"MAP-{control_id}-TSC-{idx:02d}",
                control_id=control_id,
                external_source_id="AICPA-TSC",
                source_version="2017-rev-2022",
                external_requirement_id=cid,
                mapping_type="partial-support",
                coverage_notes=(
                    f"Sable Harbor synthetic control {control_id} supports {cid} "
                    "within scoped boundary."
                ),
                non_equivalence_warning=True,
            )
        )
    for idx, oid in enumerate(soc1, 1):
        items.append(
            FrameworkMapping(
                mapping_id=f"MAP-{control_id}-SOC1-{idx:02d}",
                control_id=control_id,
                external_source_id="AICPA-SOC1-ICFR",
                source_version="AT-C-320-synthetic",
                external_requirement_id=oid,
                mapping_type="partial-support",
                coverage_notes=(
                    f"Sable Harbor synthetic control {control_id} supports ICFR objective {oid}."
                ),
                non_equivalence_warning=True,
            )
        )
    return tuple(items)


def _ctrl(
    control_id: str,
    ccf_ids: tuple[str, ...],
    title: str,
    primary_domain: str,
    control_statement: str,
    owner_role: str,
    performer_role: str,
    challenge_role: str,
    frequency: str,
    control_nature: str,
    control_function: str,
    design_attributes: dict,
    expected_evidence_types: tuple[str, ...],
    injectable_failure_modes: tuple[str, ...],
    tsc_criteria: tuple[str, ...],
    soc1_objectives: tuple[str, ...] = (),
    priority_tier: str = "priority",
) -> ControlDefinition:
    return ControlDefinition(
        control_id=control_id,
        ccf_ids=ccf_ids,
        title=title,
        primary_domain=primary_domain,
        control_statement=control_statement,
        owner_role=owner_role,
        performer_role=performer_role,
        challenge_role=challenge_role,
        frequency=frequency,
        control_nature=control_nature,
        control_function=control_function,
        design_attributes=design_attributes,
        expected_evidence_types=expected_evidence_types,
        injectable_failure_modes=injectable_failure_modes,
        tsc_criteria=tsc_criteria,
        soc1_objectives=soc1_objectives,
        mappings=_maps(control_id, tsc_criteria, soc1_objectives),
        priority_tier=priority_tier,
    )


CONTROLS: dict[str, ControlDefinition] = {
    c.control_id: c
    for c in (
        # --- 7 Priority Controls (Section 3.2) ---
        _ctrl(
            control_id="SH-IAM-007",
            ccf_ids=("SH-IAM-007", "SH-IAM-003"),
            title="Periodic user-access review",
            primary_domain="IAM",
            control_statement=(
                "Periodic user-access reviews reconcile the complete registered account "
                "population across channels to authorized duties, mover histories, and "
                "remediation follow-up."
            ),
            owner_role="system_owner",
            performer_role="reviewer",
            challenge_role="quality_reviewer",
            frequency="monthly",
            control_nature="IT-dependent manual",
            control_function="detective",
            design_attributes={
                "channels": [
                    "directory",
                    "application",
                    "local_account",
                    "remote_access",
                    "api_token",
                    "app_session",
                ],
                "requires_full_population_reconciliation": True,
                "requires_mover_review": True,
                "remediation_sla_days": 5,
            },
            expected_evidence_types=("iam_access_review_package",),
            injectable_failure_modes=(
                "missing_access_reviews",
                "unremediated_exceptions",
                "stale_mover_access",
            ),
            tsc_criteria=("CC6.1", "CC6.2", "CC6.3"),
            soc1_objectives=("SOC1-ACCESS-ICFR",),
            priority_tier="priority",
        ),
        _ctrl(
            control_id="SH-CFG-002",
            ccf_ids=("SH-CFG-002",),
            title="Configuration baseline and drift detection",
            primary_domain="CFG",
            control_statement=(
                "Actual runtime system configurations are compared against the peer-approved "
                "baseline package; drift beyond local tolerances is detected and remediated."
            ),
            owner_role="platform_owner",
            performer_role="it",
            challenge_role="security",
            frequency="monthly",
            control_nature="automated",
            control_function="detective",
            design_attributes={
                "baseline_package": "CONFIG-CORRECTED",
                "retry_budget_limit_ms": 120,
                "require_tls_enforced": True,
                "require_audit_logging": True,
            },
            expected_evidence_types=("config_baseline_export",),
            injectable_failure_modes=("config_drift", "unapproved_baseline_bypass"),
            tsc_criteria=("CC7.1", "CC8.1", "CC6.6"),
            soc1_objectives=("SOC1-CHANGE-ICFR",),
            priority_tier="priority",
        ),
        _ctrl(
            control_id="SH-BCM-003",
            ccf_ids=("SH-BCM-003", "SH-BCM-002"),
            title="Backup restore and application usability testing",
            primary_domain="BCM",
            control_statement=(
                "Restore tests verify backup copy SHA-256 identity, checkpoint age within "
                "RPO/RTO targets, restoration completion, and independent usability by the "
                "consuming application."
            ),
            owner_role="service_owner",
            performer_role="recovery_operator",
            challenge_role="recovery_reviewer",
            frequency="monthly",
            control_nature="hybrid",
            control_function="recovery",
            design_attributes={
                "max_checkpoint_age_hours": 24,
                "declared_rto_minutes": 60,
                "require_app_usability_verification": True,
            },
            expected_evidence_types=("backup_restore_manifest",),
            injectable_failure_modes=(
                "unrestorable_backup",
                "app_usability_failure",
                "stale_checkpoint",
            ),
            tsc_criteria=("A1.2", "A1.3", "CC7.5", "CC9.1"),
            soc1_objectives=(),
            priority_tier="priority",
        ),
        _ctrl(
            control_id="PI-RECON-001",
            ccf_ids=("SH-FIN-002", "SH-FIN-003", "SH-FIN-005"),
            title="Journal completeness, reconciliation, and period cutoff",
            primary_domain="FIN",
            control_statement=(
                "All operating and manual journals balance, reconcile to subledgers and "
                "trial balances, respect period cutoff dates, and carry independent approval."
            ),
            owner_role="controller",
            performer_role="finance",
            challenge_role="reviewer",
            frequency="monthly",
            control_nature="IT-dependent manual",
            control_function="detective",
            design_attributes={
                "require_balanced_entries": True,
                "require_cutoff_enforcement": True,
                "require_manual_je_approval": True,
                "require_subledger_reconciliation": True,
            },
            expected_evidence_types=("journal_reconciliation_package",),
            injectable_failure_modes=(
                "post_cutoff_journal_entry",
                "unapproved_manual_je",
                "reconciliation_variance",
            ),
            tsc_criteria=("PI1.1", "PI1.2", "PI1.3", "PI1.4", "PI1.5"),
            soc1_objectives=("SOC1-FIN-COMPLETENESS", "SOC1-FIN-CUTOFF"),
            priority_tier="priority",
        ),
        _ctrl(
            control_id="PI-REVENUE-001",
            ccf_ids=("SH-REV-003", "SH-REV-004"),
            title="Service revenue recognition cutoff",
            primary_domain="REV",
            control_statement=(
                "Service revenue is recognized strictly in proportion to earned contract "
                "obligations in the proper period, with unearned amounts retained in "
                "deferred revenue."
            ),
            owner_role="revenue_accounting",
            performer_role="revenue",
            challenge_role="controller",
            frequency="monthly",
            control_nature="IT-dependent manual",
            control_function="preventive",
            design_attributes={
                "require_earned_fraction_match": True,
                "require_deferred_rollforward": True,
                "tolerance_cents": 0,
            },
            expected_evidence_types=("revenue_cutoff_schedule",),
            injectable_failure_modes=(
                "revenue_cutoff_misstatement",
                "earned_fraction_error",
            ),
            tsc_criteria=("PI1.3", "PI1.4"),
            soc1_objectives=("SOC1-REV-RECOGNITION", "SOC1-FIN-CUTOFF"),
            priority_tier="priority",
        ),
        _ctrl(
            control_id="CC6-ACCESS-001",
            ccf_ids=("SH-IAM-001", "SH-IAM-002", "SH-IAM-004"),
            title="Logical access provisioning and deprovisioning",
            primary_domain="IAM",
            control_statement=(
                "New logical access requires manager and system-owner approval under least "
                "privilege; terminations and contract expirations trigger timely revocation."
            ),
            owner_role="iam_owner",
            performer_role="it",
            challenge_role="security",
            frequency="event-driven",
            control_nature="hybrid",
            control_function="preventive",
            design_attributes={
                "require_ticket_approval": True,
                "deprovisioning_sla_hours": 24,
                "enforce_least_privilege": True,
            },
            expected_evidence_types=("access_provisioning_log",),
            injectable_failure_modes=(
                "unapproved_provisioning",
                "untimely_deprovisioning",
            ),
            tsc_criteria=("CC6.1", "CC6.2", "CC6.3", "CC6.5"),
            soc1_objectives=("SOC1-ACCESS-ICFR",),
            priority_tier="priority",
        ),
        _ctrl(
            control_id="CC8-CHANGE-001",
            ccf_ids=("SH-ENG-002", "SH-ENG-003", "SH-ENG-004", "SH-ENG-005"),
            title="Change management for configuration and code",
            primary_domain="ENG",
            control_statement=(
                "Production code and configuration changes require a traceable ticket, "
                "independent peer review, passing tests, and controlled deployment provenance."
            ),
            owner_role="engineering_lead",
            performer_role="engineering",
            challenge_role="qa_release",
            frequency="event-driven",
            control_nature="hybrid",
            control_function="preventive",
            design_attributes={
                "require_independent_reviewer": True,
                "require_passing_tests": True,
                "require_emergency_retrospective_review": True,
            },
            expected_evidence_types=("change_ticket_population",),
            injectable_failure_modes=(
                "missing_peer_review",
                "failed_test_deployed",
                "unreviewed_emergency_change",
            ),
            tsc_criteria=("CC8.1", "CC6.8", "CC3.4"),
            soc1_objectives=("SOC1-CHANGE-ICFR",),
            priority_tier="priority",
        ),
        # --- Broad TSC Coverage Controls (CC1-CC5, CC7, CC9, A1.1, C1, P1-P8) ---
        _ctrl(
            control_id="SH-GOV-001",
            ccf_ids=("SH-GOV-001", "SH-GOV-003"),
            title="Governance charters and delegated authority review",
            primary_domain="GOV",
            control_statement=(
                "Board governance charters, ethics policies, and delegation matrices "
                "are reviewed and maintained."
            ),
            owner_role="corporate_secretary",
            performer_role="governance",
            challenge_role="board",
            frequency="quarterly",
            control_nature="manual",
            control_function="directive",
            design_attributes={"require_annual_approval": True},
            expected_evidence_types=("governance_review_package",),
            injectable_failure_modes=("expired_charter_review",),
            tsc_criteria=("CC1.1", "CC1.2", "CC1.3", "CC1.4", "CC1.5", "CC5.1", "CC5.3"),
            priority_tier="core",
        ),
        _ctrl(
            control_id="SH-REC-001",
            ccf_ids=("SH-REC-001", "SH-REC-002"),
            title="Evidence provenance and communication integrity",
            primary_domain="REC",
            control_statement=(
                "Control records and assurance extracts preserve actor, timestamp, "
                "parameters, and completeness."
            ),
            owner_role="process_owner",
            performer_role="evidence_custodian",
            challenge_role="reviewer",
            frequency="continuous",
            control_nature="automated",
            control_function="directive",
            design_attributes={"require_sha256_manifest": True},
            expected_evidence_types=("evidence_provenance_log",),
            injectable_failure_modes=("missing_provenance_manifest",),
            tsc_criteria=("CC2.1", "CC2.2", "CC2.3"),
            priority_tier="core",
        ),
        _ctrl(
            control_id="SH-ERM-001",
            ccf_ids=("SH-ERM-001", "SH-ERM-002"),
            title="Enterprise risk and fraud assessment",
            primary_domain="ERM",
            control_statement=(
                "Enterprise risk register, fraud risks, and change risk assessments "
                "are refreshed quarterly."
            ),
            owner_role="risk_lead",
            performer_role="risk_owner",
            challenge_role="audit_committee",
            frequency="quarterly",
            control_nature="manual",
            control_function="directive",
            design_attributes={"require_fraud_risk_assessment": True},
            expected_evidence_types=("risk_register_snapshot",),
            injectable_failure_modes=("stale_risk_assessment",),
            tsc_criteria=("CC3.1", "CC3.2", "CC3.3", "CC3.4"),
            priority_tier="core",
        ),
        _ctrl(
            control_id="SH-SEC-002",
            ccf_ids=("SH-SEC-002", "SH-SEC-006", "SH-OPS-002"),
            title="Security logging, anomaly monitoring, and capacity review",
            primary_domain="SEC",
            control_statement=(
                "Material systems maintain security logging coverage, anomaly triage, "
                "incident response, and capacity monitoring."
            ),
            owner_role="security_ops",
            performer_role="secops",
            challenge_role="security_lead",
            frequency="continuous",
            control_nature="automated",
            control_function="detective",
            design_attributes={"min_log_coverage_pct": 100, "require_capacity_review": True},
            expected_evidence_types=("security_monitoring_report",),
            injectable_failure_modes=("logging_coverage_gap", "unreviewed_security_alert"),
            tsc_criteria=(
                "CC4.1",
                "CC4.2",
                "CC5.2",
                "CC6.4",
                "CC6.7",
                "CC7.2",
                "CC7.3",
                "CC7.4",
                "A1.1",
            ),
            priority_tier="core",
        ),
        _ctrl(
            control_id="SH-TPR-004",
            ccf_ids=("SH-TPR-004",),
            title="Critical vendor periodic monitoring",
            primary_domain="TPR",
            control_statement=(
                "Critical third-party vendors undergo periodic security, performance, "
                "and risk reviews."
            ),
            owner_role="tprm",
            performer_role="vendor_owner",
            challenge_role="compliance",
            frequency="quarterly",
            control_nature="manual",
            control_function="detective",
            design_attributes={"require_critical_vendor_review": True},
            expected_evidence_types=("vendor_monitoring_log",),
            injectable_failure_modes=("overdue_vendor_review",),
            tsc_criteria=("CC9.1", "CC9.2"),
            priority_tier="core",
        ),
        _ctrl(
            control_id="SH-DAT-001",
            ccf_ids=("SH-DAT-001", "SH-SEC-005"),
            title="Data classification and confidentiality safeguards",
            primary_domain="DAT",
            control_statement=(
                "Confidential datasets carry classification tags, encryption-at-rest flags, "
                "and controlled disposal logs."
            ),
            owner_role="data_governance",
            performer_role="platform",
            challenge_role="security",
            frequency="monthly",
            control_nature="automated",
            control_function="preventive",
            design_attributes={
                "require_encryption_at_rest": True,
                "require_classification_tag": True,
            },
            expected_evidence_types=("confidentiality_inventory",),
            injectable_failure_modes=(
                "unencrypted_confidential_store",
                "missing_data_classification",
            ),
            tsc_criteria=("C1.1", "C1.2"),
            priority_tier="extended",
        ),
        _ctrl(
            control_id="SH-DAT-002",
            ccf_ids=("SH-DAT-002", "SH-DAT-003"),
            title="Privacy inventory, consent, and retention enforcement",
            primary_domain="DAT",
            control_statement=(
                "Synthetic personal-data processing maintains notice, consent records, "
                "purpose limits, and retention deletion schedules."
            ),
            owner_role="privacy_lead",
            performer_role="data_steward",
            challenge_role="legal",
            frequency="monthly",
            control_nature="hybrid",
            control_function="preventive",
            design_attributes={
                "require_consent_binding": True,
                "require_retention_enforcement": True,
            },
            expected_evidence_types=("privacy_retention_register",),
            injectable_failure_modes=("missing_consent_record", "overdue_retention_deletion"),
            tsc_criteria=("P1.1", "P2.1", "P3.1", "P4.1", "P4.2", "P5.1", "P6.1", "P7.1", "P8.1"),
            priority_tier="extended",
        ),
    )
}

PRIORITY_CONTROL_IDS: tuple[str, ...] = (
    "SH-IAM-007",
    "SH-CFG-002",
    "SH-BCM-003",
    "PI-RECON-001",
    "PI-REVENUE-001",
    "CC6-ACCESS-001",
    "CC8-CHANGE-001",
)


def get_control(control_id: str) -> ControlDefinition:
    if control_id not in CONTROLS:
        raise KeyError(f"Unknown TPA control_id: {control_id}")
    return CONTROLS[control_id]


def controls_for_criterion(criterion_id: str) -> list[ControlDefinition]:
    return [
        ctrl
        for ctrl in CONTROLS.values()
        if criterion_id in ctrl.tsc_criteria or criterion_id in ctrl.soc1_objectives
    ]


def controls_for_category(category: str) -> list[ControlDefinition]:
    ids = {cid for cid, c in TSC_CRITERIA.items() if c.category == category}
    return [
        ctrl
        for ctrl in CONTROLS.values()
        if any(cid in ids for cid in (*ctrl.tsc_criteria, *ctrl.soc1_objectives))
    ]


def mapping_for_finding(control_id: str) -> dict:
    ctrl = get_control(control_id)
    return {
        "control_id": ctrl.control_id,
        "ccf_ids": list(ctrl.ccf_ids),
        "tsc_criteria": list(ctrl.tsc_criteria),
        "soc1_objectives": list(ctrl.soc1_objectives),
        "non_equivalence_warning": True,
    }


def tsc_coverage_summary() -> dict[str, dict]:
    """Summarize TSC category coverage across the structured control catalog."""
    categories: dict[str, dict] = {}
    for cid, crit in TSC_CRITERIA.items():
        cat = categories.setdefault(
            crit.category,
            {"criteria_total": 0, "criteria_mapped": 0, "unmapped": [], "control_ids": set()},
        )
        cat["criteria_total"] += 1
        mapped = controls_for_criterion(cid)
        if mapped:
            cat["criteria_mapped"] += 1
            cat["control_ids"].update(c.control_id for c in mapped)
        else:
            cat["unmapped"].append(cid)
    return {
        k: {
            "criteria_total": v["criteria_total"],
            "criteria_mapped": v["criteria_mapped"],
            "unmapped": v["unmapped"],
            "control_ids": sorted(v["control_ids"]),
        }
        for k, v in categories.items()
    }
