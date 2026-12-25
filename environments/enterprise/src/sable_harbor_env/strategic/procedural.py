"""Deterministic procedural strategic scenario generator for UnifiedCompanyEnv.

Generates disjoint train / validation / test / stress / ood shared-company
scenarios with varying entity cash envelopes, capital/financing proposals,
covenant thresholds, payment lags, and exogenous shocks so RL policies must
reason over legal-book liquidity headroom rather than memorizing a single fixed
public scenario.
"""

from __future__ import annotations

import copy
import random
from datetime import date, timedelta
from typing import Any

from .. import whole_company as W
from ..engine import digest
from .example import example

PROCEDURAL_VERSION = "procedural-strategic-1"
VALID_SPLITS = ("train", "validation", "test", "stress", "ood")
VALID_DIFFICULTIES = ("standard", "stress", "ood")


def _month_add(year: int, month: int, delta: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta
    return total // 12, (total % 12) + 1


def _month_str(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def _day_in_month(year: int, month: int, day: int) -> str:
    return date(year, month, max(1, min(28, day))).isoformat()


def generate_strategic_scenario(
    seed: int,
    split: str = "train",
    *,
    periods: int = 4,
    difficulty: str = "standard",
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a valid unified-company scenario payload for ``(seed, split)``.

    Uses disjoint seed-salted RNG namespaces across splits and difficulties.
    """
    if type(seed) is not int or not 0 <= seed < 2**31:
        raise ValueError("seed must be an integer in [0, 2^31)")
    if split not in VALID_SPLITS:
        raise ValueError(f"split must be one of {VALID_SPLITS}")
    if type(periods) is not int or not 1 <= periods <= 12:
        raise ValueError("periods must be in 1..12")
    if difficulty not in VALID_DIFFICULTIES:
        raise ValueError(f"difficulty must be one of {VALID_DIFFICULTIES}")

    ov = dict(overrides or {})
    rng = random.Random(f"{PROCEDURAL_VERSION}:{split}:{difficulty}:{seed}")

    body = example()
    s = body["scenario"]
    basis = copy.deepcopy(s["opening"]["basis"])
    start_year, start_month = 2026, 6

    scenario_id = f"PROC-{split.upper()}-{difficulty.upper()}-{seed}"
    s["scenario_id"] = scenario_id
    s["seed"] = seed
    s["purpose"] = (
        f"Procedural synthetic shared-company scenario ({split}/{difficulty}, seed={seed}); "
        "not company history."
    )
    s["months"] = max(12, periods + 2)
    s["entities"] = [{"entity_id": b, "federal_taxpayer": False, "basis": basis} for b in W.BOOKS]

    # Disjoint cash envelopes per entity (USD, integer dollars -> exact cents).
    cash_lo, cash_hi = ov.get(
        "opening_cash_bounds",
        (600, 1400)
        if difficulty == "ood"
        else (800, 2200)
        if difficulty == "stress"
        else (900, 2800),
    )
    opening_cash = {}
    for book in W.BOOKS:
        lo = max(500, int(cash_lo))
        hi = max(lo + 100, int(cash_hi))
        amt = rng.randint(lo // 50, hi // 50) * 50
        opening_cash[book] = amt
    s["opening"]["balances"] = {
        b: {"CASH": str(opening_cash[b]), "PAID_IN_CAPITAL": str(-opening_cash[b])} for b in W.BOOKS
    }

    # Mapped operating lines with zero plan (operating journals replace plan flows).
    s["lines"] = [
        {
            "line_id": line.upper().replace("-", "_"),
            "entity_id": (
                "ARU"
                if line == "american-resource-utility"
                else "RWH"
                if line == "pale-sun"
                else "SHI"
            ),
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

    # Varying director commitment thresholds so governance varies across episodes.
    dir_cap = rng.choice((4000, 6000, 10000, 15000))
    for director in s.get("directors", []):
        for inc in director.get("incentives", []):
            for clause in inc.get("clauses", []):
                cmp_expr = clause.get("when", {}).get("cmp")
                if isinstance(cmp_expr, list) and len(cmp_expr) == 3:
                    cmp_expr[2] = dir_cap

    s["instruments"] = []
    s["events"] = []

    # Optional debt covenant floor on CONSOLIDATED_CASH.
    covenant_floor = ov.get("covenant_floor_usd")
    if covenant_floor is None and (difficulty in {"stress", "ood"} or rng.random() < 0.5):
        total_open = sum(opening_cash.values())
        ratio = 0.72 if difficulty == "ood" else 0.62 if difficulty == "stress" else 0.50
        covenant_floor = int((total_open * ratio) // 100) * 100

    if covenant_floor is not None and covenant_floor > 0:
        s["instruments"].append(
            {
                "instrument_id": f"FAC_{seed}",
                "borrower": "SHI",
                "kind": "TERM_LOAN",
                "lender": "SCENARIO_LENDER",
                "opening_principal": "0",
                "rate": "0.00",
                "day_count": "ACT/365",
                "interest_settlement": "MONTHLY",
                "principal_schedule": [],
                "maturity": "2028-06-30",
                "accrued_from": "2026-06-30",
                "covenants": [
                    {
                        "covenant_id": f"COV-CASH-{seed}",
                        "metric": "CONSOLIDATED_CASH",
                        "op": ">=",
                        "threshold": str(covenant_floor),
                        "frequency": "MONTHLY",
                        "basis": basis,
                    }
                ],
                "basis": basis,
            }
        )

    # Optional exogenous regulatory penalty shock (neutral driver, exact cash penalty).
    shock_prob = float(
        ov.get(
            "shock_probability",
            0.65 if difficulty == "ood" else 0.40 if difficulty == "stress" else 0.15,
        )
    )
    if periods >= 2 and rng.random() < shock_prob:
        shock_offset = rng.randint(1, max(1, periods - 1))
        sy, sm = _month_add(start_year, start_month, shock_offset)
        shock_amt = rng.randint(1, 3) * 100
        shock_date = _day_in_month(sy, sm, rng.randint(5, 18))
        rec_dt = (date.fromisoformat(shock_date) + timedelta(days=rng.randint(0, 5))).isoformat()
        target_line = rng.choice(
            ("FOUNDRY_FIELD", "AMERICAN_RESOURCE_UTILITY", "PALE_SUN", "ATLAS_MERIDIAN")
        )
        m_str = _month_str(sy, sm)
        s["events"].append(
            {
                "event_id": f"SHK-REG-{seed}-M{shock_offset}",
                "kind": "SHOCK_REGULATORY_ACTION",
                "effective_at": shock_date,
                "recorded_at": rec_dt,
                "rationale": f"Procedural regulatory penalty shock ({split}/{difficulty}).",
                "payload": {
                    "line_id": target_line,
                    "from": m_str,
                    "to": m_str,
                    "revenue_factor": "1",
                    "penalty": str(shock_amt),
                },
            }
        )

    # Build 2–4 candidate fork proposals: mix of affordable, borderline, and insolvent.
    n_proposals = rng.randint(2, 4)
    budget_lo, budget_hi = ov.get("proposal_budget_bounds", (400, 2600))
    lag_choices = tuple(ov.get("payment_lag_choices", (0, 1, 2)))
    forks: dict[str, list[dict[str, Any]]] = {}

    for idx in range(n_proposals):
        m_offset = min(periods, 1 + (idx % max(1, periods - 1)))
        py, pm = _month_add(start_year, start_month, m_offset)
        ay, am = _month_add(py, pm, 1 if m_offset < periods else 0)
        eff_date = _day_in_month(py, pm, rng.randint(8, 22))
        entity = rng.choice(("SHI", "ARU", "RWH"))
        ent_cash = opening_cash[entity]
        if idx == 0:
            budget = max(
                200, min(int(budget_hi), int(ent_cash * rng.uniform(0.25, 0.55)) // 50 * 50)
            )
        elif idx == 1:
            budget = max(
                int(budget_lo),
                min(int(budget_hi), int(ent_cash * rng.uniform(1.15, 1.85)) // 50 * 50),
            )
        else:
            budget = (
                rng.randint(max(200, int(budget_lo)) // 50, max(300, int(budget_hi)) // 50) * 50
            )
        lag = int(rng.choice(lag_choices))
        fork_name = f"PROC-CAP-{idx + 1}"
        forks[fork_name] = [
            {
                "event_id": f"A5-PROC-{seed}-{idx + 1}",
                "kind": "A5_CAPITAL_PROJECT",
                "effective_at": eff_date,
                "sponsor": "DIR-A",
                "rationale": (
                    f"Procedural capital proposal {idx + 1} on {entity} "
                    f"(budget={budget}, lag={lag}m)."
                ),
                "payload": {
                    "project_id": f"PRJ-PROC-{seed}-{idx + 1}",
                    "entity_id": entity,
                    "name": f"SCENARIO procedural project {idx + 1}",
                    "band": 2,
                    "case_complete": True,
                    "commitment_date": eff_date,
                    "phases": [
                        {
                            "phase_id": f"PH1-{idx + 1}",
                            "budget": str(budget),
                            "payment_lag_months": lag,
                            "schedule": {_month_str(ay, am): str(budget)},
                        }
                    ],
                },
            }
        ]

    body["forks"] = forks
    body["integration"] = {
        "version": 1,
        "operating_lines": {line: line.upper().replace("-", "_") for line in W.LINES},
        "units": "operating integer cents; strategic USD",
        "timing": "authored monthly decisions, then operating batch, then strategic close",
    }
    body["procedural_meta"] = {
        "generator": PROCEDURAL_VERSION,
        "seed": seed,
        "split": split,
        "periods": periods,
        "difficulty": difficulty,
        "covenant_floor_usd": covenant_floor,
        "proposal_count": n_proposals,
    }
    body["procedural_meta"]["scenario_sha256"] = digest(
        {"scenario": s, "forks": forks, "integration": body["integration"]}
    )
    return body
