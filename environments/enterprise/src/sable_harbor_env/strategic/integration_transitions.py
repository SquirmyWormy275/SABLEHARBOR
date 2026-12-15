"""Apply declared strategic line changes to the existing operating mechanisms.

The source driver's revenue factors and wind-down fractions adjust the associated
contract fee, not hidden qualification probabilities or invented productivity.
Closure holds new business; surviving cash claims, inventory, paid positions,
support work, deferred service and host liabilities remain recorded. No staffing
or disposal assumption is inferred from a line's status.
"""

import copy
from decimal import ROUND_HALF_EVEN, Decimal, DecimalException, InvalidOperation

from .. import whole_company as W
from . import engine as E
from . import ledger as L
from .schema import ScenarioError

FEE_FIELDS = {
    "foundry-field": "foundry_fee",
    "atlas-meridian": "atlas_fee",
    "project-cradle": "cradle_fee",
    "pale-sun": "mine_fee",
    "american-resource-utility": "freight_fee",
    "advisory": "advisory_fee",
}


def _number(value, label):
    try:
        number = Decimal(str(value))
        if not number.is_finite() or number < 0:
            raise ValueError
        return number
    except (InvalidOperation, ValueError) as exc:
        raise ScenarioError(f"Invalid declared {label}") from exc


def _activity(line, month):
    """The same status, plan-start and wind-down boundaries as engine.driver."""
    if line["status"] in {"CLOSED", "DIVESTED", "PLANNED"}:
        return Decimal(0)
    if line["plan"] and month < min(line["plan"]):
        return Decimal(0)
    winding = line["wind_down"]
    if winding:
        if month >= winding["end"]:
            return Decimal(0)
        if month >= winding["start"]:
            return Decimal(L.months_between(month, winding["end"])) / Decimal(
                L.months_between(winding["start"], winding["end"])
            )
    return Decimal(1)


def _factor(line, month):
    factor = Decimal(1)
    for item in line["multipliers"]:
        if item["from"] <= month <= item["to"]:
            try:
                factor *= _number(item["factor"], "revenue factor")
            except DecimalException as exc:
                raise ScenarioError("Declared revenue factor cannot be represented") from exc
    return factor


def apply_transitions(operating, strategic, mapping, month):
    """Call once at monthly begin, before requesting any operating evidence.

    Returns actor-visible records of the exact source status/factors and effects.
    Native operating contractual costs remain intact. In particular, a smaller fee
    does not imply a layoff, less paid leave, cheaper inventory or a waived promise.
    Explicit additional strategic costs are posted by ``post_extra_costs`` instead.
    """
    if operating.record is not None or operating.requested is not None:
        raise ScenarioError("Line transitions must precede released monthly operating evidence")
    records, inactive = [], set()
    for name, mapped in mapping.items():
        line = strategic.lines[mapped]
        activity, revenue = _activity(line, month), _factor(line, month)
        factor = activity * revenue
        detail = {
            "month": month,
            "operating_line": name,
            "strategic_line": mapped,
            "status": line["status"],
            "activity_fraction": str(activity),
            "revenue_factor": str(revenue),
            "combined_fee_factor": str(factor),
            "source_multipliers": copy.deepcopy(line["multipliers"]),
            "source_wind_down": copy.deepcopy(line["wind_down"]),
            "cost_treatment": (
                "Existing occupied-position, support and contractual costs retained; "
                "no inferred reductions"
            ),
        }
        field = FEE_FIELDS.get(name)
        if field:
            before = operating._latent[field]
            try:
                after = int(
                    (Decimal(before) * factor).quantize(Decimal(1), rounding=ROUND_HALF_EVEN)
                )
            except (InvalidOperation, OverflowError) as exc:
                raise ScenarioError(
                    "Declared fee adjustment cannot be represented in operating cents"
                ) from exc
            operating._latent[field] = after
            detail.update(fee_field=field, fee_before_cents=before, fee_after_cents=after)
            if name == "atlas-meridian" and operating.subscription["remaining"]:
                detail["surviving_subscription"] = (
                    "Previously billed deferred amount and service rate retained; "
                    "factor affects a new subscription only"
                )
        elif name == "willow":
            if factor != 1 and any(value[0] for value in line["plan"].values()):
                raise ScenarioError(
                    "Willow has no operating revenue contract for a nonzero authored revenue driver"
                )
            if factor != 1 and line["run_rate"] and line["run_rate"][0]:
                raise ScenarioError(
                    "Willow has no operating revenue contract for a nonzero authored revenue driver"
                )
            detail["revenue_effect"] = (
                "No revenue contract in this operating mechanism; "
                "qualification probabilities unchanged"
            )
        else:
            raise ScenarioError(f"No existing operating mechanism for mapped line {name}")
        if activity == 0:
            inactive.add(name)
            operating.status[name] = W.HELD
            detail["new_activity"] = "HELD; surviving obligations and inventory preserved"
        records.append(detail)

    if "willow" in inactive:
        operating.research["disposition"] = "STRATEGIC_LINE_HOLD"
    if "atlas-meridian" in inactive:
        operating._latent["atlas_rights"] = 0
    if "advisory" in inactive:
        operating._latent["matter_allowed"] = 0
    if "pale-sun" in inactive:
        operating._latent["mine_allowed"] = 0
    if "project-cradle" in inactive:
        operating._latent["cradle_available"] = 0
    if inactive & {"american-resource-utility", "pale-sun"}:
        # This mechanism represents ARU's specific transfer to RWH. There is no
        # invented replacement customer when that source or recipient is closed.
        operating._latent["supplier_units"] = 0
        operating._latent["freight_allowed"] = 0
        operating.status["american-resource-utility"] = W.HELD
        next(r for r in records if r["operating_line"] == "american-resource-utility")[
            "supply_treatment"
        ] = "No new ARU-to-RWH dispatch; existing stock, receivables and payables retained"
    return records


def post_extra_costs(strategic, mapping, month):
    """Post exact authored USD extra costs omitted with mapped native plan flows.

    Call after operating journal import and before the ordinary strategic close.
    These are the source driver's additional fixed costs, not fee-linked estimates.
    """
    records = []
    for name, mapped in mapping.items():
        line = strategic.lines[mapped]
        if not _activity(line, month):
            continue
        for index, item in enumerate(line["extra_cost"]):
            if not item["from"] <= month <= item["to"]:
                continue
            amount = _number(item["amount"], "extra cost")
            try:
                rounded = L.cents(amount)
            except DecimalException as exc:
                raise ScenarioError("Declared extra cost cannot be represented") from exc
            if amount != rounded:
                raise ScenarioError("Declared extra costs must have exact USD cent precision")
            if not amount:
                continue
            event_id = f"MAPPED-EXTRA-{mapped}-{month}-{index}"
            if any(j.event_id == event_id for j in strategic.ledger.journals):
                raise ScenarioError("Mapped additional cost was already posted")
            E.post(
                strategic,
                line["entity"],
                month,
                L.month_end(month),
                event_id,
                [E.dr("OPEX:" + mapped, amount), E.cr("CASH", amount)],
                memo="Exact authored additional cost for " + mapped,
                recorded=E.close_date(strategic, month),
            )
            records.append(
                {
                    "operating_line": name,
                    "strategic_line": mapped,
                    "month": month,
                    "amount_usd": str(amount),
                    "source": copy.deepcopy(item),
                }
            )
    return records
