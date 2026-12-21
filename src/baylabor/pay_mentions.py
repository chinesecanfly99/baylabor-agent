"""Conservative, literal pay observations. An observation is never a calculator input."""

import re
from dataclasses import dataclass
from decimal import Decimal

_PATTERN = re.compile(
    r"(?P<label>(?<![A-Za-z])(?:monthly salary|fixed monthly pay|base pay|base salary|gross pay|net pay|amount credited|bank deposit)|月薪|基本工资|基本工資|固定工资|固定工資|實發|实发|应发|應發|到账|到賬|到帳)"
    r"\s{0,6}(?:金[额額]|工[资資])?\s{0,6}(?:[为為是:：=]|约为|約為)?\s{0,6}"
    r"(?P<currency>人民币|人民幣|港币|港幣|港元|HKD|CNY|RMB|HK\$|￥|¥|美元|USD|US\$)?\s{0,6}"
    r"(?P<number>(?:\d{1,3}(?:[,，]\d{3}){1,3}|\d{1,10})(?:\.\d{1,4})?)"
    r"(?:\s{0,6}(?P<unit>万|萬|千|k))?"
    r"(?:\s{0,6}(?P<suffix>人民币|人民幣|港币|港幣|港元|HKD|CNY|RMB|美元|USD|元))?"
    r"(?![\d.]|[,，]\d|[a-zA-Z]|\s{0,6}(?:[万萬千kK亿億%％元]|人民币|人民幣|港币|港幣|港元|HKD|RMB|美元|USD|CNY|[-~至到–—～]\s{0,6}\d))",
    re.IGNORECASE,
)
_SCALE = {"万": 10000, "萬": 10000, "千": 1000, "K": 1000}
_TRANSLATE = str.maketrans("實發應資帳賬", "实发应资账账")


@dataclass(frozen=True)
class Observation:
    label: str
    value: Decimal
    currency: str
    quote: str
    line: int = 1
    explicit_currency: bool = False


_LABELS = {
    "monthly salary": "月薪",
    "fixed monthly pay": "固定工资",
    "base pay": "基本工资",
    "base salary": "基本工资",
    "net pay": "实发",
    "gross pay": "应发",
    "amount credited": "到账",
    "bank deposit": "到账",
}


def pay_mentions(text, region):
    for m in _PATTERN.finditer(text):
        units = {x.upper() for x in (m["currency"], m["suffix"]) if x and x != "元"}
        currencies = {
            "HKD"
            if x in {"港币", "港幣", "港元", "HKD", "HK$"}
            else "USD"
            if x in {"美元", "USD", "US$"}
            else "CNY"
            for x in units
        }
        if len(currencies) > 1:
            continue
        currency = next(iter(currencies), "HKD" if region == "HK" else "CNY")
        n = Decimal(re.sub("[,，]", "", m["number"])) * _SCALE.get(
            (m["unit"] or "").upper(), 1
        )
        if n > 10000000 or n != n.quantize(Decimal(".01")):
            continue
        label = _LABELS.get(m["label"].lower(), m["label"].translate(_TRANSLATE))
        yield Observation(
            label,
            n,
            currency,
            m[0][:100],
            1 + text.count("\n", 0, m.start()),
            bool(currencies),
        )


_PERIOD = re.compile(
    r"(?:(?i:pay period|pay month|salary month)|工资月份|工資月份|工资所属期|工資所屬期|薪资月份|薪資月份|计薪月|計薪月|所属月份|所屬月份|工资期间|工資期間|薪酬月份)\s{0,6}[:：]?\s{0,6}(20\d\d)[-/年.](\d{1,2})(?!\d)|(?P<year>20\d\d)[-/年.](?P<month>\d{1,2})月?\s{0,6}(?:工资|工資|薪资|薪資|月薪|(?i:payroll|pay |wages))"
)


def pay_period(item):
    if re.search(
        r"20\d\d[-/年.]\d{1,2}月?\s*(?:(?:至|到|~|[–—～]|(?i:to))\s*(?:20\d\d[-/年.])?|-\s*20\d\d[-/年.])\d{1,2}(?!\d)",
        item.excerpt,
    ) and _PERIOD.search(item.excerpt):
        return "", "工资月不明"
    periods = {
        (m[1] or m["year"], int(m[2] or m["month"]))
        for m in _PERIOD.finditer(item.excerpt)
    }
    if periods:
        year, month = next(iter(periods))
        if len(periods) == 1 and 1 <= month <= 12:
            return f"{year}-{month:02}", "原文工资月"
        return "", "工资月不明"
    return item.date[:7], "暂按材料日期，工资月待确认"
