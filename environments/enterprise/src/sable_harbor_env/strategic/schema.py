"""Strict input schema for authored company-path scenarios.

Specification: docs/product/COMPANY_PATH_SIMULATION_SPEC_v0.1.md. Everything here
is Control (non-diegetic) authoring input. Values that are not canon carry a
SCENARIO or PROVISIONAL_ASSUMPTION fact state and a written rationale.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CLASSIFICATION = "PRIVATE_ALEXANDRIA_CONTROL_COMPANY_PATH"
FactState = Literal[
    "LOCKED",
    "DERIVED",
    "SUPPORTED_ESTIMATE",
    "PROVISIONAL_ASSUMPTION",
    "SCENARIO",
    "OPEN",
    "MODEL_PROPOSED",
]
Seat = Literal["CEO", "CFO", "GC", "SUB_HEAD"]
MatterClass = Literal[
    "CEO_RETENTION",
    "SENIOR_APPOINTMENT",
    "LINE_PORTFOLIO",
    "M&A_DIVESTITURE",
    "FINANCING_RECAP_DIVIDEND",
    "AUDITOR_CHANGE",
    "RELATED_PARTY",
    "CAPITAL_PROJECT",
    "ENTITY_CHANGE",
    "BOARD_COMPOSITION",
    "LITIGATION",
]
Vote = Literal["YES", "NO", "ABSTAIN"]
MONTH = r"^\d{4}-(0[1-9]|1[0-2])$"
NON_CAUSAL_PREFIXES = ("flavor.", "person.trait.", "person.", "employee.", "facility.ticket.")


class ScenarioError(ValueError):
    """Raised with a stable code prefix, e.g. ``NON_CAUSAL_INPUT: ...``."""


def money(value: Any) -> Decimal:
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"not an exact decimal: {value!r}") from exc
    if not d.is_finite():
        raise ValueError("amounts must be finite")
    return d


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CanonFact(Model):
    fact_id: str = Field(pattern=r"^[A-Z][A-Z0-9_]{2,79}$")
    path: str = Field(min_length=1, max_length=300)
    json_pointer: str | None = Field(default=None, max_length=300)
    contains: str | None = Field(default=None, max_length=500)
    value: Any = None
    fact_state: FactState

    @model_validator(mode="after")
    def check(self):
        if (self.json_pointer is None) == (self.contains is None):
            raise ValueError("a canon fact binds exactly one of json_pointer or contains")
        if self.json_pointer is not None and self.value is None:
            raise ValueError("a json_pointer binding states the expected value")
        return self


class Canon(Model):
    public_repository: str
    public_commit: str = Field(pattern=r"^[a-f0-9]{40}$")
    facts: list[CanonFact] = Field(min_length=1, max_length=200)


class Authored(Model):
    fact_state: FactState
    rationale: str = Field(min_length=1, max_length=2000)
    canon_fact: str | None = None

    @model_validator(mode="after")
    def origin(self):
        if self.fact_state == "LOCKED" and not self.canon_fact:
            raise ValueError("a LOCKED value must cite a canon_fact")
        return self


class Entity(Model):
    entity_id: Literal["SHI", "SHIH", "PS", "RWH", "ARU", "BST"]
    legal_name: str | None = None
    jurisdiction: str | None = None
    parent: str | None = None
    ownership_pct: str | None = None  # None = OPEN in canon
    federal_taxpayer: bool
    employer: bool = False
    basis: Authored


class Holder(Model):
    holder_id: str
    name: str
    units: int = Field(ge=0)
    basis: Authored


class Designation(Model):
    holder_id: str
    director_id: str
    threshold_units: int = Field(gt=0)
    effective_from: date
    basis: Authored


class Covenant(Model):
    covenant_id: str
    metric: Literal["CONSOLIDATED_CASH"]
    op: Literal[">="]
    threshold: str
    frequency: Literal["MONTHLY", "QUARTERLY"]
    basis: Authored


class PrincipalPayment(Model):
    date: date
    amount: str


class Instrument(Model):
    instrument_id: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,40}$")
    borrower: str
    kind: Literal["TERM_LOAN", "LEASE"]
    lender: str
    opening_principal: str
    rate: str
    day_count: Literal["ACT/365"]
    interest_settlement: Literal["MONTHLY", "WITH_PRINCIPAL"]
    principal_schedule: list[PrincipalPayment] = Field(default_factory=list)
    maturity: date
    covenants: list[Covenant] = Field(default_factory=list)
    accrued_from: date
    security: str = ""
    basis: Authored


class MonthValue(Model):
    month: str = Field(pattern=MONTH)
    revenue: str = "0"
    operating_cost: str = "0"
    capex: str = "0"


class BusinessLine(Model):
    line_id: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,40}$")
    entity_id: str
    status: Literal["PLANNED", "RAMPING", "OPERATING", "WIND_DOWN", "CLOSED", "DIVESTED"]
    plan: list[MonthValue]
    run_rate_after: MonthValue | None = None  # month field ignored; used beyond plan
    collection_lag_months: int = Field(default=1, ge=0, le=3)
    basis: Authored


class Intercompany(Model):
    agreement_id: str
    provider: str
    recipient: str
    monthly_amount: str
    settle_lag_months: int = Field(default=1, ge=0, le=3)
    basis: Authored


class Depreciation(Model):
    entity_id: str
    monthly_amount: str
    basis: Authored


class Workforce(Model):
    entity_id: str
    function: str
    opening_headcount: int = Field(ge=0)
    monthly_hires: int = Field(ge=0)
    annual_attrition: str
    average_quarterly_wage: str
    withholding_rate: str
    basis: Authored


class Settlement(Model):
    date: date
    entity_id: str
    debit: str
    credit: str
    amount: str
    memo: str = Field(min_length=1)
    counterparty_entity: str | None = None


class Opening(Model):
    """Balance-sheet and YTD income accounts at the start date, per entity.

    Income accounts are split into quarters already reported, so a later
    misstatement shock can revise a specific prior quarter bitemporally.
    """

    as_of: date
    balances: dict[str, dict[str, str]]
    reported_quarters: list[dict[str, Any]]
    settlements: list[Settlement] = Field(default_factory=list)
    basis: Authored


class SeatTenure(Model):
    seat: Seat
    entity_id: str
    person: str | None  # None = unknown occupant
    start: date | None  # None = OPEN
    basis: Authored


class Clause(Model):
    when: dict[str, Any]
    vote: Vote


class Incentive(Model):
    matter_class: MatterClass
    clauses: list[Clause] = Field(min_length=1, max_length=10)
    rationale: str = Field(min_length=1)
    fact_state: Literal["SCENARIO"] = "SCENARIO"


class Director(Model):
    director_id: str = Field(pattern=r"^DIR-[A-Z-]+$")
    name: str
    seat_class: Literal["FOUNDER", "INVESTOR_DESIGNEE", "INDEPENDENT"]
    designating_holder: str | None = None
    committees: list[str] = Field(default_factory=list)
    chairs: list[str] = Field(default_factory=list)
    is_ceo: bool = False
    incentives: list[Incentive] = Field(default_factory=list)
    basis: Authored


class Materiality(Model):
    overall: str
    performance: str
    clearly_trivial: str
    benchmark: str
    basis: Authored


class Hazard(Model):
    seat: Seat
    annual: str
    watch_multiplier: str = "1.5"
    at_risk_multiplier: str = "2.0"
    basis: Authored


class Policy(Model):
    fiscal_year_end_month: int = Field(default=12, ge=1, le=12)
    close_workday: int = Field(default=8, ge=1, le=20)
    package_due_days: int = Field(default=15, ge=1, le=60)
    support_target_band2: int = 5
    support_target_band3: int = 6
    min_independents: int = 4
    projection_months: int = Field(default=18, ge=1, le=36)
    liquidity_watch_headroom: str = "5000000"
    seat_watch_ebitda_pct: str = "0.25"
    seat_watch_ebitda_abs: str = "2000000"
    auditor_change_blackout_days: int = 90
    probable_threshold: str = "0.70"
    reasonably_possible_threshold: str = "0.20"
    committee_meetings: dict[str, list[date]] = Field(default_factory=dict)
    hazards: list[Hazard] = Field(default_factory=list)
    basis: Authored


class Event(Model):
    """A control action (A1–A10) or an injected shock."""

    event_id: str = Field(pattern=r"^[A-Z][A-Z0-9_-]{1,60}$")
    kind: Literal[
        "A1_REPLACE_CEO",
        "A2_REPLACE_SEAT",
        "A3_OPEN_LINE",
        "A4_CLOSE_LINE",
        "A5_CAPITAL_PROJECT",
        "A6_FINANCING",
        "A7_LITIGATION",
        "A8_BOARD_CHANGE",
        "A9_AUDITOR_CHANGE",
        "A10_RELATED_PARTY",
        "SHOCK_MISSTATEMENT",
        "SHOCK_LITIGATION_FILED",
        "SHOCK_REGULATORY_ACTION",
        "SHOCK_OPERATIONAL_DISRUPTION",
        "SHOCK_PRICE_PATH",
        "SHOCK_KEY_SEAT_DEPARTURE",
        "CANON",
    ]
    effective_at: date
    recorded_at: date | None = None
    sponsor: str | None = None
    probability: str | None = None  # SEEDED mode only
    payload: dict[str, Any] = Field(default_factory=dict)
    rationale: str = Field(min_length=1, max_length=4000)
    fact_state: FactState = "SCENARIO"

    @model_validator(mode="after")
    def labels(self):
        if self.kind == "CANON" and self.fact_state != "LOCKED":
            raise ValueError("CANON events carry fact_state LOCKED")
        if self.kind != "CANON" and self.fact_state == "LOCKED":
            raise ScenarioError("SCENARIO_LABEL: a non-canon event may not be LOCKED")
        return self


class ObligationRule(Model):
    obligation_id: str
    kind: Literal[
        "LENDER_RECONCILIATION",
        "FORM_941",
        "FEDERAL_INCOME_TAX_EXTENDED",
        "BOARD_LENDER_PACKAGE",
        "LIQUIDITY_CERTIFICATE",
        "STATE_ANNUAL_REPORT",
    ]
    entities: list[str]
    frequency: Literal["MONTHLY", "QUARTERLY", "ANNUAL"]
    due_rule: Literal[
        "QUARTER_END_PLUS_45_NO_ADJUST",
        "MONTH_AFTER_QUARTER_END_ROLL",
        "OCT_15_ROLL",
        "QUARTER_END_PLUS_PACKAGE_DAYS",
        "CLOSE_DATE",
        "OPEN",
    ]
    first_period: str = Field(pattern=MONTH)
    instrument_id: str | None = None
    basis: Authored


class Scenario(Model):
    classification: Literal["PRIVATE_ALEXANDRIA_CONTROL_COMPANY_PATH", "SCENARIO_COMPANY_PATH"]
    scenario_id: str = Field(pattern=r"^[A-Z][A-Z0-9_-]{2,80}$")
    scenario_version: str
    generator_version: str = "alexandria-company-paths/1"
    seed: int
    mode: Literal["DETERMINISTIC", "SEEDED"] = "DETERMINISTIC"
    purpose: str
    canon: Canon
    start: date
    months: int = Field(ge=1, le=60)
    entities: list[Entity]
    holders: list[Holder]
    designations: list[Designation]
    instruments: list[Instrument]
    lines: list[BusinessLine]
    intercompany: list[Intercompany] = Field(default_factory=list)
    depreciation: list[Depreciation] = Field(default_factory=list)
    workforce: list[Workforce] = Field(default_factory=list)
    opening: Opening
    seats: list[SeatTenure]
    directors: list[Director]
    materiality: Materiality
    policy: Policy
    obligations: list[ObligationRule] = Field(default_factory=list)
    canon_events: list[Event] = Field(default_factory=list)
    events: list[Event] = Field(default_factory=list)

    @field_validator("months")
    @classmethod
    def horizon(cls, v):
        if v > 60:
            raise ScenarioError("HORIZON: paths stop at 60 months from fork")
        return v

    @model_validator(mode="after")
    def integrity(self):
        ids = {e.entity_id for e in self.entities}
        for coll, attr in (
            (self.lines, "entity_id"),
            (self.instruments, "borrower"),
            (self.seats, "entity_id"),
            (self.workforce, "entity_id"),
            (self.depreciation, "entity_id"),
        ):
            for item in coll:
                if getattr(item, attr) not in ids:
                    raise ValueError(f"unknown entity {getattr(item, attr)}")
        if sorted(s.seat for s in self.seats) != sorted(["CEO", "CFO", "GC", "SUB_HEAD"]):
            raise ScenarioError("SEATS: exactly the four key seats CEO, CFO, GC, SUB_HEAD")
        facts = {f.fact_id for f in self.canon.facts}
        for item in _authored(self):
            if item.canon_fact and item.canon_fact not in facts:
                raise ValueError(f"unknown canon fact {item.canon_fact}")
        for d in self.directors:
            for inc in d.incentives:
                for clause in inc.clauses:
                    check_predicate(clause.when)
        seen = set()
        for e in [*self.canon_events, *self.events]:
            if e.event_id in seen:
                raise ValueError(f"duplicate event {e.event_id}")
            seen.add(e.event_id)
            if e.probability is not None and self.mode != "SEEDED":
                raise ScenarioError("MODE: event probabilities require SEEDED mode")
            check_payload_namespaces(e.payload)
        for e in self.canon_events:
            if e.kind != "CANON":
                raise ValueError("canon_events contain only CANON events")
        if self.policy.hazards and self.mode != "SEEDED":
            raise ScenarioError("MODE: seat hazards are undefended and run only in SEEDED mode")
        return self


def _authored(s: Scenario):
    for coll in (
        s.entities,
        s.holders,
        s.designations,
        s.instruments,
        s.lines,
        s.intercompany,
        s.depreciation,
        s.workforce,
        s.seats,
        s.directors,
        s.obligations,
    ):
        for item in coll:
            yield item.basis
    yield s.opening.basis
    yield s.materiality.basis
    yield s.policy.basis


# --- predicate language for declared incentives -----------------------------

METRICS = {
    "matter.commitment_usd",
    "matter.band",
    "matter.sponsor_is_ceo",
    "matter.customer_revenue_linked",
    "matter.case_complete",
    "matter.band_correct",
    "matter.related_party",
    "info.projected_min_headroom_before",
    "info.projected_min_headroom_after",
    "info.ttm_adjusted_ebitda",
    "info.ytd_ebitda_variance",
    "info.open_significant_deficiencies",
    "info.open_material_weaknesses",
    "info.covenant_breach",
    "info.disclosure_gaps",
    "committee.FI.recommendation",
    "committee.AC.recommendation",
    "committee.TO.operational_exposure",
    "committee.CHC.recommendation",
    "committee.GN.recommendation",
    "holder.units_vs_threshold",
}
OPS = {"==", "!=", "<", "<=", ">", ">="}


def check_predicate(node: Any, depth: int = 0) -> None:
    if depth > 8:
        raise ScenarioError("PREDICATE: nesting deeper than 8")
    if not isinstance(node, dict) or len(node) != 1:
        raise ScenarioError("PREDICATE: each node is a single-key object")
    ((key, arg),) = node.items()
    if key == "const":
        if not isinstance(arg, bool):
            raise ScenarioError("PREDICATE: const takes a boolean")
    elif key in ("all", "any"):
        if not isinstance(arg, list) or not arg:
            raise ScenarioError(f"PREDICATE: {key} takes a non-empty list")
        for child in arg:
            check_predicate(child, depth + 1)
    elif key == "not":
        check_predicate(arg, depth + 1)
    elif key == "cmp":
        if not (isinstance(arg, list) and len(arg) == 3 and arg[1] in OPS):
            raise ScenarioError("PREDICATE: cmp takes [metric, op, value]")
        check_metric(arg[0])
    else:
        raise ScenarioError(f"PREDICATE: unknown operator {key}")


def check_metric(name: str) -> None:
    if not isinstance(name, str):
        raise ScenarioError("PREDICATE: metric names are strings")
    if name.startswith(NON_CAUSAL_PREFIXES):
        raise ScenarioError(f"NON_CAUSAL_INPUT: {name} is not first-class state")
    if name not in METRICS:
        raise ScenarioError(f"UNKNOWN_METRIC: {name}")


def check_payload_namespaces(payload: Any, path: str = "") -> None:
    """Reject attempts to feed non-causal or individual-level inputs through payloads."""
    if isinstance(payload, dict):
        for k, v in payload.items():
            if isinstance(k, str) and k.startswith(NON_CAUSAL_PREFIXES):
                raise ScenarioError(f"NON_CAUSAL_INPUT: {path}{k}")
            if k == "rule" and isinstance(v, dict):
                check_rule(v)
            check_payload_namespaces(v, f"{path}{k}.")
    elif isinstance(payload, list):
        for i, v in enumerate(payload):
            check_payload_namespaces(v, f"{path}{i}.")
    elif isinstance(payload, str) and re.match(r"^(flavor|person\.trait)\.", payload):
        raise ScenarioError(f"NON_CAUSAL_INPUT: {path} references {payload}")


def check_rule(rule: dict) -> None:
    """Forward rules: one sentence, first-class inputs, aggregate outputs only."""
    sentence = rule.get("sentence", "")
    if not sentence or sentence.count(".") > 1:
        raise ScenarioError("ELASTICITY: a rule is exactly one written sentence")
    for name in rule.get("inputs", []):
        check_metric_or_state(name)
    target = rule.get("target", "")
    horizon = int(rule.get("horizon_months", 0))
    individual = any(
        str(n).startswith(("person.", "employee.", "hire.")) for n in rule.get("inputs", [])
    )
    if (individual or str(target).startswith(("person.", "employee.", "hire."))) and horizon > 12:
        raise ScenarioError("MICRO_CAUSAL_HORIZON: individual-level outcome beyond 12 months")
    if "sensitivity" not in rule:
        raise ScenarioError("ELASTICITY: a rule states its sensitivity range")


def check_metric_or_state(name: str) -> None:
    if str(name).startswith(("flavor.", "person.trait.", "facility.ticket.")):
        raise ScenarioError(f"NON_CAUSAL_INPUT: {name} is not first-class state")
