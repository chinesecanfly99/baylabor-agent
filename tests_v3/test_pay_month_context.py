"""Keep a bare payroll row distinct from document dates and transaction dates."""

from decimal import Decimal
from types import SimpleNamespace

import pytest
from baylabor.case_record import trace


def read(*texts):
    files = [
        SimpleNamespace(name=f"{i}.txt", date="2024-05-02", excerpt=text)
        for i, text in enumerate(texts)
    ]
    row = SimpleNamespace(period="2024-05", due=Decimal(8070), paid=Decimal(7900))
    return trace(
        SimpleNamespace(lang="zh-CN", region="HK", wages=[row], evidence=files)
    )


@pytest.mark.parametrize(
    "row,month",
    [
        ("2024年5月 实发 HKD 7900", "2024年5月"),
        ("2024年05月应发 HKD 8070，实发 HKD 7900", "2024年05月"),
        ("  ２０２４年５月　實發 港幣 7,900", "２０２４年５月"),
        ("2024年5月\t应发 HKD 8070 | 实发 HKD 7900\n", "2024年5月"),
    ],
)
def test_single_payroll_row_keeps_literal_offsets(row, month):
    entries, counts = read(row)
    assert entries and counts == {"same": len(entries)}
    assert entries[-1]["field"] == "实发"
    for entry in entries:
        assert entry["period"] == "2024-05" and entry["period_quote"] == month
        assert entry["period_line"] == entry["line"] == 1
        assert row[entry["start"] : entry["end"]] == entry["quote"]


@pytest.mark.parametrize(
    "text",
    [
        "2024年5月打印 实发 HKD 7900",
        "2024年5月 签发 实发 HKD 7900",
        "2024年5月提交\n实发 HKD 7900",
        "2024年5月制表，实发 HKD 7900",
        "2024年5月导出 实发 HKD 7900",
        "签发日期2024年5月 实发 HKD 7900",
        "2024年5月 实发 HKD 7900 制表",
        "2024年5月 实发 HKD 7900（打印）",
        "2024年5月 应发 HKD 8070，签发 实发 HKD 7900",
        "2024年5月\n实发 HKD 7900",
        "2024年5月2日 实发 HKD 7900",
        "2024年5月 到账 HKD 7900",
        "2024年5月 实发 HKD 7900；2024年6月 实发 HKD 7900",
        "2024年5月至6月 实发 HKD 7900",
        "2024年13月 实发 HKD 7900",
        "2024年5月 实发 HKD 7900 另有 HKD 300",
        "2024年5月 实发 HKD 7900 上月工资",
        "2024年5月 实发 HKD 7900\n签发日期待查",
    ],
)
def test_unscoped_date_is_not_a_payroll_month(text):
    entries, counts = read(text)
    assert entries and counts == {"unclear": len(entries)}
    assert all(not e["period"] and not e["worksheet"] for e in entries)


@pytest.mark.parametrize(
    "text,status,reason",
    [
        ("2024年5月 实发 7900", "no_currency", ""),
        ("2024年5月 实发 CNY 7900", "other_currency", ""),
        ("2024年4月 实发 HKD 7900", "no_row", ""),
        ("2024年5月 实发 HKD 7900 已冲销", "unclear", "unconfirmed"),
        (
            "2024年5月 实发 HKD 7900；2024年5月 实发 HKD 7000",
            "unclear",
            "ambiguous_amount",
        ),
        ("2024年5月 实发 HKD 7900 实发 HKD 7900", "unclear", "ambiguous_amount"),
    ],
)
def test_other_month_currency_and_status_barriers_are_preserved(text, status, reason):
    entries, counts = read(text)
    assert entries and counts == {status: len(entries)}
    for entry in entries:
        assert entry["reason"] == reason and not entry["worksheet"]


def test_mixed_currencies_are_detected_across_bare_and_explicit_rows():
    rows = ("2024年5月 实发 HKD 7900", "工资月份：2024年5月 实发 CNY 7900")
    entries, counts = read(*rows)
    assert counts == {"unclear": 1, "other_currency": 1}
    assert entries[0]["reason"] == "mixed_currency"
    for entry, text in zip(entries, rows, strict=True):
        assert text[entry["start"] : entry["end"]] == entry["quote"]
