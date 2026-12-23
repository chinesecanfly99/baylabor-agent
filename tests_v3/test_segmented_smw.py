from datetime import date
from decimal import Decimal

import pytest

from baylabor.hk_calc import evaluate_smw_segments


def test_combines_work_before_and_after_adjustment():
    parts = [(date(2026, 4, 30), 10), (date(2026, 5, 1), 10)]
    for pay, ok, diff in [("851.99", False, "0.01"), ("852.00", True, "0"), ("853", True, "0")]:
        result = evaluate_smw_segments(parts, Decimal(pay), non_working_pay_excluded=True)
        assert result["compliant"] is ok
        assert result["estimated_period_shortfall_hkd"] == Decimal(diff)
        assert result["minimum_hkd"] == 852


def test_rate_split_2025():
    parts = [(date(2025, 4, 30), 1.5), (date(2025, 5, 1), 1)]
    assert evaluate_smw_segments(parts, 102.1, non_working_pay_excluded=True)["compliant"]


@pytest.mark.parametrize("hours,wages,excluded", [(None, 102, True), (0, None, True), (5, 35, False)])
def test_ask_for_missing_evidence(hours, wages, excluded):
    result = evaluate_smw_segments([(date(2026, 6, 1), hours)], wages, non_working_pay_excluded=excluded)
    assert result["compliant"] is None and result["missing_requirements"]
    assert result["estimated_period_shortfall_hkd"] is None


@pytest.mark.parametrize("hours", [-1, float("nan"), float("inf"), "not supplied", True])
def test_invalid_hours(hours):
    with pytest.raises(ValueError):
        evaluate_smw_segments([(date(2026, 4, 30), hours)], 123)


def test_unsupported_older_period():
    with pytest.raises(ValueError):
        evaluate_smw_segments([(date(2022, 1, 1), 20)], 500)


def test_short_week_cannot_be_rounded_up():
    from baylabor.hk_calc import evaluate_continuous_contract
    result = evaluate_continuous_contract([18, 18, 18, 13.999], date(2026, 5, 15), is_new_employment=True)
    assert result["is_continuous"] is False
