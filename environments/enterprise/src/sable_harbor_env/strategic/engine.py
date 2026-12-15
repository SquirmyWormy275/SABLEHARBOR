"""Deterministic company-path engine (spec §1–§4).

Forward mechanics are the authored driver plans plus the declared rules in
the scenario. The engine never posts an amount that is not caused by a plan
driver, an instrument term, a control action, an injected shock or a stated
rule, and it never edits a closed period: corrections are new journals dated
when they are recorded.
"""

from __future__ import annotations

import copy
import hashlib
import json
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

from . import ledger as L
from .ledger import ZERO, Journal, Ledger, Line, cents
from .schema import Event, Scenario, ScenarioError, check_payload_namespaces, money

ENGINE_VERSION = "alexandria-company-paths/2"
BOUNDARY = (
    "SCENARIO — Alexandria Control company path. Not Sable Harbor canon. "
    "Management-accrual basis; no GAAP-compliance or audit claim."
)
CASH_ACCOUNTS = ("CASH",)


class CloseFailure(RuntimeError):
    def __init__(self, month, failures):
        super().__init__(f"CLOSE_FAILURE {month}: " + "; ".join(failures))
        self.month = month
        self.failures = failures


class Blocked(Exception):
    pass


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, default=_json_default
    ).encode()


def _json_default(v):
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (set, frozenset)):
        return sorted(v)
    raise TypeError(type(v))


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def D(v) -> Decimal:
    return money(v)


# --- mutable path state ------------------------------------------------------


@dataclass
class State:
    scenario: Scenario
    ledger: Ledger = field(default_factory=Ledger)
    month: str = ""
    seats: dict = field(default_factory=dict)
    directors: dict = field(default_factory=dict)
    units: dict = field(default_factory=dict)
    designations: list = field(default_factory=list)
    instruments: dict = field(default_factory=dict)
    lines: dict = field(default_factory=dict)
    intercompany: list = field(default_factory=list)
    depreciation: list = field(default_factory=list)
    projects: dict = field(default_factory=dict)
    estimates: dict = field(default_factory=dict)
    cases: dict = field(default_factory=dict)
    deficiencies: list = field(default_factory=list)
    obligations: dict = field(default_factory=dict)
    flags: dict = field(default_factory=dict)
    events: list = field(default_factory=list)
    board: list = field(default_factory=list)
    related_party: dict = field(default_factory=dict)
    scheduled: list = field(
        default_factory=list
    )  # future postings: (date, entity, lines, event, memo, extra)
    workforce: dict = field(default_factory=dict)
    auditor: dict = field(default_factory=dict)
    disclosures: list = field(default_factory=list)
    seat_status: dict = field(default_factory=dict)  # quarter -> seat -> record
    covenant_tests: list = field(default_factory=list)
    projection: bool = False
    seq: int = 0
    rng_state: Any = None

    def jid(self, prefix: str) -> str:
        self.seq += 1
        return f"{prefix}-{self.seq:06d}"


# --- construction ------------------------------------------------------------


def initial_state(s: Scenario) -> State:
    st = State(scenario=s)
    st.month = L.month_key(s.start)
    st.rng_state = random.Random(s.seed).getstate()
    for t in s.seats:
        st.seats[t.seat] = {
            "person": t.person,
            "start": t.start,
            "entity": t.entity_id,
            "status": "STABLE",
            "flags": [],
            "history": [],
            "fact_state": t.basis.fact_state,
        }
    for d in s.directors:
        st.directors[d.director_id] = d.model_dump(mode="json")
    for h in s.holders:
        st.units[h.holder_id] = h.units
    st.designations = [d.model_dump(mode="json") for d in s.designations]
    for i in s.instruments:
        st.instruments[i.instrument_id] = {
            "borrower": i.borrower,
            "kind": i.kind,
            "lender": i.lender,
            "principal": D(i.opening_principal),
            "rate": D(i.rate),
            "settlement": i.interest_settlement,
            "schedule": [(p.date, D(p.amount)) for p in i.principal_schedule],
            "maturity": i.maturity,
            "accrued_from": i.accrued_from,
            "exact_accrued": ZERO,
            "posted_accrued": ZERO,
            "covenants": [c.model_dump(mode="json") for c in i.covenants],
            "fact_state": i.basis.fact_state,
            "security": i.security,
        }
    for ln in s.lines:
        st.lines[ln.line_id] = {
            "entity": ln.entity_id,
            "status": ln.status,
            "plan": {p.month: (D(p.revenue), D(p.operating_cost), D(p.capex)) for p in ln.plan},
            "run_rate": (
                D(ln.run_rate_after.revenue),
                D(ln.run_rate_after.operating_cost),
                D(ln.run_rate_after.capex),
            )
            if ln.run_rate_after
            else None,
            "lag": ln.collection_lag_months,
            "multipliers": [],
            "wind_down": None,
            "extra_cost": [],
        }
    st.intercompany = [i.model_dump(mode="json") for i in s.intercompany]
    st.depreciation = [d.model_dump(mode="json") for d in s.depreciation]
    for w in s.workforce:
        st.workforce[f"{w.entity_id}/{w.function}"] = {
            "headcount": w.opening_headcount,
            "carry": "0",
            "hires": w.monthly_hires,
            "attrition": w.annual_attrition,
            "wage": w.average_quarterly_wage,
            "withholding": w.withholding_rate,
            "entity": w.entity_id,
            "function": w.function,
            "history": {},
        }
    st.auditor = {"name": "EXTERNAL AUDITOR (identity OPEN)", "since": None, "flags": []}
    _post_opening(st)
    _verify_opening(st)
    for ent, accts in s.opening.balances.items():
        for acct, amt in accts.items():
            if acct.startswith("ESTIMATE:"):
                st.estimates[acct.split(":", 1)[1]] = {
                    "entity": ent,
                    "balance": str(-D(amt)),
                    "kind": "OPENING_ESTIMATE",
                    "history": [
                        {
                            "date": s.opening.as_of.isoformat(),
                            "delta": str(-D(amt)),
                            "event_id": "OPENING-S0",
                        }
                    ],
                }
    _initial_obligations(st)
    cash = consolidated_cash(st)
    for iid, ins in st.instruments.items():
        for c in ins["covenants"]:
            st.covenant_tests.append(
                {
                    "month": st.month,
                    "covenant_id": c["covenant_id"],
                    "instrument_id": iid,
                    "metric": str(cash),
                    "threshold": c["threshold"],
                    "pass": cash >= D(c["threshold"]),
                    "headroom": str(cash - D(c["threshold"])),
                }
            )
    return st


def _post_opening(st: State) -> None:
    op = st.scenario.opening
    close_prev = op.as_of
    for q in op.reported_quarters:
        for ent, accts in sorted(q["entities"].items()):
            lines = []
            total = ZERO
            for acct, amt in sorted(accts.items()):
                a = D(amt)
                lines.append(Line(acct, a, ZERO) if a > 0 else Line(acct, ZERO, -a))
                total += a
            lines.append(
                Line("OPENING_EQUITY", ZERO, total)
                if total > 0
                else Line("OPENING_EQUITY", -total, ZERO)
            )
            st.ledger.post(
                Journal(
                    st.jid("OPEN"),
                    ent,
                    q["period"],
                    L.month_end(q["period"]),
                    date.fromisoformat(q["recorded_at"]),
                    "OPENING-S0",
                    tuple(lines),
                    memo=f"Opening reported {q['quarter']} results ({op.basis.fact_state})",
                )
            )
    for ent, accts in sorted(op.balances.items()):
        lines = []
        for acct, amt in sorted(accts.items()):
            a = D(amt)
            if a == 0:
                continue
            lines.append(Line(acct, a, ZERO) if a > 0 else Line(acct, ZERO, -a))
        st.ledger.post(
            Journal(
                st.jid("OPEN"),
                ent,
                L.month_key(op.as_of),
                op.as_of,
                close_prev,
                "OPENING-S0",
                tuple(lines),
                memo=f"Opening balance sheet at {op.as_of} ({op.basis.fact_state})",
            )
        )


def _verify_opening(st: State) -> None:
    for ent in {j.entity_id for j in st.ledger.journals}:
        bal = st.ledger.balances(entity=ent)
        if sum(bal.values(), ZERO) != 0:
            raise ScenarioError(f"OPENING: {ent} trial balance does not balance")
    for iid, ins in st.instruments.items():
        bal = st.ledger.balances(entity=ins["borrower"])
        if -bal.get(f"DEBT:{iid}", ZERO) != ins["principal"]:
            raise ScenarioError(f"OPENING: DEBT:{iid} balance differs from instrument principal")
        exact = (
            ins["principal"]
            * ins["rate"]
            * Decimal((st.scenario.start - ins["accrued_from"]).days)
            / Decimal(365)
        )
        ins["exact_accrued"] = exact
        ins["posted_accrued"] = cents(exact)
    for ent in {i["borrower"] for i in st.instruments.values()}:
        expected = sum(
            (i["posted_accrued"] for i in st.instruments.values() if i["borrower"] == ent), ZERO
        )
        actual = -st.ledger.balances(entity=ent).get("ACCRUED_INTEREST", ZERO)
        if actual != expected:
            raise ScenarioError(
                f"OPENING: {ent} ACCRUED_INTEREST {actual} != instrument accrual {expected}"
            )
    if sum(st.units.values()) != 100_000_000:
        raise ScenarioError("OPENING: units must total 100,000,000")


# --- helpers -----------------------------------------------------------------


def consolidated(st: State, *, through=None, since=None, known=None, period=None) -> dict:
    """Consolidated balances; intercompany accounts eliminate to zero."""
    bal = st.ledger.balances(through=through, since=since, known=known, period=period)
    return bal


def consolidated_cash(st: State, through=None, known=None) -> Decimal:
    return st.ledger.balances(through=through, known=known).get("CASH", ZERO)


def covenant_threshold(st: State) -> Decimal | None:
    ts = [
        D(c["threshold"])
        for i in st.instruments.values()
        for c in i["covenants"]
        if c["metric"] == "CONSOLIDATED_CASH" and i["principal"] > 0
    ]
    return max(ts) if ts else None


def close_date(st: State, key: str) -> date:
    return L.workday(key, st.scenario.policy.close_workday)


def latest_closed(st: State, on: date) -> str:
    key = L.month_key(on)
    k = L.next_month(key, -1)
    while close_date(st, k) > on:
        k = L.next_month(k, -1)
    return k


def fy_start(st: State, key: str) -> str:
    y, m = map(int, key.split("-"))
    fye = st.scenario.policy.fiscal_year_end_month
    start_month = fye % 12 + 1
    year = y if m >= start_month else y - 1
    if start_month == 1:
        year = y
    return f"{year:04d}-{start_month:02d}"


def log(
    st: State,
    event_id: str,
    when: date,
    kind: str,
    text: str,
    source: str,
    fact_state: str = "SCENARIO",
    recorded: date | None = None,
    **extra,
) -> None:
    if st.projection:
        return
    st.events.append(
        {
            "event_id": event_id,
            "date": when,
            "recorded_at": recorded or when,
            "kind": kind,
            "text": text,
            "source": source,
            "fact_state": fact_state,
            **extra,
        }
    )


def post(st: State, entity, period, when, event_id, lines, memo="", recorded=None, **extra):
    j = Journal(
        st.jid("J"),
        entity,
        period,
        when,
        recorded or when,
        event_id,
        tuple(lines),
        memo=memo,
        **extra,
    )
    return st.ledger.post(j)


def dr(acct, amt):
    return Line(acct, cents(Decimal(str(amt))), ZERO)


def cr(acct, amt):
    return Line(acct, ZERO, cents(Decimal(str(amt))))


def schedule(st: State, when: date, entity: str, lines, event_id: str, memo: str, **extra):
    st.scheduled.append(
        {
            "date": when,
            "entity": entity,
            "lines": lines,
            "event_id": event_id,
            "memo": memo,
            "extra": extra,
        }
    )


def _settle_driver(st: State, key, when, entity, lines, event_id, memo, **extra):
    """Settle zero-lag flows at this close; leave later authored dates scheduled."""
    if L.month_key(when) == key:
        post(
            st,
            entity,
            key,
            when,
            event_id,
            lines,
            memo,
            recorded=close_date(st, key),
            **extra,
        )
    else:
        schedule(st, when, entity, lines, event_id, memo, **extra)


def event_dispatch_date(event: Event) -> date:
    """Release supported late-known shocks at discovery without editing history.

    A delayed penalty can be appended to its original ledger period. Revisions
    of already-authored driver flows require separate correction journals; the
    kernel does not silently replace the original as-reported flows.
    """
    if (
        event.kind
        in {"SHOCK_REGULATORY_ACTION", "SHOCK_OPERATIONAL_DISRUPTION", "SHOCK_PRICE_PATH"}
        and event.recorded_at
        and event.recorded_at > event.effective_at
    ):
        if D(event.payload["revenue_factor"]) != 1 or D(
            event.payload.get("extra_monthly_cost", "0")
        ):
            raise ScenarioError(
                "DELAYED_DRIVER_REVISION: late-recorded revenue/cost changes require "
                "authored correction journals; only neutral-driver delayed penalties are supported"
            )
        return event.recorded_at
    return event.effective_at


# --- plan drivers ------------------------------------------------------------


def driver(st: State, line_id: str, key: str) -> tuple[Decimal, Decimal, Decimal]:
    ln = st.lines[line_id]
    if ln["status"] in ("CLOSED", "DIVESTED", "PLANNED"):
        return ZERO, ZERO, ZERO
    if ln["plan"] and key < min(ln["plan"]):
        return ZERO, ZERO, ZERO
    if key in ln["plan"]:
        r, c, x = ln["plan"][key]
    elif ln["run_rate"] is not None and key > max(ln["plan"]):
        r, c, x = ln["run_rate"]
    else:
        raise CloseFailure(key, [f"MISSING_STATE: no driver for {line_id} in {key}"])
    factor = Decimal(1)
    for m in ln["multipliers"]:
        if m["from"] <= key <= m["to"]:
            factor *= D(m["factor"])
    r = r * factor
    if ln["wind_down"]:
        wd = ln["wind_down"]
        if key >= wd["end"]:
            return ZERO, ZERO, ZERO
        if key >= wd["start"]:
            n = L.months_between(wd["start"], wd["end"])
            left = L.months_between(key, wd["end"])
            share = Decimal(left) / Decimal(n)
            r, c, x = r * share, c * share, ZERO
    for extra in ln["extra_cost"]:
        if extra["from"] <= key <= extra["to"]:
            c += D(extra["amount"])
    return cents(r), cents(c), cents(x)


# --- tick ---------------------------------------------------------------------


def tick(
    st: State,
    key: str,
    events: list[Event],
    snapshots: dict | None = None,
    *,
    skip_operating_lines: frozenset[str] = frozenset(),
) -> None:
    st.month = key
    start = L.month_end(L.next_month(key, -1)) + timedelta(days=1)
    end = L.month_end(key)
    closing = close_date(st, key)
    s = st.scenario

    # 1–2: canon events, then actions and shocks, released when knowable.
    dated = [(event_dispatch_date(e), e) for e in events]
    todays = sorted(
        ((on, e) for on, e in dated if start <= on <= end),
        key=lambda item: (item[0], 0 if item[1].kind == "CANON" else 1, item[1].event_id),
    )
    for _, e in todays:
        apply_event(st, e, snapshots)

    # scheduled postings with dates in this month (opening settlements, payables, accruals)
    due = [x for x in st.scheduled if start <= x["date"] <= end]
    st.scheduled = [x for x in st.scheduled if not (start <= x["date"] <= end)]
    for x in sorted(due, key=lambda x: (x["date"], x["event_id"], x["memo"])):
        post(st, x["entity"], key, x["date"], x["event_id"], x["lines"], x["memo"], **x["extra"])

    # 3: business-line drivers
    for line_id in sorted(st.lines):
        # Unified episodes supply independently balanced actual operating journals.
        # Omit only their explicitly mapped plan flows to prevent double counting.
        if line_id in skip_operating_lines:
            continue
        ln = st.lines[line_id]
        r, c, x = driver(st, line_id, key)
        ent = ln["entity"]
        ev = f"PLAN-{line_id}-{key}"
        if r:
            post(
                st,
                ent,
                key,
                end,
                ev,
                [dr("AR", r), cr(f"REVENUE:{line_id}", r)],
                "Billings at plan driver",
                recorded=closing,
            )
            _settle_driver(
                st,
                key,
                L.month_end(L.next_month(key, ln["lag"])),
                ent,
                [dr("CASH", r), cr("AR", r)],
                ev,
                f"Collection of {key} billings",
            )
        if c:
            post(
                st,
                ent,
                key,
                end,
                ev,
                [dr(f"OPEX:{line_id}", c), cr("CASH", c)],
                "Operating cost at plan driver",
                recorded=closing,
            )
        if x:
            post(
                st,
                ent,
                key,
                end,
                ev,
                [dr("PPE", x), cr("CASH", x)],
                "Maintenance capex at plan driver",
                recorded=closing,
            )
        if ln["status"] == "RAMPING" and r > 0:
            ln["status"] = "OPERATING"

    # intercompany recharges (eliminate in consolidation)
    for ic in st.intercompany:
        amt = D(ic["monthly_amount"])
        ev = f"IC-{ic['agreement_id']}-{key}"
        post(
            st,
            ic["provider"],
            key,
            end,
            ev,
            [dr("IC_RECEIVABLE", amt), cr("IC_REVENUE", amt)],
            f"Intercompany recharge {ic['agreement_id']}",
            recorded=closing,
            counterparty_entity=ic["recipient"],
        )
        post(
            st,
            ic["recipient"],
            key,
            end,
            ev,
            [dr("IC_EXPENSE", amt), cr("IC_PAYABLE", amt)],
            f"Intercompany recharge {ic['agreement_id']}",
            recorded=closing,
            counterparty_entity=ic["provider"],
        )
        settle = L.month_end(L.next_month(key, ic["settle_lag_months"]))
        _settle_driver(
            st,
            key,
            settle,
            ic["recipient"],
            [dr("IC_PAYABLE", amt), cr("CASH", amt)],
            ev,
            "Intercompany settlement",
            counterparty_entity=ic["provider"],
        )
        _settle_driver(
            st,
            key,
            settle,
            ic["provider"],
            [dr("CASH", amt), cr("IC_RECEIVABLE", amt)],
            ev,
            "Intercompany settlement",
            counterparty_entity=ic["recipient"],
        )

    for dep in st.depreciation:
        amt = D(dep["monthly_amount"])
        post(
            st,
            dep["entity_id"],
            key,
            end,
            f"DEP-{dep['entity_id']}-{key}",
            [dr("DEPRECIATION", amt), cr("ACCUM_DEP", amt)],
            "Depreciation",
            recorded=closing,
        )

    # 4: instruments
    for iid in sorted(st.instruments):
        run_instrument(st, iid, start, end, closing)

    # 5: capital projects
    for pid in sorted(st.projects):
        run_project(st, pid, key, end, closing)

    # litigation run-rate spend
    for cid in sorted(st.cases):
        case = st.cases[cid]
        if case["status"] == "OPEN" and D(case["monthly_spend"]) > 0:
            amt = D(case["monthly_spend"])
            post(
                st,
                case["entity"],
                key,
                end,
                case["event_id"],
                [dr("LEGAL_EXPENSE", amt), cr("CASH", amt)],
                f"Legal spend {cid}",
                recorded=closing,
            )

    # 6: workforce (aggregate)
    for k in sorted(st.workforce):
        w = st.workforce[k]
        exact = Decimal(w["headcount"]) * D(w["attrition"]) / Decimal(12) + D(w["carry"])
        leavers = int(exact.to_integral_value(rounding=ROUND_HALF_EVEN))
        w["carry"] = str(exact - leavers)
        w["headcount"] = w["headcount"] + w["hires"] - leavers
        w["history"][key] = {
            "hires": w["hires"],
            "departures": leavers,
            "headcount": w["headcount"],
        }

    # covenant tests
    cash = consolidated_cash(st, through=key)
    for iid, ins in st.instruments.items():
        for c in ins["covenants"]:
            if c["frequency"] == "MONTHLY" or L.is_quarter_end(key):
                if ins["principal"] <= 0:
                    continue
                ok = cash >= D(c["threshold"])
                st.covenant_tests.append(
                    {
                        "month": key,
                        "covenant_id": c["covenant_id"],
                        "instrument_id": iid,
                        "metric": str(cash),
                        "threshold": c["threshold"],
                        "pass": ok,
                        "headroom": str(cash - D(c["threshold"])),
                    }
                )
                if not ok:
                    st.flags["COVENANT_BREACH"] = key
                    log(
                        st,
                        f"BREACH-{c['covenant_id']}-{key}",
                        end,
                        "COVENANT_BREACH",
                        f"{c['covenant_id']} failed: cash {cash} < {c['threshold']}",
                        "RULE",
                    )

    if not st.projection:
        for d in st.deficiencies:
            target = d.get("remediation_target")
            if (
                d["status"] == "OPEN"
                and target
                and start <= date.fromisoformat(target) <= end
                and not d.get("remediation_blocked")
            ):
                d["status"] = "REMEDIATED"
                d["remediated"] = target
                log(
                    st,
                    f"{d['deficiency_id']}-REMEDIATED",
                    date.fromisoformat(target),
                    "DEFICIENCY_REMEDIATED",
                    f"{d['control']} {d['grade']} remediated on target (default-performance rule)",
                    "RULE",
                )
        perform_obligations(st, start, end)
        create_obligations(st, key)
        liquidity_watch(st, key, snapshots)
        if L.is_quarter_end(key):
            evaluate_seats(st, key)
        failures = invariants(st, key)
        if failures:
            raise CloseFailure(key, failures)


def run_instrument(st: State, iid: str, start: date, end: date, closing: date) -> None:
    ins = st.instruments[iid]
    ent = ins["borrower"]
    key = L.month_key(end)
    pays = sorted(p for p in ins["schedule"] if start <= p[0] <= end)
    cursor = max(ins.get("cursor", st.scenario.start), start - timedelta(days=1))
    targets = sorted({p[0] for p in pays} | {end})
    for t in targets:
        days = (t - cursor).days
        if days > 0:
            if ins["principal"] > 0:
                ins["exact_accrued"] += (
                    ins["principal"] * ins["rate"] * Decimal(days) / Decimal(365)
                )
            cursor = t
        target_posted = cents(ins["exact_accrued"])
        inc = target_posted - ins["posted_accrued"]
        if inc:
            post(
                st,
                ent,
                key,
                t,
                f"INT-{iid}-{key}",
                [dr("INTEREST_EXPENSE", inc), cr("ACCRUED_INTEREST", inc)],
                f"Interest accrual {iid} ACT/365",
                recorded=closing,
            )
            ins["posted_accrued"] = target_posted
        for pd, amt in pays:
            if pd == t:
                if ins["settlement"] == "WITH_PRINCIPAL" and ins["posted_accrued"]:
                    paid = ins["posted_accrued"]
                    post(
                        st,
                        ent,
                        key,
                        t,
                        f"PAY-{iid}-{pd}",
                        [dr("ACCRUED_INTEREST", paid), cr("CASH", paid)],
                        f"Interest settlement {iid} through {pd}",
                    )
                    ins["exact_accrued"] = ZERO
                    ins["posted_accrued"] = ZERO
                amt = min(amt, ins["principal"])
                if amt:
                    post(
                        st,
                        ent,
                        key,
                        t,
                        f"PAY-{iid}-{pd}",
                        [dr(f"DEBT:{iid}", amt), cr("CASH", amt)],
                        f"Scheduled principal {iid}",
                    )
                    ins["principal"] -= amt
                    log(
                        st,
                        f"PAY-{iid}-{pd}",
                        pd,
                        "SCHEDULED_PRINCIPAL",
                        f"{iid} principal ${amt:,.2f} paid; balance ${ins['principal']:,.2f}",
                        "SCENARIO performance of instrument terms",
                    )
    if ins["settlement"] == "MONTHLY" and ins["posted_accrued"]:
        paid = ins["posted_accrued"]
        post(
            st,
            ent,
            key,
            end,
            f"PAY-{iid}-{key}",
            [dr("ACCRUED_INTEREST", paid), cr("CASH", paid)],
            f"Monthly interest {iid}",
        )
        ins["exact_accrued"] = ZERO
        ins["posted_accrued"] = ZERO
    ins["cursor"] = cursor


def run_project(st: State, pid: str, key: str, end: date, closing: date) -> None:
    p = st.projects[pid]
    for ph in p["phases"]:
        if ph["status"] not in ("COMMITTED", "IN_PROGRESS"):
            continue
        amt = D(ph["schedule"].get(key, "0"))
        if amt:
            ph["status"] = "IN_PROGRESS"
            post(
                st,
                p["entity"],
                key,
                end,
                p["event_id"],
                [dr("CIP", amt), cr("AP", amt)],
                f"{pid}/{ph['phase_id']} incurred",
                recorded=closing,
            )
            ph["incurred"] = str(D(ph["incurred"]) + amt)
            pay = L.month_end(L.next_month(key, ph["payment_lag_months"]))
            schedule(
                st,
                pay,
                p["entity"],
                [dr("AP", amt), cr("CASH", amt)],
                p["event_id"],
                f"{pid}/{ph['phase_id']} vendor payment",
            )
        if D(ph["incurred"]) >= D(ph["budget"]) and ph["status"] == "IN_PROGRESS":
            ph["status"] = "COMPLETE"


# --- obligations -------------------------------------------------------------


def _due(st: State, rule, period: str) -> tuple[date | None, date | None, str]:
    qend = L.month_end(period)
    if rule.due_rule == "QUARTER_END_PLUS_45_NO_ADJUST":
        due = qend + timedelta(days=45)
        return due, L.last_business_day_on_or_before(due), "instrument (no business-day adjustment)"
    if rule.due_rule == "MONTH_AFTER_QUARTER_END_ROLL":
        due = L.month_end(L.next_month(period, 1))
        rolled = L.roll_forward(due)
        return rolled, rolled, "statute (IRC 7503 weekend/holiday rule)"
    if rule.due_rule == "OCT_15_ROLL":
        y = int(period.split("-")[0]) + 1
        rolled = L.roll_forward(date(y, 10, 15))
        return rolled, rolled, "statute (extended calendar-year corporate return)"
    if rule.due_rule == "QUARTER_END_PLUS_PACKAGE_DAYS":
        due = qend + timedelta(days=st.scenario.policy.package_due_days)
        return due, L.last_business_day_on_or_before(due), "company policy (SCENARIO)"
    if rule.due_rule == "CLOSE_DATE":
        d = close_date(st, period)
        return d, d, "close calendar"
    return None, None, "OPEN canon binding"


def _periods_for(rule, key: str) -> bool:
    if key < rule.first_period:
        return False
    m = int(key.split("-")[1])
    if rule.frequency == "MONTHLY":
        return True
    if rule.frequency == "QUARTERLY":
        return m % 3 == 0
    return m == 12


def _create(st: State, rule, period: str) -> None:
    for ent in rule.entities:
        oid = f"{rule.obligation_id}-{ent}-{period}"
        if oid in st.obligations:
            continue
        due, perform, basis = _due(st, rule, period)
        st.obligations[oid] = {
            "obligation_id": oid,
            "kind": rule.kind,
            "entity": ent,
            "period": period,
            "due": due,
            "perform_on": perform,
            "due_basis": basis,
            "status": "BLOCKED_OPEN_BINDING" if due is None else "SCHEDULED",
            "instrument_id": rule.instrument_id,
            "performed": None,
            "fact_state": rule.basis.fact_state,
        }


def _initial_obligations(st: State) -> None:
    key = L.month_key(st.scenario.start)
    for rule in st.scenario.obligations:
        k = rule.first_period
        while k <= key:
            if _periods_for(rule, k):
                _create(st, rule, k)
            k = L.next_month(k)


def create_obligations(st: State, key: str) -> None:
    for rule in st.scenario.obligations:
        if _periods_for(rule, key):
            _create(st, rule, key)
    if "LIQUIDITY_WATCH" in st.flags:
        oid = f"FI-LIQUIDITY-REPORT-SHI-{key}"
        st.obligations.setdefault(
            oid,
            {
                "obligation_id": oid,
                "kind": "FI_LIQUIDITY_REPORT",
                "entity": "SHI",
                "period": key,
                "due": close_date(st, key),
                "perform_on": close_date(st, key),
                "due_basis": "LIQUIDITY_WATCH rule",
                "status": "SCHEDULED",
                "instrument_id": None,
                "performed": None,
                "fact_state": "SCENARIO",
            },
        )


def perform_obligations(st: State, start: date, end: date) -> None:
    for oid in sorted(st.obligations):
        o = st.obligations[oid]
        if o["status"] == "SCHEDULED" and o["perform_on"] and start <= o["perform_on"] <= end:
            o["status"] = "PERFORMED"
            o["performed"] = o["perform_on"]
            log(
                st,
                f"OBL-{oid}",
                o["perform_on"],
                "OBLIGATION_PERFORMED",
                f"{o['kind']} {o['entity']} {o['period']} performed (due {o['due']}; {o['due_basis']})",
                "Default-performance rule",
            )


# --- projections and information sets ----------------------------------------


def projection_state(st: State) -> State:
    p = copy.deepcopy(st)
    p.projection = True
    p.events = []
    p.board = []
    # compress ledger to balances to keep projections cheap
    agg = Ledger()
    for ent in sorted({j.entity_id for j in st.ledger.journals}):
        bal = st.ledger.balances(entity=ent)
        lines = [
            Line(a, v, ZERO) if v > 0 else Line(a, ZERO, -v)
            for a, v in sorted(bal.items())
            if v and not L.is_income(a)
        ]
        income = sum((v for a, v in bal.items() if L.is_income(a)), ZERO)
        if income:
            lines.append(
                Line("OPENING_EQUITY", income, ZERO)
                if income > 0
                else Line("OPENING_EQUITY", ZERO, -income)
            )
        if lines:
            agg.post(
                Journal(
                    "PROJ-OPEN-" + ent,
                    ent,
                    st.month,
                    L.month_end(st.month),
                    L.month_end(st.month),
                    "PROJECTION",
                    tuple(lines),
                )
            )
    p.ledger = agg
    return p


def project_headroom(st: State, months: int, apply=None) -> dict:
    p = projection_state(st)
    if apply is not None:
        apply(p)
    thr = covenant_threshold(p)
    k = p.month
    lows = []
    for _ in range(months):
        k = L.next_month(k)
        tick(p, k, [])
        cash = consolidated_cash(p)
        lows.append((cash - (thr or ZERO), k, cash))
    low = min(lows, key=lambda x: (x[0], x[1]))
    return {
        "min_headroom": cents(low[0]),
        "month": low[1],
        "cash": cents(low[2]),
        "threshold": thr,
        "horizon_end": k,
    }


def _known_penalty_projection(st: State, base: State, known: date) -> State:
    """Overlay newly known penalty entries on a copy of the last closed state.

    Historical snapshots remain unchanged. Already recorded payments enter
    once; payments not yet recorded retain their exact authored future date.
    """
    prior = {e["event_id"] for e in base.events}
    released = {
        e["event_id"]
        for e in st.events
        if e["event_id"] not in prior
        and e["kind"]
        in {"SHOCK_REGULATORY_ACTION", "SHOCK_OPERATIONAL_DISRUPTION", "SHOCK_PRICE_PATH"}
        and e["date"] < e["recorded_at"] <= known
    }
    if not released:
        return base
    projected = copy.deepcopy(base)
    for j in st.ledger.journals:
        if j.event_id not in released:
            continue
        if j.recorded_at <= known:
            projected.ledger.post(j)
        else:
            schedule(
                projected,
                j.date,
                j.entity_id,
                list(j.lines),
                j.event_id,
                j.memo,
                recorded=j.recorded_at,
                original_period=j.original_period,
            )
    projected.scheduled.extend(
        copy.deepcopy([x for x in st.scheduled if x["event_id"] in released])
    )
    projected.seq = max(projected.seq, st.seq)
    return projected


def info_set(st: State, when: date, snapshots: dict | None, apply=None) -> dict:
    s = st.scenario
    closed = latest_closed(st, when)
    base_state = snapshots.get(closed) if snapshots else None
    if base_state is None:
        base_state = st
    base_state = _known_penalty_projection(st, base_state, when)
    horizon = s.policy.projection_months
    before = project_headroom(base_state, horizon)
    after = project_headroom(base_state, horizon, apply) if apply else before
    known = when
    q_months = []
    k = closed
    for _ in range(12):
        q_months.append(k)
        k = L.next_month(k, -1)
    ttm = st.ledger.balances(since=min(q_months), through=closed, known=known)
    ytd = st.ledger.balances(since=fy_start(st, closed), through=closed, known=known)
    plan = plan_ebitda(st, fy_start(st, closed), closed, None)
    return {
        "as_of": when,
        "latest_closed": closed,
        "info.projected_min_headroom_before": before["min_headroom"],
        "info.projected_min_headroom_after": after["min_headroom"],
        "projection_before": before,
        "projection_after": after,
        "info.ttm_adjusted_ebitda": cents(L.ebitda(_strip_ic(ttm))),
        "info.ytd_ebitda_variance": cents(L.ebitda(_strip_ic(ytd)) - plan),
        "info.open_significant_deficiencies": sum(
            1
            for d in st.deficiencies
            if d["status"] == "OPEN" and d["grade"] == "SIGNIFICANT_DEFICIENCY"
        ),
        "info.open_material_weaknesses": sum(
            1
            for d in st.deficiencies
            if d["status"] == "OPEN" and d["grade"] == "MATERIAL_WEAKNESS"
        ),
        "info.covenant_breach": "COVENANT_BREACH" in st.flags,
        "info.disclosure_gaps": 0,
    }


def _strip_ic(bal: dict) -> dict:
    return {k: v for k, v in bal.items() if not k.startswith(("IC_REVENUE", "IC_EXPENSE"))}


def plan_ebitda(st: State, since: str, through: str, entity: str | None) -> Decimal:
    total = ZERO
    for q in st.scenario.opening.reported_quarters:
        if since <= q["period"] <= through:
            plans = q.get("plan_ebitda", {})
            total += sum((D(v) for e, v in plans.items() if entity in (None, e)), ZERO)
    k = L.next_month(L.month_key(st.scenario.start))
    while k <= through:
        if k >= since:
            for line_id, ln in st.lines.items():
                if entity not in (None, ln["entity"]):
                    continue
                if k in ln["plan"]:
                    r, c, _ = ln["plan"][k]
                elif ln["run_rate"] is not None and ln["plan"] and k > max(ln["plan"]):
                    r, c, _ = ln["run_rate"]
                else:
                    continue
                total += r - c
            for ic in st.intercompany:
                if entity is not None:
                    if ic["provider"] == entity:
                        total += D(ic["monthly_amount"])
                    if ic["recipient"] == entity:
                        total -= D(ic["monthly_amount"])
        k = L.next_month(k)
    return total


# --- board ---------------------------------------------------------------------


def evaluate(pred: dict, ctx: dict) -> bool:
    ((key, arg),) = pred.items()
    if key == "const":
        return arg
    if key == "all":
        return all(evaluate(p, ctx) for p in arg)
    if key == "any":
        return any(evaluate(p, ctx) for p in arg)
    if key == "not":
        return not evaluate(arg, ctx)
    metric, op, value = arg
    if metric not in ctx:
        raise CloseFailure(
            st_month_unknown(ctx), [f"MISSING_STATE: metric {metric} not in information set"]
        )
    left = ctx[metric]
    if isinstance(left, Decimal) or isinstance(value, (int, float)) and not isinstance(value, bool):
        left, value = Decimal(str(left)), Decimal(str(value))
    return {
        "==": left == value,
        "!=": left != value,
        "<": left < value,
        "<=": left <= value,
        ">": left > value,
        ">=": left >= value,
    }[op]


def st_month_unknown(ctx):
    return str(ctx.get("latest_closed", "?"))


def _rationale(director: dict, matter_class: str) -> str:
    for inc in director["incentives"]:
        if inc["matter_class"] == matter_class:
            return inc["rationale"]
    return "no declared incentive"


def seat_occupant(st: State, seat_id: str, on: date) -> str | None:
    seat = st.seats[seat_id]
    for h in seat["history"]:
        if (h["start"] is None or h["start"] <= on) and on < h["end"]:
            return h["person"]
    if seat["start"] is None or seat["start"] <= on:
        return seat["person"]
    return None


def director_vote(director: dict, matter_class: str, ctx: dict) -> tuple[str, str | None]:
    for inc in director["incentives"]:
        if inc["matter_class"] != matter_class:
            continue
        for clause in inc["clauses"]:
            if evaluate(clause["when"], ctx):
                return clause["vote"], None
        return "ABSTAIN", "UNDECLARED_INCENTIVE"
    return "ABSTAIN", "UNDECLARED_INCENTIVE"


COMMITTEES = {
    "AC": "Audit & Compliance",
    "FI": "Finance & Investment",
    "TO": "Technology & Operations",
    "CHC": "Compensation & Human Capital",
    "GN": "Governance & Nominating",
}


def decide(st: State, e: Event, matter: dict, ctx: dict) -> dict:
    """Committee recommendation(s), then a board roll call; returns the record."""
    s = st.scenario
    recusals = set(matter.get("recused", []))
    committee_votes = {}
    for c in matter.get("route", []):
        members = [d for d in st.directors.values() if c in d["committees"]]
        votes = []
        for d in sorted(members, key=lambda d: d["director_id"]):
            if d["director_id"] in recusals:
                votes.append((d["director_id"], "RECUSED", None))
                continue
            v, note = director_vote(d, matter["class"], ctx)
            votes.append((d["director_id"], v, note))
        yes = sum(1 for v in votes if v[1] == "YES")
        no = sum(1 for v in votes if v[1] == "NO")
        rec = "YES" if yes > no else "NO" if no > yes else "SPLIT"
        committee_votes[c] = {"votes": votes, "recommendation": rec}
        ctx[f"committee.{c}.recommendation"] = rec
    absent = set(matter.get("absent", []))
    roll = []
    for d in sorted(st.directors.values(), key=lambda d: d["director_id"]):
        did = d["director_id"]
        if did in absent:
            roll.append({"director": did, "name": d["name"], "vote": "ABSENT"})
            continue
        if did in recusals:
            roll.append(
                {
                    "director": did,
                    "name": d["name"],
                    "vote": "RECUSED",
                    "reason": matter.get("recusal_reason", "conflict"),
                }
            )
            continue
        v, note = director_vote(d, matter["class"], ctx)
        entry = {"director": did, "name": d["name"], "vote": v}
        if note:
            entry["note"] = note
        roll.append(entry)
    in_office = len(st.directors)
    present = in_office - len(absent)
    quorum = present * 2 > in_office
    yes = sum(1 for r in roll if r["vote"] == "YES")
    no = sum(1 for r in roll if r["vote"] == "NO")
    legal = "PASSED" if quorum and yes > no else "FAILED"
    target = s.policy.support_target_band3 if matter["band"] == 3 else s.policy.support_target_band2
    support = "MET" if yes >= target else "BELOW_TARGET"
    if legal == "PASSED" and support == "BELOW_TARGET":
        legal_note = "PASSED_BELOW_SUPPORT_TARGET"
    else:
        legal_note = legal
    dissent = [r for r in roll if r["vote"] == "NO"]
    record = {
        "matter_id": e.event_id,
        "class": matter["class"],
        "band": matter["band"],
        "meeting_date": e.effective_at,
        "sponsor": e.sponsor,
        "route": matter.get("route", []),
        "committees": committee_votes,
        "roll_call": roll,
        "quorum": quorum,
        "votes_cast": yes + no,
        "yes": yes,
        "no": no,
        "abstain": sum(1 for r in roll if r["vote"] == "ABSTAIN"),
        "legal_result": legal,
        "result": legal_note,
        "support_target": target,
        "support_result": support,
        "information_set": {
            k: v
            for k, v in ctx.items()
            if k.startswith(
                ("info.", "matter.", "committee.", "latest_closed", "as_of", "projection_")
            )
        },
        "dissent": [
            {
                "director": r["director"],
                "reason": _rationale(st.directors[r["director"]], matter["class"]),
            }
            for r in dissent
        ],
        "summary": matter.get("summary", ""),
        "undeclared": [r["director"] for r in roll if r.get("note") == "UNDECLARED_INCENTIVE"],
        "fact_state": "SCENARIO",
    }
    if not st.projection:
        st.board.append(record)
        log(
            st,
            e.event_id,
            e.effective_at,
            "BOARD_DECISION",
            f"{matter['class']} {e.event_id}: {legal_note} {yes}–{no}–{record['abstain']}",
            "Control action",
            matter_class=matter["class"],
        )
    return record


# --- events ------------------------------------------------------------------


def apply_event(st: State, e: Event, snapshots) -> None:
    check_payload_namespaces(e.payload)
    dispatched = event_dispatch_date(e)
    if st.scenario.mode == "SEEDED" and e.probability is not None:
        rng = random.Random(f"{st.scenario.seed}:{e.event_id}")
        draw = Decimal(str(rng.random()))
        if draw >= D(e.probability):
            log(
                st,
                e.event_id,
                e.effective_at,
                "SHOCK_NOT_REALIZED",
                f"{e.kind} not realized (draw {draw:.6f} ≥ p {e.probability})",
                "SEEDED draw",
                recorded=max(dispatched, e.recorded_at or e.effective_at),
            )
            return
    handler = HANDLERS[e.kind]
    try:
        handler(st, e, snapshots)
    except Blocked as b:
        log(
            st,
            e.event_id,
            e.effective_at,
            "BLOCKED",
            f"{e.kind} blocked: {b}",
            "Control action",
            recorded=max(dispatched, e.recorded_at or e.effective_at),
        )


def _canon(st: State, e: Event, snapshots) -> None:
    p = e.payload
    for change in p.get("seat_changes", []):
        seat = st.seats[change["seat"]]
        seat["history"].append(
            {"person": seat["person"], "start": seat["start"], "end": e.effective_at}
        )
        seat["person"] = change["person"]
        seat["start"] = e.effective_at
        seat["fact_state"] = "LOCKED"
    for fact in p.get("instrument_facts", []):
        ins = st.instruments[fact["instrument_id"]]
        ins["security"] = fact.get("security", ins["security"])
    for d in p.get("designation_updates", []):
        match = [des for des in st.designations if des["holder_id"] == d["holder_id"]]
        if match:
            match[0]["threshold_units"] = d["threshold_units"]
            match[0]["effective_from"] = e.effective_at.isoformat()
        else:
            st.designations.append(
                {
                    "holder_id": d["holder_id"],
                    "director_id": d["director_id"],
                    "threshold_units": d["threshold_units"],
                    "effective_from": e.effective_at.isoformat(),
                    "basis": {
                        "fact_state": "LOCKED",
                        "rationale": p.get("source", "canon"),
                        "canon_fact": d.get("canon_fact"),
                    },
                }
            )
        _designation_check(st, e)
    log(
        st,
        e.event_id,
        e.effective_at,
        "CANON",
        p.get("text", e.rationale),
        p.get("source", "canon"),
        fact_state="LOCKED",
    )


def _ctx(st: State, e: Event, matter: dict, info: dict) -> dict:
    ctx = dict(info)
    ctx.update(
        {
            "matter.commitment_usd": D(matter.get("commitment", "0")),
            "matter.band": matter["band"],
            "matter.sponsor_is_ceo": e.sponsor == _ceo_director(st),
            "matter.customer_revenue_linked": bool(e.payload.get("customer_revenue_linked", False)),
            "matter.case_complete": bool(e.payload.get("case_complete", True)),
            "matter.band_correct": True,
            "matter.related_party": matter["class"] == "RELATED_PARTY",
            "committee.TO.operational_exposure": bool(e.payload.get("operational_exposure", False)),
        }
    )
    for c in COMMITTEES:
        ctx.setdefault(f"committee.{c}.recommendation", "NONE")
    return ctx


def _ceo_director(st: State) -> str | None:
    for d in st.directors.values():
        if d.get("is_ceo"):
            return d["director_id"]
    return None


def _govern(st, e, snapshots, matter, apply_fn):
    """Common pipeline: information set (with projection), vote, then consequences."""
    info = info_set(st, e.effective_at, snapshots, apply_fn) if not st.projection else {}
    ctx = _ctx(st, e, matter, info)
    if matter.get("requires_vote", True):
        record = decide(st, e, matter, ctx)
        if record["legal_result"] != "PASSED":
            return record, False
    else:
        record = None
    apply_fn(st)
    after = info.get("info.projected_min_headroom_after") if info else None
    if (
        D(matter.get("commitment", "0")) > 0
        and after is not None
        and after < D(st.scenario.policy.liquidity_watch_headroom)
        and not st.projection
    ):
        if "LIQUIDITY_WATCH" not in st.flags:
            st.flags["LIQUIDITY_WATCH"] = e.effective_at.isoformat()
            log(
                st,
                f"{e.event_id}-LIQUIDITY-WATCH",
                e.effective_at,
                "LIQUIDITY_WATCH",
                f"Projected minimum headroom after {e.event_id}: ${after:,.2f} (< ${D(st.scenario.policy.liquidity_watch_headroom):,.0f})",
                "RULE",
            )
    return record, True


def _a5_project(st: State, e: Event, snapshots) -> None:
    p = e.payload
    pid = p["project_id"]
    if pid in st.projects:
        raise Blocked(f"project {pid} already exists")
    phases = []
    for ph in p["phases"]:
        if sum((D(v) for v in ph["schedule"].values()), ZERO) != D(ph["budget"]):
            raise Blocked(f"phase {ph['phase_id']} schedule does not sum to budget")
        phases.append(ph)
    first = phases[0]

    def apply(target: State):
        target.projects[pid] = {
            "entity": p["entity_id"],
            "event_id": e.event_id,
            "name": p.get("name", pid),
            "approved": e.effective_at,
            "phases": [
                {
                    "phase_id": ph["phase_id"],
                    "budget": ph["budget"],
                    "schedule": ph["schedule"],
                    "payment_lag_months": ph.get("payment_lag_months", 1),
                    "gate": ph.get("gate"),
                    "incurred": "0",
                    "status": "COMMITTED" if i == 0 else "GATED",
                    "committed_on": p.get("commitment_date", e.effective_at.isoformat())
                    if i == 0
                    else None,
                }
                for i, ph in enumerate(phases)
            ],
            "capitalization": p.get("capitalization", "CIP; interest capitalization OPEN"),
            "fact_state": "SCENARIO",
        }

    matter = {
        "class": "CAPITAL_PROJECT",
        "band": p.get("band", 2),
        "route": ["FI"],
        "commitment": first["budget"],
        "summary": p.get("name", pid),
        "dissent_reason": "projected liquidity headroom below declared threshold",
    }
    record, passed = _govern(st, e, snapshots, matter, apply)
    if passed and not st.projection:
        log(
            st,
            f"{e.event_id}-COMMIT",
            date.fromisoformat(p.get("commitment_date", e.effective_at.isoformat())),
            "COMMITMENT",
            f"{pid}/{first['phase_id']} commitment ${D(first['budget']):,.2f}",
            "A5 consequence",
        )
        for ph in phases[1:]:
            gate = ph.get("gate") or {}
            info = info_set(
                st,
                e.effective_at,
                snapshots,
                lambda t, ph=ph: (apply(t), _activate_phase(t, pid, ph["phase_id"])),
            )
            need = D(gate.get("min_headroom", "0"))
            got = info["info.projected_min_headroom_after"]
            status = "GATED" if got < need else "ELIGIBLE_FOR_VOTE"
            for x in st.projects[pid]["phases"]:
                if x["phase_id"] == ph["phase_id"]:
                    x["status"] = status
                    x["gate_test"] = {
                        "projected_min_headroom": str(got),
                        "required": str(need),
                        "as_of": e.effective_at.isoformat(),
                    }
            log(
                st,
                f"{e.event_id}-{ph['phase_id']}-GATE",
                e.effective_at,
                "PHASE_GATE",
                f"{pid}/{ph['phase_id']} {status}: projected headroom ${got:,.2f} vs required ${need:,.2f}",
                "RULE",
            )


def _activate_phase(t: State, pid: str, phase_id: str) -> None:
    for x in t.projects[pid]["phases"]:
        if x["phase_id"] == phase_id:
            x["status"] = "COMMITTED"


def _a1_ceo(st: State, e: Event, snapshots) -> None:
    p = e.payload
    ceo_dir = _ceo_director(st)
    sep = D(p.get("separation_cost", "0"))
    ret = D(p.get("retention_grants", "0"))

    def apply(t: State):
        seat = t.seats["CEO"]
        seat["history"].append(
            {"person": seat["person"], "start": seat["start"], "end": e.effective_at}
        )
        seat["person"] = p.get("interim", t.seats["CFO"]["person"])
        seat["start"] = e.effective_at
        seat["status"] = "INTERIM"
        seat["flags"] = ["INTERIM"]
        if seat["person"] == t.seats["CFO"]["person"]:
            t.seats["CFO"]["flags"] = sorted(
                set(t.seats["CFO"]["flags"]) | {"DUAL_ROLE_INTERIM_CEO"}
            )
        k = L.month_key(e.effective_at)
        if sep:
            post(
                t,
                "SHI",
                k,
                e.effective_at,
                e.event_id,
                [dr("SEVERANCE_EXPENSE", sep), cr("ACCRUED_LIABILITIES", sep)],
                "CEO separation cost accrued",
            )
            pay = e.effective_at + timedelta(days=int(p.get("separation_payment_days", 30)))
            schedule(
                t,
                pay,
                "SHI",
                [dr("ACCRUED_LIABILITIES", sep), cr("CASH", sep)],
                e.event_id,
                "CEO separation payment",
            )
        if ret:
            months = int(p.get("retention_months", 12))
            per = cents(ret / months)
            for i in range(months):
                amt = per if i < months - 1 else ret - per * (months - 1)
                when = L.month_end(L.next_month(k, i))
                schedule(
                    t,
                    when,
                    "SHI",
                    [dr("COMPENSATION_EXPENSE", amt), cr("CASH", amt)],
                    e.event_id,
                    "Retention grant (other key seats)",
                )
        if p.get("successor"):
            start = L.month_end(L.next_month(k, int(p.get("search_months", 5))))
            t.scheduled.append(
                {
                    "date": start,
                    "entity": "SHI",
                    "lines": [],
                    "event_id": e.event_id,
                    "memo": "SEAT_SUCCESSION",
                    "extra": {},
                    "seat": "CEO",
                    "person": p["successor"],
                }
            )

    matter = {
        "class": "CEO_RETENTION",
        "band": 2,
        "route": ["CHC"],
        "recused": [ceo_dir] if ceo_dir else [],
        "recusal_reason": "CEO is the subject",
        "commitment": str(sep + ret),
        "summary": "Replace CEO",
        "dissent_reason": "declared incentive rule",
    }
    record, passed = _govern(st, e, snapshots, matter, apply)
    if passed and not st.projection:
        log(
            st,
            f"{e.event_id}-NOTE",
            e.effective_at,
            "GOVERNANCE_NOTE",
            "Removed CEO keeps units and board seat; only holders or the governing process change those.",
            "Spec §3 A1",
        )


def _a2_seat(st: State, e: Event, snapshots) -> None:
    p = e.payload
    seat_id = p["seat"]
    if seat_id not in ("CFO", "GC", "SUB_HEAD"):
        raise Blocked("A2 covers CFO, GC and SUB_HEAD")
    sep = D(p.get("separation_cost", "0"))
    search = D(p.get("search_cost", "0"))

    def apply(t: State):
        seat = t.seats[seat_id]
        seat["history"].append(
            {"person": seat["person"], "start": seat["start"], "end": e.effective_at}
        )
        seat["person"] = p.get("successor") or p.get("interim")
        seat["start"] = e.effective_at
        seat["status"] = "TRANSITION" if p.get("successor") else "INTERIM"
        k = L.month_key(e.effective_at)
        ent = seat["entity"]
        for amt, memo in ((sep, "separation"), (search, "search")):
            if amt:
                post(
                    t,
                    ent,
                    k,
                    e.effective_at,
                    e.event_id,
                    [
                        dr(
                            "SEVERANCE_EXPENSE" if memo == "separation" else "COMPENSATION_EXPENSE",
                            amt,
                        ),
                        cr("ACCRUED_LIABILITIES", amt),
                    ],
                    f"{seat_id} {memo} cost",
                )
                schedule(
                    t,
                    e.effective_at + timedelta(days=30),
                    ent,
                    [dr("ACCRUED_LIABILITIES", amt), cr("CASH", amt)],
                    e.event_id,
                    f"{seat_id} {memo} payment",
                )
        if seat_id == "CFO":
            fye = date(e.effective_at.year, t.scenario.policy.fiscal_year_end_month, 1)
            fye = L.month_end(L.month_key(fye))
            if (fye - e.effective_at).days <= 60:
                t.flags["NEW_CFO_CLOSE"] = L.month_key(fye)

    matter = {
        "class": "SENIOR_APPOINTMENT",
        "band": 2,
        "route": ["CHC"],
        "commitment": str(sep + search),
        "summary": f"Replace {seat_id}",
    }
    _govern(st, e, snapshots, matter, apply)


def _a3_open(st: State, e: Event, snapshots) -> None:
    p = e.payload
    lid = p["line_id"]
    if lid in st.lines:
        raise Blocked(f"line {lid} exists")
    if p["entity_id"] not in {x.entity_id for x in st.scenario.entities}:
        raise Blocked(
            "booking entity does not exist; a board-approved ENTITY_CHANGE must pass first"
        )
    startup = p.get("startup_capex", {})
    rr = p.get("run_rate_after")
    if rr is None:
        horizon = L.next_month(
            L.month_key(st.scenario.start),
            st.scenario.months + st.scenario.policy.projection_months,
        )
        if max(p["plan"]) < horizon:
            raise Blocked(
                "driver plan must cover the path and projection horizon or state run_rate_after"
            )

    def apply(t: State):
        t.lines[lid] = {
            "entity": p["entity_id"],
            "status": "RAMPING",
            "plan": {
                m: (
                    D(v.get("revenue", "0")),
                    D(v.get("operating_cost", "0")),
                    D(v.get("capex", "0")),
                )
                for m, v in p["plan"].items()
            },
            "run_rate": (
                D(rr.get("revenue", "0")),
                D(rr.get("operating_cost", "0")),
                D(rr.get("capex", "0")),
            )
            if rr
            else None,
            "lag": int(p.get("collection_lag_months", 1)),
            "multipliers": [],
            "wind_down": None,
            "extra_cost": [],
        }
        for m, amt in sorted(startup.items()):
            a = D(amt)
            t.scheduled.append(
                {
                    "date": L.month_end(m),
                    "entity": p["entity_id"],
                    "lines": [dr("CIP", a), cr("CASH", a)],
                    "event_id": e.event_id,
                    "memo": f"{lid} start-up capex",
                    "extra": {},
                }
            )

    commitment = sum((D(v) for v in startup.values()), ZERO)
    matter = {
        "class": "LINE_PORTFOLIO",
        "band": p.get("band", 2),
        "route": ["FI"],
        "commitment": str(commitment),
        "summary": f"Open {lid}",
    }
    _govern(st, e, snapshots, matter, apply)


def _a4_close(st: State, e: Event, snapshots) -> None:
    p = e.payload
    lid = p["line_id"]
    if lid not in st.lines:
        raise Blocked(f"unknown line {lid}")
    if "obligation_treatment" not in p:
        raise Blocked("treatment of surviving line obligations must be stated")
    sev = D(p.get("severance", "0"))
    term = D(p.get("termination_costs", "0"))
    notice = int(p.get("notice_days", 60))

    def apply(t: State):
        ln = t.lines[lid]
        start = L.month_key(e.effective_at + timedelta(days=notice))
        end = L.next_month(start, int(p.get("wind_down_months", 3)))
        ln["status"] = "WIND_DOWN"
        ln["wind_down"] = {"start": start, "end": end}
        ent = ln["entity"]
        k = L.month_key(e.effective_at)
        for amt, acct, memo in (
            (sev, "SEVERANCE_EXPENSE", "severance"),
            (term, "CLOSURE_COSTS", "contract termination"),
        ):
            if amt:
                post(
                    t,
                    ent,
                    k,
                    e.effective_at,
                    e.event_id,
                    [dr(acct, amt), cr("ACCRUED_LIABILITIES", amt)],
                    f"{lid} {memo} accrued",
                )
                schedule(
                    t,
                    L.month_end(start),
                    ent,
                    [dr("ACCRUED_LIABILITIES", amt), cr("CASH", amt)],
                    e.event_id,
                    f"{lid} {memo} paid",
                )
        for rev in p.get("estimate_revisions", []):
            _revise_estimate(
                t, rev["estimate_id"], ent, D(rev["delta"]), e, rev.get("account", "CLOSURE_COSTS")
            )
        t.scheduled.append(
            {
                "date": L.month_end(end),
                "entity": ent,
                "lines": [],
                "event_id": e.event_id,
                "memo": "LINE_CLOSED",
                "extra": {},
                "line": lid,
                "final": "DIVESTED" if p.get("divest") else "CLOSED",
            }
        )

    matter = {
        "class": "LINE_PORTFOLIO" if not p.get("divest") else "M&A_DIVESTITURE",
        "band": p.get("band", 2),
        "route": ["FI", "TO"] if p.get("physical") else ["FI"],
        "commitment": str(sev + term),
        "summary": f"Close {lid}",
    }
    _govern(st, e, snapshots, matter, apply)


def _revise_estimate(t: State, eid: str, ent: str, delta: Decimal, e: Event, account: str) -> None:
    est = t.estimates.setdefault(
        eid, {"entity": ent, "balance": "0", "history": [], "kind": "ESTIMATE"}
    )
    est["balance"] = str(D(est["balance"]) + delta)
    est["history"].append(
        {"date": e.effective_at.isoformat(), "delta": str(delta), "event_id": e.event_id}
    )
    k = L.month_key(e.effective_at)
    acct = f"ESTIMATE:{eid}"
    if delta > 0:
        post(
            t,
            ent,
            k,
            e.effective_at,
            e.event_id,
            [dr(account, delta), cr(acct, delta)],
            f"EstimateRevision {eid}",
        )
    elif delta < 0:
        post(
            t,
            ent,
            k,
            e.effective_at,
            e.event_id,
            [dr(acct, -delta), cr(account, -delta)],
            f"EstimateRevision {eid}",
        )


def _a6_financing(st: State, e: Event, snapshots) -> None:
    p = e.payload
    kind = p["kind"]
    k = L.month_key(e.effective_at)

    if kind in ("NEW_TERM_LOAN", "INCREMENTAL_DRAW"):
        amount = D(p["amount"])
        fee = D(p.get("fees", "0"))
        if kind == "INCREMENTAL_DRAW" and not p.get("lender_consent"):
            raise Blocked("incremental draw requires lender consent under the instrument")

        def apply(t: State):
            iid = p["instrument_id"]
            if kind == "NEW_TERM_LOAN":
                t.instruments[iid] = {
                    "borrower": p["borrower"],
                    "kind": "TERM_LOAN",
                    "lender": p["lender"],
                    "principal": ZERO,
                    "rate": D(p["rate"]),
                    "settlement": p.get("settlement", "MONTHLY"),
                    "schedule": [
                        (date.fromisoformat(x["date"]), D(x["amount"]))
                        for x in p.get("schedule", [])
                    ],
                    "maturity": date.fromisoformat(p["maturity"]),
                    "accrued_from": e.effective_at,
                    "exact_accrued": ZERO,
                    "posted_accrued": ZERO,
                    "cursor": e.effective_at,
                    "covenants": p.get("covenants", []),
                    "fact_state": "SCENARIO",
                    "security": p.get("security", ""),
                }
            ins = t.instruments[iid]
            _accrue_to(t, iid, e.effective_at)
            ins["principal"] += amount
            post(
                t,
                ins["borrower"],
                k,
                e.effective_at,
                e.event_id,
                [dr("CASH", amount), cr(f"DEBT:{iid}", amount)],
                f"{kind} {iid}",
            )
            if fee:
                post(
                    t,
                    ins["borrower"],
                    k,
                    e.effective_at,
                    e.event_id,
                    [dr("FINANCING_FEES", fee), cr("CASH", fee)],
                    f"{iid} fees and consent costs (expensed on management basis)",
                )

        commitment = "0"
    elif kind == "EQUITY_ISSUE":
        units = int(p["units"])
        price = D(p["consideration"])

        def apply(t: State):
            t.units[p["holder_id"]] = t.units.get(p["holder_id"], 0) + units
            post(
                t,
                "SHI",
                k,
                e.effective_at,
                e.event_id,
                [dr("CASH", price), cr("PAID_IN_CAPITAL", price)],
                f"Issue {units:,} units to {p['holder_id']}",
            )
            _designation_check(t, e)

        commitment = "0"
    elif kind == "DIVIDEND":
        per_unit = D(p["per_unit"])
        total = cents(per_unit * sum(st.units.values()))

        def apply(t: State):
            pay = date.fromisoformat(p.get("payment_date", e.effective_at.isoformat()))
            post(
                t,
                "SHI",
                k,
                e.effective_at,
                e.event_id,
                [dr("DISTRIBUTIONS", total), cr("DISTRIBUTIONS_PAYABLE", total)],
                "Distribution declared",
            )
            schedule(
                t,
                pay,
                "SHI",
                [dr("DISTRIBUTIONS_PAYABLE", total), cr("CASH", total)],
                e.event_id,
                "Distribution paid pro rata to units",
            )

        commitment = str(total)
        if not st.projection:
            proj = info_set(st, e.effective_at, snapshots, apply)
            if proj["info.projected_min_headroom_after"] < 0:
                raise Blocked("post-distribution projection fails the liquidity covenant")
    elif kind == "PREPAYMENT":
        amount = D(p["amount"])

        def apply(t: State):
            iid = p["instrument_id"]
            _accrue_to(t, iid, e.effective_at)
            ins = t.instruments[iid]
            amt = min(amount, ins["principal"])
            ins["principal"] -= amt
            post(
                t,
                ins["borrower"],
                k,
                e.effective_at,
                e.event_id,
                [dr(f"DEBT:{iid}", amt), cr("CASH", amt)],
                f"Voluntary prepayment {iid}",
            )

        commitment = str(amount)
    else:
        raise Blocked(f"unknown financing kind {kind}")

    matter = {
        "class": "FINANCING_RECAP_DIVIDEND",
        "band": p.get("band", 2),
        "route": ["FI"],
        "commitment": commitment,
        "summary": f"{kind}",
    }
    _govern(st, e, snapshots, matter, apply)


def _accrue_to(t: State, iid: str, when: date) -> None:
    ins = t.instruments[iid]
    cursor = ins.get("cursor", t.scenario.start)
    days = (when - cursor).days
    if days > 0 and ins["principal"] > 0:
        ins["exact_accrued"] += ins["principal"] * ins["rate"] * Decimal(days) / Decimal(365)
    if days > 0:
        ins["cursor"] = when


def _designation_check(t: State, e: Event) -> None:
    for des in t.designations:
        eligible = t.units.get(des["holder_id"], 0) >= des["threshold_units"]
        des["eligible"] = eligible
        if not eligible:
            log(
                t,
                f"{e.event_id}-DESIGNATION-{des['holder_id']}",
                e.effective_at,
                "DESIGNATION_LOST",
                f"{des['holder_id']} below {des['threshold_units']:,} units; designation entitlement ends",
                "RULE",
            )


def _a7_litigation(st: State, e: Event, snapshots) -> None:
    p = e.payload
    mode = p["mode"]
    cid = p["case_id"]
    k = L.month_key(e.effective_at)
    pol = st.scenario.policy
    if mode in ("LAUNCH", "DEFEND"):

        def apply(t: State):
            _open_case(t, e, p)

        matter = {
            "class": "LITIGATION",
            "band": 2,
            "route": ["AC"],
            "commitment": p.get("budget", "0"),
            "summary": f"Launch {cid}",
            "requires_vote": D(p.get("budget", "0")) >= D(st.scenario.materiality.overall),
        }
        _govern(st, e, snapshots, matter, apply)
    elif mode == "SETTLE":
        if cid not in st.cases:
            raise Blocked(f"unknown case {cid}")
        amount = D(p["settlement_amount"])

        def apply(t: State):
            case = t.cases[cid]
            ent = case["entity"]
            reserve = D(t.estimates.get(f"LIT-{cid}", {}).get("balance", "0"))
            pay = date.fromisoformat(p.get("payment_date", e.effective_at.isoformat()))
            lines = [cr("ACCRUED_LIABILITIES", amount)]
            if reserve:
                lines.insert(0, dr(f"ESTIMATE:LIT-{cid}", reserve))
                t.estimates[f"LIT-{cid}"]["balance"] = "0"
                t.estimates[f"LIT-{cid}"]["history"].append(
                    {
                        "date": e.effective_at.isoformat(),
                        "delta": str(-reserve),
                        "event_id": e.event_id,
                    }
                )
            diff = amount - reserve
            if diff > 0:
                lines.append(dr("LITIGATION_EXPENSE", diff))
            elif diff < 0:
                lines.append(cr("LITIGATION_EXPENSE", -diff))
            post(t, ent, k, e.effective_at, e.event_id, lines, f"Settlement {cid}")
            schedule(
                t,
                pay,
                ent,
                [dr("ACCRUED_LIABILITIES", amount), cr("CASH", amount)],
                e.event_id,
                f"Settlement payment {cid}",
            )
            rec = D(p.get("insurance_recovery", "0"))
            if rec and p.get("insurance_probable"):
                post(
                    t,
                    ent,
                    k,
                    e.effective_at,
                    e.event_id,
                    [dr("INSURANCE_RECEIVABLE", rec), cr("LITIGATION_EXPENSE", rec)],
                    f"Probable insurance recovery {cid}",
                )
            case["status"] = "SETTLED"

        matter = {
            "class": "LITIGATION",
            "band": 2,
            "route": ["AC"],
            "commitment": str(amount),
            "summary": f"Settle {cid}",
            "requires_vote": amount >= D(st.scenario.materiality.overall),
        }
        _govern(st, e, snapshots, matter, apply)
    else:
        raise Blocked(f"unknown litigation mode {mode}")


def _open_case(t: State, e: Event, p: dict) -> None:
    pol = t.scenario.policy
    cid = p["case_id"]
    ent = p["entity_id"]
    prob = D(p.get("p_loss", "0"))
    best = p.get("best_estimate")
    low = p.get("low_estimate")
    t.cases[cid] = {
        "entity": ent,
        "status": "OPEN",
        "monthly_spend": p.get("monthly_legal_spend", "0"),
        "event_id": e.event_id,
        "p_loss": str(prob),
        "claim": p.get("claim_amount"),
        "classification": None,
        "role": "PLAINTIFF" if p.get("mode") == "LAUNCH" else "DEFENDANT",
    }
    if t.cases[cid]["role"] == "DEFENDANT":
        if prob >= D(pol.probable_threshold) and (best or low):
            amt = D(best or low)
            t.cases[cid]["classification"] = "PROBABLE_ESTIMABLE_ACCRUED"
            _revise_estimate(t, f"LIT-{cid}", ent, amt, e, "LITIGATION_EXPENSE")
        elif prob >= D(pol.reasonably_possible_threshold):
            t.cases[cid]["classification"] = "REASONABLY_POSSIBLE_DISCLOSED"
            t.disclosures.append(
                {"case_id": cid, "date": e.effective_at.isoformat(), "claim": p.get("claim_amount")}
            )
        else:
            t.cases[cid]["classification"] = "REMOTE"


def _a8_board(st: State, e: Event, snapshots) -> None:
    p = e.payload
    kind = p["kind"]
    out_id = p.get("director_out")
    new = p.get("director_in")
    pol = st.scenario.policy
    if out_id and out_id not in st.directors:
        raise Blocked(f"{out_id} is not a sitting director")
    if kind == "DESIGNEE_REPLACEMENT":
        holder = p["designating_holder"]
        cur = st.directors[out_id]
        if cur.get("designating_holder") != holder:
            raise Blocked("a holder may replace only its own nominee")
        des = [d for d in st.designations if d["holder_id"] == holder]
        if not des or st.units.get(holder, 0) < des[0]["threshold_units"]:
            raise Blocked("holder is below its designation threshold")
    projected = dict(st.directors)
    chaired = []
    if out_id:
        chaired = projected[out_id].get("chairs", [])
        projected.pop(out_id)
    if new:
        projected[new["director_id"]] = new
    indep = sum(1 for d in projected.values() if d["seat_class"] == "INDEPENDENT")
    if indep < pol.min_independents:
        raise Blocked(f"independent directors would fall to {indep} (< {pol.min_independents})")
    for c in chaired:
        if not (new and c in new.get("chairs", [])) and c not in (
            p.get("chair_replacements") or {}
        ):
            raise Blocked(f"{c} chair leaves; a replacement chair must be named")
    if new and not new.get("incentives"):
        raise Blocked("new director needs declared incentives before sitting")

    def apply(t: State):
        if out_id:
            t.directors.pop(out_id)
        if new:
            t.directors[new["director_id"]] = new
        for c, did in sorted((p.get("chair_replacements") or {}).items()):
            if did in t.directors:
                t.directors[did]["chairs"] = sorted(set(t.directors[did].get("chairs", [])) | {c})
                t.directors[did]["committees"] = sorted(set(t.directors[did]["committees"]) | {c})

    matter = {
        "class": "BOARD_COMPOSITION",
        "band": 2,
        "route": ["GN"],
        "summary": f"{kind}",
        "requires_vote": kind != "DESIGNEE_REPLACEMENT",
    }
    _govern(st, e, snapshots, matter, apply)
    if not st.projection and kind == "DESIGNEE_REPLACEMENT":
        log(
            st,
            e.event_id,
            e.effective_at,
            "BOARD_CHANGE",
            f"{p['designating_holder']} replaced its nominee {out_id} by written notice",
            "A8 designation right",
        )


def _a9_auditor(st: State, e: Event, snapshots) -> None:
    p = e.payload
    pol = st.scenario.policy
    fye = L.month_end(f"{e.effective_at.year}-{pol.fiscal_year_end_month:02d}")
    if (fye - e.effective_at).days < pol.auditor_change_blackout_days and not p.get("forced"):
        raise Blocked(f"within {pol.auditor_change_blackout_days} days before year-end")
    fee = D(p.get("transition_fee", "0"))
    premium = D(p.get("first_year_premium", "0"))

    def apply(t: State):
        prev = t.auditor["name"]
        t.auditor = {
            "name": p["new_auditor"],
            "since": e.effective_at.isoformat(),
            "flags": ["PREDECESSOR_AUDITOR"],
            "predecessor": prev,
        }
        k = L.month_key(e.effective_at)
        total = fee + premium
        if total:
            post(
                t,
                "SHI",
                k,
                e.effective_at,
                e.event_id,
                [dr("AUDIT_FEES", total), cr("ACCRUED_LIABILITIES", total)],
                "Auditor transition fee and first-year premium",
            )
            schedule(
                t,
                e.effective_at + timedelta(days=60),
                "SHI",
                [dr("ACCRUED_LIABILITIES", total), cr("CASH", total)],
                e.event_id,
                "Auditor transition payment",
            )
        oid = f"AUDITOR-COMMUNICATIONS-{e.event_id}"
        t.obligations[oid] = {
            "obligation_id": oid,
            "kind": "AUDITOR_CHANGE_COMMUNICATIONS",
            "entity": "SHI",
            "period": k,
            "due": e.effective_at + timedelta(days=30),
            "perform_on": L.last_business_day_on_or_before(e.effective_at + timedelta(days=30)),
            "due_basis": "A9 consequence",
            "status": "SCHEDULED",
            "instrument_id": None,
            "performed": None,
            "fact_state": "SCENARIO",
        }

    matter = {
        "class": "AUDITOR_CHANGE",
        "band": 2,
        "route": ["AC"],
        "commitment": str(fee + premium),
        "summary": f"Change auditor to {p['new_auditor']}",
    }
    _govern(st, e, snapshots, matter, apply)


def _a10_rpt(st: State, e: Event, snapshots) -> None:
    p = e.payload
    if not str(p.get("arm_length_rationale", "")).strip():
        raise Blocked("related-party terms need a stated arm's-length rationale")
    conflicted = list(p.get("conflicted_directors", []))
    for d in st.directors.values():
        if p.get("counterparty_holder") and d.get("designating_holder") == p["counterparty_holder"]:
            conflicted.append(d["director_id"])
    conflicted = sorted(set(conflicted))
    amt = D(p["amount"])
    rid = p["rpt_id"]

    def apply(t: State):
        t.related_party[rid] = {
            "counterparty": p["counterparty"],
            "amount": str(amt),
            "recused": conflicted,
            "approved": e.effective_at.isoformat(),
            "event_id": e.event_id,
        }
        k = L.month_key(e.effective_at)
        acct = p.get("account", "RELATED_PARTY_EXPENSE")
        post(
            t,
            p["entity_id"],
            k,
            e.effective_at,
            e.event_id,
            [dr(acct, amt), cr("AP", amt)],
            f"Related-party transaction {rid} with {p['counterparty']}",
            related_party_id=rid,
        )
        schedule(
            t,
            e.effective_at + timedelta(days=30),
            p["entity_id"],
            [dr("AP", amt), cr("CASH", amt)],
            e.event_id,
            f"Related-party payment {rid}",
            related_party_id=rid,
        )
        t.disclosures.append(
            {
                "rpt_id": rid,
                "counterparty": p["counterparty"],
                "amount": str(amt),
                "date": e.effective_at.isoformat(),
            }
        )

    matter = {
        "class": "RELATED_PARTY",
        "band": 2,
        "route": ["AC"],
        "recused": conflicted,
        "recusal_reason": "related-party conflict",
        "commitment": str(amt),
        "summary": f"RPT {rid}",
    }
    _govern(st, e, snapshots, matter, apply)


# --- shocks ------------------------------------------------------------------


def _misstatement(st: State, e: Event, snapshots) -> None:
    p = e.payload
    s = st.scenario
    amt = D(p["amount"])
    orig = p["original_period"]
    correct = p.get("correct_period")
    mat = s.materiality
    same_year = correct is not None and fy_start(st, orig) == fy_start(st, correct)
    annual_effect = ZERO if same_year else amt
    flags = list(p.get("qualitative_flags", []))
    if annual_effect >= D(mat.overall):
        cls = "RESTATEMENT"
    elif amt >= D(mat.clearly_trivial) and (flags or amt >= D(mat.performance)):
        cls = "REVISION"
    else:
        cls = "IMMATERIAL_CURRENT_PERIOD"
    ent = p["entity_id"]
    dr_acct, cr_acct = p["original_debit"], p["original_credit"]
    when = e.effective_at
    cur = L.month_key(when)
    if cls == "IMMATERIAL_CURRENT_PERIOD":
        post(
            st,
            ent,
            cur,
            when,
            e.event_id,
            [dr(cr_acct, amt), cr(dr_acct, amt)],
            f"Out-of-period correction of {orig}",
            original_period=orig,
        )
    else:
        post(
            st,
            ent,
            orig,
            when,
            e.event_id,
            [dr(cr_acct, amt), cr(dr_acct, amt)],
            f"{cls}: reverse {orig} recognition",
            original_period=orig,
        )
    if correct:
        post(
            st,
            ent,
            max(correct, cur) if cls == "IMMATERIAL_CURRENT_PERIOD" else correct,
            when,
            e.event_id,
            [dr(dr_acct, amt), cr(cr_acct, amt)],
            f"Recognize in {correct} (correct period)",
            original_period=orig,
        )
    ctrl = p.get("control", {})
    if ctrl.get("reasonably_possible_material"):
        grade = "MATERIAL_WEAKNESS"
    elif amt >= D(mat.clearly_trivial) and (amt >= D(mat.performance) or flags):
        grade = "SIGNIFICANT_DEFICIENCY"
    else:
        grade = "DEFICIENCY"
    meetings = sorted(d for d in s.policy.committee_meetings.get("AC", []) if d >= when)
    report = meetings[0] if meetings else None
    st.deficiencies.append(
        {
            "deficiency_id": f"DEF-{e.event_id}",
            "grade": grade,
            "status": "OPEN",
            "owner_seat": ctrl.get("owner_seat", "CFO"),
            "opened": when.isoformat(),
            "event_id": e.event_id,
            "control": ctrl.get("name", "control"),
            "reported_to_ac": report.isoformat() if report else None,
            "remediation_target": ctrl.get("remediation_target"),
            "remediation_blocked": bool(ctrl.get("remediation_fails", False)),
            "quarters_open": 0,
        }
    )
    st.flags.setdefault("REVISIONS", [])
    st.flags["REVISIONS"].append(
        {
            "event_id": e.event_id,
            "classification": cls,
            "amount": str(amt),
            "original_period": orig,
            "correct_period": correct,
            "annual_effect": str(annual_effect),
            "flags": flags,
            "discovered": when.isoformat(),
        }
    )
    affected = covenant_retest(st, orig, when)
    log(
        st,
        e.event_id,
        when,
        "MISSTATEMENT",
        f"{p.get('description', 'Misstatement')} ${amt:,.2f}: {cls}; control {grade}; covenant re-test {affected}",
        "Injected shock",
    )
    if report:
        oid = f"AC-DEFICIENCY-REPORT-{e.event_id}"
        st.obligations[oid] = {
            "obligation_id": oid,
            "kind": "AC_DEFICIENCY_REPORT",
            "entity": "SHI",
            "period": cur,
            "due": report,
            "perform_on": report,
            "due_basis": "next A&C meeting",
            "status": "SCHEDULED",
            "instrument_id": None,
            "performed": None,
            "fact_state": "SCENARIO",
        }


def covenant_retest(st: State, period: str, known: date) -> str:
    cash = consolidated_cash(st, through=period, known=known)
    results = []
    for iid, ins in st.instruments.items():
        for c in ins["covenants"]:
            ok = cash >= D(c["threshold"])
            results.append(f"{c['covenant_id']} {'PASS' if ok else 'BREACH_DISCOVERED'}")
            if not ok:
                st.flags["COVENANT_BREACH"] = period
    return ", ".join(results) or "no covenants"


def _litigation_filed(st: State, e: Event, snapshots) -> None:
    p = dict(e.payload)
    p["mode"] = "DEFEND"
    _open_case(st, e, p)
    log(
        st,
        e.event_id,
        e.effective_at,
        "LITIGATION_FILED",
        f"{p['case_id']} filed against {p['entity_id']}: {st.cases[p['case_id']]['classification']}",
        "Injected shock",
    )


def _multiplier_shock(st: State, e: Event, snapshots) -> None:
    p = e.payload
    when = event_dispatch_date(e)
    lid = p["line_id"]
    if lid not in st.lines:
        raise Blocked(f"unknown line {lid}")
    if when == e.effective_at:
        st.lines[lid]["multipliers"].append(
            {
                "from": p["from"],
                "to": p["to"],
                "factor": p["revenue_factor"],
                "event_id": e.event_id,
            }
        )
    if D(p.get("extra_monthly_cost", "0")):
        st.lines[lid]["extra_cost"].append(
            {"from": p["from"], "to": p["to"], "amount": p["extra_monthly_cost"]}
        )
    if D(p.get("penalty", "0")):
        amt = D(p["penalty"])
        ent = st.lines[lid]["entity"]
        k = L.month_key(e.effective_at)
        post(
            st,
            ent,
            k,
            when,
            e.event_id,
            [dr("REGULATORY_PENALTY", amt), cr("ACCRUED_LIABILITIES", amt)],
            "Regulatory penalty assessed",
            recorded=when,
            original_period=k if when > close_date(st, k) else None,
        )
        due = e.effective_at + timedelta(days=int(p.get("penalty_days", 30)))
        payment = [dr("ACCRUED_LIABILITIES", amt), cr("CASH", amt)]
        if due < when:
            # An already-due payment is a new journal in its original period,
            # not a scheduled item in a month the tick will never visit again.
            payment_period = L.month_key(due)
            post(
                st,
                ent,
                payment_period,
                when,
                e.event_id,
                payment,
                "Regulatory penalty paid",
                recorded=when,
                original_period=payment_period if when > close_date(st, payment_period) else None,
            )
        else:
            schedule(st, due, ent, payment, e.event_id, "Regulatory penalty paid")
    log(
        st,
        e.event_id,
        e.effective_at,
        e.kind,
        f"{lid} revenue ×{p['revenue_factor']} {p['from']}–{p['to']}",
        "Injected shock",
        recorded=e.recorded_at,
    )


def _seat_departure(st: State, e: Event, snapshots) -> None:
    p = e.payload
    seat = st.seats[p["seat"]]
    seat["history"].append(
        {"person": seat["person"], "start": seat["start"], "end": e.effective_at}
    )
    seat["person"] = p.get("interim")
    seat["start"] = e.effective_at
    seat["status"] = "INTERIM" if p.get("interim") else "VACANT"
    log(
        st,
        e.event_id,
        e.effective_at,
        "KEY_SEAT_DEPARTURE",
        f"{p['seat']} departure; {seat['status']}",
        "Injected shock",
    )


HANDLERS = {
    "CANON": _canon,
    "A1_REPLACE_CEO": _a1_ceo,
    "A2_REPLACE_SEAT": _a2_seat,
    "A3_OPEN_LINE": _a3_open,
    "A4_CLOSE_LINE": _a4_close,
    "A5_CAPITAL_PROJECT": _a5_project,
    "A6_FINANCING": _a6_financing,
    "A7_LITIGATION": _a7_litigation,
    "A8_BOARD_CHANGE": _a8_board,
    "A9_AUDITOR_CHANGE": _a9_auditor,
    "A10_RELATED_PARTY": _a10_rpt,
    "SHOCK_MISSTATEMENT": _misstatement,
    "SHOCK_LITIGATION_FILED": _litigation_filed,
    "SHOCK_REGULATORY_ACTION": _multiplier_shock,
    "SHOCK_OPERATIONAL_DISRUPTION": _multiplier_shock,
    "SHOCK_PRICE_PATH": _multiplier_shock,
    "SHOCK_KEY_SEAT_DEPARTURE": _seat_departure,
}


# --- seats and liquidity -----------------------------------------------------


def evaluate_seats(st: State, key: str) -> None:
    s = st.scenario
    pol = s.policy
    qend = L.month_end(key)
    known = close_date(st, key)
    since = fy_start(st, key)
    q = L.quarter_of(key)
    prev = st.seat_status.get(_prev_quarter(st, q), {})
    out = {}
    for d in st.deficiencies:
        if d["status"] == "OPEN":
            d["quarters_open"] += 1
    for seat_id, seat in st.seats.items():
        rules = []
        status = "STABLE"
        if seat["person"] is None and seat["status"] == "VACANT":
            status = "VACANT"
        elif seat["status"] == "INTERIM":
            status = "INTERIM"
        else:
            if seat["start"] is not None and (qend - seat["start"]).days < 180:
                status, rules = "TRANSITION", ["tenure < 180 days"]
            entity = (
                None if seat_id in ("CEO",) else seat["entity"] if seat_id == "SUB_HEAD" else "NONE"
            )
            if entity != "NONE":
                bal = st.ledger.balances(
                    since=since, through=key, known=known, **({"entity": entity} if entity else {})
                )
                actual = L.ebitda(_strip_ic(bal) if entity is None else bal)
                plan = plan_ebitda(st, since, key, entity)
                miss = plan - actual
                if miss > abs(plan) * D(pol.seat_watch_ebitda_pct) and miss > D(
                    pol.seat_watch_ebitda_abs
                ):
                    status, rules = "WATCH", rules + [f"YTD EBITDA miss {cents(miss)}"]
                rules.append(f"YTD EBITDA {cents(actual)} vs plan {cents(plan)}")
            if any(
                d["status"] == "OPEN"
                and d["owner_seat"] == seat_id
                and d["grade"] == "SIGNIFICANT_DEFICIENCY"
                and d["quarters_open"] > 2
                for d in st.deficiencies
            ):
                status, rules = "WATCH", rules + ["significant deficiency open > 2 quarters"]
            if any(
                d["status"] == "OPEN"
                and d["grade"] == "MATERIAL_WEAKNESS"
                and d["owner_seat"] in (seat_id,)
                for d in st.deficiencies
            ):
                status, rules = "AT_RISK", rules + ["material weakness"]
            if status == "WATCH" and prev.get(seat_id, {}).get("status") in ("WATCH", "AT_RISK"):
                status, rules = (
                    "AT_RISK",
                    rules + ["WATCH condition persists from prior quarter-end"],
                )
            if "COVENANT_BREACH" in st.flags and seat_id in ("CEO", "CFO"):
                status, rules = "AT_RISK", rules + ["covenant breach without cure"]
        seat["status"] = status if status not in ("INTERIM", "VACANT") else seat["status"]
        out[seat_id] = {
            "person": seat["person"],
            "start": seat["start"],
            "status": status,
            "rules": rules,
            "flags": list(seat["flags"]),
            "fact_state": seat["fact_state"],
        }
    st.seat_status[q] = out
    if s.mode == "SEEDED":
        for hz in pol.hazards:
            st_ = out[hz.seat]["status"]
            mult = (
                D(hz.at_risk_multiplier)
                if st_ == "AT_RISK"
                else D(hz.watch_multiplier)
                if st_ == "WATCH"
                else Decimal(1)
            )
            annual = min(D(hz.annual) * mult, Decimal("0.99"))
            pq = 1 - (1 - float(annual)) ** 0.25
            rng = random.Random(f"{s.seed}:{hz.seat}:{q}")
            if rng.random() < pq:
                ev = Event(
                    event_id=f"HAZARD-{hz.seat}-{q}",
                    kind="SHOCK_KEY_SEAT_DEPARTURE",
                    effective_at=qend,
                    payload={"seat": hz.seat, "interim": None},
                    rationale="SEEDED hazard draw (undefended multiplier, spec §6.1)",
                )
                _seat_departure(st, ev, None)


def _prev_quarter(st, q):
    y, n = q.split("-Q")
    y, n = int(y), int(n)
    return f"{y - 1}-Q4" if n == 1 else f"{y}-Q{n - 1}"


def liquidity_watch(st: State, key: str, snapshots) -> None:
    pol = st.scenario.policy
    if not L.is_quarter_end(key):
        return
    proj = project_headroom(st, pol.projection_months)
    st.flags.setdefault("PROJECTIONS", {})[key] = {
        k: str(v) if isinstance(v, Decimal) else v for k, v in proj.items()
    }
    if proj["min_headroom"] < D(pol.liquidity_watch_headroom) and "LIQUIDITY_WATCH" not in st.flags:
        st.flags["LIQUIDITY_WATCH"] = L.month_end(key).isoformat()
        log(
            st,
            f"LIQUIDITY-WATCH-{key}",
            L.month_end(key),
            "LIQUIDITY_WATCH",
            f"Quarter-end projection: minimum headroom ${proj['min_headroom']:,.2f} in {proj['month']}",
            "RULE",
        )


# --- invariants (spec §4.4) ----------------------------------------------------


def invariants(st: State, key: str) -> list[str]:
    f = []
    ents = sorted({j.entity_id for j in st.ledger.journals})
    for ent in ents:
        bal = st.ledger.balances(entity=ent, through=key)
        if sum(bal.values(), ZERO) != 0:
            f.append(f"TB_UNBALANCED {ent}")
    full = st.ledger.balances(through=key)
    for a, b in (("IC_RECEIVABLE", "IC_PAYABLE"), ("IC_REVENUE", "IC_EXPENSE")):
        if full.get(a, ZERO) + full.get(b, ZERO) != 0:
            f.append(f"IC_ELIMINATION {a}/{b} {full.get(a, ZERO) + full.get(b, ZERO)}")
    for j in st.ledger.journals:
        # opening IC balances are pairs proven by the elimination test above
        if (
            j.event_id != "OPENING-S0"
            and any(l.account.startswith("IC_") for l in j.lines)
            and not j.counterparty_entity
        ):
            f.append(f"IC_NO_AGREEMENT {j.journal_id}")
    for iid, ins in st.instruments.items():
        bal = -st.ledger.balances(entity=ins["borrower"], through=key).get(f"DEBT:{iid}", ZERO)
        if bal != ins["principal"]:
            f.append(f"DEBT_ROLLFORWARD {iid} ledger {bal} != instrument {ins['principal']}")
    accrued = {}
    for ins in st.instruments.values():
        accrued[ins["borrower"]] = accrued.get(ins["borrower"], ZERO) + ins["posted_accrued"]
    for ent, amt in accrued.items():
        if -st.ledger.balances(entity=ent, through=key).get("ACCRUED_INTEREST", ZERO) != amt:
            f.append(f"INTEREST_ACCRUAL {ent}")
    # orphans: CIP must equal incurred project cost; AP must equal unpaid scheduled payables + opening AP
    cip_projects = sum(
        (D(ph["incurred"]) for p in st.projects.values() for ph in p["phases"]), ZERO
    )
    opening = st.scenario.opening.balances
    cip_open = sum((D(v.get("CIP", "0")) for v in opening.values()), ZERO)
    startup = sum(
        (
            sum((l.debit for l in j.lines if l.account == "CIP"), ZERO)
            for j in st.ledger.journals
            if j.memo.endswith("start-up capex")
        ),
        ZERO,
    )
    if full.get("CIP", ZERO) != cip_open + cip_projects + startup:
        f.append(
            f"CIP_ORPHAN ledger {full.get('CIP', ZERO)} != projects {cip_open + cip_projects + startup}"
        )
    pending_ap = sum((l.debit for x in st.scheduled for l in x["lines"] if l.account == "AP"), ZERO)
    if -full.get("AP", ZERO) != pending_ap:
        f.append(f"AP_ORPHAN ledger {-full.get('AP', ZERO)} != scheduled settlements {pending_ap}")
    pending_ar = sum(
        (l.credit for x in st.scheduled for l in x["lines"] if l.account == "AR"), ZERO
    )
    if full.get("AR", ZERO) != pending_ar:
        f.append(f"AR_ORPHAN ledger {full.get('AR', ZERO)} != scheduled collections {pending_ar}")
    for j in st.ledger.journals:
        for l in j.lines:
            if (
                l.account.startswith("ESTIMATE:")
                and j.event_id != "OPENING-S0"
                and not j.memo.startswith(("EstimateRevision", "Settlement"))
            ):
                f.append(f"RESERVE_WITHOUT_REVISION {j.journal_id}")
            if l.account == "RELATED_PARTY_EXPENSE" or j.related_party_id:
                rid = j.related_party_id
                if not rid or rid not in st.related_party:
                    f.append(f"RPT_UNAPPROVED {j.journal_id}")
    if sum(st.units.values()) < 100_000_000:
        f.append("UNITS_BELOW_REGISTER")
    for d in st.directors.values():
        for c in d["committees"]:
            if c not in COMMITTEES:
                f.append(f"COMMITTEE_UNKNOWN {d['director_id']} {c}")
    if (
        sum(1 for d in st.directors.values() if d["seat_class"] == "INDEPENDENT")
        < st.scenario.policy.min_independents
    ):
        f.append("INDEPENDENTS_BELOW_MINIMUM")
    for j in st.ledger.journals:
        if j.event_id in ("OPENING-S0", "PROJECTION"):
            continue
        if j.recorded_at > close_date(st, j.period) and not j.original_period:
            f.append(f"RETROSPECTIVE_UNLABELED {j.journal_id}")
    return f


# --- snapshots, runs and forks ----------------------------------------------


def state_view(st: State) -> dict:
    j = [x.as_dict() for x in st.ledger.journals]
    return {
        "month": st.month,
        "ledger_hash": digest(j),
        "seats": st.seats,
        "directors": sorted(st.directors),
        "units": st.units,
        "designations": st.designations,
        "instruments": {
            k: {"principal": v["principal"], "accrued": v["posted_accrued"]}
            for k, v in st.instruments.items()
        },
        "lines": {
            k: {"status": v["status"], "multipliers": v["multipliers"], "wind_down": v["wind_down"]}
            for k, v in st.lines.items()
        },
        "projects": st.projects,
        "estimates": st.estimates,
        "cases": st.cases,
        "deficiencies": st.deficiencies,
        "obligations": st.obligations,
        "flags": st.flags,
        "events": st.events,
        "board": st.board,
        "related_party": st.related_party,
        "workforce": {k: v["headcount"] for k, v in st.workforce.items()},
        "auditor": st.auditor,
        "seat_status": st.seat_status,
        "covenants": st.covenant_tests,
        "scheduled": [
            {
                "date": x["date"],
                "entity": x["entity"],
                "event_id": x["event_id"],
                "memo": x["memo"],
                "lines": [[l.account, str(l.debit), str(l.credit)] for l in x["lines"]],
            }
            for x in st.scheduled
        ],
    }


def _apply_scheduled_markers(st: State, key: str) -> None:
    """Non-posting scheduled markers (succession, line closure) handled at month start."""
    start = L.month_end(L.next_month(key, -1)) + timedelta(days=1)
    end = L.month_end(key)
    keep = []
    for x in st.scheduled:
        if x["lines"] or not (start <= x["date"] <= end):
            keep.append(x)
            continue
        if x["memo"] == "SEAT_SUCCESSION":
            seat = st.seats[x["seat"]]
            seat["history"].append(
                {"person": seat["person"], "start": seat["start"], "end": x["date"]}
            )
            seat.update(person=x["person"], start=x["date"], status="TRANSITION", flags=[])
            for other in st.seats.values():
                other["flags"] = [f for f in other["flags"] if f != "DUAL_ROLE_INTERIM_CEO"]
            log(
                st,
                f"{x['event_id']}-SUCCESSION",
                x["date"],
                "SEAT_SUCCESSION",
                f"{x['seat']} successor {x['person']} starts",
                "A1 consequence",
            )
        elif x["memo"] == "LINE_CLOSED":
            st.lines[x["line"]]["status"] = x["final"]
            log(
                st,
                f"{x['event_id']}-CLOSED",
                x["date"],
                "LINE_CLOSED",
                f"{x['line']} {x['final']}",
                "A4 consequence",
            )
    st.scheduled = keep


@dataclass
class PathResult:
    scenario: Scenario
    path_id: str
    events: list
    snapshots: dict  # month -> state hash
    chain: list  # [(month, hash, parent)]
    states: dict  # month -> State (deep copies)
    final: State

    @property
    def head(self) -> str:
        return self.chain[-1][1]


def run(
    scenario: Scenario, extra_events: list[Event] | None = None, path_id: str = "PATH-BASE"
) -> PathResult:
    events = [*scenario.canon_events, *scenario.events, *(extra_events or [])]
    ids = [e.event_id for e in events]
    if len(ids) != len(set(ids)):
        raise ScenarioError("duplicate event ids across scenario and fork events")
    first = L.next_month(L.month_key(scenario.start))
    for e in events:
        if e.effective_at <= scenario.start:
            raise ScenarioError(
                f"HISTORY: {e.event_id} is dated on or before the start; history is never edited"
            )
    st = initial_state(scenario)
    for item in _opening_schedule(scenario):
        st.scheduled.append(item)
    states = {L.month_key(scenario.start): copy.deepcopy(st)}
    parent = digest(
        {
            "scenario": digest(scenario.model_dump(mode="json", exclude={"events"})),
            "opening": state_view(st),
        }
    )
    chain = [(L.month_key(scenario.start), parent, None)]
    snaps = {L.month_key(scenario.start): parent}
    k = L.month_key(scenario.start)
    for _ in range(scenario.months):
        k = L.next_month(k)
        _apply_scheduled_markers(st, k)
        tick(st, k, events, states)
        h = digest({"parent": parent, "state": state_view(st)})
        chain.append((k, h, parent))
        snaps[k] = h
        states[k] = copy.deepcopy(st)
        parent = h
    return PathResult(scenario, path_id, events, snaps, chain, states, st)


def _opening_schedule(s: Scenario) -> list:
    """Settlements of opening balances (collections, billings, payments) on authored dates."""
    return [
        {
            "date": x.date,
            "entity": x.entity_id,
            "lines": [dr(x.debit, D(x.amount)), cr(x.credit, D(x.amount))],
            "event_id": "OPENING-S0",
            "memo": x.memo,
            "extra": {"counterparty_entity": x.counterparty_entity}
            if x.counterparty_entity
            else {},
        }
        for x in s.opening.settlements
    ]


def fork(parent: PathResult, events: list[Event], path_id: str) -> PathResult:
    child = run(
        parent.scenario,
        [
            *[
                e
                for e in parent.events
                if e not in [*parent.scenario.canon_events, *parent.scenario.events]
            ],
            *events,
        ],
        path_id,
    )
    first = min(e.effective_at for e in events)
    shared = [m for m in parent.snapshots if L.month_end(m) < first.replace(day=1)]
    for m in shared:
        if parent.snapshots[m] != child.snapshots[m]:
            raise ScenarioError(f"FORK: snapshot {m} differs before the fork event")
    return child
