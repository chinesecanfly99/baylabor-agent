"""Literal, local-only review checks with synthetic payslips."""

from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace

import pytest

from baylabor.case_record import LIMIT, attach, trace


def project(*extracts, region="HK", lang="zh-CN"):
    return SimpleNamespace(
        region=region,
        lang=lang,
        topics=[],
        wages=[
            SimpleNamespace(period="2026-09", due=Decimal(16000), paid=Decimal(9000)),
            SimpleNamespace(
                period="2026-10", due=Decimal("18000.25"), paid=Decimal(15000)
            ),
        ],
        evidence=[
            SimpleNamespace(name="copy.txt", date="2026-10-31", excerpt=excerpt)
            for excerpt in extracts
        ],
    )


def test_literal_sources_and_columns_survive_ocr_and_localisation():
    month = "薪資所屬月份：２０２６年１０月"
    gross = "應發工資合計（港幣）：１８，０００．２５"
    net = "實發薪金 ＨＫ＄ １．５萬"
    raw = f"📎 轉錄\r\n本期 {month}\r\n\r\n{gross}；{net}"
    p = project(raw, lang="zh-HK")
    snapshot = deepcopy(p)
    entries, counts = trace(p)
    assert p == snapshot
    assert counts == {"same": 2}
    assert [x["worksheet"] for x in entries] == ["18,000.25", "15,000.00"]
    assert [x["field"] for x in entries] == ["應發", "實發"]
    for entry, quote in zip(entries, [gross, net], strict=True):
        assert entry["file"] == 1 and entry["line"] == 4
        assert entry["period"] == "2026-10" and entry["currency"] == "HKD"
        assert entry["period_quote"] == month and entry["period_line"] == 2
        assert raw[entry["start"] : entry["end"]] == entry["quote"] == quote


@pytest.mark.parametrize(
    ("period", "field", "region", "expected"),
    [
        ("Payroll month: 2026/10", "Net salary (HKD): 15k", "HK", "same"),
        ("Salary period 2026-10", "Bank credit HKD 14,999.99", "HK", "different"),
        ("2026年10月工资", "实付工资人民币1.5万元", "PRC", "same"),
        ("工资所属期：2026.10", "银行入账金额：CNY 15,000", "PRC", "same"),
        ("2026年10月薪金", "銀行入賬 HKD 15,000", "HK", "same"),
        ("薪酬月份 2026-10", "净工资（元）: 15000", "PRC", "no_currency"),
        ("计薪月 2026-10", "实发 15000 元", "HK", "no_currency"),
        ("工资月份 2026-10", "实发 USD 15000", "HK", "other_currency"),
        ("Pay period: 2026-09", "Net pay HKD 15000", "HK", "different"),
        ("Pay period: 2026-08", "Net pay HKD 15000", "HK", "no_row"),
        ("Pay period: 2026-10", "Monthly salary HKD 15000", "HK", "terms"),
    ],
)
def test_labelled_month_never_falls_back_to_receipt_date(
    period, field, region, expected
):
    entries, counts = trace(project(f"{period}\r{field}", region=region))
    assert counts == {expected: 1}
    entry = entries[0]
    assert entry["quote"] == field and entry["line"] == 2
    assert entry["period_quote"] == period and entry["period_line"] == 1
    if "2026-09" in period:
        assert entry["worksheet"] == "9,000.00"
    if expected not in {"same", "different"}:
        assert entry["worksheet"] == ""


@pytest.mark.parametrize(
    "header",
    [
        "",
        "凭证日期：2026-10-31",
        "到账日期：2026-10 工资转账",
        "Pay date 2026-10",
        "Pay period 2026-10-01 to 2026-11-01",
        "工资月份 2026年10月到11月",
        "工资月份 2026-10/11",
        "工资月份 2026-10\n另含上月",
        "工资月份 2026-10\n次月",
        "工资月份 2026-10\n另含九月",
        "Pay month 2026-10\nNov 2026",
        "工资月份 2026-10\n2026-09",
        "工资月份 2026-10，薪资月份 2026-09",
        "工资期间 2026-13",
    ],
)
def test_no_receipt_date_or_partial_month_inference(header):
    entries, counts = trace(project(header + "\n实发 HKD 15000"))
    assert counts == {"unclear": 1}
    assert entries[0]["worksheet"] == entries[0]["period"] == ""
    assert entries[0]["period_quote"] == "" and entries[0]["period_line"] is None


@pytest.mark.parametrize(
    "text",
    [
        "应发/实发 HKD 15000",
        "Gross pay and Net pay HKD 15,000",
        "实发 HKD 15000 / HKD 8000",
        "实发 HKD 15000\n/ HKD 8000",
        "实发 HKD 15000\r\n/ HKD 8000\r\n备注",
        "实发 HKD 15000\n另有 HKD 7000",
        "实发 HKD 15000，实发 HKD 8000",
        "实发 HKD 15000\n到账 HKD 8000",
        "实发 HKD 15000，实发 HKD 15000",
    ],
)
def test_ambiguous_fields_do_not_pick_or_sum_a_value(text):
    raw = "工资月份 2026-10\n" + text
    entries, counts = trace(project(raw))
    assert entries and counts == {"unclear": len(entries)}
    assert len({x["start"] for x in entries}) == len(entries)
    for entry in entries:
        assert raw[entry["start"] : entry["end"]] == entry["quote"]
        assert entry["reason"] == "ambiguous_amount" and not entry["worksheet"]


@pytest.mark.parametrize(
    "text",
    [
        "年内累计实发 HKD 15000",
        "年初至今实发 HKD 15000",
        "实发 HKD 15000（冲账）",
        "已沖銷：到賬 HKD 15000",
        "未到账 HKD 15000",
        "实发 HKD 15000\n该笔已退回",
        "Net pay HKD 15000 (YTD)",
        "Net pay HKD 15000, reversed",
        "Estimated net pay HKD 15000",
    ],
)
def test_cumulative_or_unconfirmed_payment_never_matches(text):
    entries, counts = trace(project("工资月份 2026-10\n" + text))
    assert counts == {"unclear": 1}
    assert entries[0]["reason"] == "unconfirmed" and not entries[0]["worksheet"]


def test_conflict_scope_is_the_pay_month_even_when_files_have_identical_names():
    p = project(
        "工资月份 2026-09\n实发 HKD 9000",
        "工资月份 2026-10\n实发 HKD 15000",
        "工资月份 2026-10\n到账 RMB 15000",
    )
    entries, counts = trace(p)
    assert counts == {"same": 1, "unclear": 1, "other_currency": 1}
    assert [x["file"] for x in entries] == [1, 2, 3]
    assert entries[1]["reason"] == "mixed_currency"
    assert entries[1]["worksheet"] == entries[2]["worksheet"] == ""
    assert entries[2]["currency"] == "CNY"


def test_two_currencies_on_one_slip_are_never_converted_or_compared():
    p = project("工资月份 2026-10\n应发 HKD 18000.25，实发人民币15000")
    entries, counts = trace(p)
    assert counts == {"unclear": 1, "other_currency": 1}
    assert entries[0]["reason"] == "mixed_currency"
    assert all(not entry["worksheet"] for entry in entries)


def test_later_currency_conflict_cannot_hide_beyond_cap():
    p = project(
        "Pay month 2026-10\nNet pay HKD 15000",
        *["Monthly salary 1000\n" * 30 for _ in range(4)],
        "Pay month 2026-10\nNet pay USD 15000",
    )
    entries, counts = trace(p)
    assert len(entries) == LIMIT
    assert counts == {"unclear": 1, "terms": 120, "other_currency": 1}
    assert entries[0]["reason"] == "mixed_currency" and not entries[0]["worksheet"]


def test_dont_join_lines_or_accept_malformed_amounts():
    for field in (
        "Net pay\nHKD 15000",
        "实发 HKD 15,00",
        "实发 HKD 15000.009",
        "实发 HKD 15000人民币",
    ):
        entries, counts = trace(project("工资月份 2026-10\n" + field))
        assert not counts and not entries


def test_review_sheet_includes_only_the_literal_month_and_amount_not_adjacent_text():
    p = project("private note\nPay month 2026-10\nYTD Net pay HKD 15000", lang="en")
    report = {"sections": [], "sheets": {}}
    letter = {"payment_letter": True}
    record = attach(
        p, {"reports": [report, letter], "followup": {"issues": []}, "steps": []}
    )
    assert record["action"] == "evidence" and record["flags"] == {"unclear": 1}
    row = report["sheets"]["Review trail"][1]
    assert row[0] == "#1 L3" and row[-1] == "L2 Pay month 2026-10"
    assert row[6] == "" and "Verify payment status" in row[7]
    assert "private note" not in str(report)
    assert letter == {"payment_letter": True}


def test_unusable_extract_does_not_close_pay_review():
    p = project("工资月份 2026-10\n实发 HKD 15000人民币")
    result = {
        "reports": [{"sections": [], "sheets": {}}],
        "followup": {"issues": []},
        "steps": [],
    }
    record = attach(p, result)
    assert record["action"] == "evidence"
    assert not record["entries"] and not result["reports"][0]["sheets"]
