"""Paraphrases for spoken dates, working time, corrections and quoted thresholds."""

import pytest

from baylabor.consult_hk import check


def test_elliptical_dates_work_hours_and_payday_are_distinct():
    result = check(
        "香港，2025年4月29日做2个半小时，\n4月30日工作3小时，5月3日上班1小时。\n"
        "5月20日发薪，依法可计的工资共260港元。最低合计多少？",
        "zh-CN",
    )
    assert result["formula"] == "2.5 × 40.00 + 3 × 40.00 + 1 × 42.10"
    assert result["amount"] == "262.10" and result["as_of"] == "2025-05-03"
    assert result["calculation"][-1]["value"] == "HKD 2.10"
    assert [v["line"] for v in result["facts"]] == [1, 2, 2, 1, 2, 2, 3]


@pytest.mark.parametrize(
    "phrase",
    [
        "香港，2025年4月30日、5月2日合计12个可算的小时",
        "香港，2025年4月至5月的工時合共12個可計工時",
        "香港，2026年4月及5月合计12小时",
        "香港，2023年4月29日和5月1日共12小时",
    ],
)
def test_combined_hours_cannot_bridge_rate_bands(phrase):
    r = check(phrase + "，工资520港元。达最低工资吗？", "zh-CN")
    assert r["missing"] == "split" and not r["calculation"]
    assert "打卡" in r["questions"][0]


@pytest.mark.parametrize(
    "phrase, reason",
    [
        ("2025年4月30日做2小时，5月32日做7小时", "date"),
        ("2025年12月31日做2小时，1月2日做7小时", "date"),
        ("去年工作12小时", "date"),
        ("2026年6月5日不是工作日，但我有7小时", "date"),
        ("2026年6月1日发薪，共10小时", "date"),
        ("2026年5月上班时间不是5小时", "hours"),
        ("2026年5月不算的7小时", "hours"),
        ("2026年5月7小时是饭钟", "hours"),
        ("2025年2月做3.5个半小时", "hours"),
        ("2025年2月约6个半小时", "hours"),
    ],
)
def test_negative_or_ambiguous_input_stays_open(phrase, reason):
    r = check("香港，" + phrase + "，工资900元，够最低工资？", "zh-CN", "2026-11-30")
    assert r["status"] == "ask" and r["missing"] == reason and r["amount"] is None


def test_hours_do_not_turn_into_day_or_payment_evidence():
    r = check("香港，2026年4月4.5小时，不是工资380元。最低工资？", "zh-CN")
    assert r["amount"] == "189.45" and r["missing"] == "wage"
    assert r["facts"][0]["value"] == "2026-04"


@pytest.mark.parametrize(
    "employer",
    [
        "一直是同一位老板，没中断过",
        "一直没换过公司",
        "同個老闆，沒有中斷",
        "從未更換僱主",
    ],
)
def test_weekly_observation_excludes_reported_requirement(employer):
    r = check(
        f"香港，2026年4月5日开始返工，{employer}。首四個完整星期每週都正好17.5個可計工時。"
        "經理說每星期18個鐘才算連續性合約，正確嗎？",
        "zh-HK",
    )
    assert r["outcome"] == "sufficient" and r["calculation"][-1]["value"] == "70"


@pytest.mark.parametrize(
    "employer",
    [
        "我没有同一个雇主",
        "不是同个老板",
        "原是同一雇主，后来换了公司",
        "同一雇主但中间中断过",
        "不确定是否同一个雇主",
        "同一雇主，后来调到另一家公司",
    ],
)
def test_employer_or_continuity_must_be_verified(employer):
    r = check(
        f"香港，2026年4月5日入职，{employer}，四周每周17小时，连续性合约？", "zh-CN"
    )
    assert r["missing"] == "employer" and r["status"] == "ask"


@pytest.mark.parametrize(
    "hours",
    [
        "经理说每周18个钟才算",
        "每周18小时才算",
        "每周17小时左右",
        "不是每周17小时",
        "每周17小时，另记每周16小时",
        "17、17、17、16.779",
    ],
)
def test_quoted_or_ambiguous_hours_are_not_evidence(hours):
    r = check(
        "香港，2026年2月1日入职，同一雇主，首四周，" + hours + "，连续性合约？", "zh-CN"
    )
    assert r["status"] == "ask" and r["missing"] == "hours"


def test_weekly_line_numbers_and_tenure():
    r = check(
        "香港，2026年3月8日入职，雇主没变。首四个整星期工时\n20、\n15、\n27、\n17，连续性合约？",
        "zh-CN",
    )
    assert r["outcome"] == "shortfall"
    assert [v["line"] for v in r["facts"][-4:]] == [2, 3, 4, 5]
    r = check(
        "香港，2026年3月8日入职，同一雇主，还没满四个整星期，每周20小时，连续性合约？",
        "zh-CN",
    )
    assert r["missing"] == "tenure"


def test_rates_in_the_followup_are_dated_and_do_not_assume_a_split():
    r = check(
        "香港，2025年4月28日、5月4日合计9个小时，工资368港元，最低工资够吗？", "zh-CN"
    )
    question = r["questions"][0]
    assert all(s in question for s in ("2023-05-01", "40.00", "2025-05-01", "42.10"))
    assert len(r["sources"]) == 3 and r["amount"] is None and r["missing"] == "split"


@pytest.mark.parametrize(
    "start, hours, reason, outcome",
    [
        ("2025-03-02", [19, 19, 17, 24], "第3周 17 小时", "shortfall"),
        ("2026-03-01", [16, 25, 16, 19], "第1周 16 小时、第3周 16 小时", "shortfall"),
        ("2026-03-01", [18, 18, 18, 14], "68 小时", "sufficient"),
        ("2026-03-01", [18, 18, 18, 13], "67 小时", "shortfall"),
    ],
)
def test_first_four_week_explanation(start, hours, reason, outcome):
    values = "、".join(map(str, hours))
    r = check(f"香港，{start}入职，同一雇主，首四周工时{values}，连续性合约？", "zh-CN")
    assert r["outcome"] == outcome and r["amount"] is None and reason in r["summary"]
    for i, h in enumerate(hours, 1):
        assert f"第{i}周 {h} 小时" in r["formula"]


def test_spoken_dates_and_hours_across_a_revision():
    r = check(
        "香港，二零二六年這期兩張打卡記錄。\n四月三十號三個半鐘，\n五月二號一個半小時。"
        "計入最低工資的金額一共211.99港元。",
        "zh-HK",
    )
    assert r["formula"] == "3.5 × 42.10 + 1.5 × 43.10"
    assert r["amount"] == "212.00" and r["calculation"][-1]["value"] == "HKD 0.01"
    assert [f["line"] for f in r["facts"]] == [2, 3, 2, 3, 3]


@pytest.mark.parametrize(
    "spoken,expected",
    [
        ("半个钟", "20.00"),
        ("两小时三十分钟", "100.00"),
        ("十一個鐘頭", "440.00"),
        ("一百零二小时", "4080.00"),
        ("一百二十个钟", "4800.00"),
    ],
)
def test_spoken_time_forms(spoken, expected):
    r = check(f"香港2025年2月，做了{spoken}。最低工资多少？", "zh-CN")
    assert r["amount"] == expected


@pytest.mark.parametrize(
    "spoken",
    [
        "三四个钟",
        "三至四个钟",
        "不是六个钟",
        "负七小时",
        "大概八个半钟",
        "两个半钟左右",
        "半个小时不算",
        "七个钟半",
        "四小时和几个钟",
    ],
)
def test_uncertain_spoken_hour_is_not_a_firm_input(spoken):
    r = check(f"香港2025年2月，{spoken}。最低工资多少？", "zh-CN")
    assert r["missing"] == "hours" and r["amount"] is None


@pytest.mark.parametrize(
    "intro",
    [
        "入职2023年",
        "不是2023年",
        "2024年入职，去年",
        "2024年公告",
        "发薪日2024年",
        "没写年份",
    ],
)
def test_do_not_inherit_an_unrelated_year(intro):
    r = check(
        f"香港，{intro}。四月八号做了三小时。最低工资多少？", "zh-CN", "2026-01-07"
    )
    assert r["status"] == "ask" and r["missing"] == "date"


def test_spoken_week_series_with_corroboration_and_conflict():
    base = "香港，2026年2月1日入职，雇主没换，头四周工时十七、二十二、十八、十二个钟，连续性合约？"
    r = check(base + "最后一周才十二个钟。", "zh-CN")
    assert r["outcome"] == "sufficient" and r["calculation"][-1]["value"] == "69"
    assert check(base + "最后一周才九个钟。", "zh-CN")["missing"] == "hours"


def test_weekly_countable_hours_over_a_rule_quote():
    r = check(
        "香港，2025年8月3日第一次上班，同一雇主四周，每周核实的工时全是十八小时。"
        "同事说每周十九个钟才算连续性合约。",
        "zh-CN",
    )
    assert r["outcome"] == "sufficient" and r["calculation"][-1]["value"] == "72"
