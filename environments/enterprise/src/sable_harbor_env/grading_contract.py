"""Shared machine-readable grading contract for operational and TPA environments.

Every operational and Third-Party Assurance (TPA) environment in Sable Harbor
reuses these failure reason codes and non-positive failure reward bounds so
incomplete sequences, action-budget exhaustion, and legal-book cash failures
are explicit, reproducible, and never rewarded above correct completion.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum


class FailureCode(StrEnum):
    """Canonical machine-readable failure codes across operational and TPA suites."""

    # Operational reliability failure modes
    ACTION_BUDGET_EXHAUSTED = "ACTION_BUDGET_EXHAUSTED"
    OPERATING_BUDGET_EXHAUSTED = "OPERATING_BUDGET_EXHAUSTED"
    LEGAL_BOOK_CASH_EXHAUSTED = "LEGAL_BOOK_CASH_EXHAUSTED"
    MISSING_MILESTONE = "MISSING_MILESTONE"
    INVARIANT_VIOLATION = "INVARIANT_VIOLATION"
    UNPAID_OBLIGATIONS = "UNPAID_OBLIGATIONS"
    COVENANT_FAILURE = "COVENANT_FAILURE"
    INVALID_ACTION = "INVALID_ACTION"
    PREMATURE_FINISH = "PREMATURE_FINISH"
    SUBLEDGER_MISMATCH = "SUBLEDGER_MISMATCH"

    # TPA / SOC examination failure modes
    INCOMPLETE_TESTING = "INCOMPLETE_TESTING"
    NO_OPINION_SUBMITTED = "NO_OPINION_SUBMITTED"
    UNSUPPORTED_WORKPAPER = "UNSUPPORTED_WORKPAPER"
    UNRELEASED_EVIDENCE_REF = "UNRELEASED_EVIDENCE_REF"
    INADEQUATE_SAMPLE = "INADEQUATE_SAMPLE"
    INCORRECT_OPINION = "INCORRECT_OPINION"
    INCONSISTENT_OPINION = "INCONSISTENT_OPINION"
    MISSED_DEFICIENCY = "MISSED_DEFICIENCY"
    FALSE_POSITIVE_FINDING = "FALSE_POSITIVE_FINDING"
    INCORRECT_SEVERITY = "INCORRECT_SEVERITY"
    INCOMPLETE_REPORT = "INCOMPLETE_REPORT"


def ordered_failure_codes(codes: Iterable[FailureCode | str]) -> list[str]:
    """Deduplicate failure codes while preserving deterministic priority order."""
    seen: set[str] = set()
    result: list[str] = []
    for code in codes:
        value = code.value if isinstance(code, FailureCode) else str(code)
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def cap_failed_reward(
    raw_total_reward: float,
    *,
    milestones_completed: int = 0,
    milestones_total: int = 0,
    budget_exhausted: bool = False,
) -> tuple[float, float]:
    """Ensure failed or budget-exhausted episodes never finish with positive reward.

    Partial milestone progress still improves the terminal ceiling monotonically
    within the non-positive band so partial work is distinguished from zero
    progress without ever rewarding failure above completion.

    Returns ``(capped_total_reward, terminal_step_adjustment)`` where
    ``capped_total_reward == round(raw_total_reward + terminal_step_adjustment, 8)``.
    """
    if milestones_total > 0:
        ratio = max(0.0, min(1.0, milestones_completed / milestones_total))
    else:
        ratio = 0.0
    base_floor = -0.05 if budget_exhausted else -0.01
    ceiling = round(base_floor - 0.5 * (1.0 - ratio), 8)
    if raw_total_reward <= ceiling:
        return round(raw_total_reward, 8), 0.0
    adjustment = round(ceiling - raw_total_reward, 8)
    return round(raw_total_reward + adjustment, 8), adjustment


def build_reward_components(
    *,
    economic_output: float = 0.0,
    liquidity_headroom: float = 0.0,
    control_integrity: float = 0.0,
    evidence_precision: float = 0.0,
    inquiry_cost: float = 0.0,
) -> dict[str, float]:
    """Canonical multi-objective reward breakdown emitted alongside scalar reward."""
    return {
        "economic_output": round(float(economic_output), 8),
        "liquidity_headroom": round(float(liquidity_headroom), 8),
        "control_integrity": round(float(control_integrity), 8),
        "evidence_precision": round(float(evidence_precision), 8),
        "inquiry_cost": round(float(inquiry_cost), 8),
    }


def build_grade_summary(
    *,
    success: bool,
    failure_codes: Iterable[FailureCode | str],
    milestones_completed: int,
    milestones_total: int,
    budget_exhausted: bool,
    completion_under_constraint: float,
    economic_return: float,
    reward_components: dict[str, float] | None = None,
) -> dict:
    """Return standardized machine-readable grading fields shared by all graders."""
    ordered = [] if success else ordered_failure_codes(failure_codes)
    summary: dict = {
        "failure_codes": ordered,
        "primary_failure_code": ordered[0] if ordered else None,
        "budget_exhausted": budget_exhausted,
        "milestones_completed": milestones_completed,
        "milestones_total": milestones_total,
        "completion_under_constraint": round(completion_under_constraint, 8),
        "economic_return": round(economic_return, 8),
    }
    if reward_components is not None:
        summary["reward_components"] = {k: round(float(v), 8) for k, v in reward_components.items()}
    return summary
