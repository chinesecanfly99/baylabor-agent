"""Build a private rehearsal from checked findings, never from invented HR statements."""

from __future__ import annotations

import re
from typing import Literal

from . import coach_dialogue

Style = Literal["firm", "delay", "friendly"]
REQUEST = re.compile(
    r"(?:准备|準備|整理|做个|做個|给我|給我).{0,14}(?:面[谈談]|[沟溝]通[包稿]|[谈談]判|跟\s*HR\s*[谈談])|"
    r"(?:和|跟|找)\s*HR\s*(?:面[谈談]|聊|[谈談])|(?:签前|簽前|HR)\s*(?:面[谈談]|[沟溝]通包)|"
    r"(?:面对|面對|如果|万一|萬一).{0,20}(?:催[签簽]|不肯写|唔肯寫|先[签簽])|"
    r"brief me|(?:prepare|prep).{0,32}(?:HR|meeting|negotiat)|(?:meeting|negotiation) brief|talk (?:to|with) HR",
    re.IGNORECASE,
)
# The answers are suggested questions, never statements of entitlement or acceptance.
RESPONSES = {
    "firm": (
        "如果统一版本不方便改，能否在附件或确认邮件里单独写明这项安排？",
        "若統一版本不便修改，可否在附件或確認電郵中列明這項安排？",
        "If the standard form cannot change, could you record this in an annex or a confirmation email?",
    ),
    "delay": (
        "能否先书面区分已确定和待审批的部分，并约好由谁在签字前回复、何时回复？",
        "能否先以書面分清已確定及待批部分，並約定由誰在簽署前回覆、何時回覆？",
        "Could we separate confirmed terms from pending approvals in writing and agree who will reply by when before signing?",
    ),
    "friendly": (
        "谢谢，我也希望尽快安排入职。能否先发一封邮件确认这项条件和适用日期？",
        "謝謝，我也希望盡快安排入職。可否先以電郵確認這項條件及生效日期？",
        "Thank you, I would like to sort out the start date too. Could we confirm this term and its effective date by email first?",
    ),
}


def build(req, items, topic, questions, style):
    primary = next(x for x in items if x["topic"] == topic)
    if not primary["refs"]:
        raise ValueError("no evidence")
    if not style:
        style = (
            "delay"
            if re.search(r"审批|審批|催|先[签簽]|approv|delay|rush", req.message, re.IGNORECASE)
            else "firm"
        )
    scenarios = []
    for variant in (style, "firm" if style == "delay" else "delay"):
        scenario = {"style": variant, "lines": {}}
        for idx, lang in enumerate(("zh-CN", "zh-HK", "en")):
            ask = questions[lang]
            drill = coach_dialogue.Drill(topic=topic, ask=ask[:240], style=variant)
            turn = coach_dialogue.Turn(dossier_id=req.dossier_id, ui_lang=lang, drill=drill, role="hr")
            # The existing coach generates the simulated objection. Do not book an extra model call.
            prompt = coach_dialogue.rules(turn, ask, "", hold=False, review=False)["question"]
            reply = RESPONSES[variant][idx]
            if variant == "firm":
                reply = ask + " " + reply
            scenario["lines"][lang] = {"objection": prompt, "reply": reply}
        scenarios.append(scenario)
    return {"topic": topic, "scenarios": scenarios}
