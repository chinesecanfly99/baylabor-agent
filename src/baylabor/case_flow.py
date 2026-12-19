"""Departure-specific orchestration. Keep comparisons and drafts out of the case store."""

from __future__ import annotations

import re
from datetime import date

from .case_review import review_amounts
from .case_turn import interpret, pay_candidates
from .departure_context import case_summary
from .regional_knowledge import places
from .worker_advisor import _compute_prc_departure_rights, _extract_worker_numbers
from .worker_archive import get_dossier_if_exists, save_dossier_state
from .worker_coach import verification_required
from .worker_guidance import guided_consult


def wording(lang, cn, hk, en):
    return {"zh-CN": cn, "zh-HK": hk, "en": en}[lang]


def values(facts):
    return {k: v["value"] for k, v in facts.items() if isinstance(v, dict) and v.get("value") is not None}


def scenario(turn, prior, city, when, lang):
    def tr(cn, hk, en):
        return wording(lang, cn, hk, en)

    result = {}
    heading = tr("**假设试算 · 不写入案卷**", "**假設試算 · 不寫入個案**", "**What-if · not saved**")
    # A single change to the pay basis may be compared with all other inputs fixed.
    candidates = list(pay_candidates(turn.scenario))
    if len(candidates) != 1 or re.search(
        r"辞职|辭職|解除|辞退|裁员|裁員|解僱|平均|resign|dismiss|redundan|quit|工龄|年资|年資|工作.{0,6}年|HKD|港币|港幣",
        turn.scenario,
        re.IGNORECASE,
    ):
        return heading + "\n" + tr(
            "这是假设情形，原来的事实和测算不变。你想单独比较哪项条件？",
            "這是假設情況，原有資料和估算不變。想單獨比較哪項條件？",
            "Your actual case is unchanged. Which one assumption should I compare?",
        ), result
    alternative = candidates[0]
    if prior.get("avg_wage_12m"):
        return heading + "\n" + tr(
            "已有单独的应发均薪。只改变月薪不会改变本次使用的均薪，需要同时假设均薪变化吗？",
            "已有獨立的平均工資。只更改月薪不會更改均薪，是否要同時假設均薪改變？",
            "The calculation uses a separate average. Should the average change as well?",
        ), result
    if not prior.get("monthly_wage") or not (
        prior.get("tenure_months")
        or prior.get("tenure_years")
        or (prior.get("hire_date") and prior.get("termination_date"))
    ):
        return heading + "\n" + tr(
            "请提供实际月薪和工龄中尚未说明的一项，才能与假设金额对比。",
            "請補充實際月薪或年資，才能與假設金額對比。",
            "To compare pay, I need the missing monthly rate or length of service.",
        ), result
    for label, wage in (("current", prior["monthly_wage"]), ("scenario", alternative)):
        data = {**prior, "monthly_wage": wage}
        dep = _compute_prc_departure_rights(data, {key: "user_input" for key in data}, city, when, "", {})
        review_amounts(dep, data)
        amount = dep["total_estimated_or_verified"]
        if amount is None:
            return heading + "\n" + tr(
                "现有信息无法比较金额，本案保持不变。",
                "現有資料無法比較金額，原案不變。",
                "There is no comparable estimate for these facts.",
            ), {}
        result[label] = amount
    result.update(monthly_wage=alternative, delta=round(result["scenario"] - result["current"], 2))
    a = f"CNY {result['current']:,.2f} → CNY {result['scenario']:,.2f}"
    change = f"CNY {result['delta']:+,.2f}"
    line = tr(
        f"仅把月薪设为 {alternative:,.2f} 元，其他条件不变。条件估算 {a}，变化 {change}。",
        f"僅把月薪設為 {alternative:,.2f} 元，其他條件不變。條件估算 {a}，變化 {change}。",
        f"Changing only monthly pay to CNY {alternative:,.2f} gives a conditional estimate of {a}, a change of {change}.",
    )
    return heading + "\n" + line, result


def draft_card(facts, lang):
    def tr(cn, hk, en):
        return wording(lang, cn, hk, en)

    if facts.get("worker_goal") == "stay":
        draft = tr(
            "您好，我希望继续在公司工作，方便一起聊聊原岗安排或内部转岗的可能性吗？",
            "您好，我希望繼續留任，方便一起討論原職安排或內部轉職的可能性嗎？",
            "I'd like to stay with the company. Could we discuss keeping my role or an internal transfer?",
        )
    elif facts.get("employer_request"):
        draft = tr(
            "您好，关于您提到的离职安排，能否麻烦您先把公司的意向、原因和具体方案发我一份，方便我了解？",
            "您好，關於您提到的離職安排，可否先提供公司的意向、原因及具體方案，讓我了解一下？",
            "Could you please send me the company's proposal and reasons in writing so I can review them?",
        )
    elif facts.get("separation_offer"):
        draft = tr(
            "您好，方便把之前提到的离职方案、工资基数和计算明细发给我核对一下吗？",
            "您好，方便把之前提到的離職方案、工資基數和計算明細發給我核對嗎？",
            "Could you share the proposed separation terms, pay basis and breakdown for me to check?",
        )
    else:
        draft = tr(
            "您好，方便把公司接下来的工作安排和考虑发给我一份，让我先了解一下吗？",
            "您好，方便把公司接下來的工作安排及考慮發給我，讓我先了解一下嗎？",
            "Could you share the planned work arrangements and the reasons in writing?",
        )
    return {
        "topic": "stay" if facts.get("worker_goal") else "written_terms",
        "title": tr("给 HR 的草稿 · 未发送", "給 HR 的草稿 · 未傳送", "Message to HR · not sent"),
        "evidence": tr("保留对方的书面回复", "保留對方的書面回覆", "Keep HR's written response"),
        "draft": draft,
        "mode": "rules",
        "lang": lang,
        "priority": "negotiation",
    }


def plain(req, text, status="ok"):
    return {
        "dossier_id": req.dossier_id,
        "status": status,
        "assistant_reply": text,
        "prioritized_questions": [],
        "cards": [],
        "can_export_formal_report": False,
        "can_export_missing_checklist": False,
    }


def run_turn(req, reading):
    """Return response and a public, structured account of this turn's decisions."""
    old = get_dossier_if_exists(req.dossier_id) or {}
    if (
        req.use_sample
        or old.get("is_sample_demo")
        or req.confirmed_overrides
        or req.withdraw_confirmations
        or req.resume_pending
        or verification_required(old)
        or old.get("pending_task")
    ):
        return guided_consult(req), {}
    lang = req.ui_lang or "zh-CN"

    def tr(cn, hk, en):
        return wording(lang, cn, hk, en)

    same = req.jurisdiction in ("UNSET", old.get("jurisdiction")) and (
        not req.city or not old.get("city") or req.city == old["city"]
    )
    region, _ = places(
        req.message,
        old.get("jurisdiction", "UNSET") if req.jurisdiction == "UNSET" else req.jurisdiction,
        req.city,
    )
    hk = region == "HK"
    facts = old.get("facts", {}) if same else {}
    prior = values(facts)
    city = old.get("city") if same else req.city
    turn = interpret(req.message, prior, reading)
    info = {
        "understanding": turn.observation(),
        "reader": "model" if turn.model_used else "rules",
        "checked": True,
        "revised": turn.overridden,
    }
    if hk:
        turn.corrected_offer = ""
    pending = old.get("pending_wage") if same else None
    if pending and pending["version"] == old["version"] and not req.file_text:
        if re.fullmatch(
            r"用新[的数額额字]*|按新[的数額额字]*|确认新月薪|確認新月薪|use new",
            req.message.strip(),
            re.IGNORECASE,
        ):
            turn = interpret(f"更正，月薪是{pending['amount']:.2f}元", prior)
            info.update(understanding=turn.observation(), reader="rules")
        elif re.fullmatch(r"保留原月薪|用原来的|用原來的|keep original", req.message.strip(), re.IGNORECASE):
            save_dossier_state(req.dossier_id, {"pending_wage": None}, persist_to_archive=False)
            return plain(
                req,
                tr(
                    "已保留原月薪，未采用新数字。", "已保留原月薪，未採用新數字。", "Kept your original rate."
                ),
            ), info
    if turn.ask_pay and (req.file_text or old.get("documents")):
        # Existing document reconciliation must see the competing candidate.
        turn.ask_pay = None
    if turn.ask_pay and prior.get("monthly_wage"):
        before = prior["monthly_wage"]
        save_dossier_state(
            req.dossier_id,
            {"pending_wage": {"amount": turn.ask_pay, "version": old["version"]}},
            persist_to_archive=False,
        )
        response = plain(
            req,
            tr(
                f"原月薪是 {before:,.2f} 元，这次提到 {turn.ask_pay:,.2f} 元。需要更新本人的月薪吗？确认前保留原值。",
                f"原月薪為 {before:,.2f} 元，今次提到 {turn.ask_pay:,.2f} 元。是否更新本人的月薪？確認前保留原值。",
                f"Your recorded pay is {before:,.2f}. Should I change it to {turn.ask_pay:,.2f}? The original is unchanged.",
            ),
            "need_more",
        )
        response["prioritized_questions"] = [
            tr("用新的", "用新的", "Use new"),
            tr("保留原月薪", "保留原月薪", "Keep original"),
        ]
        info.update(missing=["confirm_pay"], revised=True)
        return response, info
    if turn.goal == "recap" and prior and not req.file_text and not turn.correction and not turn.wage:
        summary = case_summary(facts, city, lang, hk=hk)
        if summary:
            info["case_summary"] = summary
            response = plain(req, summary)
            if old.get("last_departure_check"):
                response["cards"] = [
                    {
                        "card_type": "departure_rights",
                        "title": tr("本案记录", "個案紀錄", "Case notes"),
                        "data": old["last_departure_check"],
                    }
                ]
                response["dossier_version"] = old["version"]
            return response, info
    memo = turn.personal
    has_facts = bool(
        turn.pressure
        or turn.stay
        or turn.wage
        or turn.corrected_offer
        or _extract_worker_numbers(memo)
        or re.search("提出|被.{0,3}ai|公司提的|同意|答应", memo, re.IGNORECASE)
    )
    read_only = not req.file_text and (
        not memo or ((turn.excluded or turn.goal == "message") and not has_facts)
    )
    if read_only:
        response = plain(req, "")
    else:
        response = guided_consult(
            req.model_copy(update={"message": memo or "请核对上传的材料"}), case_turn=turn
        )
        info["revised"] = turn.overridden
        if (
            response["status"] not in ("ok", "need_more")
            or response.get("jurisdiction") != region
            or response.get("injection_blocked")
        ):
            return response, info
        dep = next((x["data"] for x in response["cards"] if x["card_type"] == "departure_rights"), None)
        if not dep:
            return response, info
        facts = dep["facts_with_provenance"]
        city = dep.get("city")
        prior = values(facts)
        info["fact_changes"] = [
            row for row in dep["fact_history"] if row["version"] == response["dossier_version"]
        ]
    summary = case_summary(facts, city, lang, hk=hk)
    if summary:
        info["case_summary"] = summary
    if turn.goal == "message":
        response = plain(req, tr("可以这样回复。", "可以這樣回覆。", "Here's a draft."))
        response["action_plan"] = draft_card(prior, lang)
        info.pop("case_summary", None)
        return response, info
    if turn.scenario:
        try:
            when = date.fromisoformat(
                req.business_date or old.get("business_date") or date.today().isoformat()
            )
        except ValueError:
            when = date.today()
        if hk:
            note = tr(
                "这是香港个案的假设，原有记录不变。请先确认要比较的是通知期、遣散费还是长期服务金。",
                "這是香港個案的假設，原有紀錄不變。想比較通知期、遣散費還是長期服務金？",
                "This Hong Kong scenario was not saved. Compare notice, severance or long service payment?",
            )
            calc = {}
        elif not prior or (read_only and old.get("jurisdiction") != "PRC"):
            note = tr(
                "本轮是假设，没有写入案卷。请先说明本人的实际情况。",
                "本輪為假設，沒有寫入個案。請先說明本人的實際情況。",
                "This is hypothetical and was not saved. Please give your own circumstances first.",
            )
            calc = {}
        else:
            note, calc = scenario(turn, prior, city, when, lang)
        if calc:
            info["simulation"] = calc
        response = plain(req, note + ("\n\n" + summary if summary else ""))
        return response, info
    if read_only:
        if "other" in turn.excluded:
            note = tr(
                "这段说的是另一位当事人，没有改动你的记录。如果要核对对方的情况，请新建独立会话。",
                "這段涉及另一位當事人，未有改動你的紀錄。可另開對話核對對方的情況。",
                "This describes someone else. Your case is unchanged. Use a separate chat for their circumstances.",
            )
        elif "wish" in turn.excluded:
            note = tr(
                "我会把这个数当作你的谈判目标，未作为公司报价入账。",
                "我會把這個數字視為你的談判目標，未計作公司報價。",
                "I treated this as a negotiation target, not an employer offer.",
            )
        else:
            note = tr(
                "这句话的归属或更正内容还不明确。请说明要修改哪一项，原记录已保留。",
                "這句話的歸屬或更正內容未明，請說明要修改哪一項。",
                "Which fact should I change? The prior record is unchanged.",
            )
        return plain(req, note + ("\n\n" + summary if summary else "")), info
    if prior.get("employer_request") or turn.goal == "stay":
        intent = (
            tr(
                "你希望继续工作，先确认岗位安排和可选方案。",
                "你希望繼續工作，先確認職位安排和可選方案。",
                "The priority is retaining your job. Check what roles are available.",
            )
            if prior.get("worker_goal") or turn.goal == "stay"
            else tr(
                "我把公司要求你辞职和你本人的决定分开记录。",
                "已將公司要求你辭職和你本人的決定分開記錄。",
                "The employer's request is separate from your own decision.",
            )
        )
        q = tr(
            "公司有没有把这个要求写在邮件或聊天记录里？",
            "公司有沒有在電郵或訊息中寫下這項要求？",
            "Did the employer put this request in writing?",
        )
        response["assistant_reply"] = "\n\n".join(filter(None, [summary, intent, q]))
        response["prioritized_questions"] = [q]
        response["action_plan"] = draft_card(prior, lang)
        info["missing"] = ["written_request"]
    elif summary:
        reply = response["assistant_reply"]
        if reply.startswith("🔄") and "\n\n" in reply:
            reply = reply.split("\n\n", 1)[1]
        response["assistant_reply"] = summary + "\n\n" + reply
        response["prioritized_questions"] = response["prioritized_questions"][:1]
    return response, info
