"""Review month-level balances after confirmed back payments, without editing the inputs."""
from decimal import Decimal, InvalidOperation

from . import delivery_review, service_mcp, service_reports, studio


def money(value):
    try:
        amount = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("invalid amount") from exc
    if not amount.is_finite() or abs(amount) > 10_000_000 or amount != amount.quantize(Decimal("0.01")):
        raise ValueError("invalid amount")
    return amount


def review_revisions(request, confirmed, reported):
    """Check two sets of monthly differences against baseline wages and confirmed payments.

    confirmed maps a month to its additional payment, already verified against
    a source record. reported maps pay and letter to the balances on each draft.
    All amounts use the request's currency. Reusing the same baseline is safe.
    """
    months = {row.period for row in request.wages}
    if not months or not set(confirmed) <= months:
        raise ValueError("payment period")
    if set(reported) != {"pay", "letter"} or any(set(v) != months for v in reported.values()):
        raise ValueError("month coverage")
    rows = []
    for row in request.wages:
        extra = money(confirmed.get(row.period, 0))
        if extra < 0:
            raise ValueError("negative additional payment")
        rows.append(dict(row.model_dump(), paid=row.paid + extra))
    updated = service_reports.Request(
        kind="bundle", region=request.region, city=request.city, lang=request.lang,
        standard=request.standard, wages=rows, employer=request.employer,
    )
    sheet = service_reports.payroll(updated)
    letter = service_mcp.payment_letter(updated)
    delivery_review.check_pay(updated, [sheet, letter], studio.math_review)
    currency, outstanding, overtime = sheet["amounts"]
    mismatches = []
    for row in sorted(updated.wages, key=lambda x: x.period):
        actual = row.due - row.paid
        for doc in ("pay", "letter"):
            shown = money(reported[doc][row.period])
            if shown != actual:
                mismatches.append(dict(document=doc, period=row.period, shown=f"{shown:.2f}",
                                       expected=f"{actual:.2f}", correction=f"{actual-shown:.2f}"))
    return {
        "currency": currency, "outstanding": outstanding.replace(",", ""),
        "excess": sheet["excess"].replace(",", ""), "overtime": overtime.replace(",", ""),
        "blocked": sorted({x["document"] for x in mismatches}),
        "mismatches": mismatches, "recalculated": {"pay": sheet, "letter": letter},
    }


def review_payment_events(request, events, reported):
    """Replay a payment history against the unchanged baseline and both drafts.

    IDs identify a single amount and pay month. A later confirmation supersedes
    pending notices, and a reversal is final even if confirmation is replayed.
    Monthly totals cover all worksheet rows. ID lists retain first-seen order.
    """
    if not isinstance(events, list) or any(not isinstance(e, dict) for e in events):
        raise ValueError("payment events must be a list of records")
    confirmed = {row.period: Decimal(0) for row in request.wages}
    priority = {"pending": 0, "confirmed": 1, "reversed": 2}
    payments = {}
    for event in events:
        if set(event) != {"id", "period", "amount", "status"} or not all(
            isinstance(value, str) for value in event.values()
        ):
            raise ValueError("invalid payment event")
        key, period = event["id"], event["period"]
        raw, status = event["amount"], event["status"]
        if not key or key.strip() != key or status not in priority:
            raise ValueError("invalid payment ID or status")
        if period not in confirmed:
            raise ValueError("payment period")
        if not raw.isascii() or not raw.replace(".", "", 1).isdigit():
            raise ValueError("invalid payment amount")
        amount = money(raw)
        if amount <= 0:
            raise ValueError("payment amount must be positive")
        if key in payments:
            old_period, old_amount, old_status = payments[key]
            if (period, amount) != (old_period, old_amount):
                raise ValueError("conflicting payment ID")
            if priority[status] <= priority[old_status]:
                continue
        payments[key] = period, amount, status

    pending_ids, reversed_ids = [], []
    for key, (period, amount, status) in payments.items():
        if status == "confirmed":
            confirmed[period] += amount
        elif status == "pending":
            pending_ids.append(key)
        else:
            reversed_ids.append(key)

    result = review_revisions(request, confirmed, reported)
    result.update(
        confirmed_by_month={k: f"{v:.2f}" for k, v in confirmed.items()},
        pending_ids=pending_ids,
        reversed_ids=reversed_ids,
    )
    return result


def confirmed_receipt_matches(claim_id, claim_amount, records):
    """Check one claim against scoped receipt events in the same case and currency.

    An exact ID and amount must be confirmed, with no contradictions or reversals.
    An absent or ambiguous record is never treated as proof of payment.
    """
    if not isinstance(claim_id, str) or not claim_id.strip() or not isinstance(records, list):
        return False
    amount = money(claim_amount)
    if amount <= 0:
        return False
    confirmed = False
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("id"), str):
            return False
        if record["id"] != claim_id:
            continue
        if record.get("status") not in ("pending", "confirmed"):
            return False
        if money(record.get("amount")) != amount:
            return False
        confirmed |= record["status"] == "confirmed"
    return confirmed
