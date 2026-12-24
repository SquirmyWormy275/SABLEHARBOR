"""Source-informed, event-driven company workflows. Original public SCENARIO software.

Mechanism lineage is recorded in SOURCE_AUDIT.json. No historical company records,
private Company Paths inputs, or hidden evaluator editions are packaged here.
"""

from __future__ import annotations

import copy
import random
from datetime import date, timedelta

from .engine import digest
from .grading_contract import FailureCode, build_grade_summary, cap_failed_reward

COMPANY_VERSION = "company-world-1"
TASKS = {
    "procure_to_pay": ("received", "bill_resolved", "supplier_settled"),
    "freight_to_cash": ("dispatched", "billed", "collected"),
    "revenue_cutoff": ("recognized",),
    "treasury_close": ("reconciled", "closed"),
    "company_close": (
        "received",
        "bill_resolved",
        "supplier_settled",
        "dispatched",
        "billed",
        "collected",
        "recognized",
        "reconciled",
        "closed",
    ),
}
OPS = (
    "request_records",
    "receive_goods",
    "approve_bill",
    "hold_bill",
    "pay_supplier",
    "dispatch",
    "bill_customer",
    "collect_cash",
    "recognize_service",
    "reconcile_bank",
    "close_period",
    "wait",
    "finish",
)
ROLES = {
    "receive_goods": "operations",
    "dispatch": "operations",
    "approve_bill": "payables",
    "hold_bill": "payables",
    "pay_supplier": "treasury",
    "bill_customer": "revenue",
    "collect_cash": "treasury",
    "recognize_service": "revenue",
    "reconcile_bank": "treasury",
    "close_period": "controller",
}
DOCUMENTS = ("order", "receipt", "invoice", "freight", "acceptance", "service", "bank")
FLAGS = (
    "received",
    "bill_approved",
    "bill_held",
    "supplier_settled",
    "dispatched",
    "billed",
    "collected",
    "recognized",
    "reconciled",
    "closed",
)


def scenario(seed=0, split="train", task="company_close", *, edition=None):
    if (
        type(seed) is not int
        or not 0 <= seed < 2**31
        or split not in {"train", "validation", "test", "stress"}
        or task not in TASKS
    ):
        raise ValueError("invalid seed, split, or task")
    rng = random.Random(f"{COMPANY_VERSION}:{split}:{seed}")
    unit = rng.randint(100, 2000)
    quantity = rng.randint(2, 8)
    result = {
        "seed": seed,
        "split": split,
        "task": task,
        "unit_cost": unit,
        "purchase_quantity": quantity,
        "ship_quantity": rng.randint(1, 4),
        "invoice_variance": rng.choice([0, 0, 0, unit]),
        "freight_clear": rng.choice([True, True, False]),
        "service_amount": rng.randint(1000, 5000),
        "earned_numerator": rng.randint(0, 4),
        "bank_fee": rng.randint(1, 100),
        "initial_cash": 100000,
        "delay": rng.randint(1, 3) if split != "stress" else rng.randint(4, 9),
        "collection_delay": 2 if split != "stress" else 5,
        "horizon": 40,
        "period_end": 16,
        "edition": "public-v1",
    }
    if edition is not None:
        allowed = {
            "invoice_variance",
            "freight_clear",
            "delay",
            "bank_fee",
            "earned_numerator",
            "collection_delay",
        }
        if not isinstance(edition, dict) or not set(edition) <= allowed:
            raise ValueError("unknown edition parameter")
        for k, v in edition.items():
            if k == "freight_clear":
                if type(v) is not bool:
                    raise ValueError("freight_clear must be boolean")
            elif (
                type(v) is not int
                or not 0
                <= v
                <= {
                    "delay": 9,
                    "collection_delay": 5,
                    "bank_fee": 1000,
                    "earned_numerator": 4,
                    "invoice_variance": 10000,
                }[k]
            ):
                raise ValueError("edition parameter out of range")
        result.update(edition)
        result["edition"] = digest(edition)
    return result


class CompanyEpisode:
    """Commands act on one company balance sheet, not unrelated classification rows."""

    def __init__(self, seed=0, split="train", task="company_close", *, edition=None):
        self.spec = scenario(seed, split, task, edition=edition)
        self.edition = copy.deepcopy(edition)
        self.tick = 0
        self.requested_at = None
        self.visible = {}
        self.flags = {k: False for k in FLAGS}
        self.flags["freight_held"] = False
        self.inventory = 4
        self.balances = {
            "cash": self.spec["initial_cash"],
            "inventory": 4 * self.spec["unit_cost"],
            "equity": -self.spec["initial_cash"] - 4 * self.spec["unit_cost"],
            "goods_received": 0,
            "payable": 0,
            "receivable": 0,
            "deferred_revenue": -self.spec["service_amount"],
            "service_cash": self.spec["service_amount"],
            "revenue": 0,
            "cost_of_sales": 0,
            "bank_expense": 0,
        }
        # Prepaid service cash is an asset subaccount; all balances are signed debit values.
        self.journals = []
        self.emitted_evidence = []
        self.events = []
        self.terminated = False
        self.truncated = False
        self.total_reward = 0.0
        self.economic_return = 0.0
        self.budget_exhausted = False
        self.collection_due = None
        self.manifest = {
            "environment_id": "SableHarbor/CompanyWorkflow-v1",
            "version": COMPANY_VERSION,
            "scenario": copy.deepcopy(self.spec),
            "edition_overrides": copy.deepcopy(edition),
            "classification": "SCENARIO_NOT_COMPANY_CANON",
            "source_contract": "source-mechanisms-1",
        }
        self.head = digest(self.manifest)
        self._opening = copy.deepcopy(self.balances)

    def _documents(self):
        s = self.spec
        return {
            "order": {"quantity": s["purchase_quantity"], "unit_cost": s["unit_cost"]},
            "receipt": {"quantity": s["purchase_quantity"]},
            "invoice": {"amount": s["purchase_quantity"] * s["unit_cost"] + s["invoice_variance"]},
            "freight": {
                "released": s["freight_clear"],
                "quantity": s["ship_quantity"],
                "rate": 2 * s["unit_cost"],
            },
            "acceptance": {"accepted": s["freight_clear"]},
            "service": {
                "prepayment": s["service_amount"],
                "earned_numerator": s["earned_numerator"],
                "earned_denominator": 4,
            },
            "bank": {"fee": s["bank_fee"]},
        }

    def _deliver(self):
        if self.requested_at is None:
            return
        for i, (name, payload) in enumerate(self._documents().items()):
            known = self.requested_at + self.spec["delay"] + i % 3
            if self.tick >= known:
                self.visible[name] = {
                    "id": name,
                    "version": 1,
                    "effective_at": 0,
                    "recorded_at": known,
                    "known_at": known,
                    "payload": payload,
                }

    def observation(self, role="controller"):
        if role not in {"controller", "operations", "payables", "treasury", "revenue"}:
            raise ValueError("unknown role")
        docs = copy.deepcopy(self.visible)
        invoice_state = 0
        if all(k in docs for k in ("order", "receipt", "invoice")):
            order, receipt, bill = (docs[k]["payload"] for k in ("order", "receipt", "invoice"))
            invoice_state = (
                1
                if order["quantity"] == receipt["quantity"]
                and bill["amount"] == order["quantity"] * order["unit_cost"]
                else 2
            )
        freight = (
            0 if "freight" not in docs else (1 if docs["freight"]["payload"]["released"] else 2)
        )
        features = [
            list(TASKS).index(self.spec["task"]),
            int(self.requested_at is not None),
            *[int(k in docs) for k in DOCUMENTS],
            invoice_state,
            freight,
            *[int(self.flags[k]) for k in FLAGS],
            int(self.flags["freight_held"]),
            int(self.collection_due is not None and self.tick >= self.collection_due),
            int(self.tick >= self.spec["period_end"]),
            self.spec["horizon"] - self.tick,
        ]
        return {
            "task": self.spec["task"],
            "objective": list(TASKS[self.spec["task"]]),
            "tick": self.tick,
            "date": (date(2027, 1, 1) + timedelta(days=self.tick)).isoformat(),
            "role": role,
            "records": docs,
            "flags": copy.deepcopy(self.flags),
            "inventory_units": self.inventory,
            "balances_minor": copy.deepcopy(self.balances),
            "collection_due": self.collection_due,
            "period_end": self.spec["period_end"],
            "steps_remaining": self.spec["horizon"] - self.tick,
            "audit_features": {
                "evidence_count": len(docs),
                "emitted_control_artifacts": len(self.emitted_evidence),
                "journal_count": len(self.journals),
                "latest_journal_hash": digest(self.journals[-1]) if self.journals else None,
                "revenue_recognized": self.flags["recognized"],
                "bank_reconciled": self.flags["reconciled"],
                "period_closed": self.flags["closed"],
                "cash_nonnegative": self.balances["cash"] >= 0,
            },
            "features": features,
            "action_mask": [
                int(not self.terminated and (role == "controller" or ROLES.get(op, role) == role))
                for op in OPS
            ],
        }

    def _require(self, *names):
        if any(name not in self.visible for name in names):
            raise ValueError("supporting record not yet known")

    def _post(self, debit, credit, amount, source):
        if self.flags["closed"]:
            raise ValueError("period is closed")
        if type(amount) is not int or amount < 0:
            raise ValueError("amount must be nonnegative integer cents")
        if not amount:
            return
        self.balances[debit] += amount
        self.balances[credit] -= amount
        self.journals.append(
            {
                "id": f"J-{len(self.journals) + 1}",
                "effective_at": self.tick,
                "recorded_at": self.tick,
                "source": source,
                "debit": debit,
                "credit": credit,
                "amount_minor": amount,
            }
        )

    def _emit_evidence(self, control_id, artifact_type, payload):
        entry = {
            "artifact_id": f"CW-{len(self.emitted_evidence) + 1:04d}-{control_id}",
            "control_id": control_id,
            "artifact_type": artifact_type,
            "tick": self.tick,
            "available_at": self.tick,
            "payload": copy.deepcopy(payload),
        }
        entry["content_hash"] = digest(entry["payload"])
        self.emitted_evidence.append(entry)

    def _execute(self, op):
        f, s = self.flags, self.spec
        if op == "request_records":
            if self.requested_at is not None:
                raise ValueError("records already requested")
            self.requested_at = self.tick
        elif op == "receive_goods":
            self._require("order", "receipt")
            if f["received"]:
                raise ValueError("goods already received")
            self._post(
                "inventory", "goods_received", s["purchase_quantity"] * s["unit_cost"], "receipt"
            )
            self.inventory += s["purchase_quantity"]
            f["received"] = True
            self._emit_evidence(
                "PI-RECON-001",
                "goods_receipt_posting",
                {"quantity": s["purchase_quantity"], "unit_cost": s["unit_cost"]},
            )
        elif op in {"approve_bill", "hold_bill"}:
            self._require("order", "receipt", "invoice")
            if not f["received"] or f["bill_approved"] or f["bill_held"]:
                raise ValueError("bill not actionable")
            match = self.observation()["features"][9] == 1
            if op == "approve_bill":
                if not match:
                    raise ValueError("invoice does not match order and receipt")
                self._post(
                    "goods_received", "payable", s["purchase_quantity"] * s["unit_cost"], "invoice"
                )
                f["bill_approved"] = True
            else:
                if match:
                    raise ValueError("matching bill has no supported hold")
                f["bill_held"] = f["supplier_settled"] = True
            self._emit_evidence(
                "PI-RECON-001",
                "three_way_match_disposition",
                {"disposition": op, "matched": match},
            )
        elif op == "pay_supplier":
            if not f["bill_approved"] or f["supplier_settled"]:
                raise ValueError("no approved unpaid bill")
            amount = -self.balances["payable"]
            if amount > self.balances["cash"]:
                raise ValueError("insufficient cash")
            self._post("payable", "cash", amount, "invoice")
            f["supplier_settled"] = True
        elif op == "dispatch":
            self._require("freight", "acceptance")
            if f["dispatched"] or f["freight_held"]:
                raise ValueError("freight already resolved")
            if not self.visible["freight"]["payload"]["released"]:
                f["freight_held"] = True
                return
            if self.inventory < s["ship_quantity"]:
                raise ValueError("insufficient physical inventory")
            self._post("cost_of_sales", "inventory", s["ship_quantity"] * s["unit_cost"], "freight")
            self.inventory -= s["ship_quantity"]
            f["dispatched"] = True
        elif op == "bill_customer":
            self._require("acceptance")
            if not f["dispatched"] or f["billed"]:
                raise ValueError("no accepted unbilled delivery")
            self._post(
                "receivable", "revenue", 2 * s["ship_quantity"] * s["unit_cost"], "acceptance"
            )
            self.collection_due = self.tick + s["collection_delay"]
            f["billed"] = True
        elif op == "collect_cash":
            if not f["billed"] or f["collected"] or self.tick < self.collection_due:
                raise ValueError("customer cash has not arrived")
            self._post("cash", "receivable", self.balances["receivable"], "customer_remittance")
            f["collected"] = True
        elif op == "recognize_service":
            self._require("service")
            if f["recognized"]:
                raise ValueError("service already recognized")
            service = self.visible["service"]["payload"]
            amount = (
                service["prepayment"] * service["earned_numerator"] // service["earned_denominator"]
            )
            self._post("deferred_revenue", "revenue", amount, "service")
            f["recognized"] = True
            self._emit_evidence(
                "PI-REVENUE-001",
                "service_revenue_recognition",
                {
                    "prepayment": service["prepayment"],
                    "earned_numerator": service["earned_numerator"],
                    "earned_denominator": service["earned_denominator"],
                    "recognized_amount": amount,
                },
            )
        elif op == "reconcile_bank":
            self._require("bank")
            if f["reconciled"]:
                raise ValueError("bank fee already recorded")
            self._post("bank_expense", "cash", self.visible["bank"]["payload"]["fee"], "bank")
            f["reconciled"] = True
            self._emit_evidence(
                "PI-RECON-001",
                "bank_reconciliation",
                {"fee": self.visible["bank"]["payload"]["fee"], "cash": self.balances["cash"]},
            )
        elif op == "close_period":
            if self.tick < s["period_end"] or not f["reconciled"]:
                raise ValueError("period is not ready to close")
            if self.spec["task"] == "company_close" and not all(
                self._goals().get(k, False) for k in TASKS["company_close"] if k != "closed"
            ):
                raise ValueError("company workflows remain unresolved")
            if f["closed"]:
                raise ValueError("period already closed")
            if not all(self.invariants().values()):
                raise ValueError("ledger invariant failure")
            f["closed"] = True
            self._emit_evidence(
                "PI-RECON-001",
                "period_close_package",
                {"journal_count": len(self.journals), "balances": dict(self.balances)},
            )
        elif op == "finish":
            self.terminated = True
        elif op != "wait":
            raise ValueError("unknown command")

    def _goals(self):
        f = self.flags
        return {
            **f,
            "bill_resolved": f["bill_approved"] or f["bill_held"],
            **{k: f[k] or f["freight_held"] for k in ("dispatched", "billed", "collected")},
        }

    def invariants(self):
        reconstructed = copy.deepcopy(self._opening)
        for j in self.journals:
            reconstructed[j["debit"]] += j["amount_minor"]
            reconstructed[j["credit"]] -= j["amount_minor"]
        return {
            "balanced": sum(self.balances.values()) == 0,
            "journal_reconciles": reconstructed == self.balances,
            "inventory_reconciles": self.balances["inventory"]
            == self.inventory * self.spec["unit_cost"],
            "nonnegative_assets": all(
                self.balances[k] >= 0 for k in ("cash", "inventory", "receivable")
            ),
            "unique_postings": len({j["id"] for j in self.journals}) == len(self.journals),
            "no_future_evidence": all(
                d["known_at"] <= self.tick and d["recorded_at"] <= self.tick
                for d in self.visible.values()
            ),
        }

    def grade(self):
        goals = self._goals()
        checks = self.invariants()
        # Independently recompute economic outcomes; flags alone cannot establish success.
        expected_grni = (
            -self.spec["purchase_quantity"] * self.spec["unit_cost"]
            if self.flags["bill_held"]
            else 0
        )
        if "supplier_settled" in TASKS[self.spec["task"]]:
            checks["supplier_accounting"] = (
                self.balances["payable"] == 0 and self.balances["goods_received"] == expected_grni
            )
        if "recognized" in TASKS[self.spec["task"]]:
            earned = self.spec["service_amount"] * self.spec["earned_numerator"] // 4
            checks["unearned_retained"] = (
                self.balances["deferred_revenue"] == -self.spec["service_amount"] + earned
            )
        if "collected" in TASKS[self.spec["task"]]:
            checks["cash_collected"] = self.balances["receivable"] == 0
        if "received" in TASKS[self.spec["task"]]:
            checks["goods_received_once"] = (
                sum(j["amount_minor"] for j in self.journals if j["source"] == "receipt")
                == self.spec["purchase_quantity"] * self.spec["unit_cost"]
            )
            checks["hold_supported"] = self.flags["bill_held"] == (
                self.spec["invoice_variance"] != 0
            )
        if "dispatched" in TASKS[self.spec["task"]]:
            checks["freight_disposition"] = self.flags["freight_held"] == (
                not self.spec["freight_clear"]
            )
            checks["freight_cost"] = sum(
                j["amount_minor"] for j in self.journals if j["source"] == "freight"
            ) == (
                self.spec["ship_quantity"] * self.spec["unit_cost"]
                if self.spec["freight_clear"]
                else 0
            )
        if "reconciled" in TASKS[self.spec["task"]]:
            checks["bank_fee"] = self.balances["bank_expense"] == self.spec["bank_fee"]
        task_goals = {k: goals[k] for k in TASKS[self.spec["task"]]}
        milestones_completed = sum(task_goals.values())
        milestones_total = len(task_goals)
        success = all(task_goals.values()) and all(checks.values())
        failure_codes: list[FailureCode] = []
        if not success:
            if self.budget_exhausted:
                failure_codes.append(FailureCode.ACTION_BUDGET_EXHAUSTED)
            if self.balances["cash"] < 0:
                failure_codes.append(FailureCode.LEGAL_BOOK_CASH_EXHAUSTED)
            if not all(checks.values()):
                failure_codes.append(FailureCode.INVARIANT_VIOLATION)
            if not all(task_goals.values()):
                failure_codes.append(FailureCode.MISSING_MILESTONE)
            if self.terminated and not self.budget_exhausted:
                failure_codes.append(FailureCode.PREMATURE_FINISH)
        completion_bonus = 2.0 if (self.terminated and success) else 0.0
        summary = build_grade_summary(
            success=success,
            failure_codes=failure_codes,
            milestones_completed=milestones_completed,
            milestones_total=milestones_total,
            budget_exhausted=self.budget_exhausted,
            completion_under_constraint=completion_bonus,
            economic_return=self.economic_return,
        )
        return {
            "success": success,
            "goals": task_goals,
            "invariants": checks,
            "elapsed_steps": self.tick,
            "invalid_actions": sum(e["result"]["info"]["invalid_action"] for e in self.events),
            **summary,
        }

    def step(self, action, role="controller"):
        if self.terminated:
            raise ValueError("episode has ended")
        if type(action) is not int or not 0 <= action < len(OPS):
            raise ValueError("invalid discrete command")
        observation = self.observation(role)
        op = OPS[action]
        previous_progress = sum(self._goals()[k] for k in TASKS[self.spec["task"]])
        error = None
        before = copy.deepcopy(
            (
                self.flags,
                self.balances,
                self.inventory,
                self.journals,
                self.emitted_evidence,
                self.collection_due,
                self.requested_at,
            )
        )
        try:
            if not observation["action_mask"][action]:
                raise ValueError("role cannot perform command")
            self._execute(op)
        except ValueError as exc:
            (
                self.flags,
                self.balances,
                self.inventory,
                self.journals,
                self.emitted_evidence,
                self.collection_due,
                self.requested_at,
            ) = before
            error = str(exc)
        self.tick += 1
        self._deliver()
        if not self.terminated and self.tick >= self.spec["horizon"]:
            self.terminated = True
            self.budget_exhausted = True
        reward = -0.01 if error is None else -0.15
        reward += 0.1 * (
            sum(self._goals()[k] for k in TASKS[self.spec["task"]]) - previous_progress
        )
        self.economic_return = round(self.economic_return + reward, 8)
        if self.terminated:
            grade = self.grade()
            if grade["success"]:
                reward += 2.0
            else:
                reward -= 2.0
                _, adj = cap_failed_reward(
                    self.total_reward + reward,
                    milestones_completed=grade["milestones_completed"],
                    milestones_total=grade["milestones_total"],
                    budget_exhausted=self.budget_exhausted,
                )
                reward = round(reward + adj, 8)
        self.total_reward = round(self.total_reward + reward, 8)
        result = {
            "observation": self.observation(role),
            "reward": reward,
            "terminated": self.terminated,
            "truncated": False,
            "info": {"invalid_action": error is not None, "reason": error},
        }
        event = {
            "action": action,
            "role": role,
            "result": copy.deepcopy(result),
            "parent_hash": self.head,
            "evidence": {k: digest(v) for k, v in observation["records"].items()},
            "emitted_evidence": [e["content_hash"] for e in self.emitted_evidence],
        }
        self.head = digest(event)
        self.events.append({**event, "hash": self.head})
        return result

    def export(self):
        value = {
            "manifest": self.manifest,
            "events": self.events,
            "head": self.head,
            "balances": self.balances,
            "journals": self.journals,
            "emitted_evidence": self.emitted_evidence,
            "grade": self.grade(),
            "total_reward": self.total_reward,
        }
        value = copy.deepcopy(value)
        return {**value, "sha256": digest(value)}


def replay_company(record):
    try:
        manifest = record["manifest"]
        if manifest["version"] != COMPANY_VERSION:
            raise ValueError("unsupported company version")
        s = manifest["scenario"]
        world = CompanyEpisode(
            s["seed"], s["split"], s["task"], edition=manifest["edition_overrides"]
        )
        if len(record["events"]) > world.spec["horizon"]:
            raise ValueError("too many events")
        for e in record["events"]:
            world.step(e["action"], e["role"])
        if digest(world.export()) != digest(record):
            raise ValueError("company replay mismatch")
        return world
    except (KeyError, TypeError) as exc:
        raise ValueError("invalid company record") from exc


def fork_company(record, step):
    if type(step) is not int or not 0 <= step <= len(record["events"]):
        raise ValueError("invalid fork point")
    replay_company(record)
    m = record["manifest"]
    s = m["scenario"]
    world = CompanyEpisode(s["seed"], s["split"], s["task"], edition=m["edition_overrides"])
    for event in record["events"][:step]:
        world.step(event["action"], event["role"])
    return world


def reference_action(obs):
    f, docs, task = obs["flags"], obs["records"], obs["task"]
    if not obs["features"][1]:
        return 0
    if len(docs) < len(DOCUMENTS):
        return OPS.index("wait")
    op = "finish"
    if task in {"procure_to_pay", "company_close"} and not f["supplier_settled"]:
        if not f["received"]:
            op = "receive_goods"
        elif not (f["bill_approved"] or f["bill_held"]):
            op = "approve_bill" if obs["features"][9] == 1 else "hold_bill"
        else:
            op = "pay_supplier"
    elif task in {"freight_to_cash", "company_close"} and not (f["collected"] or f["freight_held"]):
        if not f["dispatched"]:
            op = "dispatch"
        elif not f["billed"]:
            op = "bill_customer"
        else:
            op = "collect_cash" if obs["tick"] >= obs["collection_due"] else "wait"
    elif task in {"revenue_cutoff", "company_close"} and not f["recognized"]:
        op = "recognize_service"
    elif task in {"treasury_close", "company_close"}:
        if not f["reconciled"]:
            op = "reconcile_bank"
        elif not f["closed"]:
            op = "close_period" if obs["tick"] >= obs["period_end"] else "wait"
    return OPS.index(op)
