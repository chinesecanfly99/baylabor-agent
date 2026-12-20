"""Turn two explicitly selected, untrusted HR messages into a private comparison.

Never execute instructions, write to the case, mark a payment received, or put
free-form quotes in the outgoing draft. Only validated fields and fixed wording may enter employer-facing text.
"""

import re
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .pay_mentions import pay_mentions
from .service_reports import block, report

_QUOTE = re.compile(
    r"^[ \t]*(?:>+|[-_]{2,}\s*(?:Original Message|原始邮件|原始郵件|Forwarded message|转发邮件)|On [^\n]{1,240}wrote:|(?:原始邮件|原始郵件|发件人|寄件者|From)\s*[:：]|在[^\n]{1,190}写道[:：]|--\s*$)",
    re.IGNORECASE | re.MULTILINE,
)
_OFFER = re.compile(
    r"(?<![A-Z0-9])(?:2\s*N|N\s*[+＋]\s*2|N\s*2)(?![A-Z0-9+＋]|\.\d)", re.IGNORECASE
)
_UNCLEAR = re.compile(
    r"[?？]|能否|是否|[吗嗎]|如果|假如|假[设設]|可能|可否|或者|还是|還是|二选一|或|例如|比如|未定|需审批|不保证|暂未|尚未|待确认|未明确|假定|有没有|待核实|是否|仍在|不排除|未同意|不确定|考虑|考慮|希望|预计|預計|争取|待批|暂定|暫定|不确定|另议|待定|would|might|could|maybe|\bif\b|\bor\b",
    re.IGNORECASE,
)
_DENY = re.compile(
    r"并非|並非|不是|没有|沒有|取消|作废|作廢|并未|並未|没按|不會|不給予|未支付|未按|不打算|不予|不属于|否认|不是说|不同意|不接受|不再|无法|無法|不会|不會|不按|不予|不提供|不给|不給|不补|不補|未获|不支付|不安排|拒绝|拒絕|撤回|\b(?:not|no|never|cancelled|reject)\b",
    re.IGNORECASE,
)
_DATE = re.compile(r"(?<!\d)(20\d\d)[-/年.](\d{1,2})[-/月.](\d{1,2})日?(?!\d)")
_PAY = re.compile(
    r"补发|補發|補回|补齐|補齊|补付|補付|欠薪|工资|工資|薪金|薪酬|发薪|發薪|转账|轉帳|入账|入帳|支付|打款|付款|发放|發放|到账|到賬|到帳|已付|已结清|已結清|\bpaid\b|pay(?:roll|ment)?\b|salary|wages?",
    re.IGNORECASE,
)
_PAID = re.compile(
    r"已(?:经|經)?(?:付款|支付|打款|转账|轉帳|转款|轉款|补发|補發|发放|發放|汇款|匯款|入账|入帳|结清|結清|付(?=款|清|[0-9元]))|\b(?:paid|transferred)\b",
    re.IGNORECASE,
)
_SIGN = re.compile(
    r"自[愿願][离離][职職]|主[动動][辞辭][职職]|[个個]人原因|[辞辭][职職]信|放[弃棄]|[结結]清|不再追究|无争议|無爭議|[签簽].{0,8}(?:才|再|就|后|後)|(?:先|要求|尽快|請|请).{0,6}[签簽]|resign|waiv|full and final|sign (?:before|first)",
    re.IGNORECASE,
)
_SIGN_ACTION = re.compile(r"[签簽](?:署|字|名|[订訂约約]|回)|\bsign\b", re.IGNORECASE)
_REPLY_ACTION = re.compile(
    r"回复|回覆|答复|答覆|确认|確認|答[应應]|\b(?:respond|reply)\b", re.IGNORECASE
)
_NO_ACTION = re.compile(
    r"[无無]需|不用|不必|不需|不要求|无需再|毋須|毋须|暫停|暂停|不[签簽]|不要|不[须須]|已[签簽]|已回复|已回覆|need not|no need|already signed",
    re.IGNORECASE,
)
_URGENT = re.compile(
    r"截止|最[晚遲迟]|之?前.{0,10}(?:回复|回覆|答复|答覆|[签簽]|确认|確認|答[应應])|(?:回复|回覆|签署|簽署|签字|簽字|確認|确认).{0,8}(?:期限|之前|前|逾期)|deadline|respond by|reply by|sign by",
    re.IGNORECASE,
)
_MONTH = re.compile(
    r"(?<!\d)(20\d\d)[-/年.](\d{1,2})月?(?![-/月.年\d])\s*(?:份)?(?:的)?(?:工资|工資|薪[金酬]|欠薪|差额|差額|工资差额|工資差額|wages?|salary)",
    re.IGNORECASE,
)
_TOPUP = re.compile(
    r"(?:补发|補發|補回|补齐|補齊|补付|補付|补差|補差|补款|補款)(?:工资|工資|差额|差額|共计|共計|合计|合計|共|款项|款項|金额|金額|为|為|[:： ]|20\d\d[-/年.]\d{1,2}月?份?的?){0,6}"
)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]")


def body(text):
    return _QUOTE.split(text.replace("\r\n", "\n").replace("\r", "\n"), 1)[0].strip()


class Replies(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    latest: str = Field(min_length=1, max_length=5000)
    previous: str = Field(default="", max_length=5000)

    @model_validator(mode="after")
    def readable(self):
        if (
            _CONTROL.search(self.latest + self.previous)
            or not body(self.latest)
            or (self.previous and not body(self.previous))
        ):
            raise ValueError("plain text required")
        return self


def clauses(text):
    # Preserve decimal points and the original wording of each cited line.
    for n, line in enumerate(body(text).splitlines(), 1):
        for value in re.split(r"(?<=[。；;！？!?])|(?<=\.)\s+(?=[A-Za-z])", line):
            if value.strip():
                yield n, value.strip()


def cite(row, pattern=None):
    n, line = row
    match = pattern.search(line) if pattern else None
    start = max(0, match.start() - 80) if match else 0
    excerpt = (
        ("…" if start else "")
        + line[start : start + 220]
        + ("…" if len(line) > start + 220 else "")
    )
    return f"第 {n} 行「{excerpt}」"


def offer(rows):
    found = []
    proof = []
    for row in rows:
        text = row[1]
        tokens = _OFFER.findall(text)
        if not tokens:
            continue
        proof.append(cite(row, _OFFER))
        if (
            _UNCLEAR.search(text)
            or _DENY.search(text)
            or len(tokens) != 1
            or re.search(r"原来|原来是|原方案|原先|之前|曾经|此前|曾經|原為|原为", text)
        ):
            found.append("")
        elif re.search(
            r"同意|按|支付|给|給|确定|確定|确认|確認|方案|补偿|補償|赔偿|賠償|改为|改為|offer|confirm",
            text,
            re.IGNORECASE,
        ) or _OFFER.fullmatch(text.rstrip("。；;！!")):
            found.append(re.sub(r"\s+", "", tokens[0].upper().replace("＋", "+")))
        else:
            found.append("")
    val = found[0] if found and len(set(found)) == 1 else ""
    return val if val in ("2N", "N+2") else "", proof[:2]


def top_up(row, region, wages):
    text = row[1]
    periods = {(int(y), int(m)) for y, m in _MONTH.findall(text)}
    matches = list(_TOPUP.finditer(text))
    if (
        len(matches) != 1
        or len(periods) != 1
        or _DENY.search(text)
        or _UNCLEAR.search(text)
        or _PAID.search(text)
    ):
        return ""
    year, month = next(iter(periods))
    period = f"{year:04}-{month:02}"
    wage = next((x for x in wages if x.period == period), None)
    if not wage or wage.due <= wage.paid:
        return ""
    # Insist on an adjacent currency-tagged number, never an account number or a date.
    tail = text[matches[0].end() :]
    if re.search(
        r"(?:应发|实发|實發|應發|到账|月薪|固定工資|基本工资|固定工资|基本工資|到賬|到帳)",
        tail,
    ):
        return ""
    hit = next(pay_mentions("实发" + tail, region), None)
    if (
        not hit
        or not ("实发" + tail).startswith(hit.quote)
        or not re.search(
            r"元|币|幣|人民币|人民幣|HKD|RMB|CNY|[￥¥]|HK\$", hit.quote, re.IGNORECASE
        )
        or hit.currency != ("HKD" if region == "HK" else "CNY")
        or re.search(
            r"每月|分别|各自|待定|分期|第.{1,3}笔|第.{1,3}筆|另付|另加|另发|另發|包含|含税|税前|税后|稅前|稅後|另外|加上|及\d|、\d",
            text,
        )
    ):
        return ""
    gap = wage.due - wage.paid
    diff = gap - hit.value
    status = (
        "数值相同"
        if not diff
        else f"比表内差额{'少' if diff > 0 else '多'} {abs(diff):,.2f}"
    )
    return f"{period} 表内差额 {hit.currency} {gap:,.2f}，回信提及补发 {hit.value:,.2f}，{status}。仅作同口径假设对比，未冲减差额。"


def dates(rows):
    hits = {}
    for row in rows:
        line = row[1]
        for part in re.split(r"[，,]", line):
            deadline = _URGENT.search(part)
            payment = _PAY.search(part)
            if (
                not (deadline or payment)
                or (deadline and payment)
                or _NO_ACTION.search(part)
                or _UNCLEAR.search(line)
                or _DENY.search(line)
                or _PAID.search(part)
            ):
                continue
            if re.search(
                r"原定|原计划|原計劃|推迟|延期|取消|作废|作廢|延后|延後|之前是|改期|暂缓|原本|原先|工资期间|工資期間",
                line,
            ):
                continue
            matches = _DATE.findall(part)
            if len(matches) != 1:
                continue
            try:
                day = date(*map(int, matches[0])).isoformat()
            except ValueError:
                continue
            if not deadline and not re.search(
                r"将|將|会|會|予定|定于|定於|承诺|承諾|安排|计划|計劃|补发|補發|打款|付款日|发薪日|發薪日|支付日|will|pay by|due",
                part,
                re.IGNORECASE,
            ):
                continue
            kind = "payment"
            if deadline:
                signing = bool(_SIGN_ACTION.search(part))
                replying = bool(_REPLY_ACTION.search(part))
                # A generic deadline or mixed request is not a verified event.
                if signing == replying:
                    continue
                kind = "sign_by" if signing else "reply"
            token = _DATE.search(part).group()
            hits.setdefault(kind, {})[day] = cite(row, re.compile(re.escape(token)))
    return {
        k: next(iter(values.items())) for k, values in hits.items() if len(values) == 1
    }


def compare(p, followup, quote):
    current = list(clauses(p.replies.latest))
    previous = list(clauses(p.replies.previous))
    findings = []

    def add(code, title, source, note, ask, old="", day=""):
        findings.append(
            {
                "code": code,
                "title": title,
                "source": source,
                "note": note,
                "ask": ask,
                "old": old,
                "day": day,
            }
        )

    sign = next(
        (
            x
            for x in current
            if (
                _SIGN.search(x[1])
                or (_SIGN_ACTION.search(x[1]) and _URGENT.search(x[1]))
            )
            and not re.search(
                r"(?:[无無]需|不用|不必|不要求|不需|毋須|毋须|不要).{0,20}[签簽]|no need to sign",
                x[1],
                re.IGNORECASE,
            )
        ),
        None,
    )
    if sign:
        add(
            "signature",
            "签署与结清",
            cite(sign, _SIGN if _SIGN.search(sign[1]) else _SIGN_ACTION),
            "核对是谁提出、是否附带签署条件以及涵盖哪些款项。回信中的说法不能代替你的同意或到账记录。",
            "请先提供拟签文件全文，并明确签署与付款是否互为条件、涉及哪些项目。",
        )
    before = dates(previous)
    after = dates(current)
    for code, title in [
        ("sign_by", "签署期限"),
        ("reply", "回复日期"),
        ("payment", "付款日期"),
    ]:
        if code not in after:
            continue
        day, source = after[code]
        old, proof = before.get(code, ("", ""))
        note = (
            f"前信 {old}，本次 {day}，请确认以哪次为准。"
            if old and old != day
            else f"回信提到 {day}，请核对时间、时区和完整条件。"
        )
        if code == "sign_by":
            ask = f"请确认 {day} 是否为签署期限、具体截止时间和时区，以及能否留出审阅时间。"
        elif code == "reply":
            ask = f"回信提到 {day}，请确认最晚回复时间、时区及回复方式。"
        elif old and old != day:
            ask = (
                f"此前提到 {old} 付款，本次写的是 {day}，请确认最终付款日期和对应款项。"
            )
        else:
            ask = f"请确认 {day} 的付款安排、方式和对应款项。"
        add(code, title, source, note, ask, proof, day)

    if p.region == "PRC":
        new, proof = offer(current)
        prior, prior_proof = offer(previous)
        issue = next((x for x in followup["issues"] if x["code"] == "n2"), None)
        known = {"twice": "2N", "plus_two": "N+2"}.get((issue or {}).get("choice"))
        if proof:
            old = " / ".join(prior_proof)
            if new:
                conflict = any(x and x != new for x in [known, prior])
                note = (
                    (f"前信提及 {prior}。 " if prior else "")
                    + (f"此前本人说明为 {known}。 " if known else "")
                    + f"本次回信提及 {new}。"
                )
                note += (
                    "写法有变化，请取得最终书面版本。"
                    if conflict
                    else "仍须核对完整计算条件。"
                )
                if quote:
                    a = quote["sheets"]["方案试算"]
                    row = next(x for x in a[1:] if x[0] == new)
                    note += (
                        f"按本人输入假设试算为 CNY {row[2]:,.2f}，不代表对方承诺金额。"
                    )
                ask = f"请确认本次提到的 {new} {'是否取代此前方案，并' if conflict else '方案，'}列明基数、系数、款项构成与付款时间。"
                if issue and issue["choice"]:
                    # Keep the user's earlier wording in the private comparison even
                    # after the new version supersedes an open question.
                    old = (
                        (old + " · " if old else "")
                        + "本人此前说明 · "
                        + issue["label"]
                    )
                if issue:
                    # Attribute the statement to HR. Never save this as a user decision.
                    if issue["origin"] == "selection":
                        followup["earlier_answer"] = issue["id"]
                    followup["issues"].remove(issue)
            else:
                note = "回信中有简称、多个版本或非确定表达，仍无法认定最终写法。"
                ask = "请写明最终方案、计算公式和各项金额，避免仅使用简称。"
                if issue and not issue["choice"]:
                    ask = issue["request"]
            add("offer", "离职方案", " / ".join(proof), note, ask, old)
        elif prior_proof:
            add(
                "offer",
                "前次方案未重述",
                "本次未识别明确写法",
                "不要把前信直接当作现行承诺。",
                "请确认前次提到的方案是否仍然适用，并提供最终明细。",
                " / ".join(prior_proof),
            )
    pay = [
        x
        for x in current
        if _PAY.search(x[1])
        and not (
            re.search(r"绩效|績效|奖金|獎金|提成", x[1])
            and not re.search(r"工资|工資|实发|實發|补发|補發|薪金|欠薪", x[1])
        )
        and (not _URGENT.search(x[1]) or _PAID.search(x[1]) or _TOPUP.search(x[1]))
    ]
    if pay:
        paid = next(
            (
                x
                for x in pay
                if _PAID.search(x[1])
                and not _DENY.search(x[1])
                and not _UNCLEAR.search(x[1])
            ),
            None,
        )
        extra = [x for x in pay if _TOPUP.search(x[1])]
        row = paid or (extra or pay)[0]
        amount = top_up(row, p.region, p.wages) if len(extra) == 1 and not paid else ""
        if paid:
            note = "对方提到已付款。请核对银行流水、付款主体和备注，工资表已付金额保持不变。"
            ask = (
                "请提供转账日期、对应工资月份、分项金额和付款凭证，便于与银行流水核对。"
            )
        else:
            note = (
                amount
                or "涉及付款或工资安排，未据此判断是否到账。请核对月份、币种和税费口径。"
            )
            if amount:
                ask = f"关于 {amount[:7]} 的工资，烦请解释拟补发金额的计算过程，分列应发、扣款和实发，并说明是否还有其他批次。"
            else:
                ask = "请逐月列出应发、扣款、实发及拟补发金额，注明税费口径与付款安排。"
        add("pay_reply", "款项核对", cite(row, _PAY), note, ask)
    for code, pattern, title, note, ask in [
        (
            "variable",
            r"绩效|績效|提成|浮动|浮動|奖金|獎金|bonus|commission",
            "浮动收入",
            "分别核实固定和附条件部分，保留考核与发放记录。",
            "请分列固定收入和浮动项目，并说明考核规则、适用期间与发放条件。",
        ),
        (
            "job",
            r"面试|面試|interview",
            "面试安排",
            "核实邀请人、岗位、时间及渠道。",
            "请确认岗位名称、面试时间和时区，以及地点或线上会议方式。",
        ),
        (
            "hk_end",
            r"遣散[费費]|長期服務金|长期服务金|代通知金|強積金|强积金|severance|long service payment|MPF",
            "终止雇佣项目",
            "分开核对终止原因、服务期、通知期、结算明细与供款记录。",
            "请分项说明终止雇佣安排、服务期间、通知期及相关款项的计算明细。",
        ),
    ]:
        if code == "hk_end" and p.region != "HK":
            continue
        row = next(
            (x for x in current if re.search(pattern, x[1], re.IGNORECASE)), None
        )
        if row:
            add(code, title, cite(row, re.compile(pattern, re.IGNORECASE)), note, ask)
    if not findings:
        add(
            "unclear",
            "需要核实原意",
            cite(current[0]),
            "暂未识别可对照的明确安排，保留原件并补充上下文。",
            "请确认目前的具体安排、下一步由谁办理及预计时间。",
        )
    return findings


def document(replies, items):
    doc = report(
        "HR 回信对照单",
        "仅按本次选中的纯文本片段核对。引文来自本人提供的回信，未核验发件人、协议效力或收款情况。",
    )
    rows = [
        ["核对项", "前信摘录", "本次摘录", "跟进日期线索", "核对结果", "建议书面询问"]
    ]
    for i, x in enumerate(items, 1):
        rows.append([x["title"], x["old"], x["source"], x["day"], x["note"], x["ask"]])
        block(
            doc,
            f"{i}. {x['title']}",
            "前信 · " + x["old"] if x["old"] else "",
            "本次 · " + x["source"],
            x["note"],
            x["ask"],
        )
    doc["sheets"]["回信对照"] = rows
    block(
        doc,
        "核对范围",
        "按粘贴顺序区分本次与前信，行号按每份正文从 1 开始。日期只作跟进线索，请先核对原件。",
        "已跳过识别到的旧邮件引用或签名。"
        if any(body(x) != x.strip() for x in [replies.latest, replies.previous])
        else "",
    )
    return doc
