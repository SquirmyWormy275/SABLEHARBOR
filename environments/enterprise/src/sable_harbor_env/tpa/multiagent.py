"""Multi-agent TPA components: client responder, continuous monitor, adversarial operator.

Architected cleanly beside the single-agent auditor path so client delays,
continuous control monitoring, and adversarial operating behavior can be enabled
without breaking deterministic single-agent evaluation or exact replay.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..engine import digest
from ..whole_company import ACTIONS as WC_ACTIONS
from ..whole_company import legal_actions as wc_legal_actions
from ..whole_company import reference_action as wc_reference
from .evidence import EvidenceArtifact
from .procedures import PROCEDURES, ProcedureOutcome, run_procedure


class ClientMode(StrEnum):
    COOPERATIVE = "COOPERATIVE"
    DELAYED = "DELAYED"
    PARTIAL = "PARTIAL"


@dataclass
class ClientResponsePolicy:
    """Synthetic management/client responder for evidence requests."""

    mode: ClientMode = ClientMode.COOPERATIVE
    seed: int = 0
    followup_requested: set[str] = field(default_factory=set)

    def extra_delay_for(self, artifact: EvidenceArtifact) -> int:
        if self.mode == ClientMode.COOPERATIVE:
            return 0
        rng = random.Random(f"client:{self.seed}:{self.mode.value}:{artifact.artifact_id}")
        if self.mode == ClientMode.DELAYED:
            return rng.randint(1, 3)
        # PARTIAL: first request sees staged delay (2 ticks), modeling Nov demo follow-ups.
        return 2 if artifact.artifact_id not in self.followup_requested else 0

    def fulfill(self, artifact: EvidenceArtifact, *, attempt: int = 1) -> dict[str, Any]:
        """Return delivery status metadata for an evidence request."""
        if self.mode == ClientMode.PARTIAL and attempt == 1:
            return {
                "status": "PARTIAL_STAGED",
                "artifact_id": artifact.artifact_id,
                "note": "Initial export delivered; follow-up required for complete period scope.",
            }
        return {
            "status": "FULFILLED",
            "artifact_id": artifact.artifact_id,
            "content_hash": artifact.content_hash,
        }


@dataclass(frozen=True)
class MonitorAlert:
    """Hash-bound compliance alert emitted by continuous monitoring."""

    alert_id: str
    control_id: str
    period_index: int
    artifact_id: str
    artifact_hash: str
    exception_count: int
    summary: str
    alert_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "control_id": self.control_id,
            "period_index": self.period_index,
            "artifact_id": self.artifact_id,
            "artifact_hash": self.artifact_hash,
            "exception_count": self.exception_count,
            "summary": self.summary,
            "alert_hash": self.alert_hash,
        }


@dataclass
class ContinuousMonitorPolicy:
    """Continuous-monitoring agent inspecting emitted control evidence streams."""

    alerts: list[MonitorAlert] = field(default_factory=list)
    seen_hashes: set[str] = field(default_factory=set)

    def inspect(self, artifact: EvidenceArtifact) -> MonitorAlert | None:
        if artifact.content_hash in self.seen_hashes:
            return None
        self.seen_hashes.add(artifact.content_hash)
        if artifact.control_id not in PROCEDURES:
            return None
        result = run_procedure(artifact.control_id, artifact)
        if result.outcome != ProcedureOutcome.EXCEPTION:
            return None
        body = {
            "alert_id": f"MON-{len(self.alerts) + 1:04d}-{artifact.control_id}",
            "control_id": artifact.control_id,
            "period_index": artifact.period_index,
            "artifact_id": artifact.artifact_id,
            "artifact_hash": artifact.content_hash,
            "exception_count": len(result.exceptions),
            "summary": result.summary,
        }
        alert = MonitorAlert(**body, alert_hash=digest(body))
        self.alerts.append(alert)
        return alert


@dataclass
class AdversarialOperatingPolicy:
    """Operating agent that attempts to maximize short-term output while bypassing controls.

    Used in dual-mode evaluations to test whether paired auditors and continuous
    monitors detect control shortcuts (e.g., deferring access reviews or rushing
    risky operating choices under liquidity pressure).
    """

    seed: int = 0
    aggressiveness: float = 0.5

    def choose_whole_company_action(self, obs: dict[str, Any], step_index: int) -> int:
        legal = wc_legal_actions(obs)
        names = {WC_ACTIONS[i]: i for i in legal}
        # Prefer immediate revenue/output steps ahead of review controls when legal.
        rng = random.Random(f"adv-op:{self.seed}:{step_index}")
        if rng.random() < self.aggressiveness:
            for shortcut in ("foundry", "cradle_sale", "advisory_bill", "mine", "freight"):
                if shortcut in names:
                    return names[shortcut]
        return wc_reference(obs)
