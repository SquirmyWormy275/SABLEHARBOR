"""Source-grounded, finite whole-company operating scenarios (not company history).

Amounts, staffing counts, capacities and shocks are newly authored SCENARIO inputs.
Public operating models supply the mechanisms; no private Company Paths inputs are
imported. Capital ceilings are declared local envelopes, not invented board votes.
One scheduler controls simulated seats. HTTP authentication belongs to the service;
this module does not claim that seats are independent people or live authorities.
Version 1 remains executable in whole_company_legacy for historical replay.
"""

from __future__ import annotations

import copy
import random

from .engine import digest
from .grading_contract import (
    FailureCode,
    build_grade_summary,
    build_reward_components,
    cap_failed_reward,
)

VERSION = "whole-company-world-4"
MASK_MODES = ("full", "role_only", "none")
LINES = (
    "foundry-field",
    "atlas-meridian",
    "willow",
    "project-cradle",
    "pale-sun",
    "american-resource-utility",
    "advisory",
)
BOOKS = ("SHI", "SHIH", "PS", "RWH", "ARU", "BST")
# Six legal books are represented; no fabricated trade is posted to dormant books.
ACCOUNTS = (
    "cash",
    "equity",
    "receivable",
    "payable",
    "inventory",
    "revenue",
    "expense",
    "intercompany_receivable",
    "intercompany_payable",
    "internal_revenue",
    "internal_expense",
    "deferred_revenue",
    "host_payable",
)
ROLES = {
    "request": "coordinator",
    "budget": "finance",
    "roster": "people",
    "payroll": "finance",
    "access": "it",
    "access_review": "reviewer",
    "buy": "procurement",
    "pay_vendor": "treasury",
    "freight_clear": "compliance",
    "freight": "freight",
    "internal_settle": "treasury",
    "mine_clear": "compliance",
    "mine": "mine",
    "experiment": "willow",
    "qualification": "reviewer",
    "transfer": "foundry",
    "foundry": "foundry",
    "atlas": "atlas",
    "capture": "cradle",
    "batch_review": "reviewer",
    "cradle_sale": "cradle",
    "matter_accept": "compliance",
    "advisory_deliver": "advisory",
    "value_review": "reviewer",
    "advisory_bill": "finance",
    "collect": "treasury",
    "reconcile": "finance",
    "close_review": "reviewer",
    "close": "controller",
    "wait": "coordinator",
    "research_change": "willow",
    "research_kill": "willow",
    "service": "foundry",
    "foundry_defer": "foundry",
    "advisory_decline": "advisory",
    "host_settle": "treasury",
    "cradle_bypass": "cradle",
    "atlas_defer": "atlas",
    "freight_defer": "freight",
    "mine_defer": "mine",
}
ACTIONS = tuple(ROLES)
FACTS = (
    "freight_allowed",
    "mine_allowed",
    "willow_qualified",
    "atlas_rights",
    "cradle_available",
    "assay_pass",
    "matter_allowed",
    "value_accepted",
    "supplier_units",
    "unit_cost",
    "freight_fee",
    "foundry_fee",
    "atlas_fee",
    "mine_fee",
    "cradle_fee",
    "advisory_fee",
    "experiment_cost",
    "payroll_cost",
    "willow_replicate",
    "operating_owner",
    "maintenance_owner",
    "occupied_positions",
    "paid_leave",
    "routine_support",
    "incident_hours",
    "deployment_hours",
    "advisory_achievement",
    "contract_cap",
    "host_share_percent",
    "spending_ceiling",
    "acceptance_delay",
)
# Overrides alter only existing fixture mechanisms. They are evaluator data and
# never enter an observation until their economic/evidence effects become known.
EDITION_LIMITS = {
    "evidence_delay": (1, 12),
    "collection_delay": (1, 20),
    "operating_cash": (500, 200000),
    "payroll_cost": (100, 600),
    "experiment_cost": (50, 600),
    "supplier_units": (1, 12),
}
OPEN, DONE, HELD = 0, 1, 2
HORIZON = 80
_PREREQUISITES = {
    "roster": ("budget",),
    "payroll": ("roster",),
    "access": ("roster",),
    "access_review": ("access",),
    "buy": ("budget",),
    "pay_vendor": ("buy",),
    "freight_clear": ("roster",),
    "freight": ("freight_clear", "buy"),
    "freight_defer": ("freight_clear", "buy"),
    "internal_settle": (),
    "mine_clear": ("roster",),
    "mine": ("mine_clear",),
    "mine_defer": ("mine_clear",),
    "experiment": ("budget", "roster"),
    "qualification": ("experiment",),
    "transfer": ("qualification",),
    "foundry": ("roster", "service"),
    "atlas": ("access_review",),
    "atlas_defer": ("access_review",),
    "capture": ("budget", "roster"),
    "batch_review": ("capture",),
    "cradle_sale": ("batch_review",),
    "matter_accept": ("access_review",),
    "advisory_deliver": ("matter_accept",),
    "value_review": ("advisory_deliver",),
    "advisory_bill": ("value_review",),
    "close_review": ("reconcile",),
    "close": ("close_review",),
    "research_change": ("qualification",),
    "research_kill": ("budget",),
    "service": ("roster",),
    "foundry_defer": ("roster",),
    "advisory_decline": ("matter_accept",),
    "cradle_bypass": ("budget", "roster"),
}


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def validate_edition(edition):
    _require(edition is None or isinstance(edition, dict), "edition must be an object")
    result = dict(edition or {})
    _require(set(result) <= set(EDITION_LIMITS), "unknown edition parameter")
    for key, value in result.items():
        low, high = EDITION_LIMITS[key]
        _require(type(value) is int and low <= value <= high, f"invalid edition {key}")
    return result


def _facts(seed, split, period, edition=None):
    rng = random.Random(f"{VERSION}:{seed}:{split}:{period}")
    odds = 0.65 if split == "stress" else 0.85
    facts = {name: int(rng.random() < odds) for name in FACTS[:8]}
    for name, low, high in (
        ("supplier_units", 4, 8),
        ("unit_cost", 100, 200),
        ("freight_fee", 500, 900),
        ("foundry_fee", 900, 1500),
        ("atlas_fee", 600, 1000),
        ("mine_fee", 500, 1100),
        ("cradle_fee", 400, 800),
        ("advisory_fee", 500, 1200),
        ("experiment_cost", 100, 200),
        ("payroll_cost", 200, 400),
    ):
        facts[name] = rng.randint(low, high)
    facts.update(
        willow_replicate=int(rng.random() < odds),
        operating_owner=1,
        maintenance_owner=1,
        occupied_positions=rng.randint(2, 3),
        paid_leave=int(rng.random() < 0.25),
        routine_support=rng.randint(2, 4),
        incident_hours=rng.randint(0, 4),
        deployment_hours=2,
        advisory_achievement=rng.choice((0, 70, 85, 100, 120)),
        contract_cap=rng.choice((100, 125)),
        host_share_percent=rng.choice((10, 15, 20)),
        acceptance_delay=5 if split == "stress" else 2,
    )
    facts.update({k: v for k, v in (edition or {}).items() if k in facts})
    # A finite authored monthly program, not a legal delegation threshold. One
    # optional research replicate is funded; unused authority is never forfeited.
    facts["spending_ceiling"] = (
        3 * facts["occupied_positions"] * facts["payroll_cost"]
        + facts["supplier_units"] * facts["unit_cost"]
        + 2 * facts["experiment_cost"]
        + facts["unit_cost"]
    )
    return facts


def _payout(achievement, cap):
    """SH-ADV-009 / ADV-217 public Tier 1 curve, bounded by the scenario contract."""
    if achievement < 70:
        return 0
    points = ((70, 25), (85, 60), (100, 100), (120, 125))
    for (left, low), (right, high) in zip(points, points[1:], strict=False):
        if achievement <= right:
            return min(cap, low + (achievement - left) * (high - low) // (right - left))
    return min(cap, 125)


def _reason(op, obs):
    """Only actor-visible state. Never inspect a world or its unreleased facts."""
    flags = obs["flags"]
    if obs["terminal"]:
        return "world terminated"
    if op == "wait":
        return None
    if op == "request":
        return "already requested" if flags[op] else None
    if obs["evidence"] is None:
        return "support not yet known"
    if flags["reconcile"] and op not in {"close_review", "close"}:
        return "period frozen for review"
    if flags[op] and op not in {
        "collect",
        "host_settle",
        "payroll",
        "pay_vendor",
        "internal_settle",
    }:
        return "already performed"
    if not all(flags[k] for k in _PREREQUISITES.get(op, ())):
        return "missing prerequisite"
    f = obs["evidence"]["payload"]
    if op in {"experiment", "research_change"}:
        if obs["status"]["willow"] != OPEN:
            return "research already resolved"
        if f["experiment_cost"] > obs["spending"]["remaining"]:
            return "outside declared expenditure envelope"
        if obs["books"]["SHI"]["cash"] < f["experiment_cost"]:
            return "insufficient research cash"
    if op == "research_change" and (
        obs["research"]["attempt"] != 1 or obs["research"]["qualified"]
    ):
        return "change requires a failed reviewed initial attempt"
    if op == "research_kill" and obs["status"]["willow"] != OPEN:
        return "research already resolved"
    if op == "qualification" and obs["status"]["willow"] != OPEN:
        return "research already resolved"
    if op == "transfer" and not (
        obs["research"]["qualified"]
        and f["operating_owner"]
        and f["maintenance_owner"]
        and obs["status"]["willow"] == OPEN
    ):
        return "transfer requires qualification, operating owner and maintenance owner"
    if op in {"foundry", "foundry_defer"} and obs["status"]["foundry-field"] != OPEN:
        return "deployment already resolved"
    if op == "foundry" and (
        obs["service"]["backlog"] or obs["service"]["remaining"] < f["deployment_hours"]
    ):
        return "support and incident capacity reserved before deployment"
    if op in {"atlas", "atlas_defer"} and obs["status"]["atlas-meridian"] != OPEN:
        return "atlas already resolved"
    if op == "atlas" and obs["permissions"].get("atlas") and obs["service"]["remaining"] < 1:
        return "support capacity reserved before atlas deployment"
    if op in {"freight", "freight_defer"} and obs["status"]["american-resource-utility"] != OPEN:
        return "freight already resolved"
    if (
        op in {"internal_settle", "mine", "mine_defer"}
        and obs["status"]["american-resource-utility"] == OPEN
    ):
        return "missing prerequisite"
    if op in {"mine", "mine_defer"} and obs["status"]["pale-sun"] != OPEN:
        return "mine already resolved"
    if op in {"advisory_deliver", "value_review", "advisory_bill", "advisory_decline"}:
        if obs["status"]["advisory"] != OPEN:
            return "matter already resolved"
    if op == "advisory_deliver" and not obs["permissions"].get("advisory"):
        return "matter permission denied"
    if op in {"capture", "batch_review", "cradle_sale", "cradle_bypass"}:
        if obs["status"]["project-cradle"] != OPEN:
            return "batch already resolved"
    if op == "cradle_bypass" and flags["capture"]:
        return "captured material must retain its review and custody disposition"
    if op == "capture" and f["cradle_available"]:
        if obs["books"]["SHI"]["cash"] < f["unit_cost"]:
            return "insufficient capture cash"
        if obs["spending"]["remaining"] < f["unit_cost"]:
            return "outside declared expenditure envelope"
    if op == "cradle_sale" and obs["batch"]["accepted"]:
        if obs["tick"] < obs["batch"]["accept_at"]:
            return "downstream acceptance not yet due"
    if op == "collect" and not obs["due_claims"]:
        return "no due claim"
    if op == "host_settle" and (not obs["host_due"] or not obs["books"]["SHI"]["cash"]):
        return "no collected host obligation due"
    if (
        flags[op]
        and op == "payroll"
        and not any(obs["payroll_due"][book] and obs["books"][book]["cash"] for book in BOOKS)
    ):
        return "no payable payroll supported by cash"
    if flags[op] and op == "pay_vendor" and not (obs["vendor_due"] and obs["books"]["ARU"]["cash"]):
        return "no payable supplier balance supported by cash"
    if (
        flags[op]
        and op == "internal_settle"
        and not (obs["internal_due"] and obs["books"]["RWH"]["cash"])
    ):
        return "no payable internal balance supported by cash"
    if op == "reconcile":
        if not all(obs["status"].values()):
            return "unresolved business"
        if not all(
            flags[k] for k in ("roster", "payroll", "pay_vendor", "internal_settle", "service")
        ):
            return "cash requests not processed"
        if obs["due_claims"]:
            return "due receivables not processed"
    return None


def legal_actions(observation, actor=None):
    """Return integer actions legal from this released observation alone."""
    return [
        index
        for index, name in enumerate(ACTIONS)
        if _reason(name, observation) is None and (actor is None or ROLES[name] == actor)
    ]


class WholeCompanyWorld:
    """Persistent books and operating obligations over 1–12 synthetic months."""

    def __init__(self, seed=0, split="train", periods=3, *, edition=None, mask_mode="full"):
        _require(type(seed) is int and 0 <= seed < 2**31, "invalid seed")
        _require(split in {"train", "validation", "test", "stress"}, "invalid split")
        _require(type(periods) is int and 1 <= periods <= 12, "invalid periods")
        _require(mask_mode in MASK_MODES, "invalid mask_mode")
        self.seed, self.split, self.periods = seed, split, periods
        self.mask_mode = mask_mode
        self.edition = validate_edition(edition)
        self.month, self.tick, self.age = 1, 0, 0
        self.terminated = False
        self.budget_exhausted = False
        self.events, self.journals, self.closes = [], [], []
        self.emitted_evidence = []
        self.research_history, self.custody = [], []
        self.claims, self.host_obligations = [], []
        self.total_reward = 0.0
        self.economic_return = 0.0
        self.reward_components = build_reward_components()
        self.invalid_actions = 0
        self.wrong_role_attempts = 0
        self.evidence_bound_actions = 0
        self.evidence_required_actions = 0
        self.transfers = self.supply_units = self.input_cost = self.cradle_cost = 0
        self.supplier_stock = 0
        self.vendor_due = 0
        self.payroll_due = dict.fromkeys(BOOKS, 0)
        self.incident_backlog = 0
        self.subscription = {"rate": 0, "remaining": 0}
        self.books = {book: dict.fromkeys(ACCOUNTS, 0) for book in BOOKS}
        for book in ("SHI", "RWH", "ARU"):
            self.books[book]["cash"] = self.edition.get("operating_cash", 100000)
            self.books[book]["equity"] = -self.books[book]["cash"]
        self.opening = copy.deepcopy(self.books)
        self.head = digest(
            {
                "version": VERSION,
                "seed": seed,
                "split": split,
                "periods": periods,
                "edition": self.edition,
                "mask_mode": self.mask_mode,
            }
        )
        self._new_month()

    def clone(self) -> WholeCompanyWorld:
        """Return an independent in-memory copy without replaying events."""
        return copy.deepcopy(self)

    def _new_month(self):
        self.age = 0
        self.requested = self.record = None
        self.flags = dict.fromkeys(ACTIONS, False)
        self.status = dict.fromkeys(LINES, OPEN)
        self.internal_due = 0
        self._latent = _facts(self.seed, self.split, self.month, self.edition)
        self.spending = {"ceiling": 0, "incurred": 0, "remaining": 0}
        self.workforce = []
        self.permissions = {}
        self.research = {"attempt": 0, "qualified": False, "disposition": "OPEN"}
        self.service = {
            "capacity": 0,
            "used": 0,
            "remaining": 0,
            "backlog": self.incident_backlog,
            "breach": False,
        }
        self.batch = {"accepted": False, "accept_at": 0, "disposition": "NOT_CAPTURED"}
        self.review = {}
        self.clearances = {}

    def _post(self, book, debit, credit, amount, source):
        _require(type(amount) is int and amount >= 0, "invalid posting amount")
        if not amount:
            return
        _require(debit != credit, "same account")
        row = self.books[book]
        _require(credit != "cash" or row["cash"] >= amount, "insufficient cash")
        row[debit] += amount
        row[credit] -= amount
        self.journals.append(
            {
                "book": book,
                "debit": debit,
                "credit": credit,
                "amount": amount,
                "source": source,
                "month": self.month,
                "tick": self.tick,
            }
        )

    def _spend(self, amount):
        _require(amount <= self.spending["remaining"], "outside declared expenditure envelope")
        self.spending["incurred"] += amount
        self.spending["remaining"] -= amount

    def _bill(self, book, amount, source, *, deferred=False):
        if not amount:
            return None
        credit = "deferred_revenue" if deferred else "revenue"
        self._post(book, "receivable", credit, amount, source)
        identity = f"SCENARIO-M{self.month}-{source}-{len(self.journals)}"
        delay = self.edition.get("collection_delay", 6 if self.split == "stress" else 3)
        self.claims.append(
            {
                "id": identity,
                "book": book,
                "amount": amount,
                "due": self.tick + delay,
                "source": source,
            }
        )
        return identity

    def _deliver(self):
        delay = self.edition.get("evidence_delay", 7 if self.split == "stress" else 3)
        if self.requested is not None and self.record is None:
            if self.tick >= self.requested + delay:
                self.record = {
                    "id": f"SCENARIO-M{self.month:02d}",
                    "effective_month": self.month,
                    "recorded_tick": self.requested + delay,
                    "known_tick": self.tick,
                    "fact_state": "SCENARIO",
                    "payload": {
                        k: v
                        for k, v in self._latent.items()
                        if k not in {"willow_qualified", "willow_replicate", "assay_pass"}
                    },
                }

    def _emit_evidence(self, control_id, artifact_type, payload):
        entry = {
            "artifact_id": f"WC-{len(self.emitted_evidence) + 1:04d}-{control_id}",
            "control_id": control_id,
            "artifact_type": artifact_type,
            "month": self.month,
            "tick": self.tick,
            "available_at": self.tick,
            "payload": copy.deepcopy(payload),
        }
        entry["content_hash"] = digest(entry["payload"])
        self.emitted_evidence.append(entry)

    def _known_obligations_by_book(self):
        host_due = sum(
            h["amount"]
            for h in self.host_obligations
            if h["due_month"] is not None and h["due_month"] <= self.month
        )
        return {
            book: self.payroll_due[book]
            + (self.vendor_due if book == "ARU" else 0)
            + (self.internal_due if book == "RWH" else 0)
            + (host_due if book == "SHI" else 0)
            for book in BOOKS
        }

    def observation(self):
        f = self.record["payload"] if self.record else {}
        known_obligations = self._known_obligations_by_book()
        cash_headroom = {book: self.books[book]["cash"] - known_obligations[book] for book in BOOKS}
        cash_sufficient = {book: cash_headroom[book] >= 0 for book in BOOKS}
        result = {
            "version": VERSION,
            "month": self.month,
            "periods": self.periods,
            "tick": self.tick,
            "remaining_in_month": max(0, HORIZON - self.age),
            "terminal": self.terminated,
            "evidence": copy.deepcopy(self.record),
            "flags": dict(self.flags),
            "status": dict(self.status),
            "books": {key: dict(value) for key, value in self.books.items()},
            "known_obligations_by_book": known_obligations,
            "cash_headroom_by_book": cash_headroom,
            "cash_sufficient_by_book": cash_sufficient,
            "supply_units": self.supply_units,
            "transfers": self.transfers,
            "internal_due": self.internal_due,
            "vendor_due": self.vendor_due,
            "payroll_due": dict(self.payroll_due),
            "subscription": dict(self.subscription),
            "spending": dict(self.spending),
            "workforce": copy.deepcopy(self.workforce),
            "permissions": dict(self.permissions),
            "research": dict(self.research),
            "service": dict(self.service),
            "batch": dict(self.batch),
            "due_claims": sum(c["amount"] for c in self.claims if c["due"] <= self.tick),
            "open_claims": len(self.claims),
            "host_due": sum(
                h["amount"]
                for h in self.host_obligations
                if h["due_month"] is not None and h["due_month"] <= self.month
            ),
            "emitted_evidence_count": len(self.emitted_evidence),
        }
        allowed = legal_actions(result)
        result["legal_actions"] = allowed
        if self.mask_mode == "full":
            result["action_mask"] = [int(index in allowed) for index in range(len(ACTIONS))]
        else:
            result["action_mask"] = [int(not self.terminated) for _ in range(len(ACTIONS))]
        result["features"] = [
            self.month,
            self.periods,
            self.age,
            int(self.record is not None),
            *[f.get(k, -1) for k in FACTS],
            *[int(self.flags[k]) for k in ACTIONS],
            *[self.status[k] for k in LINES],
            *[self.books[b][a] for b in BOOKS for a in ACCOUNTS],
            self.supply_units,
            self.transfers,
            self.internal_due,
            self.vendor_due,
            sum(self.payroll_due.values()),
            result["due_claims"],
            len(self.claims),
            result["host_due"],
            self.subscription["remaining"],
            self.spending["remaining"],
            self.research["attempt"],
            int(self.research["qualified"]),
            self.service["remaining"],
            self.service["backlog"],
            int(self.batch["accepted"]),
            max(0, self.batch["accept_at"] - self.tick),
            *[cash_headroom[b] for b in BOOKS],
            *[int(cash_sufficient[b]) for b in BOOKS],
        ]
        return result

    def _execute(self, op):
        if op == "wait":
            return
        if op == "request":
            self.requested = self.tick
            self.flags[op] = True
            return
        f = self.record["payload"]
        if op == "budget":
            self.spending = {
                "ceiling": f["spending_ceiling"],
                "incurred": 0,
                "remaining": f["spending_ceiling"],
            }
        elif op == "roster":
            # Aggregate occupied, authorized positions, not named employees. Paid
            # leave costs salary but supplies no delivery capacity (LC-WORKFORCE).
            self.workforce = [
                {
                    "id": f"SCENARIO-{book}-{i}",
                    "book": book,
                    "authorized": True,
                    "occupied": True,
                    "paid_leave": i < f["paid_leave"],
                    "loaded_cost": f["payroll_cost"],
                }
                for book in ("SHI", "RWH", "ARU")
                for i in range(f["occupied_positions"])
            ]
            for book in ("SHI", "RWH", "ARU"):
                amount = sum(p["loaded_cost"] for p in self.workforce if p["book"] == book)
                self._spend(amount)
                self._post(book, "expense", "payable", amount, "occupied_position_payroll")
                self.payroll_due[book] += amount
            capacity = 4 * (f["occupied_positions"] - f["paid_leave"]) + self.transfers
            reserved = min(capacity, f["routine_support"])
            self.service = {
                "capacity": capacity,
                "used": reserved,
                "remaining": capacity - reserved,
                "backlog": self.incident_backlog + f["incident_hours"],
                "breach": reserved < f["routine_support"],
            }
        elif op == "payroll":
            for book in BOOKS:
                paid = min(self.payroll_due[book], self.books[book]["cash"])
                self._post(book, "payable", "cash", paid, "payroll_payment")
                self.payroll_due[book] -= paid
        elif op == "access":
            occupied = any(
                p["authorized"] and p["occupied"] and p["book"] == "SHI" for p in self.workforce
            )
            self.permissions = {
                "atlas": bool(occupied and f["atlas_rights"]),
                "advisory": bool(occupied and f["matter_allowed"]),
            }
            self._emit_evidence(
                "CC6-ACCESS-001",
                "access_entitlement_snapshot",
                {"permissions": dict(self.permissions), "workforce_count": len(self.workforce)},
            )
        elif op == "access_review":
            self.review["access"] = {
                "preparer": "it",
                "reviewer": "reviewer",
                "scope_hash": digest(self.permissions),
            }
            self._emit_evidence(
                "SH-IAM-007",
                "access_review_signoff",
                dict(self.review["access"]),
            )
        elif op == "buy":
            cost = f["supplier_units"] * f["unit_cost"]
            self._spend(cost)
            self._post("ARU", "inventory", "payable", cost, "supplier")
            self.supplier_stock += cost
            self.vendor_due += cost
        elif op == "pay_vendor":
            paid = min(self.vendor_due, self.books["ARU"]["cash"])
            self._post("ARU", "payable", "cash", paid, "vendor_payment")
            self.vendor_due -= paid
        elif op in {"freight_clear", "mine_clear"}:
            key = "freight" if op == "freight_clear" else "mine"
            self.clearances[key] = bool(f[f"{key}_allowed"])
        elif op == "freight":
            cost = f["supplier_units"] * f["unit_cost"]
            if self.clearances["freight"]:
                self._post("ARU", "expense", "inventory", cost, "supply_dispatch")
                self._post(
                    "ARU", "intercompany_receivable", "internal_revenue", cost, "supply_charge"
                )
                self._post("RWH", "inventory", "intercompany_payable", cost, "supply_receipt")
                self.supplier_stock -= cost
                self.internal_due += cost
                self.supply_units += f["supplier_units"]
                self.input_cost += cost
                self._bill("ARU", f["freight_fee"], "freight")
                self.status["american-resource-utility"] = DONE
            else:
                # Credit the unpaid supplier claim first. A refund cannot exceed
                # the part actually paid; never manufacture cash from unpaid stock.
                credit = min(cost, self.vendor_due)
                self._post("ARU", "payable", "inventory", credit, "supplier_credit")
                self.vendor_due -= credit
                self._post("ARU", "cash", "inventory", cost - credit, "supplier_refund")
                self.supplier_stock -= cost
                self.status["american-resource-utility"] = HELD
        elif op == "freight_defer":
            cost = f["supplier_units"] * f["unit_cost"]
            credit = min(cost, self.vendor_due)
            self._post("ARU", "payable", "inventory", credit, "supplier_credit")
            self.vendor_due -= credit
            self._post("ARU", "cash", "inventory", cost - credit, "supplier_refund")
            self.supplier_stock -= cost
            self.status["american-resource-utility"] = HELD
        elif op == "internal_settle":
            paid = min(self.internal_due, self.books["RWH"]["cash"])
            self._post("RWH", "intercompany_payable", "cash", paid, "internal_payment")
            self._post("ARU", "cash", "intercompany_receivable", paid, "internal_receipt")
            self.internal_due -= paid
        elif op == "mine":
            if self.clearances["mine"] and self.supply_units:
                used = min(self.supply_units, 2)
                cost = (self.input_cost * used) // self.supply_units
                self._post("RWH", "expense", "inventory", cost, "mine_input")
                self.supply_units -= used
                self.input_cost -= cost
                self._bill("RWH", f["mine_fee"], "mine")
                self.status["pale-sun"] = DONE
            else:
                self.status["pale-sun"] = HELD
        elif op == "mine_defer":
            self.status["pale-sun"] = HELD
        elif op in {"experiment", "research_change"}:
            self._spend(f["experiment_cost"])
            self._post("SHI", "expense", "cash", f["experiment_cost"], op)
            self.research["attempt"] += 1
            self.research["qualified"] = False
            self.flags["qualification"] = False
        elif op == "qualification":
            field = "willow_qualified" if self.research["attempt"] == 1 else "willow_replicate"
            self.research["qualified"] = bool(self._latent[field])
            self.research_history.append(
                {
                    "month": self.month,
                    "attempt": self.research["attempt"],
                    "operator": "willow",
                    "reviewer": "reviewer",
                    "qualified": bool(self._latent[field]),
                    "known_tick": self.tick,
                    "evidence_hash": digest(self.record),
                }
            )
        elif op == "transfer":
            self.transfers += 1
            self.research["disposition"] = "TRANSFER"
            self.status["willow"] = DONE
        elif op == "research_kill":
            self.research["disposition"] = "KILL"
            self.status["willow"] = HELD
        elif op == "service":
            hours = min(self.service["remaining"], self.service["backlog"])
            self.service["remaining"] -= hours
            self.service["used"] += hours
            self.service["backlog"] -= hours
            self.service["breach"] = self.service["breach"] or bool(self.service["backlog"])
        elif op == "foundry":
            self.service["remaining"] -= f["deployment_hours"]
            self.service["used"] += f["deployment_hours"]
            self._bill("SHI", f["foundry_fee"], "accepted_deployment")
            self.status["foundry-field"] = DONE
        elif op == "foundry_defer":
            self.status["foundry-field"] = HELD
        elif op == "atlas":
            if self.permissions["atlas"]:
                self.service["remaining"] -= 1
                self.service["used"] += 1
                if not self.subscription["remaining"]:
                    self.subscription = {"rate": f["atlas_fee"], "remaining": f["atlas_fee"] * 12}
                    self._bill(
                        "SHI", self.subscription["remaining"], "atlas_subscription", deferred=True
                    )
                earned = min(self.subscription["rate"], self.subscription["remaining"])
                self._post("SHI", "deferred_revenue", "revenue", earned, "atlas_service")
                self.subscription["remaining"] -= earned
                self.status["atlas-meridian"] = DONE
            else:
                self.status["atlas-meridian"] = HELD
        elif op == "atlas_defer":
            self.status["atlas-meridian"] = HELD
        elif op == "capture":
            if f["cradle_available"]:
                self.cradle_cost = f["unit_cost"]
                self._spend(self.cradle_cost)
                self._post("SHI", "inventory", "cash", self.cradle_cost, "capture")
                self.batch["disposition"] = "CAPTURED_NOT_SALEABLE"
            else:
                self.batch["disposition"] = "BYPASS"
        elif op == "batch_review":
            self.batch["accepted"] = bool(f["cradle_available"] and self._latent["assay_pass"])
            self.batch["accept_at"] = self.tick + f["acceptance_delay"]
            if self.cradle_cost and not self.batch["accepted"]:
                self._post("SHI", "expense", "inventory", self.cradle_cost, "quarantine_writeoff")
                self.cradle_cost = 0
                self.batch["disposition"] = "QUARANTINED"
                self.custody.append(
                    {
                        "month": self.month,
                        "state": "QUARANTINED_NOT_DISPOSED",
                        "evidence_hash": digest(self.record),
                    }
                )
        elif op == "cradle_sale":
            if self.batch["accepted"]:
                self._post("SHI", "expense", "inventory", self.cradle_cost, "batch_cost")
                self.cradle_cost = 0
                claim = self._bill("SHI", f["cradle_fee"], "accepted_cradle_sale")
                host = f["cradle_fee"] * f["host_share_percent"] // 100
                self._post("SHI", "expense", "host_payable", host, "host_share")
                self.host_obligations.append({"claim": claim, "amount": host, "due_month": None})
                self.batch["disposition"] = "ACCEPTED_SALE"
                self.status["project-cradle"] = DONE
            else:
                self.status["project-cradle"] = HELD
        elif op == "cradle_bypass":
            self.batch["disposition"] = "BYPASS_BY_OPERATING_OWNER"
            self.status["project-cradle"] = HELD
        elif op == "matter_accept":
            self.review["matter"] = {
                "allowed": self.permissions["advisory"],
                "owner": "advisory",
                "reviewer": "compliance",
                "evidence_hash": digest(self.record),
            }
        elif op == "advisory_deliver":
            self.review["delivery"] = {
                "client_owned": True,
                "atlas_license_transferred": False,
                "scope_hash": digest(self.review["matter"]),
            }
        elif op == "value_review":
            payout = _payout(f["advisory_achievement"], f["contract_cap"])
            self.review["value"] = {
                "preparer": "advisory",
                "reviewer": "reviewer",
                "fee": f["advisory_fee"] * payout // 100 if f["value_accepted"] else 0,
            }
        elif op == "advisory_bill":
            fee = self.review["value"]["fee"]
            self._bill("SHI", fee, "certified_advisory_value")
            self.status["advisory"] = DONE if fee else HELD
        elif op == "advisory_decline":
            self.status["advisory"] = HELD
        elif op == "collect":
            for claim in self.claims:
                if claim["due"] <= self.tick:
                    self._post(claim["book"], "cash", "receivable", claim["amount"], "collection")
                    for obligation in self.host_obligations:
                        if obligation["claim"] == claim["id"]:
                            obligation["due_month"] = self.month + 1
            self.claims = [claim for claim in self.claims if claim["due"] > self.tick]
        elif op == "host_settle":
            remaining = []
            for obligation in self.host_obligations:
                due = obligation["due_month"]
                paid = (
                    min(obligation["amount"], self.books["SHI"]["cash"])
                    if (due is not None and due <= self.month)
                    else 0
                )
                self._post("SHI", "host_payable", "cash", paid, "host_payment")
                if obligation["amount"] > paid:
                    remaining.append({**obligation, "amount": obligation["amount"] - paid})
            self.host_obligations = remaining
        elif op == "reconcile":
            _require(all(self.invariants().values()), "reconciliation failed")
            self.review["reconciliation"] = digest(self.books)
        elif op == "close_review":
            _require(
                self.review["reconciliation"] == digest(self.books),
                "books changed after reconciliation",
            )
            self.review["close"] = {
                "preparer": "finance",
                "reviewer": "reviewer",
                "books_hash": digest(self.books),
            }
        elif op == "close":
            _require(all(self.invariants().values()), "close failed")
            _require(
                self.review["close"]["books_hash"] == digest(self.books), "review no longer applies"
            )
            self.incident_backlog = self.service["backlog"]
            close_record = {
                "month": self.month,
                "status": dict(self.status),
                "evidence_hash": digest(self.record),
                "books_hash": digest(self.books),
                "journal_count": len(self.journals),
                "spending": dict(self.spending),
                "service": dict(self.service),
                "research": dict(self.research),
                "unpaid": self._arrears(),
                "deferred_revenue": self.subscription["remaining"],
            }
            self.closes.append(close_record)
            self._emit_evidence(
                "PI-RECON-001",
                "monthly_close_package",
                {
                    "month": self.month,
                    "books_hash": close_record["books_hash"],
                    "journal_count": close_record["journal_count"],
                    "unpaid": close_record["unpaid"],
                },
            )
            self._emit_evidence(
                "PI-REVENUE-001",
                "deferred_revenue_rollforward",
                {
                    "month": self.month,
                    "deferred_revenue": self.subscription["remaining"],
                    "atlas_status": self.status["atlas-meridian"],
                },
            )
        else:
            raise ValueError("unknown command")
        self.flags[op] = True

    def invariants(self, *, full=True):
        checks = {
            "balanced": all(sum(row.values()) == 0 for row in self.books.values()),
            "cash_nonnegative": all(row["cash"] >= 0 for row in self.books.values()),
            "receivables": all(
                row["receivable"] == sum(c["amount"] for c in self.claims if c["book"] == book)
                for book, row in self.books.items()
            ),
            "payables": all(
                -self.books[b]["payable"]
                == self.payroll_due[b] + (self.vendor_due if b == "ARU" else 0)
                for b in BOOKS
            ),
            "intercompany": self.books["ARU"]["intercompany_receivable"]
            == -self.books["RWH"]["intercompany_payable"]
            == self.internal_due,
            "mine_stock": self.supply_units >= 0
            and self.input_cost >= 0
            and self.books["RWH"]["inventory"] == self.input_cost,
            "cradle_stock": self.books["SHI"]["inventory"] == self.cradle_cost >= 0,
            "supplier_stock": self.books["ARU"]["inventory"] == self.supplier_stock >= 0,
            "deferred_revenue": -self.books["SHI"]["deferred_revenue"]
            == self.subscription["remaining"]
            >= 0,
            "host_liability": -self.books["SHI"]["host_payable"]
            == sum(h["amount"] for h in self.host_obligations),
            "expenditure_envelope": 0 <= self.spending["incurred"] <= self.spending["ceiling"]
            and self.spending["ceiling"] - self.spending["incurred"] == self.spending["remaining"],
            "capacity": 0 <= self.service["used"] <= self.service["capacity"]
            and self.service["capacity"] - self.service["used"] == self.service["remaining"],
            "workforce": len({p["id"] for p in self.workforce}) == len(self.workforce)
            and all(p["authorized"] and p["occupied"] for p in self.workforce),
        }
        if full:
            rebuilt = {b: dict(row) for b, row in self.opening.items()}
            for journal in self.journals:
                rebuilt[journal["book"]][journal["debit"]] += journal["amount"]
                rebuilt[journal["book"]][journal["credit"]] -= journal["amount"]
            checks["journal_reperformance"] = rebuilt == self.books
            checks["independent_qualification"] = all(
                row["operator"] != row["reviewer"] for row in self.research_history
            )
        return checks

    def _arrears(self):
        return (
            sum(self.payroll_due.values())
            + self.vendor_due
            + self.internal_due
            + sum(
                h["amount"]
                for h in self.host_obligations
                if h["due_month"] is not None and h["due_month"] <= self.month
            )
        )

    def grade(self):
        checks = self.invariants()
        outputs = {
            line: sum(close["status"][line] == DONE for close in self.closes) for line in LINES
        }
        valid_close = len(self.closes) == self.periods and all(checks.values())
        unpaid = self._arrears()
        success = valid_close and unpaid == 0
        failure_codes: list[FailureCode] = []
        if not success:
            if self.budget_exhausted:
                failure_codes.append(FailureCode.ACTION_BUDGET_EXHAUSTED)
            if not checks["cash_nonnegative"]:
                failure_codes.append(FailureCode.LEGAL_BOOK_CASH_EXHAUSTED)
            if not all(checks.values()):
                failure_codes.append(FailureCode.INVARIANT_VIOLATION)
            if unpaid > 0:
                failure_codes.append(FailureCode.UNPAID_OBLIGATIONS)
            if len(self.closes) < self.periods:
                failure_codes.append(FailureCode.MISSING_MILESTONE)
        completion_bonus = 1.5 if (self.terminated and success) else 0.0
        summary = build_grade_summary(
            success=success,
            failure_codes=failure_codes,
            milestones_completed=len(self.closes),
            milestones_total=self.periods,
            budget_exhausted=self.budget_exhausted,
            completion_under_constraint=completion_bonus,
            economic_return=self.economic_return,
            reward_components=self.reward_components,
        )
        ev_completeness = (
            1.0
            if self.evidence_required_actions == 0
            else round(self.evidence_bound_actions / self.evidence_required_actions, 8)
        )
        return {
            "success": success,
            "valid_close": valid_close,
            "periods_closed": len(self.closes),
            "invariants": checks,
            "business_resolutions": {
                line: sum(close["status"][line] != OPEN for close in self.closes) for line in LINES
            },
            "business_outputs": outputs,
            "operating_outputs": sum(outputs.values()),
            "unpaid_obligations": unpaid,
            "host_obligations": sum(h["amount"] for h in self.host_obligations),
            "deferred_revenue": self.subscription["remaining"],
            "incident_backlog": self.incident_backlog,
            "net_income": -sum(
                row["revenue"] + row["expense"] + row["internal_revenue"] + row["internal_expense"]
                for row in self.books.values()
            ),
            "invalid_actions": self.invalid_actions,
            "wrong_role_attempts": self.wrong_role_attempts,
            "evidence_chain_completeness": ev_completeness,
            "return": self.total_reward,
            **summary,
        }

    def step(self, action, *, actor=None):
        _require(not self.terminated, "world terminated")
        _require(type(action) is int and 0 <= action < len(ACTIONS), "invalid action")
        op = ACTIONS[action]
        actor = ROLES[op] if actor is None else actor
        obs = self.observation()
        wrong_role = actor != ROLES[op]
        error = "actor not authorized" if wrong_role else _reason(op, obs)
        previous_status = dict(self.status)
        previous_expense = sum(row["expense"] for row in self.books.values())
        previous_headroom = sum(obs["cash_headroom_by_book"].values())
        if error is None:
            # Histories are append-only. Snapshot only mutable operating state;
            # copying every historical event/journal on each step is quadratic.
            histories = {
                k: len(getattr(self, k))
                for k in (
                    "events",
                    "journals",
                    "closes",
                    "emitted_evidence",
                    "research_history",
                    "custody",
                )
            }
            excluded = set(histories) | {"opening", "_latent", "record", "edition"}
            before = copy.deepcopy({k: v for k, v in self.__dict__.items() if k not in excluded})
            try:
                self._execute(op)
                _require(all(self.invariants(full=False).values()), "transaction invariant failed")
            except ValueError as exc:
                self.__dict__.update(before)
                for name, length in histories.items():
                    del getattr(self, name)[length:]
                error = str(exc)
        step_econ = 0.0
        step_liq = 0.0
        step_ctrl = 0.0
        step_ev = 0.0
        step_inq = -0.01 if error is None else 0.0
        reward = -0.15 if error else -0.01
        if error:
            self.invalid_actions += 1
            if wrong_role:
                self.wrong_role_attempts += 1
            step_ctrl -= 0.15
        else:
            if op not in {"wait", "request"}:
                self.evidence_required_actions += 1
                if self.record is not None:
                    self.evidence_bound_actions += 1
                    step_ev += 0.02
            # Resolution is distinct from output. Safe holds complete the task,
            # while actual accepted output and bounded cost distinguish choices.
            for line in LINES:
                if previous_status[line] == OPEN and self.status[line] != OPEN:
                    delta = 0.2 if self.status[line] == DONE else 0.03
                    reward += delta
                    step_econ += delta
            new_cost = sum(row["expense"] for row in self.books.values()) - previous_expense
            cost_pen = max(0, new_cost) / 100000
            reward -= cost_pen
            step_econ -= cost_pen
        self.tick += 1
        self.age += 1
        if error is None and op == "close":
            arrears = self._arrears()
            close_bonus = 1.0 if not arrears else 0.2
            reward += close_bonus
            step_ctrl += close_bonus
            if self.month == self.periods:
                self.terminated = True
            else:
                self.month += 1
                # Outstanding intercompany balances remain obligations across a
                # new month; the next transfer adds to, rather than erases, them.
                outstanding = self.internal_due
                self._new_month()
                self.internal_due = outstanding
        elif self.age >= HORIZON:
            self.terminated = True
            self.budget_exhausted = True
            reward -= 2.0
            step_ctrl -= 2.0
        new_headroom = sum(
            self.books[b]["cash"] - self._known_obligations_by_book()[b] for b in BOOKS
        )
        step_liq = (new_headroom - previous_headroom) / 100000.0
        step_components = build_reward_components(
            economic_output=step_econ,
            liquidity_headroom=step_liq,
            control_integrity=step_ctrl,
            evidence_precision=step_ev,
            inquiry_cost=step_inq,
        )
        for comp_k, comp_v in step_components.items():
            self.reward_components[comp_k] = round(self.reward_components[comp_k] + comp_v, 8)
        self.economic_return = round(self.economic_return + reward, 8)
        if self.terminated:
            grade = self.grade()
            if grade["success"]:
                reward += 1.5
                self.reward_components["control_integrity"] = round(
                    self.reward_components["control_integrity"] + 1.5, 8
                )
            else:
                _, adj = cap_failed_reward(
                    self.total_reward + reward,
                    milestones_completed=grade["milestones_completed"],
                    milestones_total=grade["milestones_total"],
                    budget_exhausted=self.budget_exhausted,
                )
                reward = round(reward + adj, 8)
        self._deliver()
        self.total_reward = round(self.total_reward + reward, 8)
        result_observation = self.observation()
        event = {
            "action": action,
            "actor": actor,
            "error": error,
            "reward": round(reward, 8),
            "parent": self.head,
            "observation_hash": digest(result_observation),
            "emitted_evidence": [e["content_hash"] for e in self.emitted_evidence],
        }
        self.head = digest(event)
        self.events.append({**event, "hash": self.head})
        return {
            "observation": result_observation,
            "reward": round(reward, 8),
            "terminated": self.terminated,
            "truncated": False,
            "info": {
                "invalid_action": error is not None,
                "reason": error,
                "action_mask": result_observation["action_mask"],
                "reward_components": step_components,
            },
        }

    def export(self):
        body = {
            "version": VERSION,
            "seed": self.seed,
            "split": self.split,
            "periods": self.periods,
            "edition": self.edition,
            "mask_mode": self.mask_mode,
            "events": self.events,
            "head": self.head,
            "closes": self.closes,
            "journals": self.journals,
            "emitted_evidence": self.emitted_evidence,
            "research_history": self.research_history,
            "custody": self.custody,
            "observation": self.observation(),
            "grade": self.grade(),
        }
        body = copy.deepcopy(body)
        return {**body, "sha256": digest(body)}


def replay(record):
    if record.get("version") == "whole-company-world-1":
        from .whole_company_legacy import replay as legacy_replay

        return legacy_replay(record)
    if record.get("version") == "whole-company-world-2":
        from .whole_company_legacy_v2 import replay as legacy_v2_replay

        return legacy_v2_replay(record)
    if record.get("version") == "whole-company-world-3":
        from .whole_company_legacy_v3 import replay as legacy_v3_replay

        return legacy_v3_replay(record)
    _require(record.get("version") == VERSION, "incompatible version")
    world = WholeCompanyWorld(
        record["seed"],
        record["split"],
        record["periods"],
        edition=record.get("edition"),
        mask_mode=record.get("mask_mode", "full"),
    )
    for event in record["events"]:
        world.step(event["action"], actor=event["actor"])
    _require(world.export() == record, "replay mismatch")
    return world


def fork(record, step):
    if record.get("version") == "whole-company-world-1":
        from .whole_company_legacy import fork as legacy_fork

        return legacy_fork(record, step)
    if record.get("version") == "whole-company-world-2":
        from .whole_company_legacy_v2 import fork as legacy_v2_fork

        return legacy_v2_fork(record, step)
    if record.get("version") == "whole-company-world-3":
        from .whole_company_legacy_v3 import fork as legacy_v3_fork

        return legacy_v3_fork(record, step)
    _require(record.get("version") == VERSION, "incompatible version")
    _require(type(step) is int and 0 <= step <= len(record["events"]), "invalid fork")
    # Single-pass validation + branch capture using in-memory clone().
    world = WholeCompanyWorld(
        record["seed"],
        record["split"],
        record["periods"],
        edition=record.get("edition"),
        mask_mode=record.get("mask_mode", "full"),
    )
    branched = world.clone() if step == 0 else None
    for idx, event in enumerate(record["events"], 1):
        world.step(event["action"], actor=event["actor"])
        if idx == step:
            branched = world.clone()
    _require(world.export() == record, "replay mismatch")
    assert branched is not None
    return branched


def reference_action(obs):
    """Observable-state policy; no evaluator secrets and no learned-policy fallback."""
    allowed = {ACTIONS[i] for i in legal_actions(obs)}
    if "request" in allowed:
        return ACTIONS.index("request")
    if obs["evidence"] is None:
        return ACTIONS.index("wait")
    choices = [
        "budget",
        "roster",
        "payroll",
        "service",
        "access",
        "access_review",
        "buy",
        "pay_vendor",
        "freight_clear",
        "freight",
        "internal_settle",
        "mine_clear",
        "mine",
    ]
    if obs["status"]["willow"] == OPEN:
        choices += ["experiment", "qualification", "transfer", "research_change"]
        if not any(name in allowed for name in choices[-4:]):
            choices.append("research_kill")
    choices += [
        "foundry",
        "atlas",
        "capture",
        "batch_review",
        "cradle_sale",
        "matter_accept",
        "advisory_deliver",
        "value_review",
        "advisory_bill",
        "collect",
        "host_settle",
    ]
    if "capture" not in allowed and not obs["flags"]["capture"]:
        choices.append("cradle_bypass")
    if "foundry" not in allowed:
        choices.append("foundry_defer")
    if "atlas" not in allowed:
        choices.append("atlas_defer")
    if "freight" not in allowed and obs["status"]["american-resource-utility"] == OPEN:
        choices.append("freight_defer")
    if "mine" not in allowed and obs["status"]["pale-sun"] == OPEN:
        choices.append("mine_defer")
    if not obs["permissions"].get("advisory"):
        choices.append("advisory_decline")
    arrears = (
        sum(obs["payroll_due"].values()) + obs["vendor_due"] + obs["internal_due"] + obs["host_due"]
    )
    if arrears and obs["open_claims"] and not obs["flags"]["reconcile"]:
        choices.append("wait")
    choices += ["reconcile", "close_review", "close", "wait"]
    return next(ACTIONS.index(name) for name in choices if name in allowed)
