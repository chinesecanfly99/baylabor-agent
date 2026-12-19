"""Attribute each clause before the departure tool can write a worker's facts."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

READING_PROMPT = """
When choosing departure and case_clauses is non-empty, add "reading":{"roles":["self","other"],"goal":"review"}.
Give exactly one role per clause, in order. self = worker report, other = someone else's situation,
hypothesis = what-if or desired outcome, request = employer asking the worker to resign (not a resignation),
unclear = insufficient attribution. Carry subjects and conditionals across clauses where appropriate.
Do not mistake quotes for signed terms. For goal choose review, message (only wants wording), stay
(wants to keep working), or recap (only asks what was said). Optionally set pay_clause to the zero-based index of a self clause with a single, actual current monthly
pay amount expressed colloquially. Never for a target, other person, gross average, past pay, annual pay or offer.
Never return monetary values, quotes or legal labels.
"""


class Reading(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    roles: list[Literal["self", "other", "hypothesis", "request", "unclear"]] = Field(
        min_length=1, max_length=24
    )
    goal: Literal["review", "message", "stay", "recap"] = "review"
    pay_clause: int | None = Field(default=None, ge=0, lt=24)


def pattern(s):
    return re.compile(s, re.IGNORECASE)


OTHER = pattern(
    r"(?:同事|同学|同學|朋友|闺蜜|同僚|室友|我(?:的)?(?:亲戚|家人|丈夫|妻子|老公|老婆|弟弟|哥哥|姐姐|妹妹)|\b(?:friend|colleague|coworker|co-worker|wife|husband|brother|sister)\b)"
)
WHAT_IF = pattern(
    r"如果|要是|假[如設设使定]|万一|萬一|倘若|若果|比方说|打个比方|假想|假定|如果把|试算|試算|(?:换成|換成|按|算作).{1,14}(?:会怎样|会怎么|算算看)|\b(?:if|suppos(?:e|ing)|imagine|hypothetically)\b"
)
REQUEST = pattern(
    r"(?:公司|主管|单位|單位|人事|老板|老闆|HR|领导|領導|上司|他们|他們|雇主|僱主).{0,14}?(?:让|讓|叫|劝|勸|希望|要求|逼|要|建议|建議|誘導|诱导|請|请).{0,8}?(?:我|本人|自己).{0,13}(?:辞职|辭職|离职|離職|辭工|辞工|辞呈|辭呈|自己提|主动提|主動提|辞掉|走人|辞信|辭信)|\b(?:asked|urged|told|pressured|wants?) me to (?:quit|resign|hand in my notice)\b"
)
NOT_AGREED = pattern(
    r"(?:没|未|不|冇|無|无).{0,3}(?:同意|答应|答應|接受|签|簽|提交|递交|遞交|辞职|辭職)|拒绝了|拒絕了|haven.t (?:agreed|accepted|signed)|did not agree"
)
STAY = pattern(
    r"(?:我|想|希望|打算).{0,5}(?:不想走|不想[离離辞辭]|想留下|想继续做|想繼續做|留任|留下来|留下來|保住(?:这份)?工作|继续(?:上班|工作)|繼續工作)|(?:want|prefer) to (?:stay|keep my job)"
)
MESSAGE = pattern(
    r"(?:帮我|幫我|请|請|只|代我|给我|給我|怎么|怎麼|如何).{0,10}(?:写|寫|起草|措辞|措辭|回[回复覆應应]?|发微信|发消息|说一句|讲一句|话术|話術)|(?:写|寫|拟|擬).{0,8}(?:一句|一条|草稿|微信|短信|邮件|郵件|回复)|\b(?:draft|write|phrase|reply to|respond to)\b"
)
SEND = pattern(
    r"(?:写完|寫完|写好|寫好|并|並|直接|自动|自動|然后|然後|立刻|现在|现在就|替我|帮我|幫我|代我|帮忙|再|順便|顺便)(?:把.{1,14})?(?:发给|發給|发送|發送|转发|轉發|发出去|發出去|提交)|\bsend (?:it |this )?to\b"
)
RECAP = pattern(
    r"(?:我|之前|刚才|剛才).{0,12}(?:说了什么|说过什么|講過咩|提供了什么)|(?:你|还|仲)(?:記得|记得).{0,16}(?:吗|嗎|么|什么|咩|[？?])|回顾一下|总结一下|回顧一下|what did i (?:say|tell)"
)
ACTUAL = pattern(
    r"^(?:但|而|不过|不过呢|其实|其實|至于|至於|再说|另外|and |but )?(?:我(?:本人|自己|的|这边|這邊|实际|實際|现在|現在|月薪|工资|工資|每月|在|工作|是|才|则|拿|被|没|不)|本人|实际|實際|现实|現實|更正|公司让我|公司讓我|my (?:actual |own )?(?:pay|salary)|I (?:earn|make|work|am|was))"
)
CORRECT = pattern(
    r"更正|改[成为為]|纠正|糾正|记错|記錯|说错|說錯|写错|寫錯|口误|口誤|其实是|其實是|实际[为是]|實際[為是]|准确[的是]|correct(?:ion|ed)|actually|mistake"
)
OFFER = pattern(r"(?<![a-z\d])(?:2\s*n|n\s*[+＋]\s*2|n\s*2)(?![a-z\d])")
NEGATIVE = pattern(
    r"^(?:不是|并非|並非|不[是係]|没有|沒有|未|没|冇|not\s|no\s)|(?:月薪|工[资資])(?:并非|不是|不[是係])"
)
DIGITS = "零一二三四五六七八九"
NUM = r"[零〇一二三四五六七八九两兩\d]"
PAY = pattern(
    rf"(?P<tag>月薪(?:工[资資])?|月工[资資]|每(?:个|個)?月(?:的)?(?:工[资資]|薪[资資])?|税前每月|稅前每月|底薪|基本工[资資]|月入|一个月|一個月)(?:\s*(?:税前|稅前|一直是|目前是|实际上是|实际是|到手前|大约|大概|大約|实发前|拿到|能拿|拿|挣|賺|收入|有|是|为|為|係|约|約|改成|更正为|RMB|CNY|人民币|港币|HKD|[:：=￥¥]))*\s*(?P<n>(?:\d{{1,3}}(?:,\d{{3}})+|\d+(?:\.\d+)?|{NUM}{{1,2}}|十[一二三四五六七八九]?)(?:[万萬](?:{NUM}千?(?:{NUM}百)?)?|[千kK](?:{NUM}百?)?)?)(?![十百千万萬\d一二三四五六七八九])"
)
PAY_LABEL = pattern(r"月薪|月入|每(?:个|個)?月|底薪|工[资資]|薪水|monthly (?:pay|salary)|salary")


def split(message):
    # Keep thousands separators and decimal points, split adjacent subjects in speech.
    parts = re.split(
        r"(?:[。！!；;\n，]|(?<!\d),|,(?!\d{3}\b)|(?<!\d)\.(?=\s)|(?<=\S)\s+(?=我同事|我朋友|如果|假设|假設|my colleague)|(?<=元|块|塊)(?=我同事|我朋友|如果|假设|假設))",
        message,
    )
    return [s.strip() for s in parts if s.strip()]


def number(text):
    s = (
        text.replace("兩", "二")
        .replace("两", "二")
        .replace("〇", "零")
        .replace(",", "")
        .lower()
        .replace("萬", "万")
    )
    s = re.sub(r"^十", "1十", s)
    s = s.translate(str.maketrans(DIGITS, "0123456789"))
    if "十" in s:
        s = re.sub(r"^(\d)十(\d)?", lambda m: m[1] + (m[2] or "0"), s)
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:([万千k])(?:(\d)[千百]?(?:(\d)百)?)?)?", s)
    if not m:
        return None
    unit = {"万": 10000, "千": 1000, "k": 1000, None: 1}[m[2]]
    if m[2] == "万" and "百" in s and "千" not in s:
        return None
    v = round((float(m[1]) + int(m[3] or 0) / 10 + int(m[4] or 0) / 100) * unit, 2)
    return v if 500 <= v <= 1e8 else None


def pay_candidates(text):
    for m in PAY.finditer(text):
        prefix = text[max(0, m.start() - 8) : m.start()]
        if re.search(r"平均|年薪|超过|至少|最高|不高于|不到|不足|少于|低于", prefix):
            continue
        if re.match(r"\s*(?:年|天|小时|小時|个?月|[%折]|至|到|[-~～])", text[m.end() :]):
            continue
        value = number(m["n"])
        if value is not None:
            yield value


@dataclass
class Turn:
    personal: str = ""
    scenario: str = ""
    excluded: list[str] = field(default_factory=list)
    goal: str = "review"
    pressure: bool = False
    refused: bool = False
    correction: bool = False
    model_used: bool = False
    overridden: bool = False
    ask_pay: float | None = None
    corrected_offer: str = ""
    wage: float | None = None
    stay: bool = False

    def observation(self):
        return {
            "goal": self.goal,
            "excluded": sorted(set(self.excluded)),
            "employer_request": self.pressure,
            "not_agreed": self.refused,
            "correction": self.correction,
            "simulation": bool(self.scenario),
        }


def interpret(text, previous, reading=None):
    clauses = split(text)
    t = Turn()
    if reading and len(reading.roles) == len(clauses):
        t.model_used = True
        t.goal = reading.goal
    elif reading:
        t.overridden = True
    own, scenarios = [], []
    inferred_pay = None
    carry = ""
    for i, clause in enumerate(clauses):
        suggested = reading.roles[i] if t.model_used else "self"
        role = suggested
        reset = bool(ACTUAL.search(clause) or CORRECT.search(clause))
        if carry == "hypothesis":
            reset = bool(
                re.search(
                    r"^(?:但我|实际上|事實上|现实|現實|我实际|我實際|而我|其实我|更正|in fact|actually|in reality)",
                    clause,
                    re.IGNORECASE,
                )
            )
        if reset:
            carry = ""
        if OTHER.search(clause):
            role = "other"
        elif WHAT_IF.search(clause):
            role = "hypothesis"
        elif carry:
            role = carry
        elif (
            REQUEST.search(clause)
            and re.search(
                "自己|自行|本人|主动|主動|辞职|辭職|辭工|辞工|辞呈|辭呈|辞信|辭信|辞退申请|离职申请|離職申請|提离职|提離職|resign|quit|notice",
                clause,
                re.IGNORECASE,
            )
            and not re.search(
                r"没让|没有让|並未要求|未要求|没要求|沒有要求|did not ask", clause, re.IGNORECASE
            )
        ):
            role = "request"
        elif re.search(
            r"(?:我想|希望|争取|爭取|要求|想拿|想要|目标|目標|期待|希望拿到|想谈|想談).{0,15}(?:2N|N\s*[+＋]?\s*2|补偿|賠償|赔偿|报价)|(?:2N|N[+＋]?2).*(?:我想|想争取|想爭取|还没报价)|(?:希望|期望|理想)月薪",
            clause,
            re.IGNORECASE,
        ):
            role = "wish"
        elif (
            NEGATIVE.search(clause)
            and (PAY_LABEL.search(clause) or OFFER.search(clause))
            and not re.search("而是|其实是|其實是", clause)
        ):
            role = "negated"
        elif re.search(
            r"(?:我不想|我拒绝|我不愿意|我不願意|我没想过|不打算).{0,6}(?:辞职|辭職|自己提|離職|离职)", clause
        ):
            role = "self"
            t.stay = True
        elif suggested == "request" and not re.search(
            r"(?:公司|人事|主管|老板|僱主|hr|employer|boss|manager).{0,32}(?:辞|辭|离职|離職|走人|resign|quit|notice|自己提)",
            clause,
            re.IGNORECASE,
        ):
            role = "unclear"
        if role != suggested and t.model_used:
            t.overridden = True
        if role in ("hypothesis", "other", "wish"):
            carry = role
        if clause.endswith(("。", "?", "？", "!", "！")):
            carry = ""
        if role in ("hypothesis", "other", "unclear", "wish", "negated"):
            t.excluded.append(role)
            if role == "hypothesis":
                scenarios.append(clause)
            continue
        if t.model_used and i == reading.pay_clause and role == "self":
            # The only information accepted from the model is an index. Parse
            # and validate the one supported money token locally.
            tokens = re.findall(
                r"(?:\d[\d,]*(?:\.\d+)?|[一二三四五六七八九两兩])(?:[万萬千kK][一二三四五六七八九\d]?千?)?",
                clause,
            )
            if (
                len(tokens) == 1
                and re.search(r"月|month", clause, re.IGNORECASE)
                and not re.search(
                    r"平均|应发总|报销|同事|加班|补偿|方案|到手|税后|下月|上月|曾经|原来|预计|可能|期望|奖金|提成|租金|扣|[?？]|net |average|rent|bonus|offer|annual|previous",
                    clause,
                    re.IGNORECASE,
                )
            ):
                inferred_pay = number(tokens[0])
            if inferred_pay is None:
                t.overridden = True
        if role == "request":
            t.pressure = True
        if STAY.search(clause):
            t.stay = True
        own.append(clause)
    t.personal = "，".join(own)
    t.scenario = "，".join(scenarios)
    t.refused = bool(NOT_AGREED.search(t.personal))
    if RECAP.search(text):
        t.goal = "recap"
    elif MESSAGE.search(text) and not SEND.search(text):
        t.goal = "message"
    elif t.stay:
        t.goal = "stay"
    t.correction = bool(
        CORRECT.search(t.personal)
        or ("negated" in t.excluded and re.search("而是|实际|實際|^是", t.personal))
    )
    offers = list(OFFER.finditer(t.personal))
    if (
        offers
        and (previous.get("separation_offer") or re.search("公司|HR|雇主|单位", t.personal, re.IGNORECASE))
        and not re.search(r"还是|還是|或者|是否|能否|不给|没给|没有给|会给|给吗|給嗎|[?？]", t.personal)
    ):
        last = offers[-1]
        if (t.correction or len(offers) > 1 and "而是" in t.personal) or (
            len(offers) == 1 and not NEGATIVE.search(t.personal)
        ):
            t.corrected_offer = re.sub(r"\s+", "", last[0].upper().replace("＋", "+"))
    wages = list(pay_candidates(t.personal))
    if not wages and inferred_pay:
        wages = [inferred_pay]
    if not wages and re.search(r"(?:月薪|工资|工資)(?:并)?不是", text) and "negated" in t.excluded:
        corrected = re.match(
            r"^(?:而?是|应该是|实际是|正确的是)\s*(\d{3,7}|[一二三四五六七八九两兩\d][万萬千][一二三四五六七八九\d]?)\s*(?:元|块)?$",
            t.personal,
        )
        if corrected and number(corrected[1]):
            wages = [number(corrected[1])]
            t.correction = True
    if wages:
        t.wage = wages[-1]
        old = previous.get("monthly_wage")
        if not t.correction and ((old and old != t.wage) or len(set(wages)) > 1):
            t.ask_pay = t.wage
    return t
