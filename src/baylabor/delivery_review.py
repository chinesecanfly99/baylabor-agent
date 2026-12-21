"""End-of-run checks. Never use model text or other documents as pay inputs."""

from datetime import date
from decimal import Decimal

from .tool_locale import text


def check_pay(q, reports, verify_math):
    """Check the rendered rows too. A correct workbook cannot vouch for a letter."""
    if not q.wages:
        return
    by_month = sorted(q.wages, key=lambda row: row.period)
    currency = "HKD" if q.region == "HK" else "CNY"
    tables = [r for r in reports if "月度工资" in r["sheets"]]
    letters = [r for r in reports if r.get("payment_letter")]
    if q.kind in ("bundle", "pay"):
        if len(tables) != 1 or not verify_math(q.wages, reports, q.region):
            raise ValueError("workbook mismatch")
        rows = tables[0]["sheets"]["月度工资"][1:]
        compare_months(tables[0], by_month, currency, rows)
    if q.kind in ("bundle", "letter"):
        if len(letters) != 1:
            raise ValueError("letter missing or duplicated")
        compare_months(letters[0], by_month, currency, None)


def compare_months(doc, months, currency, table):
    monthly = []
    for section in doc["sections"]:
        label = section["heading"]
        if label[:1].isdigit():
            monthly.append((label, section["lines"]))
    if len(monthly) != len(months):
        raise ValueError("month coverage")
    for i, (source, (period, lines)) in enumerate(zip(months, monthly, strict=True)):
        due, paid = source.due, source.paid
        gap = Decimal(int(due * 100) - int(paid * 100)) / 100
        if table is None:
            expected = [
                f"同口径应付 {due:,.2f}，已付 {paid:,.2f}，待核差额 {gap:,.2f} {currency}"
            ]
        else:
            hours = source.weekday + source.rest + source.holiday
            expected = [
                f"应付 {due:,.2f} - 已付 {paid:,.2f} = {gap:,.2f} {currency}",
                f"加班参考 {table[i][9]:,.2f} {currency}" if hours else "未填加班时数",
            ]
        if period != source.period or lines != expected:
            raise ValueError("document mismatch")


def check_evidence(q, reports):
    """Match every index entry once. Missing or reordered originals cannot be certified."""
    if q.kind not in ("bundle", "timeline") or not q.evidence:
        return
    sheets = [r["sheets"]["证据时间线"] for r in reports if "证据时间线" in r["sheets"]]
    if len(sheets) != 1 or len(sheets[0]) != len(q.evidence) + 1:
        raise ValueError("timeline incomplete")
    expected = []
    for i, item in enumerate(q.evidence, 1):
        try:
            day = date.fromisoformat(item.date).isoformat()
        except ValueError:
            day = "待核"
        expected.append([i, day, item.name, item.source, item.purpose, item.basis])
    if sheets[0][1:] != sorted(
        expected, key=lambda x: x[1] if x[1] != "待核" else "9999"
    ):
        raise ValueError("timeline mismatch")


def expected_names(q, reports):
    for i, report in enumerate(reports, 1):
        for ext in ("docx", "pdf"):
            yield f"{i:02}-{report['title']}.{ext}"
        if q.kind == "resume":
            for j in range(1, 1 + len(report["sections"][::2])):
                yield f"CV-{j}.docx"
                yield f"CV-{j}.pdf"
    if any(r["sheets"] for r in reports):
        yield text(q.lang, "核对明细.xlsx")
    if q.kind == "bundle" and q.evidence:
        yield text(q.lang, "证据目录.docx")
    if q.kind == "bundle" and q.requests:
        yield text(
            q.lang,
            "劳资调停准备单.docx" if q.region == "HK" else "劳动仲裁申请书草稿.docx",
        )


def inventory(q, reports, files, missing=(), *, case=None):
    """A partial export may be downloaded, but must never look complete."""
    generated = {f["name"] for f in files}
    absent = set(missing)
    if len(generated) != len(files) or generated.intersection(absent):
        raise ValueError("ambiguous inventory")
    allowed = set(expected_names(q, reports))
    if q.kind == "bundle" and case:
        from .action_desk import eligible

        if eligible(case.get("last_departure_check")):
            allowed.add(text(q.lang, "离职核对单.docx"))
    if len(absent) != len(missing) or (generated | absent) - allowed:
        raise ValueError("unexpected export")
    if allowed.difference(generated, absent):
        raise ValueError("silent export omission")
    return {
        "state": "partial" if absent else "ready",
        "generated": len(files),
        "missing": len(absent),
        "pay_months": len(q.wages),
    }
