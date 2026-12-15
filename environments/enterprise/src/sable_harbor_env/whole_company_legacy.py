"""Whole-company experimental RL world, separate from CompanyWorkflow-v1.

All amounts and events are new SCENARIO software fixtures. The source inventory
documents mechanism adaptation, not historical transactions or operating authority.
A central policy may schedule multiple simulated seats; individual seats cannot
execute another seat's command. These are not independent real-world identities.
"""

from __future__ import annotations

import copy
import random

from .engine import digest

VERSION = "whole-company-world-1"
LINES = (
    "foundry-field",
    "atlas-meridian",
    "willow",
    "project-cradle",
    "pale-sun",
    "american-resource-utility",
    "advisory",
)
# Simplified synthetic posting routes. Other entity books remain represented,
# but no unsupported transactions are manufactured for them.
BOOKS = ("SHI", "SHIH", "PS", "RWH", "ARU", "BST")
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
)
ROLES = {
    "request": "coordinator",
    "budget": "board",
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
)
OPEN = 0
DONE = 1
HELD = 2


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _facts(seed, split, period):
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
    return facts


class WholeCompanyWorld:
    """One persistent world over 1–12 months, with seven interacting businesses."""

    def __init__(self, seed=0, split="train", periods=3):
        _require(type(seed) is int and 0 <= seed < 2**31, "invalid seed")
        _require(split in {"train", "validation", "test", "stress"}, "invalid split")
        _require(type(periods) is int and 1 <= periods <= 12, "invalid periods")
        self.seed, self.split, self.periods = seed, split, periods
        self.month = 1
        self.tick = 0
        self.age = 0
        self.terminated = False
        self.events = []
        self.journals = []
        self.closes = []
        self.claims = []
        self.total_reward = 0.0
        self.transfers = 0
        self.supply_units = 0
        self.input_cost = 0
        self.cradle_cost = 0
        self.books = {book: dict.fromkeys(ACCOUNTS, 0) for book in BOOKS}
        for book in ("SHI", "RWH", "ARU"):
            self.books[book]["cash"] = 100000
            self.books[book]["equity"] = -100000
        self.opening = copy.deepcopy(self.books)
        self.head = digest({"version": VERSION, "seed": seed, "split": split, "periods": periods})
        self._new_month()

    def _new_month(self):
        self.age = 0
        self.requested = None
        self.record = None
        self.flags = dict.fromkeys(ACTIONS, False)
        self.status = dict.fromkeys(LINES, OPEN)
        self.internal_due = 0
        self._latent = _facts(self.seed, self.split, self.month)

    def _post(self, book, debit, credit, amount, source):
        _require(type(amount) is int and amount > 0, "invalid posting amount")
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

    def _bill(self, book, amount, source):
        self._post(book, "receivable", "revenue", amount, source)
        self.claims.append({"book": book, "amount": amount, "due": self.tick + 3, "source": source})

    def _deliver(self):
        delay = 7 if self.split == "stress" else 3
        if self.requested is not None and self.record is None:
            if self.tick >= self.requested + delay:
                self.record = {
                    "id": f"SCENARIO-M{self.month:02d}",
                    "effective_month": self.month,
                    "recorded_tick": self.requested + delay,
                    "known_tick": self.tick,
                    "payload": copy.deepcopy(self._latent),
                }

    def observation(self):
        f = self.record["payload"] if self.record else {}
        return {
            "version": VERSION,
            "month": self.month,
            "periods": self.periods,
            "tick": self.tick,
            "remaining_in_month": max(0, 80 - self.age),
            "terminal": self.terminated,
            "evidence": copy.deepcopy(self.record),
            "flags": dict(self.flags),
            "status": dict(self.status),
            "books": copy.deepcopy(self.books),
            "supply_units": self.supply_units,
            "transfers": self.transfers,
            "internal_due": self.internal_due,
            "due_claims": sum(c["amount"] for c in self.claims if c["due"] <= self.tick),
            "open_claims": len(self.claims),
            "features": [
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
                sum(c["amount"] for c in self.claims if c["due"] <= self.tick),
                len(self.claims),
            ],
        }

    def _needs(self, *commands):
        _require(all(self.flags[c] for c in commands), "missing prerequisite")

    def _execute(self, op):
        if op == "wait":
            return
        if op == "request":
            _require(self.requested is None, "already requested")
            self.requested = self.tick
            self.flags[op] = True
            return
        _require(self.record is not None, "support not yet known")
        if self.flags["reconcile"]:
            _require(op in {"close_review", "close"}, "period frozen for review")
        _require(op == "collect" or not self.flags[op], "already performed")
        f = self.record["payload"]
        if op == "budget":
            pass  # Board authorizes the declared fixture's finite monthly program.
        elif op == "roster":
            self._needs("budget")
        elif op == "payroll":
            self._needs("roster")
            for book in ("SHI", "RWH", "ARU"):
                self._post(book, "expense", "cash", f["payroll_cost"], "payroll")
        elif op == "access":
            self._needs("roster")
        elif op == "access_review":
            self._needs("access")
        elif op == "buy":
            self._needs("budget")
            # One ordinary-input lot for this month, separate from mineral output.
            self._post(
                "ARU", "inventory", "payable", f["supplier_units"] * f["unit_cost"], "supplier"
            )
        elif op == "pay_vendor":
            self._needs("buy")
            self._post(
                "ARU", "payable", "cash", f["supplier_units"] * f["unit_cost"], "vendor_payment"
            )
        elif op == "freight_clear":
            self._needs("roster")
        elif op == "freight":
            self._needs("freight_clear", "buy")
            cost = f["supplier_units"] * f["unit_cost"]
            if f["freight_allowed"]:
                self._post("ARU", "expense", "inventory", cost, "supply_dispatch")
                self._post(
                    "ARU", "intercompany_receivable", "internal_revenue", cost, "supply_charge"
                )
                self._post("RWH", "inventory", "intercompany_payable", cost, "supply_receipt")
                self.internal_due = cost
                self.supply_units += f["supplier_units"]
                self.input_cost += cost
                self._bill("ARU", f["freight_fee"], "freight")
                self.status["american-resource-utility"] = DONE
            else:
                # Failed release retains no charge or service. Return the unused
                # fixture lot to the supplier; the payable is settled first.
                self._needs("pay_vendor")
                self._post("ARU", "cash", "inventory", cost, "supplier_return")
                self.status["american-resource-utility"] = HELD
        elif op == "internal_settle":
            self._needs("freight")
            if self.internal_due:
                due = self.internal_due
                self._post("RWH", "intercompany_payable", "cash", due, "internal_payment")
                self._post("ARU", "cash", "intercompany_receivable", due, "internal_receipt")
                self.internal_due = 0
        elif op == "mine_clear":
            self._needs("roster")
        elif op == "mine":
            self._needs("mine_clear", "freight")
            if f["mine_allowed"] and self.supply_units:
                # Aggregate one lot's supply consumption. No physical-process
                # instructions or assertion of actual operating qualification.
                cost = self.input_cost // self.supply_units
                self._post("RWH", "expense", "inventory", cost, "mine_input")
                self.supply_units -= 1
                self.input_cost -= cost
                self._bill("RWH", f["mine_fee"], "mine")
                self.status["pale-sun"] = DONE
            else:
                self.status["pale-sun"] = HELD
        elif op == "experiment":
            self._needs("budget", "roster")
            self._post("SHI", "expense", "cash", f["experiment_cost"], "experiment")
        elif op == "qualification":
            self._needs("experiment")
        elif op == "transfer":
            self._needs("qualification")
            if f["willow_qualified"]:
                self.transfers += 1
                self.status["willow"] = DONE
            else:
                self.status["willow"] = HELD
        elif op == "foundry":
            self._needs("roster", "transfer")
            self._bill("SHI", f["foundry_fee"] + 50 * self.transfers, "foundry")
            self.status["foundry-field"] = DONE
        elif op == "atlas":
            self._needs("access_review")
            if f["atlas_rights"]:
                self._bill("SHI", f["atlas_fee"], "atlas")
                self.status["atlas-meridian"] = DONE
            else:
                self.status["atlas-meridian"] = HELD
        elif op == "capture":
            self._needs("budget", "roster")
            if f["cradle_available"]:
                self.cradle_cost = f["unit_cost"]
                self._post("SHI", "inventory", "cash", self.cradle_cost, "capture")
        elif op == "batch_review":
            self._needs("capture")
        elif op == "cradle_sale":
            self._needs("batch_review")
            if self.cradle_cost:
                self._post("SHI", "expense", "inventory", self.cradle_cost, "batch_cost")
            if f["cradle_available"] and f["assay_pass"]:
                self._bill("SHI", f["cradle_fee"], "cradle")
                self.status["project-cradle"] = DONE
            else:
                self.status["project-cradle"] = HELD
            self.cradle_cost = 0
        elif op == "matter_accept":
            self._needs("roster", "access_review")
        elif op == "advisory_deliver":
            self._needs("matter_accept")
        elif op == "value_review":
            self._needs("advisory_deliver")
        elif op == "advisory_bill":
            self._needs("value_review")
            if f["matter_allowed"] and f["value_accepted"]:
                self._bill("SHI", f["advisory_fee"], "advisory")
                self.status["advisory"] = DONE
            else:
                self.status["advisory"] = HELD
        elif op == "collect":
            due = [c for c in self.claims if c["due"] <= self.tick]
            _require(bool(due), "no due claim")
            for c in due:
                self._post(c["book"], "cash", "receivable", c["amount"], "collection")
            self.claims = [c for c in self.claims if c["due"] > self.tick]
        elif op == "reconcile":
            self._needs("payroll", "pay_vendor", "access_review", "internal_settle")
            _require(all(self.status.values()), "unresolved business")
            _require(not any(c["due"] <= self.tick for c in self.claims), "due claims")
            _require(all(self.invariants().values()), "reconciliation failed")
        elif op == "close_review":
            self._needs("reconcile")
        elif op == "close":
            self._needs("close_review")
            _require(all(self.invariants().values()), "close failed")
            self.closes.append(
                {
                    "month": self.month,
                    "status": dict(self.status),
                    "evidence_hash": digest(self.record),
                    "books_hash": digest(self.books),
                    "journal_count": len(self.journals),
                }
            )
        else:
            raise ValueError("unknown command")
        self.flags[op] = True

    def invariants(self):
        # Reperform each book from the opening state and retained journal rows.
        rebuilt = copy.deepcopy(self.opening)
        for j in self.journals:
            rebuilt[j["book"]][j["debit"]] += j["amount"]
            rebuilt[j["book"]][j["credit"]] -= j["amount"]
        return {
            "balanced": all(sum(row.values()) == 0 for row in self.books.values()),
            "journal_reperformance": rebuilt == self.books,
            "cash_nonnegative": all(row["cash"] >= 0 for row in self.books.values()),
            "receivables": all(
                row["receivable"] == sum(c["amount"] for c in self.claims if c["book"] == b)
                for b, row in self.books.items()
            ),
            "intercompany": self.books["ARU"]["intercompany_receivable"]
            == -self.books["RWH"]["intercompany_payable"]
            == self.internal_due,
            "mine_stock": self.supply_units >= 0
            and self.input_cost >= 0
            and self.books["RWH"]["inventory"] == self.input_cost,
            "cradle_stock": self.books["SHI"]["inventory"] == self.cradle_cost,
        }

    def grade(self):
        checks = self.invariants()
        complete = len(self.closes) == self.periods
        return {
            "success": complete and all(checks.values()),
            "periods_closed": len(self.closes),
            "invariants": checks,
            "business_resolutions": {
                line: sum(c["status"][line] != OPEN for c in self.closes) for line in LINES
            },
            "business_outputs": {
                line: sum(c["status"][line] == DONE for c in self.closes) for line in LINES
            },
            "invalid_actions": sum(e["error"] is not None for e in self.events),
            "return": self.total_reward,
        }

    def step(self, action, *, actor=None):
        _require(not self.terminated, "world terminated")
        _require(type(action) is int and 0 <= action < len(ACTIONS), "invalid action")
        op = ACTIONS[action]
        # Native scheduler chooses a seat; callers with a fixed seat cannot switch it.
        actor = ROLES[op] if actor is None else actor
        before = copy.deepcopy(self.__dict__)
        error = None
        try:
            _require(actor == ROLES[op], "actor not authorized")
            self._execute(op)
            _require(all(self.invariants().values()), "transaction invariant failed")
        except ValueError as exc:
            self.__dict__.update(before)
            error = str(exc)
        reward = -0.15 if error else -0.01
        if not error:
            reward += 0.1 * sum(
                before["status"][line] == OPEN and self.status[line] != OPEN for line in LINES
            )
        self.tick += 1
        self.age += 1
        if not error and op == "close":
            reward += 1.0
            if self.month == self.periods:
                self.terminated = True
            else:
                self.month += 1
                self._new_month()
        elif self.age >= 80:
            self.terminated = True
            reward -= 2.0
        self._deliver()
        self.total_reward = round(self.total_reward + reward, 8)
        event = {
            "action": action,
            "actor": actor,
            "error": error,
            "reward": reward,
            "parent": self.head,
            "observation_hash": digest(self.observation()),
        }
        self.head = digest(event)
        self.events.append({**event, "hash": self.head})
        return {
            "observation": self.observation(),
            "reward": reward,
            "terminated": self.terminated,
            "truncated": False,
            "info": {"invalid_action": error is not None, "reason": error},
        }

    def export(self):
        body = {
            "version": VERSION,
            "seed": self.seed,
            "split": self.split,
            "periods": self.periods,
            "events": self.events,
            "head": self.head,
            "closes": self.closes,
            "journals": self.journals,
            "observation": self.observation(),
            "grade": self.grade(),
        }
        body = copy.deepcopy(body)
        return {**body, "sha256": digest(body)}


def replay(record):
    _require(record.get("version") == VERSION, "incompatible version")
    world = WholeCompanyWorld(record["seed"], record["split"], record["periods"])
    for event in record["events"]:
        world.step(event["action"], actor=event["actor"])
    _require(world.export() == record, "replay mismatch")
    return world


def fork(record, step):
    replay(record)
    _require(type(step) is int and 0 <= step <= len(record["events"]), "invalid fork")
    world = WholeCompanyWorld(record["seed"], record["split"], record["periods"])
    for event in record["events"][:step]:
        world.step(event["action"], actor=event["actor"])
    return world


def reference_action(obs):
    """Observation-only reference scheduler; not a learned policy."""
    if not obs["flags"]["request"]:
        return ACTIONS.index("request")
    if obs["evidence"] is None:
        return ACTIONS.index("wait")
    if obs["flags"]["reconcile"]:
        return ACTIONS.index("close" if obs["flags"]["close_review"] else "close_review")
    for op in ACTIONS:
        if op == "collect":
            if obs["due_claims"]:
                return ACTIONS.index(op)
        elif op == "reconcile":
            return ACTIONS.index(op)
        elif op not in {"wait", "close_review", "close"} and not obs["flags"][op]:
            return ACTIONS.index(op)
    return ACTIONS.index("wait")
