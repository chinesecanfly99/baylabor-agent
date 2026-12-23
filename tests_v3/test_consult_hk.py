"""Synthetic local checks. These tests never load saved consultations or benchmarks."""

import json

import pytest
from baylabor.consult_hk import check, rate_claim


@pytest.mark.parametrize(
    "day,amount",
    [
        ("2019-05-01", "375.00"),
        ("2023-04-30", "375.00"),
        ("2023-05-01", "400.00"),
        ("2025年4月30日", "400.00"),
        ("2025年5月1日", "421.00"),
        ("2026-04-30", "421.00"),
        ("2026-05-01", "431.00"),
        ("2026年8月", "431.00"),
    ],
)
def test_change_applies_on_work_date(day, amount):
    result = check(f"香港，{day}共10小时，工资{amount}港元。足最低工资吗？", "zh-CN")
    assert result["outcome"] == "sufficient" and result["amount"] == amount
    assert result["check_id"] == "minimum_wage"
    assert result["missing"] == ""
    assert all(
        x["url"].startswith(("https://www.labour.gov.hk/", "https://www.info.gov.hk/"))
        for x in result["sources"]
    )


def test_mixed_rate_order_and_one_cent():
    r = check(
        "Hong Kong. Worked 3 hours on 1 May 2026, 2 hours on 30 April 2026.\n"
        "Countable pay HKD 213.49. Is the minimum wage met?",
        "en",
    )
    assert r["outcome"] == "shortfall" and r["amount"] == "213.50"
    assert r["calculation"][-1]["value"] == "HKD 0.01"
    assert r["facts"][-1]["line"] == 2 and len(r["sources"]) == 3
    assert r["formula"] == "3 × 43.10 + 2 × 42.10"


def test_partial_hours_and_payday():
    r = check(
        "香港發薪日2026-05-02，2026-04-29工作7小時30分鐘，本期可計入工資315.75港元。最低工資？",
        "zh-HK",
    )
    assert (
        r["status"] == "ok" and r["as_of"] == "2026-04-29" and r["amount"] == "315.75"
    )
    assert r["title"] == "法定最低工資核對"


@pytest.mark.parametrize(
    "topic,missing",
    [
        ("工作8小时", "date"),
        ("2026-02-29 工作7小时", "date"),
        ("2019-03-03 工作8小时", "date"),
        ("2027-06-01 工作8小时", "date"),
        ("發薪日2026年6月2日，共8小時", "date"),
        ("2025-05-01 没有工时", "hours"),
        ("2025-05-01 大约8小时", "hours"),
        ("2025-05-01 10到12小时", "hours"),
        ("2025-05-01 每天工作6小时", "hours"),
        ("2025-05-01 7小时90分钟", "hours"),
        ("2025-05-01 10小时半", "hours"),
        ("2025-05-01 -3小时", "hours"),
        ("2025-05-01 共7小时其中有1小时饭休", "hours"),
        ("2025-05-01 實習學生4小時", "coverage"),
        ("2026-04-30至2026-05-01共10小时", "split"),
        ("2026-04-30、2026-05-01工时7小时及3小时", "split"),
    ],
)
def test_wage_ambiguity(topic, missing):
    result = check("香港，" + topic + "，可计入工资400港元，最低工资达标？", "zh-CN")
    assert result["status"] == "ask" and result["questions"]
    assert (
        result["outcome"] == "unknown"
        and result["amount"] is None
        and result["missing"] == missing
    )


@pytest.mark.parametrize(
    "pay",
    [
        "",
        "实发工资900",
        "工资1.2万",
        "工资420, 工资600",
        "工资900美元",
        "工资95074612344",
    ],
)
def test_estimate_without_comparable_pay(pay):
    r = check(
        "香港，工作10小时，" + pay + "，最低工资该是多少？", "zh-CN", "2026-10-05"
    )
    assert (
        r["amount"] == "431.00"
        and r["status"] == "estimate"
        and r["outcome"] == "unknown"
    )
    assert r["missing"] == "wage" and r["facts"][0]["line"] == 0


@pytest.mark.parametrize(
    "start,hours,outcome",
    [
        ("2025-12-21", "18,18,18,18", "sufficient"),
        ("2025-12-21", "18,18,25,17", "shortfall"),
        ("2026-01-18", "17,17,17,17", "sufficient"),
        ("2026-01-18", "16,27,27,17", "shortfall"),
        ("2026-01-18", "21.5,18,17,11.5", "sufficient"),
        ("2026-01-18", "21.5,18,17,11.49", "shortfall"),
        ("2026-01-18", "18,?,20,11", "unknown"),
        ("2026-01-18", "18,17,200,11", "unknown"),
        ("2026-01-04", "18,18,18,18", "unknown"),
    ],
)
def test_continuity_boundary(start, hours, outcome):
    r = check(
        f"香港，新入职日期{start}，同一雇主的首四周工时{hours}，有连续性合约吗？",
        "zh-CN",
    )
    assert r["outcome"] == outcome and r["check_id"] == "continuous_contract"
    assert r["amount"] is None
    if outcome == "unknown":
        assert r["status"] == "ask" and r["questions"]


def test_english_weekly_hours():
    r = check(
        "Hong Kong. I joined the same employer on 1 February 2026 for four weeks, "
        "each week 17 hours. Continuous contract?",
        "en",
    )
    assert r["status"] == "ok" and r["calculation"][-1]["value"] == "68"


@pytest.mark.parametrize(
    "phrase,missing",
    [
        ("首四周 18,18,18,18", "employer"),
        ("不是同一僱主 首四周 18,18,18,18", "employer"),
        ("同一僱主未滿四週 18,18,18,18", "tenure"),
        ("同一僱主近四星期共68小時", "hours"),
        ("同一僱主近四星期 13,19,21,18", "hours"),
    ],
)
def test_no_inferred_continuity(phrase, missing):
    r = check("香港截至2026-04-25，" + phrase + "，有連續性合約嗎？", "zh-HK")
    assert r["status"] == "ask" and r["missing"] == missing


@pytest.mark.parametrize(
    "statement,outcome,amount",
    [
        ("香港，2026年4月最低時薪是42.10港元嗎？", "supported", "42.10"),
        ("香港，2026年5月最低工資每小時42.1元？", "unsupported", "43.10"),
        ("2023-04-28，37.5港元是香港法定最低时薪吗？", "supported", "37.50"),
        (
            "Hong Kong. Is the statutory minimum wage HK$43.10 in August 2026?",
            "supported",
            "43.10",
        ),
        (
            "Hong Kong on 1 May 2025. The minimum wage is still HKD 40, correct?",
            "unsupported",
            "42.10",
        ),
        ("香港，法定最低时薪是43.10？", "unverified", None),
        ("香港，2025年3月和5月法定最低时薪是40港元还是42.1？", "unverified", None),
        ("香港，2026年4月法定最低时薪是43美元？", "unverified", None),
        ("香港，2027年6月法定最低时薪仍是43.1港元？", "unverified", None),
    ],
)
def test_hourly_rate_claim(statement, outcome, amount):
    r = rate_claim(statement, "zh-CN")
    assert r["check_id"] == "hourly_rate" and r["outcome"] == outcome
    assert r["amount"] == amount


def test_no_private_input_or_state_shared_between_cases():
    prompt = "香港，2026-06-01工作10小时，可计入工资418港元。够最低工资？"
    before = check(prompt, "zh-CN")
    after = check(
        prompt + "\n来信人：匿名学员QZZ；模拟电话：0009990000；出生日期2001-02-01",
        "zh-CN",
    )
    assert before == after and before["status"] == "risk"
    assert "0009990000" not in json.dumps(after) and "QZZ" not in json.dumps(after)
    after["facts"].clear()
    assert check(prompt, "zh-CN") == before
    assert rate_claim(prompt, "zh-CN") is None
    assert (
        check("香港工作10小时，工作日期未知，最低工资？", "zh-CN", "2026-06-30")[
            "missing"
        ]
        == "date"
    )


@pytest.mark.parametrize(
    "text",
    [
        "",
        "香港想问假期",
        "内地最低工资",
        "香港和深圳轮岗最低工资",
        "香港最低时薪和连续性合约如何核实",
        "香港最低工资" + "x" * 17000,
    ],
)
def test_other_routes(text):
    assert check(text, "zh-CN") is None and rate_claim(text, "zh-CN") is None


def test_month_precision_preserved_and_stale_form_date_ignored():
    r = check(
        "香港2025年7月工作10小时，工资       421港元。最低工资？", "zh-HK", "2026-11-05"
    )
    assert r["amount"] == "421.00"
    assert r["facts"][0]["value"] == "2025-07"
    assert r["facts"][1]["label"] == "2025-07"
    assert r["status"] == "ok"


def test_long_whitespace_and_explicit_date_do_not_produce_wage():
    r = check(
        "香港最低工资，工作5小时，本期工资" + " " * 12000 + "2026年5月8日", "zh-CN"
    )
    assert r["status"] == "estimate" and r["missing"] == "wage"
