"""Short replies add attributed facts. None of these fields decide legal entitlement."""

import re


def supplement_facts(message, previous, parsed, last_check=None):
    if parsed.get("dismissal_nature") in ("__RETRACT__", "unverified_hypothetical"):
        return {}
    out = {}
    last_questions = (last_check or {}).get("prioritized_questions") or []
    # A bare "same" only has a referent when the first pending question compares these two figures.
    answering_average = bool(last_questions and last_questions[0].startswith("已记下月薪"))
    if (
        previous.get("monthly_wage")
        and not previous.get("avg_wage_12m")
        and not parsed.get("avg_wage_12m")
        and (
            (
                answering_average
                and re.fullmatch(
                    r"(?:一样|一樣|相同|是一样的|一樣嘅|same|the same)[。.!！]?", message.strip(), re.IGNORECASE
                )
            )
            or re.fullmatch(
                r"(?:(?:过去|過去|近)?(?:12|十二)个?月)?(?:税前|稅前)?(?:应发|應發)?(?:平均(?:工资|工資|月薪)|均薪|月均工资)(?:和|跟|与|與)?(?:月薪|工资|工資)?(?:相同|一[样樣]|没[有]?区别)[。.!！]?",
                message.strip(),
            )
        )
    ):
        out["avg_wage_12m"] = previous["monthly_wage"]
    for part in re.split(r"[,，。;；\n]", message):
        if re.search(r"如果|假设|假設|假如|要是|是否|[?？]|吗$|嗎$|\b(?:if|suppose)\b", part, re.IGNORECASE):
            continue
        if re.search(
            r"(?:被.{0,5}(?:ai|人工智能|人工智慧)(?:代替|取代|替代)|replaced by ai)", part, re.IGNORECASE
        ) and not re.search(r"没有被|沒被|没被|不是被|未被|not replaced", part, re.IGNORECASE):
            out["reported_reason"] = "automation"
        # A company offer does not identify who initiated termination.
        for who, label in (("公司|单位|單位|雇主|僱主|老板|老闆", "employer"), ("我|本人|自己", "worker")):
            match = re.search(
                rf"(?:{who})\s*(?:先|主动|主動)?提(?:出|的|议|議)?(?:的)?\s*(?=$|离职|離職|解除|辞退|辭退|协商|協商|辞职|辭職)",
                part,
            )
            if match and not re.search(
                r"不[是係]|并非|並非|没[有]?|沒有|非|未|让|讓|要求|逼|由谁|由誰",
                part[max(0, match.start() - 7) : match.start()],
            ):
                out["departure_initiator"] = label
        if re.fullmatch(
            r"(?:the )?(company|employer|i) (?:proposed|initiated)(?: it)?\.?", part.strip(), re.IGNORECASE
        ):
            out["departure_initiator"] = "worker" if part.strip().lower().startswith("i ") else "employer"
        if re.search(
            r"(?:公司|HR|单位|單位|雇主|老板).{0,10}(?:给|給|方案|报价|补偿|赔偿|开|開|说|話|提)|(?:company|employer).{0,12}offer",
            part,
            re.IGNORECASE,
        ) or previous.get("separation_offer"):
            if re.search("如果|假设|假設|还是|還是|应该|應該|争取|爭取|能否|要求|可以|[想要]拿", part):
                continue
            match = re.search(
                r"(?<![A-Za-z\d])(?:2\s*N|N\s*[+＋]\s*2|N\s*2)(?![A-Za-z\d])", part, re.IGNORECASE
            )
            if match and not re.search(
                r"不是|并非|没有|沒[有]?|不[给給]|否认|否認", part[max(0, match.start() - 6) : match.start()]
            ):
                out["separation_offer"] = re.sub(r"\s+", "", match[0].upper().replace("＋", "+"))
    if parsed.get("dismissal_nature") == "voluntary_resignation":
        out["departure_initiator"] = "worker"
    return out


def planning_context(facts):
    # Do not copy prior free text, amounts, identities, or user files into the model request.
    allowed = {
        "departure_initiator": {"employer", "worker"},
        "reported_reason": {"automation"},
        "employer_request":{"resign"},
        "employee_response":{"not_agreed"},
        "worker_goal":{"stay"},
        "separation_offer": {"N2", "2N", "N+2"},
        "dismissal_nature": {
            "unilateral_illegal",
            "mutual_agreement",
            "mutual_agreement_proposed",
            "voluntary_resignation",
            "redundancy",
            "summary_dismissal",
        },
    }
    out = {}
    for k, values in allowed.items():
        val = facts.get(k, {}).get("value")
        if isinstance(val, str) and val in values:
            out[k] = val
    for key in (
        "monthly_wage",
        "avg_wage_12m",
        "tenure_months",
        "tenure_years",
        "hire_date",
        "termination_date",
        "company_offer_amount",
        "unused_annual_leave_days",
    ):
        if key in facts:
            out[key] = "provided"
    return out


def case_summary(facts, city, lang, *, hk=False):
    def t(cn, hk, en):
        return {"zh-CN": cn, "zh-HK": hk, "en": en}[lang]

    def value(k):
        return facts.get(k, {}).get("value")

    known = planning_context(facts)
    if not known:
        return ""
    parts = []
    if city and re.fullmatch(r"[\u4e00-\u9fffA-Za-z ]{1,24}", city):
        parts.append(city)
    if known.get("reported_reason"):
        parts.append(t("岗位被 AI 替代", "職位被 AI 取代", "Job replaced by AI"))
    months = value("tenure_months")
    if months:
        parts.append(
            t(f"工龄 {months:g} 个月", f"年資 {months:g} 個月", f"{months:g} months of service")
            if months % 12
            else t(f"工龄 {months / 12:g} 年", f"年資 {months / 12:g} 年", f"{months:g} months of service")
        )
    elif value("tenure_years"):
        parts.append(
            t("工龄", "年資", "Years of service") + " " + f"{value('tenure_years'):g}" + t(" 年", " 年", "")
        )
    for k, title in (
        ("monthly_wage", t("月薪", "月薪", "Monthly rate")),
        ("avg_wage_12m", t("12 个月应发均薪", "12 個月應發平均薪金", "12-month average")),
        ("company_offer_amount", t("公司报价", "公司報價", "Company offer")),
    ):
        number = value(k)
        if isinstance(number, (int, float)) and number > 0:
            parts.append(title + (" HKD " if hk else " CNY ") + f"{number:,.2f}".rstrip("0").rstrip("."))
    actor = known.get("departure_initiator")
    if actor:
        parts.append(
            t("公司先提出", "公司先提出", "Employer initiated")
            if actor == "employer"
            else t("本人先提出", "本人先提出", "Worker initiated")
        )
    if known.get("dismissal_nature") == "unilateral_illegal":
        parts.append(
            t(
                "你认为属于单方违法解除，待核实",
                "你認為屬單方違法解除，待核實",
                "Disputed dismissal, unverified",
            )
        )
    if known.get("employer_request"):
        parts.append(t("公司要求本人辞职", "公司要求本人辭職", "Employer requested resignation"))
    if known.get("employee_response"):
        parts.append(t("尚未同意", "尚未同意", "No agreement reported"))
    if known.get("worker_goal"):
        parts.append(t("希望留任","希望留任","Wants to stay"))
    offer = known.get("separation_offer")
    if offer:
        parts.append(
            t("方案写法 ", "方案寫法 ", "Offer wording ")
            + offer
            + (t("（含义待确认）", "（含義待確認）", " (unclear)") if offer == "N2" else "")
        )
    if not parts:
        return ""
    return "**" + t("本案已记录", "本案已記錄", "Case notes") + "**　" + " · ".join(parts)
