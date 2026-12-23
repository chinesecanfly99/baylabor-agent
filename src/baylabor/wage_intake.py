"""Draft one payroll row from explicit statements, never from implied dates or stored evidence."""

import asyncio
import re
from decimal import Decimal

from . import delivery_review, service_mcp
from . import payroll_followup as followup
from . import regional_knowledge as kb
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
_AMOUNT = r"\s*[:：]?\s*(?:人民[币幣]|港[币幣]|HKD|CNY|RMB|[¥￥])?\s*([0-9]{1,7}(?:\.[0-9]{1,2})?)(?!\.[0-9.]|[0-9万萬千kK%至到\-~]|[,，][0-9])"
_DUE = re.compile(
    r"(?:应付|應付|应发|應發|应得|應得|owed|due)(?:工[资資]|薪金)?(?:是|为|為)?"
    + _AMOUNT,
    re.IGNORECASE,
)
_PAID = re.compile(
    r"(?:已(?:经|經)?(?:支付|收到|付|发|發|给|給|到账)|实收|實收|实发|實發|到账|到帳|只(?:给|給|付|发|發)|实收总计|實收總計|[补補][发發款]|收到|入[账賬帳]|[多又][给給打]|[转轉]入|\breceived|\bpaid)(?:了|工[资資]|是|为|為)?"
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


_PROMISE = re.compile(
    r"承[诺諾]|[答同][应應意]|[将將]于?|明天|下周|下[週月]|预计|預計|到时|[会會]付|[会會]到|声称|聲稱|"
    r"(?:公司|HR|人事|[对對]方|老板|老闆|[雇僱]主).{0,4}(?:[说說]|表示|稱|称)|[会會][补補][发發]|"
    r"未[收到]|[没沒]有?(?:[收见見到]|入[賬账帳])|[还還]未|尚未|未入[账賬帳]|并未|"
    r"\b(?:will|promised?|says?|claims?|tomorrow|not|never|hasn.t|haven.t|didn.t|due to be paid)\b",
    re.IGNORECASE,
)
_OTHER = re.compile(
    r"[报報][销銷]|借款|[垫墊]付|[还還]款|[退還]款|reimburs|refund|loan", re.IGNORECASE
)
_TOTAL = re.compile(
    r"累[计計]|合[计計]|[总總]共|一共|更正|修正|[总總][额額]|[说說][错錯]|correct(?:ed|ion)|\btotal\b",
    re.IGNORECASE,
)
_DELTA = re.compile(
    r"新增|又|再[付发發]|[补補][发發付]|刚|剛|多付|另付|[另新]到|more|additional|extra|another",
    re.IGNORECASE,
)
_FOLLOW = re.compile(
    r"催[款薪付]|[证證][据據]清[单單]|[咨諮][询詢][准準][备備]|demand letter|evidence list|"
    r"实收|實收|[补補][发發]|[转轉]入|入[账賬帳]|received|[没沒]收到|未收到|[还還][没沒]到|"
    r"收到|[报報][销銷]|[多又][给給打]|[补補]款|[结結]清|付款承[诺諾]|not received|[还還]差多少|payment received|[还還]欠多少|[继繼][续續]追[薪糧]",
    re.IGNORECASE,
)


_REPLY = re.compile(
    r"(?:(?:这笔|這筆|是|这笔是|這筆是)?(?P<extra>新增(?:的|入[账帳])?|额外的|額外的|additional|extra)|"
    r"(?:是)?(?P<total>累[计計](?:的|[实實]收)?|total)|"
    r"(?P<keep>[实實]收不[变變]|原[来來]金[额額]不[变變]|keep previous total))[。.!！]?",
    re.IGNORECASE,
)

# A refusal to share identifiers is not a cancellation of the pay check.
# Ignore only an explicit privacy instruction when testing for negative intent.
# The actual narrative still goes through all masking, scope and amount checks.
_OMIT_PRIVATE = re.compile(
    r"(?:不需要|不用|无需|無需|不必|不要|不想)(?:再|另外|额外|額外)?"
    r"(?:提供|填写|填寫|展示|公开|公開|发送|發送|披露|提交|留下|透露|列出|写明|寫明)"
    r"(?:我的|本人|任何|具体|具體)?(?:个人|個人|本人|身份|私隐|私隱|隐私|隱私)(?:信息|資訊|资料|資料|详情|詳情)"
    r"|\b(?:do not|don't) (?:share|show|send|include|disclose|provide) (?:any |my )?"
    r"(?:personal|private|identifying) (?:information|details|data)\b", re.I
)


def _sum(note):
    if note.pending == "receipt" and note.candidate and note.paid:
        total = Decimal(note.paid) + Decimal(note.candidate)
        if Decimal(note.candidate) > 0 and total < 10_000_000:
            return f"{total:.2f}"
    return ""


def _receipt(note, text, paid, previous):
    if previous and note.pending and (answer := _REPLY.fullmatch(text.strip())):
        confirmed = {
            "extra": _sum(note),
            "total": note.candidate if note.pending == "receipt" else "",
            "keep": note.paid,
        }[answer.lastgroup]
        if confirmed:
            if answer.lastgroup == "extra":
                followup.credit(note, note.candidate)
            else:
                followup.confirm_total(note, confirmed)
        return
    # A promise, reimbursement or partial payment is never a confirmed total.
    payment = re.compile(
        r"已付|[会會再]付|支付|到[账帳]|收到|[转轉]|[发發]放|[补補][发發款]|[报報][销銷]|paid|pay(?:ment)?\b|receiv|deposit",
        re.IGNORECASE,
    )
    claims = any(
        _PROMISE.search(part) and (payment.search(part) or _PAID.search(part))
        for part in re.split(r"[。！？!?\n；;]|\.(?=\s|$)", followup.NEGATED_TOTAL.sub("", text))
    )
    if claims or (_OTHER.search(text) and (paid or payment.search(text))):
        note.pending = "other" if _OTHER.search(text) else "promise"
        note.candidate = ""
    elif paid:
        value = paid[0]
        if previous and followup.update_payment(note, text, value):
            return
        changed = previous and note.paid and Decimal(note.paid) != Decimal(value)
        if not _TOTAL.search(text) and (changed or note.pending or _DELTA.search(text)):
            note.pending, note.candidate = "receipt", value
        else:
            followup.confirm_total(note, value)
    elif previous and re.search(
        r"入[账賬帳]|[转轉]入|到[帐账帳]|[补補][发發款]|收到|[结結]清|received|paid",
        text,
        re.IGNORECASE,
    ):
        note.pending, note.candidate = "receipt", ""


def explicit_reconciliation(text):
    """Disambiguate a payroll difference from questions about contract pay."""
    return bool(
        re.search(r"差[额額]|pay gap", text, re.I)
        and not re.search(
            r"合同|合[约約]|仲裁|[证證]据|催付|[违違][约約]|[赔賠][偿償]|"
            r"解除|[辞辭]退|[离離][职職]|contract|dismissal|letter", text, re.I
        )
        and _PAY.search(text) and _SAME.search(text) and not _MIXED.search(text)
        and len(_DUE.findall(text)) == len(_PAID.findall(text)) == 1
        and (_PERIOD.search(text) or _ISO.search(text))
    )


def _explicit_pay_place(text, region, city):
    """For a single calculation only, require a direct statement of location."""
    if not city and region != "HK":
        return False
    if re.search(
        r"跨[境区區]|派[驻駐遣]|外派|出差|[远遠]程|[两兩]地|[异異]地|境外|澳[门門]|[台臺][湾灣]|"
        r"不在|并非|並非|不是|[曾原]在|以前|上次|假[设設]|如果|\b(?:not|formerly|remote|seconded|if)\b",
        text, re.I,
    ):
        return False
    place = re.escape(city) + "市?" if city else "香港"
    english = kb.CITIES[city] if city else "hong ?kong"
    return bool(re.search(
        rf"(?:我(?:目前|现在|現在)?在|(?:工作地[点點]?|上班地[点點]?)(?:是|在|[为為]|[:：])?)"
        rf"\s*{place}(?=工作|上班|任[职職]|[，。、,\s；;]|$)|"
        rf"\bi (?:work|am based) in {english}\b",
        text.translate(kb.TRAD), re.I,
    ))


def intake(req, text, ctx):
    hr_update = (
        ctx.wage_note
        and not req.agent.docs
        and ctx.docs == {"chat": text}
        and len(text) <= 120
        and _PROMISE.search(text)
        and re.search(
            r"到账|到帳|已付|入[账帳]|[补補][款发發]|payment|paid", text, re.IGNORECASE
        )
        and not re.search(r"合同|合約|offer|contract", text, re.IGNORECASE)
    )
    if (
        req.jurisdiction not in ("PRC", "HK", "UNSET")
        or req.file_text
        or (ctx.docs and not hr_update)
        or req.use_sample
        or req.task_focus not in ("auto", "paycheck")
        or req.dossier_id.startswith("demo_")
        or req.business_date
        or _EXIT.search(text)
        or re.search(
            r"不要|不想|无需|不用|不用写|不需要|别写|仲裁申请|演练|谈判|回复HR|do not|don't|[假如]设|举例|例如|如果",
            _OMIT_PRIVATE.sub("", followup.NO_ADD.sub("", text)),
            re.IGNORECASE,
        )
    ):
        return
    selected = req.jurisdiction, req.city or ""
    region, city = kb.places(text, *selected)
    if region not in ("PRC", "HK") or (req.city and req.city != city):
        return
    one_off = (region, city) != selected
    if one_off and (
        ctx.wage_note or ctx.region not in ("", "UNSET", region)
        or not _explicit_pay_place(text, region, city)
        or not re.search(r"差[额額]|pay gap", text, re.I)
    ):
        return
    old = ctx.wage_note
    resume = (
        old
        and (old.dossier, old.region, old.city) == (req.dossier_id, region, city)
        and len(text) <= 320
        and not re.search(
            r"换个|另一|新案|重新开始|另一个|另一份|另[一个]月|不是这|另[家間间]|上个公司|前公司|新公司|不同公司|其他公司|another (?:case|employer|company)|different (?:company|employer)|new company",
            text,
            re.IGNORECASE,
        )
        and (
            (
                old.pending
                and (
                    _REPLY.fullmatch(text.strip())
                    or re.fullmatch(
                        r"(是|是的|好[的吧]?|嗯+|对|對|确认|確認|不[是对對]|不清楚|不[确確]定|[继繼][续續]|多少|yes|no|ok|continue|not sure)[。!！?？.]?",
                        text.strip(),
                        re.IGNORECASE,
                    )
                )
            )
            or _FOLLOW.search(text)
            or followup.related(text)
            or re.search(
                r"补充|補充|更正|[应應实實][发發]|应付|應付|已付|到账|到帳|20\d\d年|20\d\d-|同一?口[径徑]|口[径徑]一致|继续追薪|繼續追薪|工资条|流水|接下来|已收到|paid|same basis|retry pay check|^20\d\d$|^\d{1,2}月$",
                text,
                re.IGNORECASE,
            )
        )
    )
    if hr_update and not resume:
        return
    if not resume and not (_PAY.search(text) and _ACTION.search(text)):
        return
    note = (
        old.model_copy(deep=True)
        if resume
        else WageNote(dossier=req.dossier_id, region=region, city=city)
    )
    years = set(re.findall(r"(?<!\d)(20\d\d)年", text))
    if resume and not note.year and re.fullmatch(r"20\d\d", text):
        years.add(text)
    dates = set(_PERIOD.findall(text) + _ISO.findall(text))
    due, paid = _DUE.findall(text), _PAID.findall(text)
    # When exactly one amount due and one total paid were supplied, referring
    # back to "these two amounts" to compare them does not imply two deposits.
    count_text = text
    if len(due) == len(paid) == 1 and re.search(followup.TOTAL, text, re.I):
        count_text = re.sub(
            r"(?:[这這]|以上|上述|前述)[两兩][笔筆](?:金额|金額|[数數]字)?"
            r"(?=.{0,4}(?:核[对對]|比[对對]|相[减減]|[计計]?算|差[额額]))", "", text
        )
    duplicate = bool(
        resume and not (due or dates or years) and followup.DUPLICATE.search(text)
        and not re.search(r"更正|修正|替[换換]|撤回|撤[销銷]|correct|replace|withdraw", text, re.I)
    )
    if (
        len(dates) > 1
        or len(years) > 1
        or len(due) > 1
        or len(paid) > 1
        or re.search(
            r"上个?月|下个?月|本月|今月|[去今明]年|(?:last|next|this) (?:month|year)|[两兩多几幾][笔筆]|\d\s*(?:多|余|餘|左右|万|萬|[→+])|大[约約]|约\s*\d|約\s*\d|approximately|around\s*\d",
            count_text,
            re.IGNORECASE,
        )
        or (
            resume
            and not (due or paid or dates or years)
            and re.search(r"\d", text)
            and not (
                _PROMISE.search(text)
                or _OTHER.search(text)
                or duplicate
                or re.fullmatch(r"20\d\d", text)
            )
        )
        or re.search(
            r"USD|美元|美金|欧元|日元|英镑|多月|[数两多几]个月|(?:\d|[一二三四五六七八九十])(?:至|到|、|和|-)\d+月|约\d|大约|[万萬千]\s*元|折算|[分拆]两次|[0-9][,，]\d{3}",
            text,
            re.IGNORECASE,
        )
        or (not duplicate and not (resume and _PROMISE.search(text)) and re.search(
            r"(?:不[是对]|未|[没沒]有|并非).{0,3}(?:[已应應实實][收发發付]|到账)", text
        ))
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
            resume = False
        note.month = m
        if y:
            note.year = y
    if years:
        if resume and note.year and note.year not in years:
            return {"phase": "manual"}
        note.year = next(iter(years))
    edited = bool(resume and not (due or paid) and
                  followup.retract_or_exclude(note, text, bool(_OTHER.search(text))))
    if (
        resume
        and re.search("更正|修正|改为|改為|說錯|说错", text)
        and not edited
        and not (due or paid or dates or years)
    ):
        return {"phase": "manual"}
    if (not due and re.search(r"(?:应付|應付|应发|應發)\D{0,4}\d", text)) or (
        not paid and re.search(r"(?:已付|实发|實發|到账|到帳)\D{0,4}\d", text)
    ):
        return {"phase": "manual"}
    if due:
        if note.due and Decimal(note.due) != Decimal(due[0]):
            note.previous_due = [*note.previous_due, note.due][-12:]
        note.due = due[0]
    if not edited and not duplicate:
        _receipt(note, text, paid, bool(resume))
    if not (edited or duplicate or paid or _PROMISE.search(text)) and re.search(r"实收不变|實收不變", text):
        note.pending = note.candidate = ""
    if re.search("催付|催薪|催款|demand letter", text, re.IGNORECASE):
        note.requested = "letter"
    elif re.search("证据|證據|材料|evidence|咨询准备|諮詢準備", text, re.IGNORECASE):
        note.requested = "bundle"
    if re.search("加班|打卡|工时|工時|overtime", text, re.IGNORECASE):
        note.priority = "hours"
    elif re.search("扣款|扣除|克扣|deduct", text, re.IGNORECASE):
        note.priority = "deduction"
    elif re.search(
        "到账|到帳|银行|銀行|流水|转账|轉賬|deposit|bank", text, re.IGNORECASE
    ):
        note.priority = "bank"
    if _MIXED.search(text):
        note.same = False
    elif _SAME.search(text):
        note.same = True
    if one_off and (
        note.requested != "review" or note.pending
        or not all((note.year, note.month, note.due, note.paid, note.same))
    ):
        return
    if hr_update and not (note.pending or edited or duplicate):
        return
    if note.pending:
        return {"phase": "receipt", "note": note, "need": ["receipt"]}
    missing = [
        k for k in ("year", "month", "due", "paid", "same") if not getattr(note, k)
    ]
    return {"phase": "collect" if missing else "review", "note": note, "need": missing}


async def confirmed_gap(note):
    """Optional reference only. An unpaid promise never unlocks a document.

    Use exactly the same local reconciliation and independent checks as a
    complete row. Leave the user's receipt hold and the original row intact.
    """
    if not note or note.pending != "promise" or not all(
        (note.year, note.month, note.due, note.paid, note.same)
    ):
        return
    prior = note.model_copy(update={"pending": "", "candidate": ""})
    checked = await reconcile({"phase": "review", "note": prior, "need": []})
    if checked.get("phase") == "review" and checked.get("estimate") and checked.get("steps"):
        return {"currency": checked["currency"], "amount": checked["estimate"],
                "period": checked["period"], "basis": "confirmed_only"}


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
    if note.pending:
        data["reason"] = note.pending
        if proposed := _sum(note):
            data["proposed_total"] = proposed
        return data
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
        from .studio import math_review

        reports, steps = await asyncio.wait_for(service_mcp.run(req, None), 2)
        delivery_review.check_pay(req, reports, math_review)
        steps = checked_steps(steps, ["reconcile_pay"])
    except (
        ArithmeticError,
        AttributeError,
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


def checked_steps(steps, expected):
    """Only return tool names, states and bounded timing after a local run."""
    if not isinstance(steps, list) or len(steps) != len(expected):
        raise ValueError("unexpected steps")
    out = []
    for row, name in zip(steps, expected, strict=True):
        if (
            not isinstance(row, dict)
            or row.get("name") != name
            or row.get("state") not in ("ok", "fallback")
        ):
            raise ValueError("tool incomplete")
        step = {"name": name, "state": row["state"]}
        if type(row.get("ms")) is int and 0 <= row["ms"] <= 60_000:
            step["ms"] = row["ms"]
        out.append(step)
    return out
