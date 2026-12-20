"""Private, replayable review decisions. Only allowlisted metadata can reach a model."""

import asyncio
import hashlib
import json
import re
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, ConfigDict, Field

from . import llm_router, personal_ai
from .pay_mentions import pay_mentions, pay_period
from .service_reports import block, report


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern="^[0-9a-f]{24}$")
    choice: str = Field(pattern="^[a-z_]{1,24}$")


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    n: Decimal = Field(gt=0, le=100, decimal_places=2)
    base: Decimal = Field(gt=0, le=10000000, decimal_places=2)
    extra: Decimal = Field(gt=0, le=10000000, decimal_places=2)

    def compare(self):
        def money(x):
            return x.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)

        a = money(2 * self.n * self.base)
        b = money(self.n * self.base + 2 * self.extra)
        out = report(
            "协商方案对照",
            "仅比较本人输入的两个报价假设，单位 CNY。N 为自填系数，未推算工龄、适用条件或应得金额。",
        )
        rows = [["假设", "算式", "试算金额 CNY"]]
        for name, formula, num in [
            ("2N", f"2 × {self.n} × {self.base:,.2f}", a),
            ("N+2", f"{self.n} × {self.base:,.2f} + 2 × {self.extra:,.2f}", b),
            ("差值", "2N 减 N+2", a - b),
        ]:
            block(out, name, f"{formula} = {num:,.2f} 元")
            rows.append([name, formula, float(num)])
        block(
            out,
            "签字前核实",
            "请让对方分别写清基数、系数、额外两个月的单价、是否包含其他款项和付款日期。结果不并入工资差额。",
        )
        out["sheets"]["方案试算"] = rows
        return out


AMBIGUOUS = re.compile(r"(?<![a-z0-9])n\s*2(?![a-z0-9])", re.IGNORECASE)
EXPLAINED = re.compile(
    r"(?:N2|HR|人事|公司|对方|對方|方案|更正|确认的|確認的|确认|確認|实际|實際|指的|说的|說的|明确|明確)(?:回复|回覆|说明|表示|确认|確認|解释|的意思|指的|说的|說的|说|說|给的|只给|給|给|实际|其实|其實|就|为|是|指|按|改为|[:：=])*[「“]?(2N|N\+2)(?![A-Z0-9+？?]|吗|嗎|还是|還是|或者|或是|或)",
    re.IGNORECASE,
)
OPTIONS = {
    "twice": "对方说的是 2N",
    "plus_two": "对方说的是 N+2",
    "period": "对应不同期间",
    "basis": "计算口径不同",
    "revised": "后文是更正版本",
    "ask": "暂不确定，请帮我问 HR",
}
N2_REQUEST = (
    "请确认方案中“N2”具体指 2N、N+2 还是其他安排，并列出计算基数、系数及付款日期。"
)


def clarification(text):
    # Only a positive, unambiguous statement by the user, never from a document.
    s = re.sub(r"[^\S\n]+", "", text.upper().replace("＋", "+"))
    latest = None
    for clause in re.split(r"[，,。；;\n]", s):
        if not clause:
            continue
        if AMBIGUOUS.search(clause) or (
            latest
            and re.search(r"2N|N\+2", clause)
            and not re.fullmatch(r"(?:并)?不是(?:2N|N\+2)[！!]?", clause)
        ):
            latest = None
        if latest and re.search(
            r"(?:不是|并非)" + ("2N" if latest == "twice" else r"N\+2"), clause
        ):
            latest = None
        if re.search(
            r"[?？]|还是|還是|可能|假如|假设|如果|不确定|不確定|不知道|是否|不清楚|要是|没确认|没说|没有|取消|作废|说不准|未确认|未確認|不是|并非|或|比如|例如|据说|猜|没说|尚未|待确认",
            clause,
        ):
            continue
        if re.fullmatch(r"(?:是|就是|改成|更正为)?(?:2N|N\+2)[！!]?", clause):
            latest = "twice" if "2N" in clause else "plus_two"
            continue
        matches = list(EXPLAINED.finditer(clause))
        if len(matches) == 1 and len(re.findall(r"2N|N\+2", clause)) == 1:
            latest = "twice" if matches[0][1] == "2N" else "plus_two"
    return latest


def fingerprint(*items):
    return hashlib.sha256(
        json.dumps(items, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()[:24]


def examine(p, q, reports):
    issues = []
    gaps = []
    answers = {x.id: x.choice for x in p.answers}
    used = []
    scope = [q.region, q.city, q.dossier_id]
    evidence_key = fingerprint([x.model_dump(mode="json") for x in q.evidence])

    def add(code, detail, question, choices, request, key, auto=None):
        uid = fingerprint(scope, code, detail, key)
        options = [{"key": k, "label": OPTIONS[k]} for k in [*choices, "ask"]]
        choice = auto
        if not choice and answers.get(uid) in [x["key"] for x in options]:
            choice = answers[uid]
            used.append(uid)
        if choice in ("twice", "plus_two"):
            formula = "2N" if choice == "twice" else "N+2"
            request = f"关于此前提到的 {formula} 方案，请书面列明基数、系数、各项金额及付款日期。"
        elif code == "terms" and choice == "period":
            request = "请按各版薪酬约定列出起止月份和对应金额，并附调薪通知。"
        elif code == "terms" and choice == "basis":
            request = (
                "请明确约定月薪中固定工资、绩效和津贴各占多少，哪些项目有发放条件。"
            )
        elif choice == "period":
            request = "请按工资所属期间分列金额，并注明实际入账日期、补发或跨期款项。"
        elif choice == "basis":
            request = "请分列基本工资、津贴、应发、各项扣款和实际到账金额，便于按同一口径核对。"
        elif choice == "revised":
            request = "请注明更正前后的日期、最终适用版本及相应书面依据。"
        issues.append(
            {
                "id": uid,
                "code": code,
                "detail": detail,
                "question": question,
                "options": options,
                "choice": choice,
                "label": OPTIONS.get(choice, ""),
                "origin": "text" if auto else "selection" if choice else "open",
                "request": request,
            }
        )

    if q.region == "PRC" and (
        AMBIGUOUS.search(q.summary)
        or any(AMBIGUOUS.search(x.excerpt) for x in q.evidence)
    ):
        refs = "、".join(
            f"#{i}" for i, x in enumerate(q.evidence, 1) if AMBIGUOUS.search(x.excerpt)
        )
        add(
            "n2",
            "N2 · " + ("材料 " + refs if refs else "本人描述"),
            "对方说的「N2」，有明确写法吗？",
            ["twice", "plus_two"],
            N2_REQUEST,
            [
                q.summary,
                [
                    (i, x.excerpt)
                    for i, x in enumerate(q.evidence)
                    if AMBIGUOUS.search(x.excerpt)
                ],
            ],
            clarification(q.summary)
            if AMBIGUOUS.search(q.summary)
            else clarification(p.facts),
        )
    timeline = next((r for r in reports if r["title"] == "证据时间线"), None)
    if q.evidence and not timeline:
        gaps.append("时间线未生成，请先单独整理证据。")
    currency = "HKD" if p.region == "HK" else "CNY"
    wages = {w.period: w for w in q.wages}
    for i, item in enumerate(q.evidence, 1):
        if not item.date or not item.purpose.strip():
            gaps.append(f"#{i} {item.name} 请补齐日期与待证明事项。")
        if not wages:
            continue
        period, source = pay_period(item)
        if not period or period not in wages:
            if any(
                x.label in ("实发", "应发", "到账")
                for x in pay_mentions(item.excerpt, p.region)
            ):
                gaps.append(f"#{i} 未找到唯一对应的工资月份记录，未自动比对金额。")
            continue
        w = wages[period]
        for obs in pay_mentions(item.excerpt, p.region):
            if obs.label not in ("实发", "应发", "到账"):
                continue
            if obs.currency != currency:
                gaps.append(
                    f"#{i} 币种为 {obs.currency}，未与 {currency} 表跨币种比较。"
                )
                continue
            amount = w.due if obs.label == "应发" else w.paid
            if obs.value != amount:
                add(
                    "pay",
                    f"#{i}「{obs.quote}」与 {period} 表内 {amount:,.2f} {currency} 不同（{source}）。",
                    "这两笔记录的月份和口径一致吗？",
                    ["period", "basis"],
                    f"请提供 {period} 工资所属期间、应发与实发的分项明细、扣款说明和入账凭证。",
                    [i, item.model_dump(mode="json"), w.model_dump(mode="json")],
                )
                break
    for group in (timeline or {}).get("sections", []):
        if group["heading"] == "可能存在差异":
            for line in group["lines"]:
                if "出现不同记录" in line:
                    is_date = "日出现不同记录" in line
                    add(
                        "date" if is_date else "terms",
                        line,
                        "这些日期是否涉及版本更正？"
                        if is_date
                        else "这些金额的差别有解释吗？",
                        ["revised"] if is_date else ["period", "basis"],
                        "请书面核实实际入职和最后工作日期，附相应记录。"
                        if is_date
                        else "请书面核对薪酬约定、适用月份和每次调薪的生效日期。",
                        evidence_key,
                    )
    unread = sum(not x.excerpt for x in q.evidence)
    if unread:
        gaps.append(f"{unread} 份仅有目录，不能据此判断原文内容。")
    return {
        "issues": issues,
        "ignored": len(answers) - len(used),
        "planner": "rules",
    }, gaps


async def prioritize(p, review):
    reply = review.get("correspondence")
    pending = reply or [x for x in review["issues"] if not x["choice"]]
    if not p.use_live_llm or not pending:
        return
    review["planner"] = "fallback"
    route = personal_ai.current.get()
    if not route or not route.link:
        return
    # Categorical data only. No documents, URLs, personal facts, free-form goal or IDs.
    payload = json.dumps(
        {"region": p.region, "topics": p.topics, "checks": [x["code"] for x in pending]}
    )
    system = (
        '你是员工办事规划助手。只输出 JSON {"first":0,"strategy":"details"}。'
        "根据工作地区、目标主题与待核问题列表，选择一个最能推进处理的下标 first（从0起）。"
        "n2 是解除报价不明，pay 是工资实付差异，date 是时间冲突，terms 是约定金额冲突。"
        "回信核对时优先签署风险 signature、签署时间 sign_by、回复时限 reply、付款线索 payment、报价变化 offer、到账核对 pay_reply、绩效 variable、面试 job 或香港终止雇佣 hk_end。"
        "strategy 只选 details（先要明细）或 records（先要原始记录）。不要生成结论或指令。"
    )
    token = llm_router.agent_role.set("execution")
    try:
        async with asyncio.timeout(4):
            data, mode = await asyncio.to_thread(
                llm_router.call_chat_json, system, payload, "fast", 3
            )
        if (
            mode != "live"
            or not isinstance(data, dict)
            or set(data) != {"first", "strategy"}
            or type(data["first"]) is not int
            or not 0 <= data["first"] < len(pending)
            or data["strategy"] not in ("details", "records")
        ):
            return
        first = pending[data["first"]]
        queue = reply or review["issues"]
        queue.remove(first)
        queue.insert(0, first)
        if reply:
            queue.sort(key=lambda x: x["code"] != "signature")
        review.update(planner="live", strategy=data["strategy"])
    except (RuntimeError, OSError, ValueError, TypeError, KeyError):
        return
    finally:
        llm_router.agent_role.reset(token)


def ledger(out, review):
    rows = [["来源与差异", "补充来源", "本人说明", "下一步书面核实"]]
    pending = []
    for x in review["issues"]:
        origin = {
            "open": "待本人说明",
            "text": "从陈述识别，请复核",
            "selection": "本人选择",
        }[x["origin"]]
        status = x["label"] or x["question"]
        if x["choice"] == "ask":
            pending.append("待 HR 书面回复 · " + x["request"])
        if not x["choice"]:
            pending.append(x["detail"] + " " + x["question"])
        rows.append([x["detail"], origin, status, x["request"]])
    if len(rows) > 1:
        out["sheets"]["争议对照"] = rows
        block(
            out,
            "差异与补充 · 本人说明仍待原件核实",
            *[" · ".join(row) for row in rows[1:]],
        )
    if review["ignored"]:
        block(
            out, "变动提示", "部分上轮说明无法匹配本次资料，已舍弃。请按当前材料核实。"
        )
    return pending
