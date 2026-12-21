"""Create a human-reviewable trail from the current request only.

Nothing here promotes extracted text into a payroll input or authorises a write.
The caller has finished all MCP calls and localisation before attaching this.
"""

from collections import Counter
from datetime import datetime, timedelta, timezone

from . import policy_review
from .pay_mentions import pay_mentions, pay_period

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
    language = ("zh-CN", "zh-HK", "en").index(p.lang)
    currency = "HKD" if p.region == "HK" else "CNY"
    wages = {w.period: w for w in p.wages}
    entries = []
    counts = Counter()
    for i, item in enumerate(p.evidence, 1):
        period, basis = pay_period(item)
        explicit = basis == "原文工资月"
        for obs in pay_mentions(item.excerpt, p.region):
            row = wages.get(period)
            value = None
            if obs.currency != currency:
                state = "other_currency"
            elif obs.label not in {"实发", "应发", "到账"}:
                state = "terms"
            elif not explicit:
                state = "unclear"
            elif not obs.explicit_currency:
                state = "no_currency"
            elif row is None:
                state = "no_row"
            else:
                value = row.due if obs.label == "应发" else row.paid
                state = "same" if value == obs.value else "different"
            counts[state] += 1
            if len(entries) < LIMIT:
                entries.append(
                    {
                        "file": i,
                        "line": obs.line,
                        "name": item.name,
                        "quote": obs.quote,
                        "field": FIELDS[obs.label][language],
                        "period": period if explicit else "",
                        "currency": obs.currency if obs.explicit_currency else "",
                        "worksheet": f"{value:,.2f}" if value is not None else "",
                        "status": state,
                        "label": STATUSES[state][language],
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
        rows = [headers]
        for e in entries:
            pos = f"#{e['file']} L{e['line']}"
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
