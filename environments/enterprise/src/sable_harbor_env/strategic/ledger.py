"""Calendar rules and a bitemporal double-entry ledger for company paths."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from functools import cache

ZERO = Decimal("0")
CENT = Decimal("0.01")


def cents(d: Decimal) -> Decimal:
    return d.quantize(CENT)


# --- calendar ----------------------------------------------------------------


def month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def month_end(key: str) -> date:
    y, m = map(int, key.split("-"))
    return date(y, m, calendar.monthrange(y, m)[1])


def next_month(key: str, n: int = 1) -> str:
    y, m = map(int, key.split("-"))
    total = y * 12 + (m - 1) + n
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def months_between(a: str, b: str) -> int:
    ya, ma = map(int, a.split("-"))
    yb, mb = map(int, b.split("-"))
    return (yb * 12 + mb) - (ya * 12 + ma)


def quarter_of(key: str) -> str:
    y, m = map(int, key.split("-"))
    return f"{y}-Q{(m - 1) // 3 + 1}"


def is_quarter_end(key: str) -> bool:
    return int(key.split("-")[1]) % 3 == 0


def _nth_weekday(y, m, weekday, n):
    d = date(y, m, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(y, m, weekday):
    d = date(y, m, calendar.monthrange(y, m)[1])
    return d - timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d: date) -> date:
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


@cache
def federal_holidays(y: int) -> frozenset[date]:
    """US federal holidays (5 U.S.C. 6103) with weekend observance."""
    days = {
        _observed(date(y, 1, 1)),
        _nth_weekday(y, 1, 0, 3),
        _nth_weekday(y, 2, 0, 3),
        _last_weekday(y, 5, 0),
        _observed(date(y, 6, 19)),
        _observed(date(y, 7, 4)),
        _nth_weekday(y, 9, 0, 1),
        _nth_weekday(y, 10, 0, 2),
        _observed(date(y, 11, 11)),
        _nth_weekday(y, 11, 3, 4),
        _observed(date(y, 12, 25)),
    }
    return frozenset(days)


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d not in federal_holidays(d.year)


def roll_forward(d: date) -> date:
    """Next business day (IRC 7503 style) when a due date is a weekend or holiday."""
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


def last_business_day_on_or_before(d: date) -> date:
    while not is_business_day(d):
        d -= timedelta(days=1)
    return d


def workday(key: str, n: int) -> date:
    """The n-th business day of the month after ``key`` (close calendar)."""
    d = month_end(key) + timedelta(days=1)
    count = 0
    while True:
        if is_business_day(d):
            count += 1
            if count == n:
                return d
        d += timedelta(days=1)


# --- ledger ------------------------------------------------------------------

INCOME_PREFIXES = (
    "REVENUE:",
    "IC_REVENUE",
    "OPEX:",
    "IC_EXPENSE",
    "DEPRECIATION",
    "INTEREST_EXPENSE",
    "SEVERANCE_EXPENSE",
    "LEGAL_EXPENSE",
    "LITIGATION_EXPENSE",
    "AUDIT_FEES",
    "COMPENSATION_EXPENSE",
    "FINANCING_FEES",
    "IMPAIRMENT",
    "CLOSURE_COSTS",
    "REGULATORY_PENALTY",
    "RELATED_PARTY_EXPENSE",
)
EBITDA_EXCLUDED = ("DEPRECIATION", "INTEREST_EXPENSE", "IMPAIRMENT", "FINANCING_FEES")


def is_income(account: str) -> bool:
    return account.startswith(INCOME_PREFIXES)


@dataclass(frozen=True)
class Line:
    account: str
    debit: Decimal = ZERO
    credit: Decimal = ZERO


@dataclass(frozen=True)
class Journal:
    journal_id: str
    entity_id: str
    period: str
    date: date
    recorded_at: date
    event_id: str
    lines: tuple[Line, ...]
    memo: str = ""
    original_period: str | None = None
    counterparty_entity: str | None = None
    related_party_id: str | None = None

    def as_dict(self):
        return {
            "journal_id": self.journal_id,
            "entity_id": self.entity_id,
            "period": self.period,
            "date": self.date.isoformat(),
            "recorded_at": self.recorded_at.isoformat(),
            "event_id": self.event_id,
            "memo": self.memo,
            "original_period": self.original_period,
            "counterparty_entity": self.counterparty_entity,
            "related_party_id": self.related_party_id,
            "lines": [[l.account, str(l.debit), str(l.credit)] for l in self.lines],
        }


class LedgerError(ValueError):
    pass


@dataclass
class Ledger:
    journals: list[Journal] = field(default_factory=list)

    def post(self, j: Journal) -> Journal:
        dr = sum((l.debit for l in j.lines), ZERO)
        cr = sum((l.credit for l in j.lines), ZERO)
        if dr != cr:
            raise LedgerError(f"UNBALANCED: {j.journal_id} {dr} != {cr}")
        if not j.event_id:
            raise LedgerError(f"LINEAGE: {j.journal_id} has no event")
        for l in j.lines:
            if l.debit < 0 or l.credit < 0:
                raise LedgerError(f"NEGATIVE_LINE: {j.journal_id}")
        self.journals.append(j)
        return j

    def select(self, *, entity=None, through=None, period=None, since=None, known=None):
        for j in self.journals:
            if entity is not None and j.entity_id != entity:
                continue
            if through is not None and j.period > through:
                continue
            if since is not None and j.period < since:
                continue
            if period is not None and j.period != period:
                continue
            if known is not None and j.recorded_at > known:
                continue
            yield j

    def balances(self, **kw) -> dict[str, Decimal]:
        out: dict[str, Decimal] = {}
        for j in self.select(**kw):
            for l in j.lines:
                out[l.account] = out.get(l.account, ZERO) + l.debit - l.credit
        return out


def debit_balance(bal: dict[str, Decimal], prefix: str) -> Decimal:
    return sum((v for k, v in bal.items() if k == prefix or k.startswith(prefix + ":")), ZERO)


def revenue(bal) -> Decimal:
    return -sum((v for k, v in bal.items() if k.startswith("REVENUE:")), ZERO)


def ebitda(bal) -> Decimal:
    total = ZERO
    for k, v in bal.items():
        if is_income(k) and not k.startswith(EBITDA_EXCLUDED):
            total -= v
    return total


def net_income(bal) -> Decimal:
    return -sum((v for k, v in bal.items() if is_income(k)), ZERO)
