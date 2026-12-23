"""Locate literal amounts for the private review trail. Never infer a pay month
from a file date, or carry an amount, currency or label across a line break.
"""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from .pay_mentions import Observation, pay_mentions

# One code point in, one out. Offsets always address the unmodified extract.
_WIDTH = str.maketrans(
    {n: n - 0xFEE0 for n in range(0xFF01, 0xFF5F)}
    | {ord("　"): " ", ord("–"): "-", ord("—"): "-"}
)
_MONTH = re.compile(r"(?<!\d)(20\d\d)[ \t]*[-/年.][ \t]*(\d{1,2})(?!\d)(?:[ \t]*月)?")
_BEFORE_MONTH = re.compile(
    r"(?:(?<![a-z])(?:pay|payroll|salary|wage) (?:period|month)"
    r"|(?:工[资資]|薪[资資酬金])(?:所[属屬])?(?:月份?|期[间間]?)"
    r"|[计計]薪月份?|(?<!\w)所[属屬]月份)[ \t]*[:=]?[ \t]*$",
    re.IGNORECASE,
)
_AFTER_MONTH = re.compile(
    r"[ \t]*(?:工[资資]|薪[资資金酬]|月薪|payroll|pay(?!\s*date)|wages)(?![a-z])",
    re.IGNORECASE,
)
_RANGE = re.compile(
    r"\s*(?:(?:[-/.,~、至到和及或与與]|to|through|and|or)\s*\d|\d{1,2}[日号號])",
    re.IGNORECASE,
)
_DATE_LABEL = re.compile(
    r"(?:日期|[凭憑][证證]|[发發]薪日|到[账賬帳]日?|[发發]放日|date)[ \t]*[:=]?[ \t]*$",
    re.IGNORECASE,
)


def _pay_month(text):
    """Only a single explicit, non-range payroll month can cover an extract."""
    matches = list(_MONTH.finditer(text))
    if not matches or len({(m[1], int(m[2])) for m in matches}) != 1:
        return None
    if re.search(
        r"(?:\d{1,2}|[一二三四五六七八九十]+)[ \t]*月|[上下次跨前][个個]?月|[上下]期|"
        r"(?:last|next|previous|prior) month|"
        r"(?<![a-z])(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+20\d\d",
        _MONTH.sub(" ", text),
        re.IGNORECASE,
    ):
        return None
    reference = None
    for m in matches:
        if not 1 <= int(m[2]) <= 12 or _RANGE.match(text, m.end()):
            return None
        prefix = _BEFORE_MONTH.search(text[: m.start()])
        suffix = _AFTER_MONTH.match(text, m.end())
        if not prefix and (not suffix or _DATE_LABEL.search(text[: m.start()])):
            continue
        start = prefix.start() if prefix else m.start()
        end = m.end() if prefix else suffix.end()
        reference = reference or (f"{m[1]}-{int(m[2]):02d}", start, end)
    return reference


# Keep the existing Decimal, unit, precision and upper-bound checks. Only
# substitute a recognised label while parsing, never while displaying a quote.
_LABELS = {
    "应发": r"[应應][发發](?:工[资資]|薪金)?(?:合[计計]|[总總][额額])?|gross (?:pay|wages|salary)",
    "实发": r"[实實][发發](?:工[资資]|薪金)?(?:合[计計]|[总總][额額])?|[实實]付工[资資]|"
    r"[实實][际際][发發]放|[净淨]工[资資]|net (?:pay|wages|salary)|take[- ]home pay",
    "到账": r"(?:[银銀]行)?[到入][账賬帳]|amount credited|bank (?:deposit|credit)",
    "月薪": r"月薪(?![金酬资資])|monthly salary",
    "固定工资": r"固定工[资資]|fixed monthly pay",
    "基本工资": r"基本工[资資]|base (?:pay|salary)",
}
_FIELD = re.compile(
    r"(?<![a-z])(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _LABELS.items()) + ")",
    re.IGNORECASE,
)
COMPARABLE = {"实发", "应发", "到账"}
_CURRENCY = re.compile(
    r"(?P<HKD>港[币幣元]|HKD|HK\$)|(?P<CNY>人民[币幣]|CNY|RMB|[¥￥])"
    r"|(?P<USD>美[元金]|USD|US\$)|(?P<other>澳[门門][币幣]|MOP|EUR|GBP|JPY|[€£])",
    re.IGNORECASE,
)
_UNIT = re.compile(
    r"\(\s*(港[币幣元]|HKD|HK\$|人民[币幣]|CNY|RMB|USD|US\$|美元|元)\s*\)\s*[:=]?",
    re.IGNORECASE,
)


def _unwrap_unit(match):
    # Payslip labels often read "Net pay (HKD):" or "实发工资（元）".
    # A bare 元 still does not specify a currency.
    code = "" if match[1] == "元" else match[1]
    return code.rjust(len(match[0]))


_UNCONFIRMED = re.compile(
    r"累[计計]|年初至今|合并|合併|[冲沖][正销銷抵回减減账賬帳]|[红紅][冲沖]|"
    r"撤[销銷回]|作[废廢]|[过過]期|退回|退票|退款|扣回|"
    r"未[曾有能]?|[没沒]有?|并非|並非|不是|待[发發付定确確]|[预預][估计計]|"
    r"(?<![合契])[约約][为為]?|假[设設]|例如|可能|是否|更正|[补補][发發]|[?]|"
    r"\b(?:ytd|year[- ]to[- ]date|cumulative|revers(?:al|ed)|cancelled|canceled|"
    r"void(?:ed)?|not|unpaid|pending|estimated?|draft|example|approx(?:imately)?)\b",
    re.IGNORECASE,
)
_CONTINUATION = re.compile(
    r"^[ \t]*(?:(?:[/+~、或至]|另[有付]|or\b|to\b)[ \t]*)?"
    r"(?:(?:" + _CURRENCY.pattern + r")[ \t]*)?\d[\d,.]*(?!\d)"
    r"[ \t]*(?:[万萬千k元]|$)",
    re.IGNORECASE | re.MULTILINE,
)


@dataclass(frozen=True)
class Located:
    observation: Observation
    line: int
    start: int
    end: int
    reason: str


def _amounts(text, region):
    offset = 0
    for line, raw in enumerate(text.splitlines(keepends=True), 1):
        fields = list(_FIELD.finditer(raw))
        hits = []
        for index, field in enumerate(fields):
            stop = fields[index + 1].start() if index + 1 < len(fields) else len(raw)
            tail = _UNIT.sub(_unwrap_unit, raw[field.end() : stop])
            alias = field.lastgroup
            obs = next(pay_mentions(alias + tail, region), None)
            if obs is None or not (alias + tail).startswith(obs.quote):
                continue
            end = field.end() + len(obs.quote) - len(alias)
            hits.append((obs, field.start(), end))
        # A single amount for two labels, or a second unlabelled figure, is
        # not enough to pick a worksheet column or select the "right" figure.
        residual = raw
        for _, start, end in reversed(hits):
            residual = residual[:start] + " " + residual[end:]
        ambiguous = len(fields) != len(hits) or re.search(
            r"\d", _MONTH.sub("", residual)
        )
        for obs, start, end in hits:
            yield Located(
                obs,
                line,
                offset + start,
                offset + end,
                "ambiguous_amount" if ambiguous else "",
            )
        offset += len(raw)


def locate(evidence, region):
    """Check all extracts before the display cap, including later conflicts."""
    records = []
    currencies = defaultdict(set)
    for item in evidence:
        text = item.excerpt.translate(_WIDTH)
        month = _pay_month(text)
        records.append((item, text, month))
        if month and any(m.lastgroup in COMPARABLE for m in _FIELD.finditer(text)):
            currencies[month[0]].update(m.lastgroup for m in _CURRENCY.finditer(text))
    for file, (item, text, month) in enumerate(records, 1):
        period, start, end = month or ("", 0, 0)
        month_line = len(text[: start + 1].splitlines()) if month else None
        hits = list(_amounts(text, region))
        labels = Counter(x.observation.label for x in hits)
        credits = {
            x.observation.value for x in hits if x.observation.label in {"实发", "到账"}
        }
        unconfirmed = _UNCONFIRMED.search(text)
        extra_amount = _CONTINUATION.search(_MONTH.sub(" ", text).replace("\r", "\n"))
        for hit in hits:
            obs = hit.observation
            reason = hit.reason
            if len(currencies[period]) > 1:
                reason = "mixed_currency"
            elif unconfirmed:
                reason = "unconfirmed"
            elif (
                extra_amount
                or labels[obs.label] > 1
                or (obs.label in {"实发", "到账"} and len(credits) > 1)
            ):
                reason = "ambiguous_amount"
            source = {
                "file": file,
                "line": hit.line,
                "name": item.name,
                "quote": item.excerpt[hit.start : hit.end],
                "start": hit.start,
                "end": hit.end,
                "period": period,
                "period_quote": item.excerpt[start:end],
                "period_line": month_line,
            }
            yield obs, source, reason
