"""Independent synthetic CNY payroll histories. No models, dates or external services."""
from copy import deepcopy
from decimal import ROUND_DOWN, localcontext
import json
from random import Random

import pytest

from baylabor.annual_audit import audit


def month(period="2025-01", **changes):
    return {"month": period, "base": "8000.00", "hours": "10.50", "rate": "32.00",
            "ot_paid": "300.00", "allowed": "500.00", "deducted": "550.00", "bank": "7600.00",
            "slip": "S01", "clock": "C01", "flow": "B01", **changes}


def receipt(key="R1", state="pending", amount="10.00", period="2025-01"):
    return {"month": period, "id": key, "amount": amount, "status": state}


def test_exact_result_event_order_and_private_fields():
    data = {"months": [month(private_note="hidden")],
            "events": [receipt(), receipt("R2", "paid", "25"), receipt("R3"),
                       receipt("R2", "reversed", "25.00"), receipt("R1", "paid"),
                       receipt("R1", "paid", "10"), receipt("R4", "paid", "10.00")],
            "private_note": "hidden"}
    data["events"][1]["private_note"] = "hidden"
    before = deepcopy(data)
    actual = audit(data)
    assert actual == {"rows": [{
        "month": "2025-01", "due": "7836.00", "received": "7620.00", "gap": "216.00",
        "flags": ["OT", "DED", "BANK", "PEND", "REV", "SHORT"],
        "refs": ["S01", "C01", "B01", "R1", "R2", "R3", "R4"],
        "base": "8000.00", "hours": "10.50", "rate": "32.00", "ot_due": "336.00",
        "ot_paid": "300.00", "allowed": "500.00", "deducted": "550.00", "bank": "7600.00",
        "confirmed": "20.00",
        "events": [{"id": "R1", "amount": "10.00", "status": "paid"},
                   {"id": "R2", "amount": "25.00", "status": "reversed"},
                   {"id": "R3", "amount": "10.00", "status": "pending"},
                   {"id": "R4", "amount": "10.00", "status": "paid"}]}]}
    assert data == before and "hidden" not in json.dumps(actual)
    actual["rows"][0]["events"][0]["status"] = "changed"
    assert data == before


def test_half_cent_and_signed_monthly_gaps_without_netting():
    rows = [month("2024-12", hours="0.50", rate="0.01", ot_paid="0",
                  deducted="500", bank="7500"),
            month(ot_paid="336", deducted="500", bank="7836.00")]
    with localcontext() as ctx:
        ctx.rounding, ctx.prec = ROUND_DOWN, 3
        december, january = audit({"months": rows, "events": [receipt("X", "paid", "0.01")]})["rows"]
    assert december["ot_due"] == "0.01" and december["flags"] == ["OT", "SHORT"]
    assert december["gap"] == "0.01" and january["gap"] == "-0.01"
    assert january["flags"] == ["OVER"] and january["refs"][-1] == "X"


def test_balanced_after_supplement_cannot_mask_slip_variance():
    row = month(ot_paid="336", deducted="500", bank="7835.99")
    checked, = audit({"months": [row], "events": [receipt("Z", "paid", "0.01")]})["rows"]
    assert checked["gap"] == "0.00" and checked["flags"] == ["BANK"]
    row["bank"] = "7836"
    assert audit({"months": [row], "events": []})["rows"][0]["flags"] == []


def test_dedup_across_refs_reversed_and_unverified():
    events = [receipt("a", "pending"), receipt("a", "pending"), receipt("C01", "reversed"),
              receipt("C01", "reversed")]
    item = audit({"months": [month(slip="B01")], "events": events})["rows"][0]
    assert item["confirmed"] == "0.00" and item["refs"] == ["B01", "C01", "a"]
    assert len(item["events"]) == 2


def test_three_year_worksheet_against_integer_cent_reference():
    rng = Random(8301)
    def fixed(n):
        return f"{n//100}.{n%100:02}"
    months, events, expected = [], [], []
    for i in range(36):
        period = f"{2024+i//12}-{i%12+1:02}"
        base, hours, rate = rng.randrange(600000, 1200000), rng.randrange(8000), rng.randrange(5000)
        allowed, bank, supplement = rng.randrange(10000), rng.randrange(600000,1200000), rng.randrange(1,999)
        months.append(month(period, base=fixed(base), hours=fixed(hours), rate=fixed(rate),
                            allowed=fixed(allowed), bank=fixed(bank)))
        events.extend([receipt(str(i), "paid", fixed(supplement), period)]*2)
        due = base + (hours*rate+50)//100 - allowed
        received = bank + supplement
        gap = due-received
        expected.append((fixed(due), fixed(received), ("-" if gap<0 else "")+fixed(abs(gap))))
    actual = audit({"months": months, "events": events})["rows"]
    assert [(r["due"], r["received"], r["gap"]) for r in actual] == expected
    with pytest.raises(ValueError):
        audit({"months": months+[month("2027-01")], "events": events})


@pytest.mark.parametrize("a,b", [("paid","pending"), ("reversed","paid"), ("reversed","pending")])
def test_backward_transitions_fail_closed(a, b):
    with pytest.raises(ValueError):
        audit({"months": [month()], "events": [receipt(state=a), receipt(state=b)]})


@pytest.mark.parametrize("events", [
    [receipt(amount="1"), receipt(amount="1.01")],
    [receipt(), receipt(period="2025-02")], [receipt(period="2025-03")],
    [receipt(amount="0")], [receipt(state="confirmed")], [receipt(key="")],
    [receipt(state=[])], [receipt(amount=1)], [None], {}, None,
])
def test_invalid_receipts_reject_entire_audit(events):
    with pytest.raises(ValueError):
        audit({"months": [month(), month("2025-02")], "events": events})


@pytest.mark.parametrize("rows", [
    [], None, [None], [month("2025-13")], [month("2025-1")], [month(), month()],
    [month(), month("2025-03")], [month("2025-02"), month()],
    [month(clock="")], [month(flow=" ")], [month(slip=None)], [month(base="-1")],
    [month(bank="1e4")], [month(rate=True)], [month(hours="0.125")],
    [month(ot_paid="NaN")], [month(allowed="inf")], [month(deducted=1.0)],
    [{key: val for key, val in month().items() if key!="bank"}],
])
def test_absent_or_inconsistent_worksheet_is_not_estimated(rows):
    with pytest.raises(ValueError):
        audit({"months": rows, "events": []})
