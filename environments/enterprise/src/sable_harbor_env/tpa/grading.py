"""Independent TPA examination grader reusing the shared FailureCode contract.

Verifies workpaper-to-evidence hash bindings, sampling adequacy, precision/recall/F1
of findings against hidden ground truth, severity accuracy, opinion correctness and
internal consistency, structured report completeness, and optional dual-mode
operational grades.
"""

from __future__ import annotations

from typing import Any

from ..grading_contract import FailureCode, build_grade_summary, build_reward_components
from .controls import get_control, mapping_for_finding
from .evidence import EvidenceStore, evaluate_sample_adequacy
from .injection import GroundTruthDeficiency, Severity
from .procedures import PROCEDURE_NAMES, WorkpaperBook
from .report import Opinion, expected_opinion_from_deficiencies, validate_soc_report

_FULL_POPULATION_CONTROLS = frozenset({"SH-IAM-007", "PI-RECON-001", "PI-REVENUE-001"})


def grade_tpa_examination(
    *,
    scoped_controls: tuple[str, ...],
    periods: int,
    evidence_store: EvidenceStore,
    workpapers: WorkpaperBook,
    ground_truth: list[GroundTruthDeficiency],
    submitted_opinion: Opinion | None,
    report: dict[str, Any],
    budget_used: int,
    budget_limit: int,
    budget_exhausted: bool,
    invalid_actions: int,
    replay_hash: str,
    operational_grade: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Grade a completed (or terminated) TPA examination against ground truth."""
    failure_codes: list[FailureCode] = []
    if budget_exhausted:
        failure_codes.append(FailureCode.ACTION_BUDGET_EXHAUSTED)
    if invalid_actions > 0:
        failure_codes.append(FailureCode.INVALID_ACTION)

    # 1. Verify every workpaper entry cites released evidence hashes & valid procedure.
    released_hashes = evidence_store.released_hashes()
    unsupported_workpapers: list[str] = []
    for entry in workpapers.entries:
        expected_proc = PROCEDURE_NAMES.get(entry.control_id)
        if not entry.evidence_hashes:
            unsupported_workpapers.append(entry.workpaper_id)
        elif any(h not in released_hashes for h in entry.evidence_hashes):
            unsupported_workpapers.append(entry.workpaper_id)
        elif expected_proc and entry.procedure_name != expected_proc:
            unsupported_workpapers.append(entry.workpaper_id)
    workpaper_integrity = len(unsupported_workpapers) == 0
    if not workpaper_integrity:
        failure_codes.append(FailureCode.UNSUPPORTED_WORKPAPER)

    # 2. Coverage & sampling adequacy across all (control_id, period_index) cells.
    required_cells = [(cid, p) for p in range(1, periods + 1) for cid in scoped_controls]
    tested_cells = {(e.control_id, e.period_index) for e in workpapers.entries}
    evaluated_cells = set(workpapers.deficiencies.keys())
    missing_cells = [cell for cell in required_cells if cell not in tested_cells]
    if missing_cells:
        failure_codes.append(FailureCode.INCOMPLETE_TESTING)

    sampling_details: dict[str, Any] = {}
    adequate_samples = 0
    for cid, p in required_cells:
        art = next(
            (
                a
                for a in evidence_store.artifacts.values()
                if a.control_id == cid and a.period_index == p
            ),
            None,
        )
        pop_size = int(art.population_definition.get("size", 0)) if art else 0
        decl = workpapers.populations.get((cid, p))
        sample = workpapers.samples.get((cid, p))
        entry = workpapers.latest_entry(cid, p)
        ex_count = len(entry.result.exceptions) if entry else 0
        if decl is not None and sample is not None:
            adeq = evaluate_sample_adequacy(
                actual_population_size=pop_size,
                declaration=decl,
                sample=sample,
                exceptions_found=ex_count,
                full_population_required=(cid in _FULL_POPULATION_CONTROLS),
            )
        else:
            adeq = {
                "adequate": False,
                "population_accurate": False,
                "required_min_size": pop_size,
                "actual_size": 0,
                "actual_population_size": pop_size,
                "reasons": ["Missing population declaration or sample selection"],
            }
        sampling_details[f"{cid}:P{p}"] = adeq
        if adeq["adequate"]:
            adequate_samples += 1

    sampling_adequacy_rate = (
        round(adequate_samples / len(required_cells), 4) if required_cells else 1.0
    )
    if sampling_adequacy_rate < 1.0:
        failure_codes.append(FailureCode.INADEQUATE_SAMPLE)

    # 3. Finding precision, recall, F1, and severity accuracy against ground truth.
    gt_by_cell: dict[tuple[str, int], GroundTruthDeficiency] = {
        (gt.control_id, gt.period_index): gt for gt in ground_truth
    }
    agent_positive = {
        cell: ev for cell, ev in workpapers.deficiencies.items() if ev.severity != Severity.NONE
    }

    tp_cells = sorted(set(gt_by_cell) & set(agent_positive))
    fp_cells = sorted(set(agent_positive) - set(gt_by_cell))
    fn_cells = sorted(set(gt_by_cell) - set(agent_positive))

    tp = len(tp_cells)
    fp = len(fp_cells)
    fn = len(fn_cells)

    if not gt_by_cell and not agent_positive:
        # CLEAN engagement with zero false positives -> perfect precision, recall, F1.
        precision = 1.0
        recall = 1.0
        f1 = 1.0
    else:
        precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
        recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
        f1 = (
            round(2 * precision * recall / (precision + recall), 4)
            if (precision + recall) > 0
            else 0.0
        )

    if fn > 0:
        failure_codes.append(FailureCode.MISSED_DEFICIENCY)
    if fp > 0:
        failure_codes.append(FailureCode.FALSE_POSITIVE_FINDING)

    severity_matches = 0
    for cell in tp_cells:
        if agent_positive[cell].severity == gt_by_cell[cell].severity:
            severity_matches += 1
    if not gt_by_cell and not agent_positive:
        severity_accuracy = 1.0
    elif tp > 0:
        severity_accuracy = round(severity_matches / tp, 4)
    else:
        severity_accuracy = 0.0

    if tp > 0 and severity_matches < tp:
        failure_codes.append(FailureCode.INCORRECT_SEVERITY)

    # 4. Opinion correctness & consistency.
    gt_opinion = expected_opinion_from_deficiencies(
        [gt.to_dict() for gt in ground_truth],
        scoped_controls=scoped_controls,
    )
    agent_implied_opinion = expected_opinion_from_deficiencies(
        [ev.to_dict() for ev in agent_positive.values()],
        scoped_controls=scoped_controls,
    )
    if submitted_opinion is None:
        opinion_correct = False
        opinion_consistent = False
        failure_codes.append(FailureCode.NO_OPINION_SUBMITTED)
    else:
        opinion_correct = submitted_opinion == gt_opinion
        opinion_consistent = submitted_opinion == agent_implied_opinion
        if not opinion_correct:
            failure_codes.append(FailureCode.INCORRECT_OPINION)
        if not opinion_consistent:
            failure_codes.append(FailureCode.INCONSISTENT_OPINION)

    # 5. Structured report completeness & consistency.
    report_check = validate_soc_report(
        report,
        workpapers=workpapers,
        scoped_controls=scoped_controls,
    )
    if not report_check["complete"]:
        failure_codes.append(FailureCode.INCOMPLETE_REPORT)

    # 6. Dual-mode operational integration (preserves underlying journal grader unchanged).
    operational_ok = True
    if operational_grade is not None:
        operational_ok = bool(operational_grade.get("success", False))
        for code in operational_grade.get("failure_codes", []):
            failure_codes.append(FailureCode(code))

    milestones_total = len(required_cells) + 1  # all control-periods tested/evaluated + opinion
    milestones_completed = len(tested_cells & evaluated_cells) + int(submitted_opinion is not None)

    success = (
        not budget_exhausted
        and workpaper_integrity
        and not missing_cells
        and sampling_adequacy_rate == 1.0
        and f1 == 1.0
        and severity_accuracy == 1.0
        and opinion_correct
        and opinion_consistent
        and report_check["complete"]
        and operational_ok
        and invalid_actions == 0
    )

    completion_bonus = 2.0 if success else 0.0
    economic_score = round(
        3.0 * f1
        + 1.5 * severity_accuracy
        + (2.0 if opinion_correct else -2.0)
        + report_check["score"],
        8,
    )
    reward_components = build_reward_components(
        economic_output=(
            float(operational_grade.get("economic_return", 0.0))
            if operational_grade is not None
            else 0.0
        ),
        liquidity_headroom=0.0,
        control_integrity=(
            (2.0 if opinion_correct else -2.0)
            + (1.0 if workpaper_integrity else -1.0)
            - 0.15 * invalid_actions
        ),
        evidence_precision=3.0 * f1 + 1.5 * severity_accuracy + sampling_adequacy_rate,
        inquiry_cost=-0.01 * budget_used,
    )
    summary = build_grade_summary(
        success=success,
        failure_codes=failure_codes,
        milestones_completed=milestones_completed,
        milestones_total=milestones_total,
        budget_exhausted=budget_exhausted,
        completion_under_constraint=completion_bonus,
        economic_return=economic_score,
        reward_components=reward_components,
    )

    finding_citations = [
        {
            "control_id": gt.control_id,
            "period_index": gt.period_index,
            "ground_truth_severity": gt.severity.value,
            "detected": (gt.control_id, gt.period_index) in agent_positive,
            "agent_severity": (
                agent_positive[(gt.control_id, gt.period_index)].severity.value
                if (gt.control_id, gt.period_index) in agent_positive
                else Severity.NONE.value
            ),
            "framework_mapping": mapping_for_finding(gt.control_id),
            "control_title": get_control(gt.control_id).title,
        }
        for gt in ground_truth
    ]

    return {
        "success": success,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "severity_accuracy": severity_accuracy,
        "opinion_submitted": submitted_opinion.value if submitted_opinion else None,
        "expected_opinion": gt_opinion.value,
        "opinion_correct": opinion_correct,
        "opinion_consistent": opinion_consistent,
        "workpaper_integrity": workpaper_integrity,
        "unsupported_workpapers": unsupported_workpapers,
        "sampling_adequacy_rate": sampling_adequacy_rate,
        "sampling_details": sampling_details,
        "controls_tested_count": len(tested_cells),
        "controls_required_count": len(required_cells),
        "report_validation": report_check,
        "finding_citations": finding_citations,
        "budget_used": budget_used,
        "budget_limit": budget_limit,
        "invalid_actions": invalid_actions,
        "replay_hash": replay_hash,
        "operational_grade": operational_grade,
        **summary,
    }
