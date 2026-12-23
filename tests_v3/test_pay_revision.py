from datetime import date
from decimal import Decimal

import pytest
from baylabor.hk_calc import evaluate_smw
from baylabor.pay_revision import review_revisions
from baylabor.service_reports import Request


@pytest.mark.parametrize("month,rate", [(4, "42.1"), (5, "43.1")])
@pytest.mark.parametrize("hours", [1, 8, 100, 166.5, 220])
@pytest.mark.parametrize("change", ["-0.01", "0.00", "0.01"])
def test_whole_period_decision(month, rate, hours, change):
    paid = Decimal(str(hours)) * Decimal(rate) + Decimal(change)
    result = evaluate_smw(None, None, date(2026, month, 25), total_hours_worked=hours,
                          reckonable_wages_hkd=float(paid), non_working_pay_excluded=True)
    assert result["compliant"] is (Decimal(change) >= 0)
    assert Decimal(str(result["estimated_period_shortfall_hkd"])) == max(0, -Decimal(change))


@pytest.mark.parametrize("region", ["PRC", "HK"])
def test_locate_equal_total_wrong_month(region):
    q = Request(region=region, kind="bundle", standard=True, wages=[
        dict(period="2026-01", due=10000, paid=7000),
        dict(period="2026-02", due=8990, paid=9000),
    ])
    pay = {"2026-01": "1999.75", "2026-02": "-10"}
    letter = {"2026-01": "1999.76", "2026-02": "-10.01"}
    def review():
        return review_revisions(q, {"2026-01": "1000.25"}, {"pay": pay, "letter": letter})
    out = review()
    assert out["blocked"] == ["letter"]
    assert out["outstanding"] == "1999.75" and out["excess"] == "10.00"
    assert [i["correction"] for i in out["mismatches"]] == ["-0.01", "0.01"]
    assert q.wages[0].paid == 7000 and out == review()
    assert review_revisions(q, {"2026-01": "1000.25"}, {"pay": pay, "letter": pay})["blocked"] == []


@pytest.mark.parametrize("extra", [{"2026-01":"-1"}, {"2026-01":"NaN"}, {"2026-02":1},
                                    {"2026-01":"0.001"}, {"2026-01":"Infinity"}])
def test_refuse_unclear_changes(extra):
    q = Request(region="PRC", kind="bundle", wages=[dict(period="2026-01", due=1, paid=0)])
    with pytest.raises(ValueError):
        review_revisions(q, extra, {"pay":{"2026-01":1},"letter":{"2026-01":1}})
