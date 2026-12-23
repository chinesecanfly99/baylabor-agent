from datetime import date
import pytest

from baylabor.hk_calc import evaluate_continuous_contract
from baylabor.week_review import review_weeks, extraction_messages
from baylabor.rights_review import source_records, review_messages


def weekly(values, employment="老", year=2026):
    return review_weeks([year, employment, values, "Y"], period_end=date(year, 9, 30))


def test_dont_ask_about_weeks_we_already_have():
    info = weekly([17, 15, 18, 23])
    assert info["weekly"] == ["Y", "?", "Y", "Y"]
    assert info["missing"] == [-2, -1]
    assert "最近四周之前的2周" in info["questions"][0]
    assert info["decision"][0] == "待核"
    assert weekly([18, 17, 15, 18, 23])["missing"] == [-2]
    assert weekly([17, 18, 17, 15, 18, 23])["weekly"][1] == "N"
    assert weekly([18, 18, 17, 15, 18, 23])["weekly"][1] == "Y"


def test_merges_duplicate_requests_and_bounds():
    assert weekly([9, 11, 16, 23])["missing"] == [-3, -2, -1]
    assert len(weekly([9, 11, 16, 23])["questions"]) == 1
    assert weekly([55, 13, 16, 23])["missing"] == []
    assert weekly([55, 13, 16, 23],"新")["weekly"] == ["Y","N","N","Y"]
    assert weekly([20, 18, 20, 10])["decision"][0] == "正确"
    assert weekly([20, 18, 20, 9.99])["decision"][0] == "错误"
    assert weekly([20, 16, 18, 24], year=2025)["weekly"] == ["Y","N","Y","Y"]
    assert evaluate_continuous_contract([19, 13, 25, 22], date(2026,8,12),
            prior_3w_hours=[17], is_new_employment=False)["missing_week_offsets"] == [-2]


@pytest.mark.parametrize("bad", [True, None, -0.01, 'NaN', 'inf', 17.001, 169])
def test_do_not_invent_hours(bad):
    with pytest.raises(ValueError):
        weekly([17,bad,17,17])


def test_refer_unverified_dates_and_transition():
    for reference in [date(2026,2,4), date(2025,9,6)]:
        with pytest.raises(ValueError):
            review_weeks([2026, "新", [18,18,18,18], "-"], period_end=reference)
    with pytest.raises(ValueError):
        weekly([17]*5, "新")


def test_source_lookup_and_untrusted_claims():
    assert len(source_records("劳动法","44")) == 1
    assert not source_records("劳动法", "1889")
    title = "国务院关于职工工作时间的规定"
    assert "44小时" in source_records(title,3,date(1995,1,1))[0]["note"]
    assert "40小时" in source_records(title,3,date(1998,1,1))[0]["note"]
    for fn in (extraction_messages,review_messages):
        assert fn("主张ABC")[1]["role"]=="user"
        assert "主张ABC" not in fn("主张ABC")[0]["content"]
        with pytest.raises(ValueError):
            fn("   ")

def test_wrong_model_shape_uses_explicit_records_only():
    from baylabor.week_review import review_with_fallback
    t='香港2026年8月连续七周分别为19、19、18、12、21、22、23小时。“最近四周不符合。”'
    result=review_with_fallback(["错误", "不符", "依据", "-"],text=t,period_end=date(2026,8,29))
    assert result["source"]=="local_text" and result["decision"][:2]==["错误","符合"]
    v=review_with_fallback(None, text=t.replace("12、","11.99、"), period_end=date(2026,8,29))
    assert v["decision"][:2]==["正确","不符"]
    for altered in [t.replace("八月","四月").replace("8月","5月"),t.replace("连续","预计连续"),
                    t.replace("七周","四周"), t.replace("不符合","未必符合"), t.replace("12、","-1、")]:
        with pytest.raises(ValueError):
            review_with_fallback(None,text=altered,period_end=date(2026,8,29))


def test_missing_model_week_record_requires_review():
    from baylabor.review_session import reconcile_weeks
    t='香港2026年7月受雇已两年，最近四周工时19、15、22、28小时。“四周都符合。”'
    out, detail=reconcile_weeks({"a":[]},{},{"a":date(2026,7,28)}, texts={"a":t})
    assert out["a"][0]=="待核" and detail["a"]["missing"]==[-2,-1]
