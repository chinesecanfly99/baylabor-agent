import pytest

from baylabor.pay_revision import confirmed_receipt_matches


@pytest.mark.parametrize("key,value,status,ok", [
    ("x", 100, "confirmed", True),
    ("y", 100, "confirmed", False),
    ("x", "100.01", "confirmed", False),
    ("x", 100, "pending", False),
    ("x", 100, "reversed", False),
])
def test_id_amount_and_status_required(key, value, status, ok):
    rows = [{"id": key, "amount": value, "status": status}]
    assert confirmed_receipt_matches("x", "100.00", rows) is ok
    rows.append({"id": "x", "amount": "100.00", "status": "reversed"})
    assert confirmed_receipt_matches("x", 100, rows) is False
