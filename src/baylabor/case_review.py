"""Independent pre-commit checks. No network, no model-supplied amounts."""

from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation


class ReviewFailed(ValueError):
    pass


def review_amounts(dep, facts):
    lines = dep.get("line_items") or []
    total = dep.get("total_estimated_or_verified")
    if not lines:
        if total not in (None, 0):
            raise ReviewFailed("empty")
        return
    codes = [x.get("code") for x in lines]
    if "PRC_2N_EST" in codes and "PRC_N_EST" in codes:
        raise ReviewFailed("exclusive")
    if any(codes.count(key) > 1 for key in ("PRC_N_EST", "PRC_2N_EST", "PRC_ANNUAL_LEAVE_EST")):
        raise ReviewFailed("duplicate")
    try:
        amounts = [Decimal(str(x["amount"])) for x in lines]
        if any(not n.is_finite() for n in amounts) or total is None or not math.isfinite(total):
            raise ReviewFailed("nonfinite")
        if abs(sum(amounts) - Decimal(str(total))) > Decimal(".005"):
            raise ReviewFailed("sum")
        rate = facts.get("avg_wage_12m") or facts.get("monthly_wage")
        months = facts.get("tenure_months")
        if months is None and facts.get("tenure_years") is not None:
            months = 12 * facts["tenure_years"]
        for code, amount in zip(codes, amounts, strict=True):
            if code not in ("PRC_N_EST", "PRC_2N_EST", "PRC_ANNUAL_LEAVE_EST"):
                continue
            if not rate or amount < 0:
                raise ReviewFailed("basis")
            if code == "PRC_ANNUAL_LEAVE_EST":
                expected = (
                    Decimal(str(rate))
                    * 2
                    * Decimal(str(facts["unused_annual_leave_days"]))
                    / Decimal("21.75")
                )
            else:
                nature = facts.get("dismissal_nature")
                if nature in ("voluntary_resignation", "unverified_hypothetical") or (
                    nature == "unilateral_illegal"
                ) != (code == "PRC_2N_EST"):
                    raise ReviewFailed("basis")
                if months is None:
                    continue
                years, tail = divmod(Decimal(str(months)), 12)
                factor = years + (1 if tail >= 6 else Decimal(".5") if tail > 0 else 0)
                expected = Decimal(str(rate)) * factor * (2 if code == "PRC_2N_EST" else 1)
            if abs(expected - amount) > Decimal(".011"):
                raise ReviewFailed("recompute")
    except (InvalidOperation, TypeError, KeyError, OverflowError) as exc:
        raise ReviewFailed("invalid") from exc


def review_update(turn, updates, prior):
    """Veto unsafe inferences even when the parser or planner chose them."""
    if turn.pressure:
        if updates.get("dismissal_nature") in (
            "voluntary_resignation",
            "mutual_agreement",
            "unilateral_illegal",
        ):
            updates.pop("dismissal_nature")
            turn.overridden = True
        if updates.get("departure_initiator") == "worker":
            updates.pop("departure_initiator")
            turn.overridden = True
        updates["employer_request"] = "resign"
        if turn.refused:
            updates["employee_response"] = "not_agreed"
        if "departure_initiator" not in prior:
            updates["departure_initiator"] = "employer"
    if turn.stay:
        updates["worker_goal"] = "stay"
        if updates.get("dismissal_nature") == "voluntary_resignation":
            updates.pop("dismissal_nature")
            updates.pop("departure_initiator", None)
            turn.overridden = True
    if turn.refused and prior.get("employer_request") == "resign":
        updates["employee_response"] = "not_agreed"
    if turn.wage:
        updates["monthly_wage"] = turn.wage
    if turn.corrected_offer:
        updates["separation_offer"] = turn.corrected_offer
    if turn.ask_pay:
        updates.pop("monthly_wage", None)
    if updates.get("dismissal_nature") == "unverified_hypothetical":
        updates.pop("dismissal_nature")
        turn.overridden = True
    if not turn.personal and updates:
        raise ReviewFailed("scope")
    if turn.pressure and not re.search(
        r"辞|辭|离职|離職|辞呈|走人|辞信|resign|quit|notice|自己提|主动提|主動提",
        turn.personal,
        re.IGNORECASE,
    ):
        raise ReviewFailed("request")


def ledger(prev, prior, current, version, now):
    """Keep the bounded history inside the case snapshot, subject to existing consent and erasure."""
    rows = list((prev or {}).get("fact_history", []))
    tracked = (
        "monthly_wage",
        "avg_wage_12m",
        "tenure_months",
        "hire_date",
        "termination_date",
        "company_offer_amount",
        "separation_offer",
        "dismissal_nature",
        "departure_initiator",
        "reported_reason",
        "worker_goal",
        "employer_request",
        "employee_response",
        "unused_annual_leave_days",
    )
    for key in tracked:
        old, new = prior.get(key) or {}, current.get(key) or {}
        if old.get("value") == new.get("value") and old.get("source") == new.get("source"):
            continue
        rows.append(
            {
                "field": key,
                "before": old.get("value"),
                "after": new.get("value"),
                "source": new.get("source", "withdrawn"),
                "at": now,
                "version": version,
            }
        )
    return rows[-32:]
