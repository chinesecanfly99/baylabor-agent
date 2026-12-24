"""Separate delivery readiness from unresolved case questions and human decisions."""

import asyncio
import json
from collections import Counter

from . import llm_router, personal_ai

LABELS = {
    "partial": (
        "文件或步骤不完整，请补办",
        "文件或步驟不完整，請補辦",
        "Incomplete files or steps. Retry.",
    ),
    "signature": (
        "签字前请专业人士核对原文",
        "簽署前請專業人士覆核原文",
        "Seek professional review before signing.",
    ),
    "currency": (
        "涉及其他币种，请分开核查",
        "涉及其他幣種，請分開核查",
        "Check different currencies separately.",
    ),
    "conflict": (
        "材料与填写金额冲突，先核对凭证",
        "材料與填寫金額衝突，先核對憑證",
        "Resolve conflicts with the original payment records.",
    ),
    "excess": (
        "不同月份的多付和少付应分开核对",
        "不同月份的多付和少付應分開核對",
        "Review overpayments and shortfalls separately.",
    ),
    "evidence": (
        "尚有材料未能逐项核对",
        "尚有材料未能逐項核對",
        "Some evidence remains unchecked.",
    ),
    "clarify": ("仍有待确认的问题", "仍有待確認的問題", "Clarifications remain open."),
    "source": (
        "部分主题缺少法规或指引正文",
        "部分主題缺少法規或指引原文",
        "Some topics lack a law or guidance text match.",
    ),
    "version": (
        "核实事件当日适用版本及条件",
        "核實事件當日適用版本及條件",
        "Confirm the version and conditions on the event date.",
    ),
    "manual": (
        "使用前请核对原件与收件人",
        "使用前請核對原件與收件人",
        "Verify originals and recipient before use.",
    ),
}
HIGH = {"signature", "currency", "conflict", "partial"}


def checks(p, result):
    rec, follow = result["record"], result["followup"]
    counts = Counter(rec["flags"])
    if (
        rec["months"] != len(p.wages)
        or rec["indexed"] != len(p.evidence)
        or sum(counts.values()) != len(rec["entries"]) + rec["omitted"]
        or Counter(row["status"] for row in rec["entries"]) - counts
        or Counter(p.topics) != Counter(row["topic"] for row in result["branches"])
    ):
        raise ValueError("review coverage mismatch")
    issues = [x for x in follow["issues"] if not x["choice"] or x["choice"] == "ask"]
    if len(issues) != rec["pending"]:
        raise ValueError("unchecked issues")
    flags = []
    if any(x["state"] == "failed" for x in result["steps"]):
        flags.append("partial")
    if any(x["code"] == "signature" for x in follow.get("correspondence", [])):
        flags.append("signature")
    if counts["other_currency"]:
        flags.append("currency")
    if counts["different"] or any(
        x["code"] in ("date", "terms", "pay") for x in issues
    ):
        flags.append("conflict")
    if any(w.paid > w.due for w in p.wages):
        flags.append("excess")
    if (
        rec["omitted"]
        or rec["excerpts"] != len(p.evidence)
        or any(counts[k] for k in ("no_row", "unclear", "no_currency"))
    ):
        flags.append("evidence")
    if issues:
        flags.append("clarify")
    if p.topics:
        if rec["policy"]["rule_topics"] < len(p.topics):
            flags.append("source")
        flags.append("version")
    return flags or ["manual"]


async def inspect(p, result):
    flags = checks(p, result)
    review = {"flags": flags, "critic": "off", "priority": flags[0], "human": True}
    if not p.critic:
        return review
    review["critic"] = "unavailable"
    connection = personal_ai.current.get()
    if not connection or not connection.link:
        return review
    # Independent call. No prior plan, filenames, free text, amounts or identifiers.
    allowed = [x for x in flags if x in HIGH] or flags
    prompt = (
        'Review risks independently. Reply with JSON only {"first":"code"} using one allowed code. '
        "Prioritize safety before signing and contradictory records. Do not decide liability or authorize action."
    )
    payload = json.dumps({"region": p.region, "allowed": allowed})
    role = llm_router.agent_role.set("interaction")
    try:
        data, mode = await asyncio.wait_for(
            asyncio.to_thread(llm_router.call_chat_json, prompt, payload, "fast", 8),
            9,
        )
        if (
            mode == "live"
            and isinstance(data, dict)
            and set(data) == {"first"}
            and data["first"] in allowed
        ):
            review.update(critic="live", priority=data["first"])
    except (OSError, ValueError, TypeError, RuntimeError, TimeoutError):
        pass
    finally:
        llm_router.agent_role.reset(role)
    return review


def finish(p, result):
    review = result["assurance"]
    if result["delivery"]["state"] != "ready":
        review["priority"] = "partial"
        if "partial" not in review["flags"]:
            review["flags"].insert(0, "partial")
    idx = ("zh-CN", "zh-HK", "en").index(p.lang)
    order = [
        review["priority"],
        *[key for key in review["flags"] if key != review["priority"]],
    ]
    review["notes"] = [LABELS[k][idx] for k in order]
