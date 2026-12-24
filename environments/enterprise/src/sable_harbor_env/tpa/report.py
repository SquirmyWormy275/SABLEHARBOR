"""Structured SOC-style examination report generation and validation.

Produces deterministic, hash-bound JSON reports mapping tested controls,
procedures, exceptions, and deficiencies to AICPA Trust Services Criteria and
SOC 1 control objectives. Explicitly labeled as synthetic evaluation output —
not a legal opinion or AICPA attestation report.
"""

from __future__ import annotations

import math
from enum import StrEnum
from typing import Any

from ..engine import digest
from .controls import TSC_CRITERIA, get_control, mapping_for_finding
from .injection import Severity
from .procedures import WorkpaperBook


class Opinion(StrEnum):
    UNQUALIFIED = "UNQUALIFIED"
    QUALIFIED = "QUALIFIED"
    ADVERSE = "ADVERSE"
    DISCLAIMER = "DISCLAIMER"


REPORT_SECTIONS: tuple[str, ...] = (
    "system_description",
    "management_assertion",
    "controls_tested",
    "deficiencies_and_tsc_mapping",
    "auditor_opinion",
)

SYNTHETIC_DISCLAIMER = (
    "SYNTHETIC EVALUATION ARTIFACT ONLY — NOT AN AICPA SOC 1/SOC 2 REPORT OR "
    "PROFESSIONAL ASSURANCE OPINION. Generated inside Sable Harbor's public "
    "agent evaluation environment."
)


def expected_opinion_from_deficiencies(
    deficiencies: list[dict[str, Any]],
    *,
    scoped_controls: tuple[str, ...] | list[str],
) -> Opinion:
    """Deterministically derive the expected opinion from a deficiency list."""
    significant_or_worse = [
        d
        for d in deficiencies
        if d.get("severity")
        in {Severity.SIGNIFICANT_DEFICIENCY.value, Severity.MATERIAL_WEAKNESS.value}
    ]
    if not significant_or_worse:
        return Opinion.UNQUALIFIED

    mw = [d for d in deficiencies if d.get("severity") == Severity.MATERIAL_WEAKNESS.value]
    if mw:
        mw_controls = {d["control_id"] for d in mw}
        mw_categories = {
            TSC_CRITERIA[cid].category
            for d in mw
            for cid in get_control(d["control_id"]).tsc_criteria
            if cid in TSC_CRITERIA
        }
        threshold = max(2, math.ceil(len(set(scoped_controls)) * 0.5))
        if len(mw_controls) >= threshold or len(mw_categories) >= 2:
            return Opinion.ADVERSE
    return Opinion.QUALIFIED


def build_soc_report(
    *,
    suite_name: str,
    period_start: str,
    period_end: str,
    periods: int,
    scoped_controls: tuple[str, ...],
    workpapers: WorkpaperBook,
    opinion: Opinion | None,
    drafted_sections: set[str] | tuple[str, ...] = REPORT_SECTIONS,
) -> dict[str, Any]:
    """Assemble a canonical, hash-bound structured SOC-style JSON report."""
    drafted = set(drafted_sections)
    controls_tested = []
    for cid in scoped_controls:
        ctrl = get_control(cid)
        ctrl_entries = [e for e in workpapers.entries if e.control_id == cid]
        ctrl_defs = [
            d.to_dict()
            for (d_cid, _), d in sorted(workpapers.deficiencies.items())
            if d_cid == cid and d.severity != Severity.NONE
        ]
        controls_tested.append(
            {
                "control_id": cid,
                "ccf_ids": list(ctrl.ccf_ids),
                "title": ctrl.title,
                "tsc_criteria": list(ctrl.tsc_criteria),
                "soc1_objectives": list(ctrl.soc1_objectives),
                "periods_tested": sorted({e.period_index for e in ctrl_entries}),
                "procedures_performed": [
                    {
                        "workpaper_id": e.workpaper_id,
                        "period_index": e.period_index,
                        "procedure_name": e.procedure_name,
                        "sample_id": e.sample_id,
                        "outcome": e.result.outcome.value,
                        "exception_count": len(e.result.exceptions),
                        "evidence_hashes": list(e.evidence_hashes),
                    }
                    for e in ctrl_entries
                ],
                "deficiencies": ctrl_defs,
            }
        )

    deficiencies_evaluated = [
        {**d.to_dict(), "framework_mapping": mapping_for_finding(d.control_id)}
        for _, d in sorted(workpapers.deficiencies.items())
        if d.severity != Severity.NONE
    ]
    tsc_mapping = {cid: mapping_for_finding(cid) for cid in scoped_controls}
    workpaper_hashes = [e.entry_hash for e in workpapers.entries]
    evidence_hashes = sorted({h for e in workpapers.entries for h in e.evidence_hashes})

    body: dict[str, Any] = {
        "report_schema": "SH-TPA-SOC-REPORT-V1",
        "disclaimer": SYNTHETIC_DISCLAIMER,
        "suite_name": suite_name,
        "drafted_sections": sorted(drafted),
        "system_description": (
            {
                "entity": "Sable Harbor, LLC (Synthetic Evaluation Boundary)",
                "examination_type": "Type 2 (Multi-Period Operating Effectiveness)"
                if periods > 1
                else "Type 1 / Single-Period",
                "period_start": period_start,
                "period_end": period_end,
                "periods": periods,
                "scoped_controls": list(scoped_controls),
            }
            if "system_description" in drafted
            else None
        ),
        "management_assertion": (
            {
                "asserted_by": "Sable Harbor Synthetic Management",
                "assertion_statement": (
                    "Management asserts that the scoped controls were suitably designed "
                    "and operating effectively during the examination period."
                ),
                "period_start": period_start,
                "period_end": period_end,
                "synthetic_only": True,
            }
            if "management_assertion" in drafted
            else None
        ),
        "auditor_opinion": (
            {
                "opinion": opinion.value if opinion is not None else None,
                "deficiency_count": len(deficiencies_evaluated),
                "exception_count": len(workpapers.recorded_exceptions),
            }
            if ("auditor_opinion" in drafted or opinion is not None)
            else None
        ),
        "controls_tested": controls_tested if "controls_tested" in drafted else [],
        "exceptions_noted": [e.to_dict() for e in workpapers.recorded_exceptions],
        "deficiencies_evaluated": (
            deficiencies_evaluated if "deficiencies_and_tsc_mapping" in drafted else []
        ),
        "tsc_mapping": tsc_mapping if "deficiencies_and_tsc_mapping" in drafted else {},
        "workpaper_hashes": workpaper_hashes,
        "evidence_hashes": evidence_hashes,
    }
    return {**body, "report_sha256": digest(body)}


def validate_soc_report(
    report: dict[str, Any],
    *,
    workpapers: WorkpaperBook,
    scoped_controls: tuple[str, ...],
) -> dict[str, Any]:
    """Verify report completeness, hash integrity, and consistency with workpapers."""
    issues: list[str] = []
    body = {k: v for k, v in report.items() if k != "report_sha256"}
    if report.get("report_sha256") != digest(body):
        issues.append("Report SHA-256 digest mismatch")

    required_sections = set(REPORT_SECTIONS)
    drafted = set(report.get("drafted_sections", []))
    missing_sections = sorted(required_sections - drafted)
    if missing_sections:
        issues.append(f"Missing report sections: {', '.join(missing_sections)}")

    if not report.get("system_description"):
        issues.append("Missing system description")
    if not report.get("management_assertion"):
        issues.append("Missing management assertion")

    opinion_obj = report.get("auditor_opinion") or {}
    if not opinion_obj.get("opinion"):
        issues.append("Missing auditor opinion")

    expected_wp_hashes = [e.entry_hash for e in workpapers.entries]
    if report.get("workpaper_hashes") != expected_wp_hashes:
        issues.append("Report workpaper hashes differ from workpaper binder")

    tested_ids = {row["control_id"] for row in report.get("controls_tested", [])}
    missing_controls = sorted(set(scoped_controls) - tested_ids)
    if missing_controls:
        issues.append(f"Report omits scoped controls: {', '.join(missing_controls)}")

    tsc_map = report.get("tsc_mapping") or {}
    if not set(scoped_controls) <= set(tsc_map):
        issues.append("Incomplete TSC criterion mapping in report")

    checks_total = 6
    checks_passed = checks_total - min(checks_total, len(issues))
    score = round(checks_passed / checks_total, 4)
    return {
        "complete": len(issues) == 0,
        "consistent_with_workpapers": "Report workpaper hashes differ from workpaper binder"
        not in issues,
        "score": score,
        "missing_sections": missing_sections,
        "issues": issues,
    }
