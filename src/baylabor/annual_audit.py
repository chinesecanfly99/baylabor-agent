"""Reconcile 1–36 consecutive CNY pay months against itemized local evidence.

Each month is independent. The bank entry excludes later transfers. The inputs
are agreed worksheet values, not legal determinations. No I/O or model calls.
"""
from decimal import Context, Decimal, ROUND_HALF_UP, localcontext
import re


_CENT = Decimal("0.01")
_NUMBER = re.compile(r"[0-9]{1,18}(?:\.[0-9]{1,2})?")
_MONTH = re.compile(r"([0-9]{4})-(0[1-9]|1[0-2])")
_VALUES = ("base", "hours", "rate", "ot_paid", "allowed", "deducted", "bank")
_STATE = {"pending": 0, "paid": 1, "reversed": 2}


def _amount(raw):
    if not isinstance(raw, str) or not _NUMBER.fullmatch(raw):
        raise ValueError("expected a non-negative decimal string with at most two decimal places")
    return Decimal(raw)


def _ref(value):
    if (not isinstance(value, str) or not value or len(value) > 256
            or value != value.strip() or not value.isprintable()):
        raise ValueError("missing or invalid evidence reference")
    return value


def _months(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 36:
        raise ValueError("expected 1 to 36 months")
    previous = None
    result = {}
    for row in rows:
        period = row.get("month") if isinstance(row, dict) else None
        match = _MONTH.fullmatch(period) if isinstance(period, str) else None
        if not match or match[1] == "0000":
            raise ValueError("invalid month")
        index = int(match[1]) * 12 + int(match[2])
        if previous is not None and index != previous + 1:
            raise ValueError("months must be consecutive and chronological")
        previous = index
        values = {field: _amount(row.get(field)) for field in _VALUES}
        refs = [_ref(row.get(field)) for field in ("slip", "clock", "flow")]
        result[period] = (values, refs)
    return result


def _receipts(events, months):
    if not isinstance(events, list) or len(events) > 10000:
        raise ValueError("expected a bounded receipt history")
    final = {}
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("invalid receipt")
        period, state = event.get("month"), event.get("status")
        if not isinstance(period, str) or period not in months:
            raise ValueError("receipt outside the worksheet")
        if not isinstance(state, str) or state not in _STATE:
            raise ValueError("invalid receipt status")
        key, amount = _ref(event.get("id")), _amount(event.get("amount"))
        if amount <= 0:
            raise ValueError("non-positive receipt")
        if key in final:
            original_period, original_amount, last = final[key]
            if (period, amount) != (original_period, original_amount):
                raise ValueError("conflicting receipt ID")
            if _STATE[state] < _STATE[last]:
                raise ValueError("receipt status moved backwards")
        final[key] = (period, amount, state)
    by_month = {period: [] for period in months}
    for key, (period, amount, state) in final.items():
        by_month[period].append({"id": key, "amount": f"{amount:.2f}", "status": state})
    return by_month


def _row(month, values, refs, events):
    ot_due = (values["hours"] * values["rate"]).quantize(_CENT, rounding=ROUND_HALF_UP)
    due = values["base"] + ot_due - values["allowed"]
    slip_net = values["base"] + values["ot_paid"] - values["deducted"]
    confirmed = sum((Decimal(e["amount"]) for e in events if e["status"] == "paid"), Decimal(0))
    received = values["bank"] + confirmed
    gap = due - received
    flags = [
        ("OT", values["ot_paid"] < ot_due),
        ("DED", values["deducted"] > values["allowed"]),
        ("BANK", values["bank"] != slip_net),
        ("PEND", any(e["status"] == "pending" for e in events)),
        ("REV", any(e["status"] == "reversed" for e in events)),
        ("SHORT", gap > 0),
        ("OVER", gap < 0),
    ]
    amounts = dict(values, ot_due=ot_due, due=due, confirmed=confirmed, received=received, gap=gap)
    return {"month": month, **{key: f"{value:.2f}" for key, value in amounts.items()},
            "flags": [code for code, matched in flags if matched],
            "refs": list(dict.fromkeys(refs + [e["id"] for e in events])), "events": events}


def audit(data):
    """Return only checked worksheet fields. Reject incomplete or conflicting histories."""
    if not isinstance(data, dict):
        raise ValueError("expected a worksheet")
    # Isolate payroll arithmetic from any caller-specific rounding mode or precision.
    with localcontext(Context(prec=48, rounding=ROUND_HALF_UP)):
        months = _months(data.get("months"))
        receipts = _receipts(data.get("events", []), months)
        return {"rows": [_row(month, values, refs, receipts[month])
                         for month, (values, refs) in months.items()]}
