"""One episode: authored strategic decisions and seven operating lines share cash.

This is an explicit monthly integration contract, not new corporate doctrine.
Strategic events keep their authored dates. Operating actions resolve a monthly
batch after its decisions; this adapter does not assert within-month daily timing.
Exact integer-cent operating journals replace mapped plan flows. Strategic AR/AP,
projects and debt retain the source engine's schedules and invariants.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import random
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import mean

from .. import whole_company as W
from ..grading_contract import (
    FailureCode,
    build_grade_summary,
    build_reward_components,
    cap_failed_reward,
)
from ..whole_company_learning import key as operating_key
from . import engine as E
from . import integration_transitions as T
from . import ledger as L
from . import rl as R
from .example import example
from .schema import ScenarioError

VERSION = "unified-company-world-3"
FORMAT = "sable-unified-company-q-4"
METHODS = ("online_q", "first_visit_mc")
DEFAULT_METHOD = "first_visit_mc"
BEGIN = len(W.ACTIONS)
OWNERS = {
    line: "ARU" if line == "american-resource-utility" else "RWH" if line == "pale-sun" else "SHI"
    for line in W.LINES
}
UNITS = "operating integer cents; strategic USD"
TIMING = "authored monthly decisions, then operating batch, then strategic close"
ACCOUNT_MAP = {
    "cash": "CASH",
    "receivable": "OPERATING_AR",
    "payable": "OPERATING_AP",
    "inventory": "OPERATING_INVENTORY",
    "revenue": "REVENUE:OPERATIONS",
    "expense": "OPEX:OPERATIONS",
    "intercompany_receivable": "IC_RECEIVABLE",
    "intercompany_payable": "IC_PAYABLE",
    "internal_revenue": "IC_REVENUE",
    "internal_expense": "IC_EXPENSE",
    "deferred_revenue": "OPERATING_DEFERRED_REVENUE",
    "host_payable": "OPERATING_HOST_PAYABLE",
}
REWARD = {
    "operating": "whole-company-world-4 action reward",
    "strategic": (
        "monthly consolidated cash change / opening cash; -0.25 per new failed covenant; "
        "-0.35 for selecting a proposal exceeding known legal-book headroom"
    ),
    "completion_under_constraint": "+2.0 only when all periods close solvent and reconciled",
    "terminal_failure": (
        "-1.0 plus non-positive failure cap so failed episodes never yield positive reward"
    ),
    "classification": "EVALUATION_RULE_NOT_COMPANY_POLICY",
}


def unified_example():
    body = example()
    s = body["scenario"]
    basis = copy.deepcopy(s["opening"]["basis"])
    s["scenario_id"] = "PUBLIC-UNIFIED"
    s["purpose"] = (
        "New synthetic shared-state integration example; no actual company forecasts or balances."
    )
    s["entities"] = [{"entity_id": b, "federal_taxpayer": False, "basis": basis} for b in W.BOOKS]
    s["opening"]["balances"] = {b: {"CASH": "1000", "PAID_IN_CAPITAL": "-1000"} for b in W.BOOKS}
    s["lines"] = [
        {
            "line_id": line.upper().replace("-", "_"),
            "entity_id": "ARU"
            if line == "american-resource-utility"
            else "RWH"
            if line == "pale-sun"
            else "SHI",
            "status": "OPERATING",
            "plan": [{"month": "2026-07", "revenue": "0", "operating_cost": "0", "capex": "0"}],
            "run_rate_after": {
                "month": "2026-07",
                "revenue": "0",
                "operating_cost": "0",
                "capex": "0",
            },
            "collection_lag_months": 1,
            "basis": basis,
        }
        for line in W.LINES
    ]
    # The previously authored example capital proposal is retained with its dates
    # and terms. It has actual payment consequences; there is no invented payoff.
    body["integration"] = {
        "version": 1,
        "operating_lines": {line: line.upper().replace("-", "_") for line in W.LINES},
        "units": UNITS,
        "timing": TIMING,
    }
    return body


def _body(state):
    return copy.deepcopy(state) if isinstance(state, dict) else json.loads(Path(state).read_text())


class Episode:
    def __init__(
        self,
        state,
        scenario_key="PUBLIC-UNIFIED",
        periods=3,
        seed=0,
        split="train",
        *,
        mask_insolvent_proposals=False,
        mask_mode="full",
    ):
        self.body = _body(state)
        self.scenario, self.candidates, binding = R.source(self.body, scenario_key, periods)
        self.mask_insolvent_proposals = bool(mask_insolvent_proposals)
        if mask_mode not in W.MASK_MODES:
            raise ScenarioError(f"Unsupported mask_mode: {mask_mode}")
        self.mask_mode = mask_mode
        integration = self.body.get("integration", {})
        mapping = integration.get("operating_lines", {})
        if integration.get("units") != UNITS or integration.get("timing") != TIMING:
            raise ScenarioError("Unsupported unified units or monthly timing contract")
        if (
            integration.get("version") != 1
            or set(mapping) != set(W.LINES)
            or len(set(mapping.values())) != len(W.LINES)
        ):
            raise ScenarioError(
                "Unified input needs an explicit one-to-one map for all seven operating lines"
            )
        if not set(W.BOOKS) <= {e.entity_id for e in self.scenario.entities}:
            raise ScenarioError("Unified input must declare all six operating legal books")
        if not set(mapping.values()) <= {line.line_id for line in self.scenario.lines}:
            raise ScenarioError("Mapped strategic line does not exist")
        if self.scenario.intercompany or self.scenario.workforce:
            raise ScenarioError(
                "Explicit workforce/intercompany reconciliation is required "
                "before importing aggregate duplicate drivers"
            )
        lines = {line.line_id: line for line in self.scenario.lines}
        for operating, strategic in mapping.items():
            if lines[strategic].entity_id != OWNERS[operating]:
                raise ScenarioError("Mapped operating line legal owner mismatch")
        if "OPERATIONS" in lines:
            raise ScenarioError("OPERATIONS is reserved for the integrated subledger")
        reserved = set(ACCOUNT_MAP.values()) - {"CASH"}
        for balances in self.scenario.opening.balances.values():
            if any(Decimal(balances.get(account, "0")) for account in reserved):
                raise ScenarioError(
                    "Nonzero opening operating accounts need explicit subledger carryforward"
                )
        self.mapping = mapping
        self.st = E.initial_state(self.scenario)
        self.st.scheduled.extend(E._opening_schedule(self.scenario))
        self.snapshots = {L.month_key(self.scenario.start): copy.deepcopy(self.st)}
        self.operating = W.WholeCompanyWorld(seed, split, periods, mask_mode=self.mask_mode)
        self.seed, self.split, self.periods = seed, split, periods
        self.binding = {
            **binding,
            "integration_sha256": E.digest(integration),
            "reward": REWARD,
            "operating_version": W.VERSION,
            "transitions_sha256": hashlib.sha256(Path(T.__file__).read_bytes()).hexdigest(),
            "adapter_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "operating_sha256": hashlib.sha256(Path(W.__file__).read_bytes()).hexdigest(),
        }
        self.phase, self.month = "decisions", 0
        self.selected, self.pending, self.imported = [], [], 0
        self.steps, self.transfers, self.imports = [], [], []
        self.transitions, self.extra_costs = [], []
        self.evidence_stream = []
        self.terminated, self.failure, self.invalid = False, None, 0
        self.budget_exhausted = False
        self.operating_budget_exhausted = False
        self.exhausted_books = []
        self.total_reward = 0.0
        self.economic_return = 0.0
        self.reward_components = build_reward_components()
        self.scale = max(abs(float(E.consolidated_cash(self.st))), 1.0)
        self.head = E.digest(
            {
                "version": VERSION,
                "binding": self.binding,
                "seed": seed,
                "split": split,
                "mask_insolvent_proposals": self.mask_insolvent_proposals,
                "mask_mode": self.mask_mode,
            }
        )
        # Operating books are a subledger. Opening cash is copied once from the
        # controlling strategic ledger; the offset is a disclosed control balance.
        for book in W.BOOKS:
            cash = self._cash(book)
            if cash < 0:
                raise ScenarioError("Unified operating opening cash cannot be negative")
            self.operating.books[book] = dict.fromkeys(W.ACCOUNTS, 0)
            self.operating.books[book]["cash"] = cash
            self.operating.books[book]["equity"] = -cash
        self.operating.opening = copy.deepcopy(self.operating.books)

    def clone(self) -> Episode:
        """Return an independent in-memory copy without replaying steps."""
        return copy.deepcopy(self)

    def _cash(self, book):
        amount = self.st.ledger.balances(entity=book).get("CASH", Decimal(0)) * 100
        if amount != amount.to_integral_value():
            raise ScenarioError("Strategic cash must have exact cent precision")
        return int(amount)

    def _horizon_end_month(self):
        return L.next_month(L.month_key(self.scenario.start), self.periods)

    def _known_future_obligations_cents(self, known: date):
        """Committed legal-book cash obligations visible as of ``known`` (no future leakage)."""
        obligations = self.operating._known_obligations_by_book()
        horizon_end_key = self._horizon_end_month()
        horizon_end_date = L.month_end(horizon_end_key)
        for item in self.st.scheduled:
            rec = item.get("recorded_at")
            if rec is not None and rec > known:
                continue
            if item["date"] > horizon_end_date:
                continue
            book = item["entity"]
            if book not in obligations:
                continue
            for line in item["lines"]:
                if line.account == "CASH" and line.credit > 0:
                    obligations[book] += int(line.credit * 100)
        for proj in self.st.projects.values():
            book = proj["entity"]
            if book not in obligations:
                continue
            for phase in proj["phases"]:
                if phase["status"] not in ("COMMITTED", "IN_PROGRESS"):
                    continue
                remaining = max(Decimal(0), Decimal(phase["budget"]) - Decimal(phase["incurred"]))
                if remaining <= 0:
                    continue
                # Include committed schedule items payable within the episode horizon.
                lag = int(phase.get("payment_lag_months", 0))
                due_in_horizon = Decimal(0)
                for mkey, amt in phase.get("schedule", {}).items():
                    pay_month = L.next_month(mkey, lag)
                    if pay_month <= horizon_end_key:
                        due_in_horizon += Decimal(str(amt))
                obligations[book] += int(min(remaining, due_in_horizon) * 100)
        for ins in self.st.instruments.values():
            book = ins["borrower"]
            if book not in obligations:
                continue
            for pay_date, amt in ins["schedule"]:
                if known <= pay_date <= horizon_end_date and amt > 0:
                    obligations[book] += int(amt * 100)
        # Include already-selected proposals still pending in this month's decision phase.
        for idx in self.pending:
            for book, amt in self._proposal_cash_outflow_cents(self.candidates[idx]).items():
                if book in obligations:
                    obligations[book] += amt
        return obligations

    def _proposal_cash_outflow_cents(self, event):
        """Disclosed legal-book cash outflows from a currently released proposal's payload."""
        outflows: dict[str, int] = {}
        payload = event.payload or {}
        horizon_end_key = self._horizon_end_month()
        if event.kind == "A5_CAPITAL_PROJECT":
            entity = payload.get("entity_id")
            if entity in W.BOOKS:
                total = Decimal(0)
                for phase in payload.get("phases", []):
                    lag = int(phase.get("payment_lag_months", 0))
                    schedule = phase.get("schedule", {})
                    if schedule:
                        for mkey, amt in schedule.items():
                            if L.next_month(mkey, lag) <= horizon_end_key:
                                total += Decimal(str(amt))
                    else:
                        total += Decimal(str(phase.get("budget", "0")))
                if total > 0:
                    outflows[entity] = int(total * 100)
        elif event.kind == "A6_FINANCING":
            subkind = payload.get("kind")
            if subkind in {"PREPAYMENT", "DIVIDEND", "REPURCHASE"}:
                amount = Decimal(str(payload.get("amount", "0")))
                entity = payload.get("entity_id")
                if not entity and payload.get("instrument_id") in self.st.instruments:
                    entity = self.st.instruments[payload["instrument_id"]]["borrower"]
                if entity in W.BOOKS and amount > 0:
                    outflows[entity] = int(amount * 100)
        return outflows

    def _emit_evidence(self, control_id, artifact_type, payload):
        entry = {
            "artifact_id": f"UN-{len(self.evidence_stream) + 1:04d}-{control_id}",
            "control_id": control_id,
            "artifact_type": artifact_type,
            "month": self.month,
            "step": len(self.steps),
            "available_at": len(self.steps),
            "payload": copy.deepcopy(payload),
        }
        entry["content_hash"] = E.digest(entry["payload"])
        self.evidence_stream.append(entry)

    def available(self):
        if self.terminated:
            return []
        if self.phase == "operations":
            return self.operating.observation()["legal_actions"]
        key = L.next_month(L.month_key(self.scenario.start), self.month + 1)
        known = date.fromisoformat(key + "-01")
        headroom = None
        if self.mask_insolvent_proposals:
            obligations = self._known_future_obligations_cents(known)
            headroom = {b: self.operating.books[b]["cash"] - obligations[b] for b in W.BOOKS}
        options = [BEGIN]
        for i, e in enumerate(self.candidates):
            if i in self.selected or L.month_key(e.effective_at) != key:
                continue
            if headroom is not None:
                outflows = self._proposal_cash_outflow_cents(e)
                if any(headroom[b] - amt < 0 for b, amt in outflows.items()):
                    continue
            options.append(BEGIN + 1 + i)
        return options

    def observation(self):
        op = self.operating.observation()
        key = L.next_month(L.month_key(self.scenario.start), self.month + 1)
        known = date.fromisoformat(key + "-01")
        closed = max(L.month_key(self.scenario.start), E.latest_closed(self.st, known))
        cash_available = {b: self.operating.books[b]["cash"] for b in W.BOOKS}
        known_obligations = self._known_future_obligations_cents(known)
        cash_headroom = {b: cash_available[b] - known_obligations[b] for b in W.BOOKS}
        cash_sufficient = {b: cash_headroom[b] >= 0 for b in W.BOOKS}
        options = self.available()
        proposals = []
        for i, e in enumerate(self.candidates):
            if BEGIN + 1 + i not in options:
                continue
            outflows = self._proposal_cash_outflow_cents(e)
            would_exhaust = any(cash_headroom[b] - amt < 0 for b, amt in outflows.items())
            proposals.append(
                {
                    "action": BEGIN + 1 + i,
                    "event_id": e.event_id,
                    "kind": e.kind,
                    "effective_at": e.effective_at.isoformat(),
                    "rationale": e.rationale,
                    "required_cash_by_book_cents": outflows,
                    "would_exhaust_legal_book": would_exhaust,
                }
            )
        all_sufficient = all(cash_sufficient.values())
        any_affordable_proposal = [int(not p["would_exhaust_legal_book"]) for p in proposals]
        return {
            "version": VERSION,
            "phase": self.phase,
            "month": self.month,
            "operating": op,
            "balances": R.plain(E.consolidated(self.st, through=closed, known=known)),
            "latest_closed_month": closed,
            "known_at": known.isoformat(),
            "cash_available_cents": cash_available,
            "known_future_obligations_cents": known_obligations,
            "cash_headroom_cents": cash_headroom,
            "cash_sufficient_by_book": cash_sufficient,
            "all_books_cash_sufficient": all_sufficient,
            "proposals": proposals,
            "available_actions": options,
            "terminated": self.terminated,
            "emitted_evidence_count": len(self.evidence_stream)
            + len(self.operating.emitted_evidence),
            "features": (
                [
                    self.month,
                    self.phase,
                    operating_key(op),
                    int(all_sufficient),
                    *any_affordable_proposal,
                    *self.selected,
                ]
                if self.phase == "decisions"
                else [self.month, self.phase, operating_key(op), *self.selected]
            ),
        }

    def _sync_cash(self):
        for book in W.BOOKS:
            cash = self._cash(book)
            if cash < 0:
                if book not in self.exhausted_books:
                    self.exhausted_books.append(book)
                raise ScenarioError(f"Strategic obligations exhausted {book} cash")
            delta = cash - self.operating.books[book]["cash"]
            if not delta:
                continue
            # This is a control transfer, not equity issuance or operating income.
            # It is excluded when importing actual operating transactions below.
            self.operating._post(
                book,
                "cash" if delta > 0 else "equity",
                "equity" if delta > 0 else "cash",
                abs(delta),
                "STRATEGIC_CONTROL_TRANSFER",
            )
            self.transfers.append(
                {
                    "month": self.month,
                    "book": book,
                    "cents": delta,
                    "strategic_ledger_sha256": E.digest(
                        [j.as_dict() for j in self.st.ledger.journals]
                    ),
                }
            )

    def _begin(self):
        key = L.next_month(L.month_key(self.scenario.start), self.month + 1)
        events = [
            *self.scenario.canon_events,
            *self.scenario.events,
            *[self.candidates[i] for i in self.pending],
        ]
        dated = [(E.event_dispatch_date(e), e) for e in events]
        events = sorted(
            ((on, e) for on, e in dated if L.month_key(on) == key),
            key=lambda item: (item[0], 0 if item[1].kind == "CANON" else 1, item[1].event_id),
        )
        E._apply_scheduled_markers(self.st, key)
        for _, event in events:
            E.apply_event(self.st, event, self.snapshots)
        self._sync_cash()
        self.transitions.extend(T.apply_transitions(self.operating, self.st, self.mapping, key))
        self._emit_evidence(
            "CC8-CHANGE-001",
            "strategic_decision_boundary",
            {
                "month": key,
                "applied_events": [e.event_id for _, e in events],
                "board_records": len(self.st.board),
            },
        )
        self.pending = []
        self.phase = "operations"

    def _close(self):
        key = L.next_month(L.month_key(self.scenario.start), self.month + 1)
        end, closing = L.month_end(key), E.close_date(self.st, key)
        rows = self.operating.journals[self.imported :]
        for offset, row in enumerate(rows, self.imported):
            if row["source"] == "STRATEGIC_CONTROL_TRANSFER":
                continue
            amount = Decimal(row["amount"]) / 100
            debit, credit = ACCOUNT_MAP[row["debit"]], ACCOUNT_MAP[row["credit"]]
            # The operating supply dispatch is an at-cost internal transfer;
            # its provider cost eliminates against the paired internal revenue.
            if row["source"] == "supply_dispatch" and row["debit"] == "expense":
                debit = "IC_EXPENSE"
            extra = {}
            if debit.startswith("IC_") or credit.startswith("IC_"):
                extra["counterparty_entity"] = "RWH" if row["book"] == "ARU" else "ARU"
            E.post(
                self.st,
                row["book"],
                key,
                end,
                f"OPERATING-{offset}",
                [E.dr(debit, amount), E.cr(credit, amount)],
                memo="Exact operating subledger " + E.digest(row),
                recorded=closing,
                **extra,
            )
        self.imported = len(self.operating.journals)
        import_record = {"month": key, "rows": len(rows), "sha256": E.digest(rows)}
        self.imports.append(import_record)
        # Authored events were applied once before the operating batch. Only the
        # mapped native plan flows are omitted; debt/projects/other lines keep
        # their original source engine rules and schedules.
        self.extra_costs.extend(T.post_extra_costs(self.st, self.mapping, key))
        E.tick(
            self.st, key, [], self.snapshots, skip_operating_lines=frozenset(self.mapping.values())
        )
        self.snapshots[key] = copy.deepcopy(self.st)
        self.month += 1
        self._sync_cash()
        self._emit_evidence(
            "PI-RECON-001",
            "unified_monthly_reconciliation",
            {
                "month": key,
                "import_sha256": import_record["sha256"],
                "reconciled": self.reconciliation(),
                "cash_by_book_cents": {b: self.operating.books[b]["cash"] for b in W.BOOKS},
            },
        )
        self.phase = "decisions"
        self.terminated = self.month == self.periods

    def step(self, action):
        if self.terminated:
            raise ScenarioError("Unified episode terminated")
        before_cash = E.consolidated_cash(self.st)
        before_covenants = sum(not x["pass"] for x in self.st.covenant_tests)
        before_obs = self.observation()
        reward = 0.0
        operating_delta = 0.0
        headroom_penalty = 0.0
        if type(action) is not int or action not in self.available():
            self.invalid += 1
            reward = -0.15
        else:
            try:
                if self.phase == "decisions":
                    if action == BEGIN:
                        self._begin()
                    else:
                        i = action - BEGIN - 1
                        proposal_info = next(
                            (p for p in before_obs["proposals"] if p["action"] == action), None
                        )
                        if proposal_info and proposal_info["would_exhaust_legal_book"]:
                            headroom_penalty = -0.35
                        self.selected.append(i)
                        self.pending.append(i)
                else:
                    closed = len(self.operating.closes)
                    before_op_econ = self.operating.economic_return
                    result = self.operating.step(action)
                    reward = result["reward"]
                    operating_delta = self.operating.economic_return - before_op_econ
                    if len(self.operating.closes) > closed:
                        self._close()
                    elif self.operating.terminated:
                        self.operating_budget_exhausted = True
                        self.budget_exhausted = True
                        self.failure, self.terminated = (
                            "Operating month exhausted its action budget",
                            True,
                        )
            except (ValueError, E.CloseFailure) as exc:
                self.failure, self.terminated = str(exc), True
        # Cash may post at the decision boundary or before a close fails.
        # Each actual ledger delta is counted once; step deltas sum to the
        # declared monthly cash change without dropping immediate financing.
        cash_delta = float(E.consolidated_cash(self.st) - before_cash) / self.scale
        covenant_penalty = -0.25 * (
            sum(not x["pass"] for x in self.st.covenant_tests) - before_covenants
        )
        reward += cash_delta + covenant_penalty + headroom_penalty
        self.economic_return += operating_delta + cash_delta + covenant_penalty
        bad_action = type(action) is not int or action not in before_obs["available_actions"]
        invalid_pen = 0.15 if bad_action else 0.0
        step_components = build_reward_components(
            economic_output=operating_delta,
            liquidity_headroom=cash_delta + headroom_penalty,
            control_integrity=covenant_penalty - invalid_pen,
            evidence_precision=0.0,
            inquiry_cost=-0.01 if self.phase == "operations" else 0.0,
        )
        for comp_k, comp_v in step_components.items():
            self.reward_components[comp_k] = round(self.reward_components[comp_k] + comp_v, 8)
        if not self.terminated and (
            len(self.steps) >= self.periods * (W.HORIZON + 1) + len(self.candidates) + 12
        ):
            self.budget_exhausted = True
            self.failure, self.terminated = "Unified action budget exhausted", True
        if self.terminated:
            grade = self.grade()
            if grade["success"]:
                reward += 2.0
                self.reward_components["control_integrity"] = round(
                    self.reward_components["control_integrity"] + 2.0, 8
                )
            else:
                reward -= 1.0
                _, adj = cap_failed_reward(
                    self.total_reward + reward,
                    milestones_completed=grade["milestones_completed"],
                    milestones_total=grade["milestones_total"],
                    budget_exhausted=self.budget_exhausted,
                )
                reward += adj
        self.total_reward += reward
        obs = self.observation()
        row = {
            "action": action,
            "reward": reward,
            "observation_sha256": E.digest(obs),
            "strategic_state_sha256": E.digest(E.state_view(self.st)),
            "evidence_stream_sha256": E.digest([e["content_hash"] for e in self.evidence_stream]),
            "previous": self.head,
        }
        self.head = E.digest(row)
        self.steps.append({**row, "sha256": self.head})
        return {
            "observation": obs,
            "reward": reward,
            "terminated": self.terminated,
            "reward_components": step_components,
        }

    def reconciliation(self):
        result = {}
        for book in W.BOOKS:
            actual = self.st.ledger.balances(entity=book)
            expected = {
                ACCOUNT_MAP[a]: Decimal(v) / 100
                for a, v in self.operating.books[book].items()
                if a in ACCOUNT_MAP
            }
            transferred = sum(
                Decimal(j["amount"]) / 100
                for j in self.operating.journals
                if j["book"] == book and j["source"] == "supply_dispatch"
            )
            expected["OPEX:OPERATIONS"] -= transferred
            expected["IC_EXPENSE"] += transferred
            result[book] = all(
                actual.get(account, Decimal(0)) == value for account, value in expected.items()
            )
        return result

    def grade(self):
        operating = self.operating.grade()
        strategic = E.invariants(self.st, self.st.month)
        reconciled = all(self._cash(b) == self.operating.books[b]["cash"] for b in W.BOOKS)
        subledger = self.reconciliation()
        failed = sum(not c["pass"] for c in self.st.covenant_tests)
        success = (
            self.terminated
            and self.month == self.periods
            and not self.failure
            and operating["success"]
            and not strategic
            and reconciled
            and all(subledger.values())
            and not failed
            and not self.invalid
        )
        failure_codes: list[FailureCode] = []
        if not success:
            if self.exhausted_books or (
                self.failure and "exhausted" in self.failure and "cash" in self.failure
            ):
                failure_codes.append(FailureCode.LEGAL_BOOK_CASH_EXHAUSTED)
            if self.operating_budget_exhausted:
                failure_codes.append(FailureCode.OPERATING_BUDGET_EXHAUSTED)
            if self.budget_exhausted:
                failure_codes.append(FailureCode.ACTION_BUDGET_EXHAUSTED)
            if failed:
                failure_codes.append(FailureCode.COVENANT_FAILURE)
            if strategic or not all(operating["invariants"].values()):
                failure_codes.append(FailureCode.INVARIANT_VIOLATION)
            if not reconciled or not all(subledger.values()):
                failure_codes.append(FailureCode.SUBLEDGER_MISMATCH)
            if self.invalid:
                failure_codes.append(FailureCode.INVALID_ACTION)
            if self.month < self.periods:
                failure_codes.append(FailureCode.MISSING_MILESTONE)
            for code in operating.get("failure_codes", []):
                failure_codes.append(FailureCode(code))
        completion_bonus = 2.0 if (self.terminated and success) else 0.0
        summary = build_grade_summary(
            success=success,
            failure_codes=failure_codes,
            milestones_completed=self.month,
            milestones_total=self.periods,
            budget_exhausted=self.budget_exhausted,
            completion_under_constraint=completion_bonus,
            economic_return=self.economic_return,
            reward_components=self.reward_components,
        )
        return {
            "success": success,
            "operating": operating,
            "strategic_invariant_failures": strategic,
            "cash_reconciled": reconciled,
            "subledger_reconciled": subledger,
            "cash": float(E.consolidated_cash(self.st)),
            "exhausted_books": list(self.exhausted_books),
            "failed_covenants": failed,
            "invalid_actions": self.invalid,
            "periods_closed": self.month,
            "failure": self.failure,
            **summary,
        }

    def export(self):
        return R.plain(
            {
                "version": VERSION,
                "binding": self.binding,
                "seed": self.seed,
                "split": self.split,
                "mask_insolvent_proposals": self.mask_insolvent_proposals,
                "mask_mode": self.mask_mode,
                "steps": self.steps,
                "grade": self.grade(),
                "head": self.head,
                "operating": self.operating.export(),
                "strategic": E.state_view(self.st),
                "imports": self.imports,
                "control_transfers": self.transfers,
                "line_transitions": self.transitions,
                "additional_costs": self.extra_costs,
                "evidence_stream": self.evidence_stream,
                "return": self.total_reward,
                "classification": "SCENARIO_NOT_COMPANY_CANON",
            }
        )


def replay(state, record):
    world = Episode(
        state,
        record["binding"]["scenario_key"],
        record["binding"]["periods"],
        record["seed"],
        record["split"],
        mask_insolvent_proposals=record.get("mask_insolvent_proposals", False),
        mask_mode=record.get("mask_mode", "full"),
    )
    if world.binding != record["binding"]:
        raise ScenarioError("Unified replay binding changed")
    for row in record["steps"]:
        world.step(row["action"])
    if world.export() != record:
        raise ScenarioError("Unified replay mismatch")
    return {"verified": True, "head": world.head}


def fork_unified(state, record, step: int) -> Episode:
    """Validate parent export and return an independent episode forked at ``step``."""
    if type(step) is not int or not 0 <= step <= len(record["steps"]):
        raise ScenarioError("Invalid unified fork step")
    world = Episode(
        state,
        record["binding"]["scenario_key"],
        record["binding"]["periods"],
        record["seed"],
        record["split"],
        mask_insolvent_proposals=record.get("mask_insolvent_proposals", False),
        mask_mode=record.get("mask_mode", "full"),
    )
    if world.binding != record["binding"]:
        raise ScenarioError("Unified replay binding changed")
    branched = world.clone() if step == 0 else None
    for idx, row in enumerate(record["steps"], 1):
        world.step(row["action"])
        if idx == step:
            branched = world.clone()
    if world.export() != record:
        raise ScenarioError("Unified replay mismatch")
    assert branched is not None
    return branched


def catalog(state, scenario_key="PUBLIC-UNIFIED", periods=3):
    w = Episode(state, scenario_key, periods)
    return {
        "environment": "unified_company",
        "version": VERSION,
        "binding": w.binding,
        "actions": [{"id": i, "name": name} for i, name in enumerate(W.ACTIONS)]
        + [{"id": BEGIN, "name": "Begin monthly operations"}]
        + [
            {"id": BEGIN + 1 + i, "name": e.event_id, "kind": e.kind}
            for i, e in enumerate(w.candidates)
        ],
        "scope": "Monthly shared ledger. Mapped lines replace plan postings; changed line drivers "
        "require explicit transition mappings. "
        "No private calibration or synthetic governance authority.",
        "reward": REWARD,
    }


def qkey(observation):
    return json.dumps(observation["features"], separators=(",", ":"))


def action_for(world, policy, rng, q=None):
    obs, options = world.observation(), world.available()
    if policy == "reference":
        return BEGIN if world.phase == "decisions" else W.reference_action(obs["operating"])
    if policy == "wait":
        return BEGIN if world.phase == "decisions" else W.ACTIONS.index("wait")
    if policy == "random":
        return rng.choice(options)
    row = (q or {}).get(qkey(obs), [0.0] * (BEGIN + 1 + len(world.candidates)))
    best = max(row[i] for i in options)
    return rng.choice([i for i in options if row[i] == best])


def validate_checkpoint(value, state):
    fields = {
        "format",
        "version",
        "scenario_key",
        "periods",
        "binding",
        "training_seed",
        "training_episodes",
        "method",
        "q",
        "sha256",
    }
    if (
        not isinstance(value, dict)
        or set(value) != fields
        or value["format"] != FORMAT
        or value["version"] != VERSION
        or value["method"] not in METHODS
    ):
        raise ScenarioError("Invalid unified checkpoint")
    world = Episode(state, value["scenario_key"], value["periods"], value["training_seed"])
    if (
        value["binding"] != world.binding
        or type(value["training_episodes"]) is not int
        or not 0 <= value["training_episodes"] <= 20000
    ):
        raise ScenarioError("Unified checkpoint binding/count mismatch")
    if not isinstance(value["q"], dict) or len(value["q"]) > 200000:
        raise ScenarioError("Invalid unified Q table")
    for key, row in value["q"].items():
        if (
            not isinstance(key, str)
            or len(key) > 2000
            or not isinstance(row, list)
            or len(row) != BEGIN + 1 + len(world.candidates)
            or any(
                type(x) not in (int, float) or abs(x) > 1e100 or not math.isfinite(x) for x in row
            )
        ):
            raise ScenarioError("Invalid unified Q row")
    normalized = {
        **value,
        "binding": world.binding,
        "q": {k: [float(x) for x in row] for k, row in value["q"].items()},
    }
    if E.digest({k: v for k, v in normalized.items() if k != "sha256"}) != value["sha256"]:
        raise ScenarioError("Unified checkpoint hash mismatch")
    return normalized


def _episode_returns(q, trajectory):
    """Credit the first visit using only rewards observed in this episode.

    A one-step backup may never carry a distant payment through hundreds of
    sparsely visited states. Full discounted returns include that consequence.
    Repeated visits to a coarse state/action get one update, not extra weight
    from waiting until the operating budget expires.
    """
    returns, value = [], 0.0
    for _, _, reward in reversed(trajectory):
        value = reward + 0.99 * value
        returns.append(value)
    seen = set()
    for (key, action, _), value in zip(trajectory, reversed(returns), strict=True):
        if (key, action) not in seen:
            q[key][action] += 0.2 * (value - q[key][action])
            seen.add((key, action))


def train(
    state,
    seed=17,
    episodes=10,
    periods=3,
    checkpoint=None,
    scenario_key="PUBLIC-UNIFIED",
    *,
    method=None,
):
    first = Episode(state, scenario_key, periods, seed)
    if type(episodes) is not int or not 1 <= episodes <= 200:
        raise ScenarioError("Unified training batches permit 1–200 episodes")
    start, q = 0, {}
    if checkpoint is not None:
        checkpoint = validate_checkpoint(checkpoint, state)
        if checkpoint["binding"] != first.binding or checkpoint["training_seed"] != seed:
            raise ScenarioError("Resume must preserve the seed and exact binding")
        if method is not None and method != checkpoint["method"]:
            raise ScenarioError("Resume must preserve the learning method")
        method = checkpoint["method"]
        start, q = checkpoint["training_episodes"], copy.deepcopy(checkpoint["q"])
    method = DEFAULT_METHOD if method is None else method
    if method not in METHODS:
        raise ScenarioError("Unknown unified learning method")
    if start + episodes > 20000:
        raise ScenarioError("Unified training lifetime exceeded")
    width = BEGIN + 1 + len(first.candidates)
    for number in range(start, start + episodes):
        rng = random.Random(f"{VERSION}:{seed}:{number}")
        world = Episode(
            state,
            scenario_key,
            periods,
            rng.randrange(2**31),
            "stress" if number % 3 == 0 else "train",
        )
        trajectory = []
        while not world.terminated:
            key = qkey(world.observation())
            row = q.setdefault(key, [0.0] * width)
            action = (
                action_for(world, "reference", rng)
                if number % 4 == 0
                else rng.choice(world.available())
                if rng.random() < max(0.06, 0.5 * 0.997**number)
                else action_for(world, "qlearning", rng, q)
            )
            result = world.step(action)
            if method == "online_q":
                nxt = q.setdefault(qkey(result["observation"]), [0.0] * width)
                target = result["reward"] + (
                    0 if world.terminated else 0.99 * max(nxt[i] for i in world.available())
                )
                row[action] += 0.2 * (target - row[action])
            else:
                trajectory.append((key, action, result["reward"]))
        if method == "first_visit_mc":
            _episode_returns(q, trajectory)
    body = {
        "format": FORMAT,
        "version": VERSION,
        "scenario_key": scenario_key,
        "periods": periods,
        "binding": first.binding,
        "training_seed": seed,
        "training_episodes": start + episodes,
        "method": method,
        "q": q,
    }
    return {**body, "sha256": E.digest(body)}


def evaluate(
    state,
    policy="reference",
    start_seed=5000,
    episodes=10,
    split="test",
    periods=3,
    checkpoint=None,
    edition=None,
    scenario_key="PUBLIC-UNIFIED",
):
    if edition is not None:
        raise ScenarioError("Unified editions require authored integrated scenario inputs")
    if policy not in {"reference", "wait", "random", "qlearning"} or split not in {
        "test",
        "validation",
        "stress",
    }:
        raise ScenarioError("Invalid unified policy or split")
    if type(episodes) is not int or not 1 <= episodes <= 100:
        raise ScenarioError("Unified evaluation permits 1–100 episodes")
    if checkpoint is not None:
        checkpoint = validate_checkpoint(checkpoint, state)
    if policy == "qlearning" and checkpoint is None:
        raise ScenarioError("Learned evaluation requires checkpoint")
    rows = []
    for number in range(episodes):
        world = Episode(state, scenario_key, periods, start_seed + number, split)
        if checkpoint is not None and checkpoint["binding"] != world.binding:
            raise ScenarioError("Policy and evaluation binding mismatch")
        rng = random.Random(f"{VERSION}:evaluation:{start_seed + number}")
        while not world.terminated:
            world.step(action_for(world, policy, rng, checkpoint["q"] if checkpoint else None))
        rows.append({**world.grade(), "return": world.total_reward, "head": world.head})
    result = {
        "episodes": episodes,
        "success_rate": mean(r["success"] for r in rows),
        "mean_return": mean(r["return"] for r in rows),
        "mean_cash": mean(r["cash"] for r in rows),
        "invalid_actions": sum(r["invalid_actions"] for r in rows),
        "failures": [r["failure"] for r in rows if r["failure"]],
        "trace_hashes": [r["head"] for r in rows],
    }
    return {
        "environment": "unified_company",
        "version": VERSION,
        "binding": world.binding,
        "policy": policy,
        "learning_method": checkpoint["method"] if policy == "qlearning" else None,
        "split": split,
        "start_seed": start_seed,
        "tasks": {"shared_company": result},
        "mean_success": result["success_rate"],
        "reward": REWARD,
        "scope": "Operating seeds are held out; strategic proposals and declared economics remain "
        "the exact authored input. No strategic transfer or profit optimality claim.",
    }
