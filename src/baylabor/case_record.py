"""Create a human-reviewable trail from the current request only.

Nothing here promotes extracted text into a payroll input or authorises a write.
The caller has finished all MCP calls and localisation before attaching this.
"""

import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from . import policy_review
from .case_evidence import COMPARABLE
from .case_evidence import locate as _locate

_ROW_MONTH = re.compile(
    r"^[ \t　]*(?P<month>[2２][0０]\d{2}年\d{1,2}月)[ \t　]*"
    r"(?=[应應实實][发發])"
)
_MONTH_PREFIX = "工资月份："
_ROW_SEPARATORS = " \t　,，;；|｜"


def _pay_row(item, region):
    """Accept a bare year/month only on a complete, single-line payroll row."""
    text = item.excerpt
    header = _ROW_MONTH.match(text)
    if not header or len(text.splitlines()) != 1:
        return False
    cursor = header.end()
    found = False
    for observation, source, _ in _locate([item], region):
        if observation.label not in {"应发", "实发"}:
            return False
        between = text[cursor : source["start"]].strip(_ROW_SEPARATORS)
        if between and (not found or between != header["month"]):
            return False
        cursor = source["end"]
        found = True
    # Free text such as a print date, memo or later transaction disqualifies
    # the inference. An explicit reversal stays subject to the usual veto.
    return found and text[cursor:].strip() in {"", "已冲销", "已沖銷"}


def locate(evidence, region):
    """Preserve the original source coordinates and cross-file conflict checks."""
    prepared = []
    prefixed = set()
    for index, item in enumerate(evidence, 1):
        if _pay_row(item, region):
            prefixed.add(index)
            item = SimpleNamespace(name=item.name, excerpt=_MONTH_PREFIX + item.excerpt)
        prepared.append(item)
    for observation, source, reason in _locate(prepared, region):
        if source["file"] in prefixed:
            source["start"] -= len(_MONTH_PREFIX)
            source["end"] -= len(_MONTH_PREFIX)
            source["period_quote"] = source["period_quote"].removeprefix(
                _MONTH_PREFIX
            ).lstrip(" \t　")
        yield observation, source, reason

LIMIT = 120
FIELDS = {
    "应发": ("应发", "應發", "Gross pay"),
    "实发": ("实发", "實發", "Net pay"),
    "到账": ("到账", "到賬", "Bank credit"),
    "基本工资": ("基本工资", "基本工資", "Base pay"),
    "固定工资": ("固定工资", "固定工資", "Fixed pay"),
    "月薪": ("月薪", "月薪", "Monthly salary"),
}
STATUSES = {
    "other_currency": (
        "币种不同，未比对",
        "幣別不同，未比對",
        "Different currency, excluded",
    ),
    "unclear": ("核实工资所属月", "核實工資所屬月份", "Check the pay month"),
    "terms": (
        "核实约定与适用期间",
        "核實約定及適用期間",
        "Check terms and effective period",
    ),
    "no_row": ("缺少当月工资记录", "欠缺該月工資紀錄", "Monthly entry missing"),
    "same": ("数字相符，口径待核", "數字相符，口徑待核", "Figures match, check basis"),
    "different": ("与手填金额不同", "與輸入金額不同", "Differs from worksheet"),
    "no_currency": ("原文未列币种", "原文未列幣別", "Currency not specified"),
}
REASONS = {
    "mixed_currency": (
        "同月出现多种币种，请分开核对",
        "同月出現多種幣別，請分開核對",
        "Multiple currencies in this pay month. Review separately.",
    ),
    "ambiguous_amount": (
        "金额归属不清，请核对分项及笔数",
        "金額歸屬不清，請核對分項及筆數",
        "Check which amounts belong to each field or payment.",
    ),
    "unconfirmed": (
        "请核实款项状态及是否为当月金额",
        "請核實款項狀態及是否為當月金額",
        "Verify payment status and whether this is a monthly figure.",
    ),
}
ACTIONS = {
    "evidence": (
        "核对材料原文及工资所属月",
        "核對文件原文及工資月份",
        "Check the extracts and pay months",
    ),
    "reply": (
        "核对回信内容与付款条件",
        "核對回覆內容和付款條件",
        "Verify reply and payment terms",
    ),
    "clarify": (
        "先核实有分歧的记录",
        "先核實有分歧的紀錄",
        "Resolve conflicting records",
    ),
    "sources": (
        "核实原文与事件当时的适用版本",
        "核實原文及事發當時適用的版本",
        "Check original sources and versions at the event date",
    ),
    "settlement": (
        "核实跨月款项的所属期间",
        "核實跨月款項的所屬期間",
        "Check which period the extra payment covers",
    ),
    "review": (
        "逐项核对草稿和原件",
        "逐項核對草稿和原件",
        "Check drafts against originals",
    ),
    "retry": (
        "部分步骤未完成，请核实后重试",
        "部分步驟未完成，請核實後重試",
        "Some steps are incomplete. Review before retrying.",
    ),
}


def trace(p):
    """Return review entries and counts. Offsets slice the supplied extract
    as excerpt[start:end]. The first line and the first file are numbered 1.
    """
    language = ("zh-CN", "zh-HK", "en").index(p.lang)
    currency = "HKD" if p.region == "HK" else "CNY"
    wages = {w.period: w for w in p.wages}
    entries = []
    counts = Counter()
    for obs, source, reason in locate(p.evidence, p.region):
        row = wages.get(source["period"])
        value = None
        if obs.currency != currency:
            state = "other_currency"
        elif obs.label not in COMPARABLE:
            state = "terms"
        elif not source["period"]:
            state = "unclear"
        elif not obs.explicit_currency:
            state = "no_currency"
        elif reason:
            state = "unclear"
        elif row is None:
            state = "no_row"
        else:
            value = row.due if obs.label == "应发" else row.paid
            state = "same" if value == obs.value else "different"
        if state != "unclear" or not source["period"]:
            reason = ""
        counts[state] += 1
        if len(entries) < LIMIT:
            entries.append(
                {
                    **source,
                    "field": FIELDS[obs.label][language],
                    "currency": obs.currency if obs.explicit_currency else "",
                    "worksheet": f"{value:,.2f}" if value is not None else "",
                    "status": state,
                    "reason": reason,
                    "label": REASONS.get(reason, STATUSES[state])[language],
                }
            )
    return entries, counts


def attach(p, result):
    """Add private handoff details to the first report, never to the HR letter."""
    idx = ("zh-CN", "zh-HK", "en").index(p.lang)

    def tr(cn, hk, en):
        return (cn, hk, en)[idx]

    follow = result["followup"]
    entries, counts = trace(p)
    total = sum(counts.values())
    excerpts = sum(bool(item.excerpt.strip()) for item in p.evidence)
    pending = sum(not i["choice"] or i["choice"] == "ask" for i in follow["issues"])
    incomplete = any(x["state"] == "failed" for x in result["steps"])
    if incomplete:
        action = "retry"
    elif pending:
        action = "clarify"
    elif (
        counts["unclear"]
        or counts["no_currency"]
        or counts["other_currency"]
        or counts["no_row"]
        or counts["different"]
        or excerpts < len(p.evidence)
        or (excerpts and p.wages and not total)
        or total > LIMIT
    ):
        action = "evidence"
    elif any(w.paid > w.due for w in p.wages):
        action = "settlement"
    elif follow.get("correspondence"):
        action = "reply"
    elif p.topics:
        action = "sources"
    else:
        action = "review"

    omitted = max(total - LIMIT, 0)
    heading = tr("核对记录", "核對紀錄", "Review trail")
    record = {
        "at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
        "action": action,
        "next": ACTIONS[action][idx],
        "pending": pending,
        "excerpts": excerpts,
        "indexed": len(p.evidence),
        "months": len(p.wages),
        "total": total,
        "omitted": omitted,
        "entries": entries,
        "flags": dict(counts),
    }
    doc = result["reports"][0]
    if p.topics:
        policy = policy_review.check(
            p, result["branches"], datetime.fromisoformat(record["at"]).date()
        )
        record["policy"] = policy
        doc["links"].extend(policy["links"])
        doc["sections"].append({"heading": policy["label"], "lines": policy["lines"]})
        if action == "sources":
            record["next"] = policy["label"]
    lines = [
        record["next"],
        tr(
            f"摘录 {excerpts}/{len(p.evidence)} 份，工资表 {len(p.wages)} 个月，待澄清 {pending} 项。",
            f"摘錄 {excerpts}/{len(p.evidence)} 份，工資表 {len(p.wages)} 個月，待澄清 {pending} 項。",
            f"Extracts reviewed: {excerpts}/{len(p.evidence)}. Pay months: {len(p.wages)}. Open questions: {pending}.",
        ),
    ]
    if entries:
        lines.append(
            tr(
                "下方行号仅对应摘录。计算按手填表，摘录未替代输入，金额相同也须核对原件及口径。",
                "下方行號只對應摘錄。計算按輸入表格，摘錄未取代輸入，金額相同也須核對原件及口徑。",
                "Line numbers refer to extracts. Calculations use worksheet inputs only. Check the originals and pay basis even where figures match.",
            )
        )
        headers = tr(
            "材料及行号|文件|工资月|项目|原文摘录|币种|手填金额|待核状态",
            "文件及行號|檔案|工資月|項目|原文摘錄|幣別|輸入金額|待核狀態",
            "File and line|File name|Pay month|Field|Original extract|Currency|Worksheet input|Review status",
        ).split("|")
        headers.append(tr("工资月出处", "工資月出處", "Pay month source"))
        rows = [headers]
        for e in entries:
            pos = f"#{e['file']} L{e['line']}"
            ref = f"L{e['period_line']} {e['period_quote']}" if e["period"] else ""
            rows.append(
                [
                    pos,
                    e["name"],
                    e["period"],
                    e["field"],
                    e["quote"],
                    e["currency"],
                    e["worksheet"],
                    e["label"],
                    ref,
                ]
            )
            lines.append(
                " · ".join(
                    filter(
                        None, [pos, e["period"], e["quote"], e["label"], e["worksheet"]]
                    )
                )
            )
        doc["sheets"][heading] = rows
    elif excerpts:
        lines.append(
            tr(
                "未定位可比对的工资金额，请查原件。",
                "未定位可比對的工資金額，請查原件。",
                "No pay figures identified. Check originals.",
            )
        )
    if omitted:
        lines.append(
            tr(
                f"另有 {omitted} 条未展示，请分批核对。",
                f"另有 {omitted} 項未顯示，請分批核對。",
                f"{omitted} entries omitted. Review in smaller batches.",
            )
        )
    doc["sections"].append({"heading": heading, "lines": lines})
    return record


def mark_partial(p, result):
    record = result["record"]
    record.update(
        action="retry", next=ACTIONS["retry"][("zh-CN", "zh-HK", "en").index(p.lang)]
    )
