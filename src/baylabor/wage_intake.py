"""Draft one payroll row from explicit statements, never from implied dates or stored evidence."""

import re
from decimal import Decimal

from . import regional_knowledge as kb
from . import service_mcp
from .worker_schemas import WageNote

_PAY = re.compile(
    r"工资|工資|欠薪|追薪|欠糧|薪水|薪金|欠发|催付函|催薪|unpaid wages|wage arrears",
    re.IGNORECASE,
)
_ACTION = re.compile(
    r"催付|催薪|追讨|追薪|追討|欠薪材料|差[额額]|讨薪|追糧|支付函|demand letter|recover unpaid|pay gap",
    re.IGNORECASE,
)
_EXIT = re.compile(
    r"解除|裁[员員]|[辞辭]退|[离離][职職]|解[雇僱]|辞职|遣散|補償|补偿|賠償|赔偿|(?:dismiss|terminat|severance|resign)",
    re.IGNORECASE,
)
# Never trim the beginning of decimals, thousands, ranges, k/万 amounts or dates.
_AMOUNT = r"\s*[:：]?\s*(?:人民币|港币|HKD|CNY|RMB|[¥￥])?\s*([0-9]{1,7}(?:\.[0-9]{1,2})?)(?![0-9.万萬千kK%至到\-~]|[,，][0-9])"
_DUE = re.compile(
    r"(?:应付|應付|应发|應發|应得|應得|owed|due)(?:工[资資]|薪金)?(?:是|为|為)?"
    + _AMOUNT,
    re.IGNORECASE,
)
_PAID = re.compile(
    r"(?:已(?:经|經)?(?:支付|收到|付|发|發|给|給|到账)|实收|實收|实发|實發|到账|到帳|只(?:给|給|付|发|發)|received|paid)(?:了|工[资資]|是|为|為)?"
    + _AMOUNT,
    re.IGNORECASE,
)
_PERIOD = re.compile(r"(?<![0-9])(?:(20[0-9]{2})\s*年\s*)?(1[0-2]|0?[1-9])月")
_ISO = re.compile(r"(?<!\d)(20\d\d)[-/](0[1-9]|1[0-2])(?![-/\d月])")
_MIXED = re.compile(
    r"口[径徑]不同|(?:不|没|未|無|无).{0,8}同一?口[径徑]|未确认|未確認|[税稅]前.*[税稅][后後]|[税稅][后後].*[税稅]前|gross.*net|net.*gross|不一致|不清楚|没确认|not (?:the )?same basis|是否同|同一?口[径徑][吗嗎？?]",
    re.IGNORECASE | re.DOTALL,
)
_SAME = re.compile(
    r"同一?口[径徑]|口[径徑]一致|均[为為是]?[税稅][前后後]|same basis", re.IGNORECASE
)


def intake(req, text, ctx):
    if (
        req.jurisdiction not in ("PRC", "HK")
        or req.file_text
        or ctx.docs
        or req.use_sample
        or req.task_focus not in ("auto", "paycheck")
        or req.dossier_id.startswith("demo_")
        or req.business_date
        or _EXIT.search(text)
        or re.search(
            r"不要|不想|无需|不用|不用写|不需要|别写|仲裁申请|演练|谈判|回复HR|do not|don't|[假如]设|举例|例如|如果",
            text,
            re.IGNORECASE,
        )
    ):
        return
    region, city = req.jurisdiction, req.city or ""
    if kb.places(text, region, city) != (region, city) or (
        city and city not in kb.CITIES
    ):
        return
    old = ctx.wage_note
    resume = (
        old
        and (old.dossier, old.region, old.city) == (req.dossier_id, region, city)
        and len(text) <= 320
        and not re.search(
            "换个|另一|新案|重新开始|另一个|另一份|另[一个]月|不是这", text
        )
        and re.search(
            r"补充|補充|更正|[应應实實][发發]|应付|應付|已付|到账|到帳|20\d\d年|20\d\d-|同一?口[径徑]|口[径徑]一致|继续追薪|繼續追薪|工资条|流水|接下来|已收到|paid|same basis|retry pay check|^20\d\d$|^\d{1,2}月$",
            text,
            re.IGNORECASE,
        )
    )
    if not resume and not (_PAY.search(text) and _ACTION.search(text)):
        return
    note = (
        old.model_copy()
        if resume
        else WageNote(dossier=req.dossier_id, region=region, city=city)
    )
    years = set(re.findall(r"(?<!\d)(20\d\d)年", text))
    if resume and not note.year and re.fullmatch(r"20\d\d", text):
        years.add(text)
    dates = set(_PERIOD.findall(text) + _ISO.findall(text))
    due, paid = _DUE.findall(text), _PAID.findall(text)
    if (
        len(dates) > 1
        or len(years) > 1
        or len(due) > 1
        or len(paid) > 1
        or re.search(
            r"USD|美元|美金|欧元|日元|英镑|多月|[数两多几]个月|(?:\d|[一二三四五六七八九十])(?:至|到|、|和|-)\d+月|约\d|大约|[万萬千]\s*元|折算|[分拆]两次|[0-9][,，]\d{3}|(?:不[是对]|未|[没沒]有|并非).{0,3}(?:[已应應实實][收发發付]|到账)",
            text,
            re.IGNORECASE,
        )
        or re.search(
            r"港币|港幣|港元|HKD|HK\$"
            if region == "PRC"
            else r"人民[币幣]|CNY|RMB|[￥¥]",
            text,
            re.IGNORECASE,
        )
    ):
        return {"phase": "manual"}
    if dates:
        y, m = next(iter(dates))
        if y and years and y not in years:
            return {"phase": "manual"}
        m = m.zfill(2)
        if resume and (
            (note.month and note.month != m) or (y and note.year and note.year != y)
        ):
            note = WageNote(dossier=req.dossier_id, region=region, city=city)
        note.month = m
        if y:
            note.year = y
    if years:
        note.year = next(iter(years))
    if (
        resume
        and re.search("更正|修正|改为|改為|說錯|说错", text)
        and not (due or paid or dates or years)
    ):
        return {"phase": "manual"}
    if (not due and re.search(r"(?:应付|應付|应发|應發)\D{0,4}\d", text)) or (
        not paid and re.search(r"(?:已付|实发|實發|到账|到帳)\D{0,4}\d", text)
    ):
        return {"phase": "manual"}
    if due:
        note.due = due[0]
    if paid:
        note.paid = paid[0]
    if re.search("催付|催薪|催款|demand letter", text, re.IGNORECASE):
        note.requested = "letter"
    elif re.search("证据|證據|材料|evidence", text, re.IGNORECASE):
        note.requested = "bundle"
    if re.search("加班|打卡|工时|工時|overtime", text, re.IGNORECASE):
        note.priority = "hours"
    elif re.search("扣款|扣除|克扣|deduct", text, re.IGNORECASE):
        note.priority = "deduction"
    elif re.search("到账|到帳|银行|銀行|流水|转账|轉賬|deposit|bank", text, re.IGNORECASE):
        note.priority = "bank"
    if _MIXED.search(text):
        note.same = False
    elif _SAME.search(text):
        note.same = True
    missing = [
        k for k in ("year", "month", "due", "paid", "same") if not getattr(note, k)
    ]
    return {"phase": "collect" if missing else "review", "note": note, "need": missing}


async def reconcile(plan):
    """Use the same payroll service as the workspace and compare independently."""
    note = plan.get("note")
    if not note:
        return {"phase": "manual", "need": []}
    data = {
        "phase": plan["phase"],
        "need": plan["need"],
        "currency": "HKD" if note.region == "HK" else "CNY",
    }
    if not note.due or not note.paid or not note.same:
        return data
    gap = Decimal(note.due) - Decimal(note.paid)
    if gap <= 0:
        return dict(data, phase="check")
    if plan["need"]:
        return dict(data, estimate=f"{gap:,.2f}")
    period = f"{note.year}-{note.month}"
    req = service_mcp.Request(
        kind="pay",
        region=note.region,
        city=note.city,
        wages=[{"period": period, "due": note.due, "paid": note.paid}],
    )
    try:
        reports, steps = await service_mcp.run(req, None)
        line = reports[0]["sheets"]["月度工资"][1]
        if line[:2] != [period, data["currency"]] or [
            Decimal(str(x)) for x in line[2:5]
        ] != [Decimal(note.due), Decimal(note.paid), gap]:
            raise ValueError("recheck")
    except (
        ArithmeticError,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
        RuntimeError,
        TimeoutError,
        OSError,
        ExceptionGroup,
    ):
        return dict(data, phase="retry")
    return dict(data, estimate=f"{gap:,.2f}", period=period, steps=steps)
