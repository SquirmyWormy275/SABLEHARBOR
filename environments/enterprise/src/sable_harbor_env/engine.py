"""A bounded, partially observed invoice-disposition world; all money is integer cents.

Fixtures are newly authored public SCENARIO examples, not company canon or private
answer keys. In-process access is for trusted research, not a secrecy boundary.
"""

from __future__ import annotations

import copy
import hashlib
import json
import random
from dataclasses import asdict, dataclass
from typing import Any

VERSION = "0.1.0"
ENVIRONMENT_ID = "SableHarbor/InvoiceReview-v0"
ACTIONS = (
    "request_purchase_order",
    "request_receipt",
    "request_payment",
    "wait",
    "approve",
    "reject_duplicate",
    "escalate",
)
RECORDS = ("purchase_order", "receipt", "payment")
SPLITS = ("train", "validation", "test", "stress")
MAX_STEPS = 12


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


@dataclass(frozen=True)
class Scenario:
    seed: int
    split: str
    quantity: int
    unit_price_minor: int
    ordered_unit_price_minor: int
    received_quantity: int
    already_paid: bool
    available_days: tuple[int, int, int]
    missing: tuple[str, ...]


def generate(seed: int, split: str) -> Scenario:
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("seed must be an integer from 0 through 2147483647")
    if split not in SPLITS:
        raise ValueError("unknown split")
    rng = random.Random(f"{ENVIRONMENT_ID}:{VERSION}:{split}:{seed}")
    quantity, price = rng.randint(2, 50), rng.randint(100, 50000)
    kind = rng.choice(("clean", "duplicate", "quantity", "price"))
    received = quantity - 1 if kind == "quantity" else quantity
    ordered_price = price + 100 if kind == "price" else price
    missing = ()
    days = tuple(rng.randint(1, 3) for _ in RECORDS)
    if split == "stress":
        days = tuple(rng.randint(2, 6) for _ in RECORDS)
        if rng.random() < 0.4:
            missing = (rng.choice(RECORDS),)
        if rng.random() < 0.4:
            received = quantity - 1
    return Scenario(
        seed, split, quantity, price, ordered_price, received, kind == "duplicate", days, missing
    )


class Episode:
    """Incremental world with delayed observations, bounded actions and replay."""

    def __init__(self, seed: int = 0, split: str = "train"):
        self.scenario = generate(seed, split)
        self.day = 0
        self.requested: set[str] = set()
        self.visible: dict[str, dict] = {}
        self.terminated = False
        self.truncated = False
        self.disposition = "pending"
        self.journals: list[dict] = []
        self.events: list[dict] = []
        self.total_reward = 0.0
        self.grade: dict | None = None
        self.manifest = {
            "environment_id": ENVIRONMENT_ID,
            "engine_version": VERSION,
            "generator_version": "invoice-world-1",
            "reward_version": "disposition-1",
            "scenario": asdict(self.scenario),
            "max_steps": MAX_STEPS,
            "classification": "PUBLIC_TRAINING_SCENARIO_NOT_COMPANY_CANON",
        }
        self.head = digest(self.manifest)

    def _deliver(self) -> None:
        s = self.scenario
        records = {
            "purchase_order": {
                "id": "PO-001",
                "quantity": s.quantity,
                "unit_price_minor": s.ordered_unit_price_minor,
            },
            "receipt": {"id": "RCPT-001", "quantity": s.received_quantity},
            "payment": {
                "id": "PAYMENT-SEARCH-001",
                "invoice_id": "INV-001",
                "settled_amount_minor": s.quantity * s.unit_price_minor if s.already_paid else 0,
                "population_complete": True,
            },
        }
        for name, day in zip(RECORDS, s.available_days, strict=True):
            if name in self.requested and self.day >= day:
                record = {"status": "unavailable", "id": f"MISSING-{name}"}
                if name not in s.missing:
                    record = {"status": "available", **records[name]}
                self.visible[name] = record

    def observation(self) -> dict:
        s = self.scenario
        po, receipt, payment = (self.visible.get(k, {}) for k in RECORDS)
        po_match = 1 if po.get("unit_price_minor") == s.unit_price_minor else 2
        receipt_match = 1 if receipt.get("quantity") == s.quantity else 2
        paid = 2 if payment.get("settled_amount_minor", 0) else 1
        features = [
            po_match if po.get("status") == "available" else 0,
            receipt_match if receipt.get("status") == "available" else 0,
            paid if payment.get("status") == "available" else 0,
            *[int(k in self.requested) for k in RECORDS],
            *[int(self.visible.get(k, {}).get("status") == "unavailable") for k in RECORDS],
            MAX_STEPS - self.day,
        ]
        return {
            "objective": "Review INV-001. Approve a supported unpaid invoice, reject a "
            "confirmed duplicate, or escalate a mismatch or unavailable evidence.",
            "day": self.day,
            "steps_remaining": MAX_STEPS - self.day,
            "invoice": {
                "id": "INV-001",
                "quantity": s.quantity,
                "unit_price_minor": s.unit_price_minor,
                "amount_minor": s.quantity * s.unit_price_minor,
                "currency": "USD",
            },
            "records": copy.deepcopy(self.visible),
            "pending_requests": sorted(self.requested - self.visible.keys()),
            "disposition": self.disposition,
            "features": features,
            # Masks depend only on observable workflow state, never hidden truth.
            "action_mask": [
                int(
                    not (self.terminated or self.truncated)
                    and (i >= 3 or RECORDS[i] not in self.requested)
                )
                for i in range(len(ACTIONS))
            ],
        }

    def _evaluate(self) -> dict:
        s = self.scenario
        mismatch = (
            s.received_quantity != s.quantity or s.ordered_unit_price_minor != s.unit_price_minor
        )
        expected = (
            "reject_duplicate"
            if s.already_paid and "payment" not in s.missing
            else ("escalate" if mismatch or s.missing else "approve")
        )
        f = self.observation()["features"]
        supported = {
            "approve": f[:3] == [1, 1, 1],
            "reject_duplicate": f[2] == 2,
            "escalate": (f[0] == 2 or f[1] == 2 or any(f[6:9])) and f[2] != 2,
        }.get(self.disposition, False)
        correct = self.disposition == expected
        return {
            "outcome_correct": correct,
            "evidence_supported": supported,
            "success": correct and supported,
            "expected_disposition": expected,
            "decision": self.disposition,
            "journal_balanced": all(
                sum(line["debit_minor"] - line["credit_minor"] for line in j["lines"]) == 0
                for j in self.journals
            ),
        }

    def step(self, action: int) -> dict:
        if self.terminated or self.truncated:
            raise ValueError("episode has ended")
        if type(action) is not int or not 0 <= action < len(ACTIONS):
            raise ValueError("unknown action")
        before = self.observation()
        invalid = not before["action_mask"][action]
        self.day += 1
        reward = -0.02
        if invalid:
            reward = -0.10
        elif action < 3:
            self.requested.add(RECORDS[action])
        # The decision is based on evidence visible BEFORE the action. Evidence
        # arriving during this tick cannot retroactively support a decision.
        elif action >= 4:
            self.disposition = ACTIONS[action]
            self.terminated = True
            self.grade = self._evaluate()
            reward += 1.0 if self.grade["success"] else -1.0
            if action == 4:
                amount = self.scenario.quantity * self.scenario.unit_price_minor
                self.journals.append(
                    {
                        "id": "REVIEW-POSTING-001",
                        "invoice_id": "INV-001",
                        "lines": [
                            {"account": "expense", "debit_minor": amount, "credit_minor": 0},
                            {
                                "account": "accounts_payable",
                                "debit_minor": 0,
                                "credit_minor": amount,
                            },
                        ],
                    }
                )
        if not self.terminated:
            self._deliver()
            if self.day >= MAX_STEPS:
                self.terminated = True
                self.grade = self._evaluate()
                reward -= 1.0
        self.total_reward = round(self.total_reward + reward, 8)
        result = {
            "observation": self.observation(),
            "reward": round(reward, 8),
            "terminated": self.terminated,
            "truncated": self.truncated,
            "info": {"invalid_action": invalid},
        }
        event = {
            "step": self.day,
            "action": action,
            "action_name": ACTIONS[action],
            "result": copy.deepcopy(result),
            "parent_hash": self.head,
        }
        self.head = digest(event)
        self.events.append({**event, "hash": self.head})
        return result

    def export(self) -> dict:
        """Evaluator export contains seed and latent state; never an agent observation."""
        value = {
            "manifest": copy.deepcopy(self.manifest),
            "events": copy.deepcopy(self.events),
            "head": self.head,
            "grade": copy.deepcopy(self.grade),
            "journals": copy.deepcopy(self.journals),
            "total_reward": self.total_reward,
        }
        return {**value, "sha256": digest(value)}


def replay(record: dict) -> Episode:
    """Regenerate and execute, checking every output, rather than trusting a hash alone."""
    try:
        m = record["manifest"]
        if m["engine_version"] != VERSION or m["environment_id"] != ENVIRONMENT_ID:
            raise ValueError("unsupported environment version")
        s = m["scenario"]
        episode = Episode(s["seed"], s["split"])
        events = record["events"]
        if not isinstance(events, list) or len(events) > MAX_STEPS:
            raise ValueError("invalid event count")
        for event in events:
            episode.step(event["action"])
        if digest(episode.export()) != digest(record):
            raise ValueError("replay differs from retained execution")
        return episode
    except (KeyError, TypeError) as exc:
        raise ValueError("invalid replay record") from exc
