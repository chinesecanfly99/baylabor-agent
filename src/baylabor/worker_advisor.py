"""P0-02 & P0-05: Worker-First Proactive Rights Discovery Advisor & Departure Offer Verification Engine (v3.1).

Upgrades implemented per 07 (A1-A6) & 08 (Optimizations 1, 3, 4):
  - A1: Structured dismissal classifier distinguishing negation, negotiation proposal, voluntary resignation,
        hypotheticals, and unilateral dismissal (separating worker statement vs verified legal status);
        Hong Kong NEVER defaults unknown termination reason to redundancy or forces notice pay.
  - A2: Persistent `active_conflicts` on dossier; follow-up questions, unrelated facts, or partial
        confirmations NEVER unpause unresolved conflicts across screen, coach, or formal DOCX export.
  - A3: Accurate wage extraction for "月薪是 HKD 22,000" / EN / zh-HK; confirmation withdrawal restores
        pre-confirmation facts and reopens unresolved cross-document conflicts cleanly.
  - A4: Reads/writes active working session via `worker_archive.get_working_dossier` / `save_dossier_state`
        so screen, coach, and DOCX stay 100% version-synchronized even when `save_consent=False`.
  - A5: Permanent `sample_demo` dependency propagation (`is_sample_demo=True` whenever any active fact
        came from sample demo); region switches quarantine old facts.
  - A6: Unified unilateral-dismissal wording (script & PPT match cleanly), structured 5-part
        `fact_change_diff` (never empty unchanged items), directional/conditional offer gap wording
        (no "差额至少", no calling 200k vs 72k "接近"), and annual-leave overtime-excluded statutory basis.
  - Opt 1/3/4: Dynamic wage figures in questions (never hardcoded 10,000), dynamic HK 468 sums & accurate
        official Week 4 rationale, pure HK hours check skips departure dates, offer update parsing,
        follow-up payslip keeps active departure goal, short pasted contracts analyzed immediately!
"""
from __future__ import annotations

import copy
import math
import re
import time
import uuid
from datetime import date, datetime, timezone
from typing import Any

from .audit_store import record_module_audit_event
from .evidence_agent import compute_doc_fingerprint, extract_fields_from_text, reconcile_documents_and_narrative
from .hk_calc import compute_hk_cap57, evaluate_continuous_contract, evaluate_smw
from .orchestrator import HK_SIGNALS_RE, PRC_SIGNALS_RE, analyze_case
from .policy_registry import check_policy_freshness
from .privacy_vault import EphemeralPrivacyVault
from .schemas import AnalyzeRequest, EvidenceDocument, HKCaseInput
from .worker_archive import (
    SUPPORTED_PRC_CITIES,
    detect_entity_jurisdiction_conflict,
    get_working_dossier,
    normalize_prc_city,
    save_dossier_state,
    update_dossier_region,
    withdraw_dossier_confirmations,
)
from .worker_contract_check import SAMPLE_WORKER_CONTRACT_HK, SAMPLE_WORKER_CONTRACT_PRC, analyze_worker_contract
from .worker_paycheck_check import _extract_payslip_components_from_text, run_personal_paycheck_check
from .worker_schemas import PaycheckEntryInput, WorkerConsultRequest

_CN_NUM = {"一": 1, "二": 2, "两": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
_EN_NUM = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_cn_or_digit_money(raw_num: str, has_wan: bool) -> float | None:
    s = raw_num.strip().replace(",", "")
    low = s.lower()
    val: float | None = None
    if s in _CN_NUM:
        val = float(_CN_NUM[s])
    elif low in _EN_NUM:
        val = float(_EN_NUM[low])
    elif s.startswith("十") and len(s) == 2 and s[1] in _CN_NUM:
        val = 10.0 + _CN_NUM[s[1]]
    elif len(s) == 2 and s[0] in _CN_NUM and s[1] == "十":
        val = _CN_NUM[s[0]] * 10.0
    elif len(s) == 3 and s[0] in _CN_NUM and s[1] == "十" and s[2] in _CN_NUM:
        val = _CN_NUM[s[0]] * 10.0 + _CN_NUM[s[2]]
    else:
        try:
            val = float(s)
        except ValueError:
            return None
    if has_wan and val is not None:
        val *= 10000.0
    return round(val, 2) if val is not None else None


def _classify_dismissal_signal(text: str) -> tuple[str | None, str | None]:
    """Classify dismissal/separation signal cleanly with negation, retraction, hypothetical,
    inquiry-only severance, and negated-resignation guards (v3.2 — B03/B04/B05/J07/J08/J14).

    Returns `(dismissal_nature, note_label)`. Returns `("__RETRACT__", ...)` when the user
    explicitly retracts or denies an earlier dismissal claim.
    """
    s = (text or "").replace("’", "'")
    # A question about a benefit is not evidence of a termination. Match
    # affirmative events separately from questions, denials and proposals.
    event = r"(?:made\s+redundant|laid\s+off|dismissed|fired|terminated)"
    denied = re.search(
        rf"\b(?:not|never|wasn't|wasn’t|haven't|hasn't|weren't|isn't)\s+(?:(?:been|actually|yet|being)\s+)*{event}\b|"
        r"\b(?:didn't|did\s+not|never)\s+(?:lay\s+me\s+off|dismiss\s+me|fire\s+me|make\s+me\s+redundant)\b|"
        r"(?:冇|未有|未曾|未|唔係|沒有|並非|並沒有|不是|没有)(?:被|畀公司|遭|畀|俾)?(?:裁員|裁员|解僱|解雇|辭退|遣散(?!費|费)|炒魷魚|炒咗|炒我)",
        s, re.I,
    )
    if denied:
        if re.search(r"只是商量|還在商量|傾緊|協商|协商|正在談|negotiat|discussing", s, re.I):
            return "mutual_agreement_proposed", "本人陈述：仍在协商"
        if not re.search(r"^(?:[，,。；;]?\s*(?:而?是|係)(?:公司)?(?:裁员|裁員|被遣散))", s[denied.end():]):
            return "__RETRACT__", "本人否认或撤回此前解除陈述"
    if re.search(
        r"\b(?:if|suppose|assuming|in case)\s+(?:i(?:'m|'ve)?|my|the|we|they|an?)\b.{0,55}"
        r"(?:redundan|lay\s+off|laid\s+off|dismiss|terminat|resign|quit|fired)|"
        r"(?:如果|假如|若果|假使|萬一).{0,20}(?:辭職|解僱|遣散|裁員|被炒)", s, re.I
    ) and not re.search(r"\bi\s+(?:was|have been)\s+(?:made redundant|laid off|dismissed|fired)\b",s,re.I):
        return "unverified_hypothetical", "假设性讨论（尚未实际发生）"
    if re.search(r"(?:係咪|是否|有冇|會唔會|可唔可以|想問|算唔算).{0,12}(?:裁員|解僱|遣散)|(?:裁員|解僱|遣散)係(?:咩|乜)|^what (?:is|counts as|does) (?:a )?(?:wrongful|unlawful|summary|redundan)",s,re.I) and not re.search(r"(?:我已|我被|我畀|我俾|我遭|公司已|公司將我|我啱啱).{0,7}(?:裁員|解僱|遣散|炒咗)",s):
        return None, None
    if re.search(r"\b(?:offered|proposed|discussing|negotiating|haven't signed|have not signed|unsigned)\b.{0,28}\b(?:mutual separation|separation agreement|severance package)|(?:傾緊離職|商討離職|未簽協議|未簽署協議|haven't signed|have not signed)", s, re.I):
        return "mutual_agreement_proposed", "本人陈述：协商中，尚未确认签署"

    # 1. Explicit voluntary resignation — ONLY when NOT negated in the same clause (B04 fix: "我并不是主动辞职，是公司裁员")!
    m_vol = re.search(
        r"(?:自己主动辞职|主动辞职|主動辭職|本人辞职|本人辭職|自己辞职|自己辭職|自己提离职|自己提離職|个人原因离职|個人原因離職|"
        r"自願辭職|我自己辭咗職|我主動辭咗職|我辭咗職|\bi\s+(?:have\s+)?resigned\b|resigned\s+voluntarily|i\s+(?:am\s+)?resigning|i\s+quit(?!\?))",
        s,
        re.IGNORECASE,
    )
    if m_vol:
        pre_vol = re.split(r"[，,。；;！？!?\n]", s[:m_vol.start()])[-1]
        is_vol_negated = bool(
            re.search(
                r"(?:并不是|並不是|不是|并非|並非|没有|沒有|没|沒|绝非|絕非|非|not|never|didn'?t|did\s+not|"
                r"唔係|冇|未有|假設|如果|what\s+if|should|can|would|could|suppose|assuming|what happens|逼我签|逼我簽|让我签|讓我簽|要求签|要求簽|拒签|拒簽)",
                pre_vol,
                re.IGNORECASE,
            )
        )
        if not is_vol_negated:
            return "voluntary_resignation", "本人陈述：主动辞职"

    # 2. Hypothetical / conditional framing (J08 fix: "如果公司今天无故辞退我" MUST remain hypothetical!)
    cond_m = re.search(
        r"(?:如果|假如|要是|万一|萬一|假设|假設|若果|假如说|如果说|what\s+if|suppose|if\s+the\s+company|if\s+my\s+employer)",
        s,
        re.IGNORECASE,
    )
    if cond_m:
        before_cond = s[:cond_m.start()]
        has_confirmed_past = bool(
            re.search(
                r"(?:已经辞退|已經辭退|已经裁员|已經裁員|已经解雇|已經解僱|已收到书面通知|已收到書面通知|已口头辞退|已口頭辭退|已经发出解除|已經發出解除)",
                before_cond,
            )
        )
        if not has_confirmed_past:
            return "unverified_hypothetical", "假设性讨论（尚未实际发生）"

    # 3. Negotiation proposal vs signed mutual agreement
    if re.search(r"\b(?:are you|what is|how does|is this|does this count as)\b.{0,26}\b(?:mutual separation|voluntary resignation)",s,re.I):
        return None, None
    if re.search(r"(?:只是跟我商量|商量离职|协商离职|協商離職|提出协商|还没签协议|還沒簽協議|未签协议|未簽協議)", s):
        return "mutual_agreement_proposed", "本人陈述：协商沟通中（尚未签署协议）"
    if re.search(r"(?:已签协商|签署了协商一致|双方协商一致|雙方協商一致|(?:signed|agreed to|entered into)\s+(?:(?:a|the)\s+)?mutual\s+separation\s+agreement)", s, re.IGNORECASE):
        return "mutual_agreement", "本人陈述：协商一致解除"

    # 4. Explicit negation / retraction of unilateral/illegal dismissal or uncertainty about legality (B05 fix!)
    negated_dismissal = bool(
        re.search(
            r"(?:并没有|並沒有|没有|沒有|并非|並非|不是|不算|未曾|并未|並未|没|沒)\s*(?:无故|無故|强行|強行|单方|單方|违法|違法|口头|口頭)?(?:辞退|辭退|解雇|解僱|开除|開除|裁员|裁員|违法解除|違法解除)",
            s,
        )
    )
    unclear_legality = bool(
        re.search(
            r"(?:是否合法|算不算违法|算不算違法|是不是违法|是不是違法|解除性质|解除性質).{0,10}(?:还不清楚|還不清楚|不确定|不確定|未知|说不清|說不清|待定)",
            s,
        )
    )

    # Check if another clause states an actual positive dismissal reason (e.g. "不是开除，是公司裁员")
    has_redundancy_event = bool(
        re.search(
            r"(?:裁员|裁員|架构重组|架構重組|架构调整|架構調整|岗位取消|崗位取消|缩编|縮編|"
            r"因遣散|被遣散|公司遣散|遣散我|遣散员工|遣散員工|"
            r"\b(?:i|we|my (?:position|role|job))\s+(?:(?:was|were|have been|had been|got|has been|am being|are being)\s+)(?:recently\s+)?(?:made\s+redundant|laid\s+off|eliminated)\b|"
            r"\b(?:they|my employer|the company|my company)\s+(?:has\s+)?(?:made\s+me\s+redundant|laid\s+me\s+off|eliminated\s+my\s+(?:job|position|role))\b|"
            r"\b(?:i've|we've)\s+been\s+(?:made redundant|laid off)\b|"
            r"\b(?:received|given)\s+(?:a\s+)?(?:written\s+)?(?:layoff|redundancy)\s+notice\b)",
            s,
            re.IGNORECASE,
        )
    )
    if negated_dismissal or unclear_legality:
        if has_redundancy_event and not re.search(r"(?:没有|沒有|没|沒|并非|並非|不是)\s*(?:裁员|裁員|遣散)", s):
            return "redundancy", "本人陈述：裁员/遣散"
        if re.search(r"(?:商量|协商|協商|谈|談|方案|报价|報價)", s):
            return "mutual_agreement_proposed", "本人陈述：否认单方辞退，目前处于沟通/协商阶段"
        return "__RETRACT__", "本人更正/否认此前解除陈述（原单方辞退定性已撤销，待核实当前状态）"

    # 5. Unilateral dismissal without lawful basis (covers BOTH "没有合法理由口头单方无故辞退" AND "无合法依据口头单方辞退" — A6!)
    has_no_lawful_basis = bool(re.search(r"(?:无合法依据|無合法依據|无合法理由|無合法理由|没有合法理由|沒有合法理由|没有合法依据|沒有合法依據|无故|無故|非法|违法|違法)", s))
    has_unilateral_act = bool(re.search(r"(?:口头|口頭|单方|單方|强行|強行)?(?:辞退|辭退|解雇|解僱|解除|开除|開除)", s))
    if (has_no_lawful_basis and has_unilateral_act) or re.search(
        r"(?:口头辞退|口頭辭退|单方辞退|單方辭退|强行辞退|強行辭退|违法解除|違法解除|(?:i experienced|i suffered|i faced)\s+(?:an?\s+)?(?:unlawful\s+dismissal|wrongful\s+termination)|i (?:was|have been) (?:wrongfully|unlawfully) (?:dismissed|terminated))",
        s,
        re.IGNORECASE,
    ):
        return "unilateral_illegal", "本人陈述：公司无合法依据单方解除（待补书面解除凭证核实）"

    # 6. Summary dismissal (Cap.57 s.9)
    if re.search(r"(?:即时解雇|即時解僱|严重过失|嚴重過失|i was summarily dismissed|i received (?:a )?summary dismissal)", s, re.IGNORECASE):
        return "summary_dismissal", "本人陈述：即时解雇/严重过失解除（须核实法定门槛）"

    # 7. Redundancy / Layoff — NEVER match bare "遣散" inside inquiry "请问我有遣散费吗？" (B03 / J14 fix!)
    if has_redundancy_event:
        return "redundancy", "本人陈述：裁员/遣散"

    return None, None


def _extract_worker_numbers(text: str) -> dict[str, Any]:
    """Extract personal-case facts across zh-CN, zh-HK, and English cleanly (role-aware dates,
    years+months, English spelled numbers, single/multi 468 sequences)."""
    out: dict[str, Any] = {}
    # Normalize a parse-only copy. Never change the user's stored words or the original file.
    text = text.replace("’", "'").replace("＄", "$")
    # Keep slash/comma-delimited hours intact; support unambiguous English dates.
    months = {m:i for i,m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(),1)}
    def iso_date(m):
        month = months.get(m[2][:3].lower())
        if month:
            try:
                return date(int(m[3]), month, int(m[1])).isoformat()
            except ValueError:
                pass
        return m[0]
    mon = r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    text = re.sub(r"\b"+mon+r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)\b",r"\2 \1 \3", text, flags=re.I)
    text = re.sub(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+"+mon+r"\s+(20\d\d)\b",iso_date,text,flags=re.I)
    def cn_amount(m):
        return str(_CN_NUM[m[1]] * 10000 + _CN_NUM[m[2]] * 1000)
    text = re.sub(r"(?<![一二兩三四五六七八九十\d])([一二兩三四五六七八九])萬([一二兩三四五六七八九])千(?![零一二兩三四五六七八九百十])",cn_amount,text)
    text = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", text)
    text = re.sub(r"(?<=\d)\s+(?:days?\s+(?:of\s+)?(?:unused|untaken)\s+annual\s+leave)\b",
                  " unused annual leave days", text, flags=re.I)
    text = re.sub(r"\b(?:earn(?:ing|ed)?|paid|make)\s+((?:(?:HKD|HK\$|RMB|CNY|\$)\s*)?\d+(?:\.\d+)?)\s*(?:a month|per month|monthly|/month)\b",
                  r"monthly salary \1", text, flags=re.I)
    text = re.sub(r"(?<![\w.])((?:HKD|HK\$|RMB|CNY)\s*\d+(?:\.\d+)?)\s*(?:a month|per month|/month)\b",
                  r"monthly salary \1", text, flags=re.I)
    text = re.sub(r"(?:月入|每月人工|每月薪金|每月收入|人工|每月搵)(?:係|為|有|大約係|大約|應該係|其實係|實際係)?(?=\s*(?:港幣|港元|人民幣|HKD|HK\$|CNY|RMB|\$|[一二兩三四五六七八九十\d]))",
                  "月薪", text, flags=re.I)
    text = re.sub(r"(?:月薪|底薪)(?:應該係|其實係|實際係|係|為|有|大約係|大約)", "月薪", text)
    text = re.sub(r"(?<![\d.])((?:港幣|港元|人民幣|HKD|HK\$|CNY|RMB)?\s*\d{3,}(?:\.\d+)?)\s*(?:蚊|港元|元)?\s*一個月",r"月薪 \1", text,flags=re.I)
    # Explicit dates can be supplied in either order.
    text = re.sub(r"(?<=\d)\s+and\s+(?=(?:my |I )?(?:last|start|terminat|leaving|joined|hired|left))", ", ", text, flags=re.I)
    text = re.sub(r"(?<=\d)\.\s+(?=[A-Z])", "。", text)

    # 1. Role-aware explicit dates (B11 & J12 fix: NEVER reverse "2026-11-30离职，2023-05-01入职" or overwrite hire_date!)
    hire_cue_re = re.compile(r"(?:入职|入職|受雇|受僱|开始工作|開始工作|起算|入司|返工日期|joined|hired|started(?:\s+work(?:ing)?)?|start\s+date|commencement)", re.IGNORECASE)
    term_cue_re = re.compile(r"(?:最后工作日|最後工作日|离职|離職|终止|終止|辞退|辭退|解雇|解僱|辞职|辭職|截止|结束|結束|最後返工日|left\s+(?:on|the company)|last\s+(?:working\s+)?day|termination|leaving\s+date)", re.IGNORECASE)
    non_emp_date_re = re.compile(r"(?:基准日|基準日|截至|入账|入賬|转账|轉賬|付款|发薪|發薪|到账|到賬|发布|發布|生效|施行|更新|快照|回单|回單|流水|发来|發來|提交|签署|簽署|承诺|承諾|报销|報銷)", re.IGNORECASE)
    unlabeled_dates: list[str] = []
    for m in re.finditer(r"(20\d{2})[-年/.](\d{1,2})[-月/.](\d{1,2})日?", text):
        try:
            iso = date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            continue
        pre_clause = re.split(r"[，,。；;！？!?\n]", text[max(0, m.start() - 52):m.start()])[-1]
        post_clause = re.split(r"[，,。；;！？!?\n]", text[m.end():min(len(text), m.end() + 18)])[0]
        pre_h, post_h = bool(hire_cue_re.search(pre_clause)), bool(hire_cue_re.search(post_clause))
        pre_t, post_t = bool(term_cue_re.search(pre_clause)), bool(term_cue_re.search(post_clause))

        # Immediate post-date cue (e.g., "2026-11-30离职", "2023-05-01入职", "2026-03-01起算") takes strongest priority
        if post_t and not post_h:
            out["termination_date"] = iso
        elif post_h and not post_t:
            out["hire_date"] = iso
        elif pre_t and not pre_h:
            out["termination_date"] = iso
        elif pre_h and not pre_t:
            out["hire_date"] = iso
        elif (pre_h or post_h) and (pre_t or post_t):
            # Both cues appear in the same clause; prefer suffix cue if present else closer prefix cue
            if post_t:
                out["termination_date"] = iso
            elif post_h:
                out["hire_date"] = iso
            else:
                last_h = max((mm.end() for mm in hire_cue_re.finditer(pre_clause)), default=-1)
                last_t = max((mm.end() for mm in term_cue_re.finditer(pre_clause)), default=-1)
                if last_t > last_h:
                    out["termination_date"] = iso
                else:
                    out["hire_date"] = iso
        elif not non_emp_date_re.search(pre_clause) and not non_emp_date_re.search(post_clause):
            unlabeled_dates.append(iso)

    if unlabeled_dates:
        if "hire_date" not in out and "termination_date" not in out:
            if len(unlabeled_dates) >= 2 and unlabeled_dates[0] <= unlabeled_dates[1]:
                out["hire_date"] = unlabeled_dates[0]
                out["termination_date"] = unlabeled_dates[1]
            elif len(unlabeled_dates) == 1:
                out["_unlabeled_single_date"] = unlabeled_dates[0]
        elif "hire_date" in out and "termination_date" not in out and unlabeled_dates[0] >= out["hire_date"]:
            out["termination_date"] = unlabeled_dates[0]
        elif "termination_date" in out and "hire_date" not in out and unlabeled_dates[0] <= out["termination_date"]:
            out["hire_date"] = unlabeled_dates[0]

    # 2. Tenure in years + optional months (CN + Traditional CN + EN spelled numbers — B10 & J09 fix!)
    # A correction can be given without repeating "worked". Total career length
    # is not interchangeable with service at the current employer.
    tenure_text = re.sub(
        r"(?:^|[，,。！？；;\s])(?:我的|本单位|本單位|这家公司的|這家公司的)?(?:工龄|工齡|司龄|司齡)"
        r"(?:我?(?:说错了|說錯了|记错了|記錯了|填错了|填錯了)[，,]?\s*)?"
        r"(?:(?:实际|實際|正确|正確|应当|應當|应该|應該|其实|其實)?(?:是|为|為)|更正为|更正為|改成|[:：])?"
        r"(?=\s*[一二两兩三四五六七八九十\d]+(?:\.\d+)?\s*年)", " 工作", text,
    )
    m_yr = re.search(
        r"(?:工作咗|做咗|返咗|做滿|工作|做了|入职|入職|在职|在職|干了|滿|满)\s*(?:了)?\s*([一二两兩三四五六七八九十\d]+(?:\.\d+)?)\s*年"
        r"(?:\s*(?:零|又)?\s*([一二两兩三四五六七八九十\d]+)\s*个?個?月|(半))?",
        tenure_text,
    )
    if m_yr:
        base_yr = _parse_cn_or_digit_money(m_yr.group(1), False)
        if base_yr is not None:
            mos_val = _parse_cn_or_digit_money(m_yr.group(2), False) if m_yr.group(2) else None
            has_half = bool(m_yr.group(3))
            if mos_val is not None:
                total_m = round(base_yr * 12.0 + mos_val, 2)
                out["tenure_months"] = total_m
                out["tenure_years"] = round(total_m / 12.0, 4)
            elif has_half:
                total_m = round(base_yr * 12.0 + 6.0, 2)
                out["tenure_months"] = total_m
                out["tenure_years"] = base_yr + 0.5
            else:
                out["tenure_months"] = round(base_yr * 12.0, 2)
                out["tenure_years"] = base_yr
    else:
        en_num_pat = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|\d+(?:\.\d+)?)"
        m_yr_en = re.search(
            rf"(?:worked|employed|tenure\s+(?:of|is)|for|service\s+of)\s+({en_num_pat})\s*(?:years?|yrs?)"
            rf"(?:\s*(?:and\s+)?({en_num_pat})\s*(?:months?|mos?))?",
            text,
            re.IGNORECASE,
        )
        if m_yr_en:
            base_yr = _parse_cn_or_digit_money(m_yr_en.group(1), False)
            if base_yr is not None:
                mos_val = _parse_cn_or_digit_money(m_yr_en.group(2), False) if m_yr_en.group(2) else None
                if mos_val is not None:
                    total_m = round(base_yr * 12.0 + mos_val, 2)
                    out["tenure_months"] = total_m
                    out["tenure_years"] = round(total_m / 12.0, 4)
                else:
                    out["tenure_months"] = round(base_yr * 12.0, 2)
                    out["tenure_years"] = base_yr

    # 3. 12-month average monthly wage (CN + EN)
    m_avg = re.search(
        r"(?:12\s*个月|12\s*個月|十二个月|十二個月|过去一年|過去一年|12[- ]?month).{0,10}?(?:平均.{0,4}?工资|平均.{0,4}?工資|平均月薪|应发平均|應發平均|average\s+(?:monthly\s+)?(?:salary|wage)).{0,8}?(?:约为|大约为|大约|约|是|为|is|of)?\s*(?:HKD|HK\$|RMB|CNY|¥|￥|港幣|港币|港元|人民幣|人民币)?\s*([一二两兩三四五六七八九十\d,]+(?:\.\d+)?)\s*(万|萬)?",
        text,
        re.IGNORECASE,
    )
    if m_avg:
        v = _parse_cn_or_digit_money(m_avg.group(1), bool(m_avg.group(2)))
        if v and v >= 500:
            out["avg_wage_12m"] = v

    # 4. Stated monthly wage — verb and currency are SEPARATE optional groups (fixes A3 "月薪是 HKD 22,000"!)
    wage_matches = re.finditer(
        r"(?:合同月薪|月薪(?:工[资資]|薪[资資])?|每月(?:的)?工[资資]|月工[资資]薪水|基本工资|基本工資|底薪|月工资|月工資|每月工资|薪资|薪資|基本薪金|monthly\s+(?:salary|wage|pay)|salary)\s*(?:实际是|實際是|其实是|其實是|更正为|更正為|改为|改為|应为|應為|[:：=]|约为|大约为|大约|约|大约是|是|为|is actually|should be|is|was|of|at)?\s*(?:HKD|HK\$|RMB|CNY|¥|￥|\$|港幣|港币|港元|人民幣|人民币)?\s*([一二两兩三四五六七八九十\d,]+(?:\.\d+)?)\s*(万|萬)?",
        text,
        re.IGNORECASE,
    )
    # "平均月薪" and "average monthly salary" must not overwrite a stated monthly rate.
    m_wage = next((m for m in wage_matches
                   if not (m_avg and m_avg.start() <= m.start() < m_avg.end())
                   and not re.search(r"(?:平均|average)\s*$", text[:m.start()], re.I)), None)
    if m_wage and not re.match(r"\s*(?:per\s+year|a\s+year|annually|/year|p\.a\.)", text[m_wage.end():], re.I) and not re.search(
            r"\b(?:annual|yearly|annualised|annualized)\s+(?:base\s+)?$", text[max(0,m_wage.start()-24):m_wage.start()],re.I):
        v = _parse_cn_or_digit_money(m_wage.group(1), bool(m_wage.group(2)))
        if v and v >= 500:
            out["monthly_wage"] = v

    # 5. Company departure offer amount — supports updates like "公司报价改成4万" / "公司要给我三万" / "offered 30,000"!
    m_off = re.search(
        r"(?:报价改成|報價改成|报价改为|報價改為|改成报价|提出给|提出給|要给我|要給我|给我|給我|给|給|补偿方案|補償方案|赔偿方案|方案|报价|報價|一次性给|一次性給|畀我|俾我|賠畀我|提出畀|提出俾|offered(?:\s+me)?|offering(?:\s+me)?|(?:departure|separation|severance)\s+offer(?:\s+is|\s+of)?)\s*(?:我)?\s*(?:为|是|到|约|大约)?\s*(?:HKD|HK\$|RMB|CNY|¥|￥|\$|港幣|港币|港元|人民幣|人民币)?\s*([一二两兩三四五六七八九十\d,]+(?:\.\d+)?)\s*(万|萬)?\s*(?:元|块|塊|港幣|港币|港元|人民幣|人民币|让我离职|讓我離職|离职|離職|走人|和解|to\s+leave)?",
        text,
        re.IGNORECASE,
    )
    if m_off:
        v = _parse_cn_or_digit_money(m_off.group(1), bool(m_off.group(2)))
        if v and v >= 500 and v != out.get("monthly_wage"):
            out["company_offer_amount"] = v

    # 6. Unused annual leave days (CN + EN)
    m_lv = re.search(
        r"(?:还有|還有|剩余|剩餘|未休|没休|沒休|剩)\s*([一二两兩三四五六七八九十\d]+(?:\.\d+)?)\s*(?:天|日)(?:未休)?(?:法定)?年(?:休)?假|"
        r"([一二两兩三四五六七八九十\d]+(?:\.\d+)?)\s*(?:天|日)(?:未休)?年(?:休)?假|"
        r"(\d+(?:\.\d+)?)\s*(?:unused\s+)?annual\s+leave\s+days?",
        text,
        re.IGNORECASE,
    )
    if m_lv:
        raw_lv = m_lv.group(1) or m_lv.group(2) or m_lv.group(3)
        v = _parse_cn_or_digit_money(raw_lv, False)
        if v is not None:
            out["unused_annual_leave_days"] = v

    # 7. Weekly hours (supports multiple 4-week sequences like 14/18/20/16 vs 20/20/20/15!)
    all_seqs: list[list[float]] = []
    for m_hrs in re.finditer(r"(\d+(?:\.\d+)?)\s*[,，、/]\s*(\d+(?:\.\d+)?)\s*[,，、/]\s*(\d+(?:\.\d+)?)\s*[,，、/]\s*(\d+(?:\.\d+)?)", text):
        all_seqs.append([float(m_hrs.group(i)) for i in range(1, 5)])
    if all_seqs:
        out["weekly_hours"] = all_seqs[0]
        if len(all_seqs) > 1:
            out["weekly_hours_sequences"] = all_seqs

    # 8. Hourly rate & MPF
    m_hr = re.search(r"(?:时薪|時薪|每小时|每小時|hourly\s+(?:rate|wage))\s*(?:约为|是|係|为|為|is|HKD|HK\$|港幣|港币)?\s*(?:HKD|HK\$)?\s*([\d,]+(?:\.\d+)?)", text, re.IGNORECASE)
    if m_hr:
        out["hourly_wage_hkd"] = float(m_hr.group(1).replace(",", ""))
    m_mpf = re.search(r"(?:MPF|强积金|強積金|ERMC)\s*(?:HKD|HK\$|港币)?\s*([\d,]+(?:\.\d+)?)", text, re.IGNORECASE)
    if m_mpf:
        out["employer_mandatory_mpf_hkd"] = float(m_mpf.group(1).replace(",", ""))

    # 9. Dismissal nature signal (A1 + A6 safe classifier!)
    d_nat, _ = _classify_dismissal_signal(text)
    if d_nat is not None:
        out["dismissal_nature"] = d_nat

    # 10. Written contract & HK 468 new-employment (supports 星期 / 週 / 周 / new hire!)
    if re.search(r"(?:冇簽書面合約|未簽書面合約|未簽僱傭合約|没签书面合同|沒簽書面合同|未签书面合同|未簽書面合同|一直没签合同|没有签合同|no\s+written\s+contract)", text, re.IGNORECASE):
        out["written_contract_status"] = "confirmed_unsigned"
    elif re.search(r"(?:已簽書面合約|簽咗僱傭合約|签过书面合同|簽過書面合同|已签合同|已簽合同|有劳动合同|signed\s+(?:a\s+)?written\s+contract)", text, re.IGNORECASE):
        out["written_contract_status"] = "signed"

    if re.search(r"(?:新入职|新入職|首四个完整周|首四個完整週|首四個完整星期|首四个完整星期|首四周|首四週|首四星期|刚入职|剛入職|頭四個完整星期|入職頭四星期|first\s+(?:4|four)\s+(?:full\s+|complete\s+)?weeks?|new\s+hire\b)", text, re.IGNORECASE):
        out["is_new_employment_468"] = True
    if re.search(r"(?:不规律佣金|不規律佣金|浮动佣金|浮動佣金|无薪假|無薪假|病假剔除|产假剔除|variable\s+commission|unpaid\s+leave)", text, re.IGNORECASE):
        out["has_variable_pay_or_disregarded_periods"] = True

    return out


def _detect_worker_city(text: str) -> str | None:
    for c in SUPPORTED_PRC_CITIES:
        if c in text:
            return c
    low = (text or "").lower()
    for alias, norm in (
        ("廣州", "广州"), ("shenzhen", "深圳"), ("beijing", "北京"),
        ("shanghai", "上海"), ("guangzhou", "广州"), ("hangzhou", "杭州"),
    ):
        if alias in low or alias in (text or ""):
            return norm
    return None


def _sanitize_overrides(raw: dict[str, Any] | None) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for k, v in (raw or {}).items():
        if v is None:
            continue
        if isinstance(v, str):
            sv = v.strip()
            if not sv or sv.lower() in ("nan", "undefined", "null"):
                continue
            clean[k] = sv
        elif isinstance(v, (int, float)):
            fv = float(v)
            if math.isnan(fv) or math.isinf(fv):
                continue
            clean[k] = fv
        else:
            clean[k] = v
    return clean


def _has_substantive_contract_text(text: str) -> bool:
    """Allow short pasted contract clauses (fixes 07 test_short_pasted_contract) while rejecting bare '我想查合同'."""
    s = (text or "").strip()
    if len(s) < 12:
        return False
    return bool(
        re.search(
            r"(?:试用期|試用期|社保|社会保险|社會保險|强积金|強積金|MPF|竞业|競業|违约金|違約金|年假|年休假|"
            r"工时|工時|418|468|时薪|時薪|为期|為期|期限|第[1-9一二三四五]条|第[1-9一二三四五]條|底薪|基本工资|月薪|"
            r"即时解雇|即時解僱|代通知金|probation|termination|annual leave|non-compete|salary|wage|hourly rate|notice period)",
            s,
            re.IGNORECASE,
        )
    )


def _detect_stage_and_focus(
    message: str,
    task_focus: str,
    file_name: str | None,
    file_text: str | None,
    *,
    has_active_departure: bool = False,
) -> str:
    if task_focus in ("contract", "paycheck", "departure"):
        return task_focus
    txt = f"{message}\n{(file_text or '')[:1200]}"
    low_fn = (file_name or "").lower()

    # Keep active departure consultation when worker uploads a follow-up payslip! (07 Sec. 03 + 08 Item 4)
    explicit_switch = re.search(r"\b(?:review|check)\s+(?:my |this |the )?(?:employment contract|contract|monthly pay|paycheck for)\b|睇合約|審閱合約|每月糧單核對",message,re.I)
    if has_active_departure and not explicit_switch and not any(k in message for k in ("每月工资体检", "本月对上月", "按月核对", "查合同", "签合同", "合同体检")):
        return "departure"

    exit_request = re.search(r"\b(?:severance|resign\w*|dismiss\w*|redundan\w*|laid off|to leave|departure|my last day)\b|遣散|畀我|俾我|叫我走|裁員|離職", message, re.I)
    if explicit_switch and re.search(r"contract|合約",message,re.I):
        return "contract"
    if not exit_request:
        if re.search(r"\b(?:employment contract|employment agreement|check (?:my |the )?contract|contract review|review my contract)\b|睇合約|審閱合約", txt, re.I):
            return "contract"
        if re.search(r"\b(?:pay\s*slip|paycheck|pay stub|gross pay|net pay|base salary)\b|糧單|出糧|實發薪金|應發薪金", txt, re.I):
            return "paycheck"
    if any(k in txt for k in ("签合同", "簽合同", "审合同", "審合同", "合同体检", "合同體檢", "入职合同", "雇佣合约", "僱傭合約", "试用期条款", "竞业限制", "霸王条款")) or (
        file_text and any(k in file_text for k in ("第1条", "第2条", "第1條", "雇佣合约", "僱傭合約", "劳动合同", "EMPLOYMENT CONTRACT"))
    ):
        if not any(k in message for k in ("离职", "離職", "裁员", "裁員", "辞退", "辭退", "遣散", "补偿", "補償", "赔偿", "賠償", "报价", "報價")):
            return "contract"

    if any(k in txt for k in ("工资单", "工資單", "工资条", "工資條", "发薪", "發薪", "扣薪", "基本工资", "实发", "月薪少发", "工资体检", "468", "连续性合约", "連續性合約", "最低工资", "最低工資", "时薪", "時薪")) and not any(
        k in message for k in ("离职", "離職", "裁员", "裁員", "辞退", "辭退", "解雇", "解僱", "遣散", "给我", "給我", "提出给", "报价", "報價", "补偿方案", "辞职", "辭職")
    ):
        return "paycheck"
    if low_fn.endswith(".csv"):
        return "paycheck"
    return "departure"


def _compute_prc_departure_rights(
    facts: dict[str, Any],
    facts_sources: dict[str, str],
    city: str | None,
    business_date: date,
    story: str,
    confirmed_overrides: dict[str, Any],
    single_month_payslip_note: str | None = None,
) -> dict[str, Any]:
    """Compute PRC worker departure rights with proactive discovery, mutual exclusion (N vs 2N), and zero guessing."""
    hire_str = facts.get("hire_date")
    term_str = facts.get("termination_date")
    tenure_yr = facts.get("tenure_years")
    tenure_months = facts.get("tenure_months")
    avg_12m = facts.get("avg_wage_12m")
    stated_wage = facts.get("monthly_wage")
    offer_amt = facts.get("company_offer_amount")
    leave_days = facts.get("unused_annual_leave_days")
    dismissal_nature = facts.get("dismissal_nature")
    initiator = facts.get("departure_initiator")
    unclear_offer = facts.get("separation_offer") == "N2"
    dismissal_retracted = bool(facts.get("_dismissal_retracted"))
    contract_st = facts.get("written_contract_status")

    wage_base = avg_12m or stated_wage
    wage_is_12m = avg_12m is not None
    exact_arb_used = False
    arb_res = None

    # Validate date ordering cleanly before passing to deterministic engine
    dates_inverted = False
    if hire_str and term_str:
        try:
            if date.fromisoformat(term_str) < date.fromisoformat(hire_str):
                dates_inverted = True
        except ValueError:
            pass

    if hire_str and term_str and not dates_inverted and wage_base and dismissal_nature in ("unilateral_illegal", "mutual_agreement", "redundancy"):
        # Provide canonical date-ordered prefix so v1 parser never misreads reversed date order ("2026-11-30离职，2023-05-01入职")
        norm_story = f"入职日期：{hire_str}，离职日期：{term_str}。{story}"
        arb_req = AnalyzeRequest(
            role="worker_rights",
            jurisdiction="PRC",
            city=city,
            story=norm_story,
            confirmed_overrides=confirmed_overrides,
            today_override=business_date,
        )
        arb_res = analyze_case(arb_req)
        if arb_res.status == "ok" and arb_res.net_cash_payable is not None:
            exact_arb_used = True

    n_months = None
    if tenure_months is not None:
        whole_yr = int(tenure_months) // 12
        rem_m = float(tenure_months) - whole_yr * 12
        n_months = whole_yr + (1.0 if rem_m >= 6.0 else (0.5 if rem_m > 0 else 0.0))
    elif tenure_yr is not None:
        whole = int(tenure_yr)
        rem = tenure_yr - whole
        n_months = whole + (1.0 if rem >= 0.5 - 1e-9 else (0.5 if rem > 1e-9 else 0.0))
    elif hire_str and term_str and not dates_inverted:
        try:
            h_dt, t_dt = date.fromisoformat(hire_str), date.fromisoformat(term_str)
            tot_m = (t_dt.year - h_dt.year) * 12 + (t_dt.month - h_dt.month) + (0 if t_dt.day >= h_dt.day else -1)
            tot_m = max(0, tot_m)
            whole_yr, rem_m = tot_m // 12, tot_m % 12
            n_months = whole_yr + (1.0 if rem_m >= 6 else (0.5 if (rem_m > 0 or t_dt > h_dt) else 0.0))
            tenure_months = float(tot_m)
            tenure_yr = round(tot_m / 12.0, 2)
        except ValueError:
            pass

    if tenure_months is not None and int(tenure_months) % 12 != 0:
        tenure_disp = f"{int(tenure_months) // 12}年{int(tenure_months) % 12}个月"
    elif tenure_yr is not None:
        tenure_disp = f"{tenure_yr:g}年"
    else:
        tenure_disp = "待核实"

    line_items: list[dict[str, Any]] = []
    excluded_items: list[dict[str, str]] = []
    proactive_discoveries: list[dict[str, Any]] = []
    unknown_facts: list[str] = []

    missing_dates = "与".join(label for label, value in (("入职日期", hire_str), ("最后工作日", term_str)) if not value)
    if missing_dates:
        unknown_facts.append(f"准确{missing_dates}（用于精确计算工龄进位及 1 年劳动仲裁时效）")
    if not city:
        unknown_facts.append("具体工作城市（用于核对当地社平工资 3 倍封顶与最低工资标准）")
    if not dismissal_nature or dismissal_nature in ("mutual_agreement_proposed", "unverified_hypothetical"):
        unknown_facts.append(("本次离职的发起方、" if not initiator else "")+"是否已收到书面解除通知或已签署协议，以及是否涉及单方无故辞退")
    elif dismissal_nature == "unilateral_illegal" and facts_sources.get("dismissal_nature") == "user_input":
        unknown_facts.append("公司单方无合法依据解除的书面通知、聊天记录或合法谈话证据（目前仅依据本人陈述）")
    if not wage_is_12m:
        unknown_facts.append("离职前 12 个月应发平均工资完整构成（含奖金、固定津贴与加班费，不含实报实销报销款）")
    if leave_days is None:
        unknown_facts.append("当年及跨年未休法定带薪年休假折算天数与累计社会工龄（决定 5/10/15 天档位）")
    if single_month_payslip_note:
        unknown_facts.append("其余 11 个月工资单或「个人所得税 App」近 12 个月应发收入纳税明细（单月工资单不能直接等同 12 个月法定均薪）")

    conditional_n = round(wage_base * n_months, 2) if (wage_base and n_months) else None
    conditional_2n = round(conditional_n * 2.0, 2) if conditional_n is not None else None
    leave_est = round((wage_base / 21.75) * 2.0 * float(leave_days), 2) if (wage_base and leave_days) else None

    if dismissal_nature == "voluntary_resignation":
        excluded_items.append({
            "item": "经济补偿金（N）与违法解除赔偿金（2N）— 主动辞职通常不适用",
            "reason": "依《劳动合同法》第三十七条、第四十六条，劳动者因个人原因主动辞职一般不享有经济补偿金（N）或赔偿金（2N），除非存在公司拖欠工资、未依法缴社保等第三十八条被迫解除情形。",
        })
        if leave_est is not None and leave_days:
            line_items.append({
                "code": "PRC_ANNUAL_LEAVE_EST",
                "name": f"未休法定带薪年休假折算差额（{leave_days:g} 天 · 条件性估算）",
                "amount": leave_est,
                "currency": "CNY",
                "verification_status": "条件性估算",
                "formula": f"(CNY {wage_base:,.2f} / 21.75) × 200% × {leave_days:g}天 = CNY {leave_est:,.2f}",
                "statute_basis": "《职工带薪年休假条例》第五条、《企业职工带薪年休假实施办法》第十、十一、十二条",
                "notes": "重要前提：依《企业职工带薪年休假实施办法》第十一、十二条，未休年假月工资基数须单独剔除加班工资，且应按当年已工作天数折算并扣除已休天数；当前仅作未剔除加班工资的条件参考。",
            })
    elif dismissal_nature == "unverified_hypothetical":
        excluded_items.append({
            "item": "假设性讨论暂不计入正式应付合计",
            "reason": "当前描述属于假设情形（如「如果公司今天无故辞退我」），尚未发生实际解除或签署协议，先列出核查维度供提前准备。",
        })
    elif dismissal_retracted and not dismissal_nature and offer_amt is None:
        excluded_items.append({
            "item": "已撤销原辞退定性 — 暂停离职补偿/赔偿金计算",
            "reason": "您已更正说明公司并未辞退您，且当前未提供公司离职方案或新的解除事由；原单方辞退/2N 估算已作废，待核实当前真实用工状态后再评估。",
        })
    elif dates_inverted:
        unknown_facts.insert(0, f"入职日期（{hire_str}）晚于离职日期（{term_str}），疑似日期顺序填写有误，请先核对正确日期后再测算。")
        excluded_items.append({
            "item": "日期顺序倒置 — 暂停金额测算",
            "reason": f"检测到入职日期 {hire_str} 晚于离职日期 {term_str}，系统不自动交换日期或按负工龄计算，请先确认准确起止日期。",
        })
    elif exact_arb_used and arb_res is not None:
        for it in arb_res.line_items:
            line_items.append({
                "code": it.code,
                "name": it.name_zh,
                "amount": it.amount,
                "currency": "CNY",
                "verification_status": "条件性估算" if facts_sources.get("dismissal_nature") == "user_input" else "已核实",
                "formula": it.formula,
                "statute_basis": ", ".join(it.statute_codes),
                "notes": it.notes,
            })
        excluded_items.append({
            "item": "经济补偿金（N）与违法解除赔偿金（2N）互斥不累加",
            "reason": "依《劳动合同法》第八十七条，用人单位支付违法解除赔偿金（2N）的，不再重复支付经济补偿（N）；两者只能择一适用。",
        })
    elif conditional_n is not None:
        if dismissal_nature == "unilateral_illegal":
            line_items.append({
                "code": "PRC_2N_EST",
                "name": "违法解除劳动合同赔偿金（2N · 条件性估算）",
                "amount": conditional_2n,
                "currency": "CNY",
                "verification_status": "条件性估算",
                "formula": f"CNY {wage_base:,.2f} × {n_months:g} 个月 × 2 = CNY {conditional_2n:,.2f}",
                "statute_basis": "《劳动合同法》第四十七条、第四十八条、第八十七条",
                "notes": (
                    f"【基于本人陈述的条件参考】按{'已补充的12个月平均工资' if wage_is_12m else '当前标称月薪（未核实12个月均薪）'}与约 {tenure_disp} 工龄（折算 {n_months:g} 个月）估算；"
                    "须核实公司单方违法解除书面/沟通证据及准确入职/离职日期后方可确定适用。"
                ),
            })
            excluded_items.append({
                "item": "经济补偿金（N）— 不予累加",
                "reason": "已按本人陈述之单方无合法依据解除列示互斥项 2N；依《劳动合同法》第八十七条，N 与 2N 属互斥项目，绝不重复相加。",
            })
        else:
            line_items.append({
                "code": "PRC_N_EST",
                "name": "经济补偿金（N · 条件性估算）",
                "amount": conditional_n,
                "currency": "CNY",
                "verification_status": "条件性估算",
                "formula": f"CNY {wage_base:,.2f} × {n_months:g} 个月 = CNY {conditional_n:,.2f}",
                "statute_basis": "《劳动合同法》第三十六条、第四十六条、第四十七条",
                "notes": (
                    f"基于{'过去12个月平均工资' if wage_is_12m else '单一标称月薪（尚未核实12个月含奖金津贴均薪）'}估算；"
                    f"仅在公司提出协商一致或符合法定补偿情形时适用；若实为公司单方违法辞退，则适用互斥项 2N（估算约 CNY {conditional_2n:,.2f}，与 N 绝不累加）。"
                ),
            })
            excluded_items.append({
                "item": f"违法解除赔偿金（2N，条件参考 CNY {conditional_2n:,.2f}）— 互斥不累加",
                "reason": "当前尚未核实是否构成单方违法解除（且协商方案未签署前不自动升级为违法辞退）；N 与 2N 属互斥法定项，绝不与 N 叠加。",
            })

        if leave_est is not None and leave_days:
            line_items.append({
                "code": "PRC_ANNUAL_LEAVE_EST",
                "name": f"未休法定带薪年休假折算差额（{leave_days:g} 天 · 条件性估算）",
                "amount": leave_est,
                "currency": "CNY",
                "verification_status": "条件性估算",
                "formula": f"(CNY {wage_base:,.2f} / 21.75) × 200% × {leave_days:g}天 = CNY {leave_est:,.2f}",
                "statute_basis": "《职工带薪年休假条例》第五条、《企业职工带薪年休假实施办法》第十、十一、十二条",
                "notes": (
                    "重要前提：按《企业职工带薪年休假实施办法》第十一、十二条，未休年假月工资基数须单独剔除加班工资（与经济补偿基数不完全相同），"
                    "且须按当年已工作天数折算可享天数并核对累计社会工龄；当前系未剔除加班工资的条件性估算。"
                ),
            })

    # Dynamic wage reference string (NEVER hardcode "10,000" — fixes 07 test_no_example_salary_in_questions!)
    ref_wage_str = f"CNY {stated_wage:,.0f}" if stated_wage else "您当前基本月薪"
    dismissal_status_badge = (
        "待补资料"
        if (not dismissal_nature or dismissal_nature in ("mutual_agreement_proposed", "unverified_hypothetical"))
        else ("条件性估算" if facts_sources.get("dismissal_nature") == "user_input" else "已核实")
    )
    dismissal_detail = (
        "已记录您说明「公司没有无故辞退，目前处于协商沟通、尚未签署协议」：暂按协商方案参考 N，绝不自动按 2N 计算；请核实是否由公司先提出协商及最终协议条款。"
        if dismissal_nature == "mutual_agreement_proposed"
        else (
            "已记录您的陈述「公司无合法依据单方解除」（暂列互斥项 2N 参考，与 N 不累加）；该项目前来源于本人陈述，须补齐书面解除通知、聊天记录或会议凭证方能核定法律性质。"
            if dismissal_nature == "unilateral_illegal"
            else (
                "已记录为本人主动辞职：通常不适用 N 或 2N，请核实是否存在公司拖欠工资或未缴社保等被迫解除情形。"
                if dismissal_nature == "voluntary_resignation"
                else (
                    f"若属公司先提协商一致，法定参考为 N（按当前口径条件估算 CNY {conditional_n:,.2f}）；若实为公司无合法依据强行单方辞退，依法可主张互斥项 2N（约 CNY {conditional_2n:,.2f}）——两者差一倍且绝不累加。"
                    if conditional_n
                    else "解除发起方与性质直接决定适用 N 还是 2N（互斥项），请先核实是否有书面通知或沟通记录。"
                )
            )
        )
    )

    if initiator and dismissal_nature=="mutual_agreement_proposed":
        dismissal_detail="已记录提出方。请核实协商是否已经签署，以及最终的条款。"

    proactive_discoveries.extend([
        {
            "key": "dismissal_legality",
            "title": "解除方式、发起方与合法性（N vs 2N 互斥判断）",
            "impact": "HIGH",
            "status": dismissal_status_badge,
            "detail": dismissal_detail,
            "next_step": "保留公司提出离职或协商的聊天记录、邮件或书面通知，区分「协商提议」「已签协议」与「单方通知解除」。",
        },
        {
            "key": "wage_composition",
            "title": "离职前 12 个月平均应发工资构成（是否低估法定基数）",
            "impact": "HIGH",
            "status": "条件性估算" if wage_is_12m else "待补资料",
            "detail": (
                f"已采信您补充的过去 12 个月应发平均工资 CNY {avg_12m:,.2f}（请核对已剔除实报实销报销款，且注意计算未休年假时依法须另行剔除加班工资）。"
                if wage_is_12m
                else (
                    (f"【单月凭证说明】{single_month_payslip_note} " if single_month_payslip_note else "")
                    + f"《劳动合同法》第四十七条按离职前 12 个月「应发平均工资」算基数，依法包含奖金、津贴、补贴与加班工资（不含报销）。若您过去一年应发均薪高于 {ref_wage_str}，仅按基本月薪测算会低估法定参考基数。"
                )
            ),
            "next_step": "打开「个人所得税 App → 收入纳税明细」并核对过去 12 个月银行流水与工资条（单月工资单不足以证明 12 个月均值）。",
        },
        {
            "key": "annual_leave",
            "title": "未休法定带薪年休假折现（独立基数与折算天数核查）",
            "impact": "MEDIUM",
            "status": "条件性估算" if leave_days is not None else "待补资料",
            "detail": (
                f"已按 {leave_days:g} 天未休年假列示条件估算（约 CNY {leave_est:,.2f}）；依《企业职工带薪年休假实施办法》第十一、十二条，正式核算须单独剔除加班工资后的 12 个月均薪并按当年在职天数折算。"
                if leave_days is not None and leave_est is not None
                else "谈离职报价时常遗漏未休法定年假！按累计社会工龄（满 1/10/20 年享 5/10/15 天）及当年在职天数折算，未休依法另补 200% 差额（基数须剔除加班工资）。"
            ),
            "next_step": "截屏 OA 剩余年假记录，并查本人累计社保缴费年限以确认 5/10/15 天法定档位。",
        },
        {
            "key": "overtime_bonus_unpaid",
            "title": "当月未结工资、加班费与已成就绩效/年终奖",
            "impact": "MEDIUM",
            "status": "待补资料",
            "detail": "核查离职报价是否已打包离职当月工资、未调休加班费及考核周期已完成的季度/年终奖（缺证不猜金额，须凭考勤审批与奖金制度核对）。",
            "next_step": "导出考勤打卡、加班审批单与奖金制度文本，确认报价涵盖哪些具体项目。",
        },
        {
            "key": "written_contract_and_agreement",
            "title": "书面合同状态 & 离职协议签字红线",
            "impact": "HIGH",
            "status": "已核实" if contract_st == "signed" else "待补资料",
            "detail": (
                "切勿在未核清全部明细前签署写有「本人因个人原因自愿离职」的文件；"
                "协议中如含「双方再无任何劳动争议/放弃一切追索」兜底条款，签字前须先核清报价是否已涵盖年假、加班费与奖金。"
            ),
            "next_step": "向公司索要书面《协商解除协议》草稿带走核阅，勿现场仓促签字。",
        },
    ])

    # Directional & strictly conditional Offer Assessment (fixes A6 "差额至少" & 07 "200k vs 72k 接近"!)
    offer_assessment = None
    est_sum = round(sum(float(x["amount"]) for x in line_items), 2) if line_items else None
    if offer_amt is not None and est_sum is not None:
        diff_amt = round(est_sum - offer_amt, 2)
        if diff_amt > 0.01:
            offer_assessment = (
                f"若上述前提条件（含解除性质、计薪基数及年假折算天数）均经凭证核实成立，当前已列出分项的条件估算合计为 CNY {est_sum:,.2f}，"
                f"较公司报价 CNY {offer_amt:,.2f} 高出约 CNY {diff_amt:,.2f}（属有前提的参考差额，非最低保证应付款；且尚未计入待核查的加班费/奖金等缺证项）。"
            )
        elif offer_amt > est_sum * 1.15:
            offer_assessment = (
                f"公司当前报价 CNY {offer_amt:,.2f} 高于目前按基础口径列出的条件估算 CNY {est_sum:,.2f}（高出约 CNY {offer_amt - est_sum:,.2f}）。"
                "在决定是否接受前，仍建议核清：该报价是否已包含离职当月工资、未休年假、未发奖金或加班费，以及是否属于互斥的 2N 情形，并确认书面协议条款与打款日期。"
            )
        else:
            offer_assessment = (
                f"公司报价 CNY {offer_amt:,.2f} 与当前基础条件估算 CNY {est_sum:,.2f} 处于相近区间；"
                "但是否划算取决于未核清的关键前提：究竟属协商 N 还是单方违法解除（互斥 2N）、12 个月应发平均工资是否高于当前月薪，以及报价是否另含年假与未结款项。"
            )

    # First-screen clear summary (08 Item 1)
    what_now = (
        "已撤销此前关于单方辞退的判断，当前未确认存在实际离职或解除事由，系统暂停离职补偿计算；若公司正提出协商方案或您有其他变动，请补充说明。"
        if (dismissal_retracted and not dismissal_nature and offer_amt is None)
        else (
            f"当前可基于您陈述的{'过去12个月均薪' if wage_is_12m else '月薪'}（CNY {wage_base:,.0f}）与工龄（{tenure_disp}，依法折算 {n_months:g} 个月）给出条件性参考"
            + (f"，并与公司报价 CNY {offer_amt:,.0f} 对照" if offer_amt else "")
            + "；尚未核实关键凭证前不出确定性最终结论。"
            if (wage_base and n_months)
            else "当前关键基础事实尚不完整，先为您梳理必须核实的核心维度。"
        )
    )
    highest_missing = (
        "解除性质与发起方（协商提议 vs 单方违法解除，直接决定适用 N 还是互斥 2N，结果相差一倍）"
        if (not dismissal_nature or dismissal_nature == "mutual_agreement_proposed")
        else (
            f"过去 12 个月完整应发平均工资（含奖金津贴不含报销，直接决定每一倍 N/2N 的基数是否高于 {ref_wage_str}）"
            if not wage_is_12m
            else (f"准确{missing_dates}与书面解除凭证" if missing_dates else "书面解除凭证和结算明细")
        )
    )

    # Dynamic top 1–2 questions (ZERO hardcoded "10,000"!)
    prioritized_questions: list[str] = []
    if not dismissal_nature or dismissal_nature == "mutual_agreement_proposed":
        prioritized_questions.append("这是公司先提出的协商方案、还是已发出书面解除通知？报价里是否明确包含未休年假与当月未结工资？")
    if initiator and (not dismissal_nature or dismissal_nature=="mutual_agreement_proposed"):
        highest_missing="目前是协商阶段，还是已经收到单方解除通知？"
        prioritized_questions[:]=[highest_missing]
    if unclear_offer:
        question="你说的「N2」是 2N 还是 N+2？可以直接回复原写法，或贴出公司方案。"
        unknown_facts.insert(0,question)
        if re.search(r"n\s*2",story,re.I):
            highest_missing=question
            prioritized_questions.insert(0,question)
    if not wage_is_12m and stated_wage:
        average_question = f"已记下月薪 {ref_wage_str}。过去 12 个月的税前应发平均工资和它相同吗？若不同，请补充平均数。"
        if not prioritized_questions:
            highest_missing = average_question
        prioritized_questions.append(average_question)
    elif not wage_is_12m:
        prioritized_questions.append(f"过去 12 个月您的税前「应发平均月薪」（含奖金/固定津贴，不含报销）是否高于 {ref_wage_str}？另外当年还有几天未休法定年假？")
    elif leave_days is None:
        prioritized_questions.append("您当年大约还有几天未休法定带薪年休假？")
    elif missing_dates:
        prioritized_questions.append(f"请补充您的准确{missing_dates}（YYYY-MM-DD），以便核对工龄。")
    elif dismissal_nature == "unilateral_illegal" and facts_sources.get("dismissal_nature") == "user_input":
        prioritized_questions.append("关于单方辞退，您目前是否已留存书面解除通知、微信/邮件记录或合法谈话录音？")

    return {
        "jurisdiction": "PRC",
        "city": city,
        "currency": "CNY",
        "policy_version": check_policy_freshness("PRC", city_key=city, today=business_date)["policy_version"],
        "exact_engine_used": exact_arb_used,
        "overall_status": "已核实" if (exact_arb_used and facts_sources.get("dismissal_nature") != "user_input") else ("条件性估算" if line_items else "待补资料"),
        "what_we_can_judge_now": what_now,
        "highest_value_missing_item": highest_missing,
        "company_offer_amount": offer_amt,
        "offer_assessment": offer_assessment,
        "total_estimated_or_verified": est_sum,
        "line_items": line_items,
        "excluded_items": excluded_items,
        "proactive_discoveries": proactive_discoveries,
        "unknown_key_facts": unknown_facts,
        "prioritized_questions": prioritized_questions[:2],
        "official_aid_channels": [
            f"用工所在地或公司注册地劳动人事争议仲裁委员会（{city or '当地'}人社局 / 线上预申请平台）",
            "全国公共法律服务免费热线：12348（劳动维权与法律援助咨询）",
            "当地总工会职工法律援助中心（面向职工的免费调解与援助）",
        ],
    }


def _compute_hk_departure_rights(
    facts: dict[str, Any],
    facts_sources: dict[str, str],
    business_date: date,
    story: str,
    confirmed_overrides: dict[str, Any],
) -> dict[str, Any]:
    """Compute HK worker rights safely (A1: NEVER default to redundancy; Opt 1/3: pure 468 hours mode & dynamic totals!)."""
    hire_str = facts.get("hire_date")
    term_str = facts.get("termination_date")
    wage = facts.get("monthly_wage")
    avg_12m = facts.get("avg_wage_12m")
    weekly_hrs = facts.get("weekly_hours")
    weekly_seqs = facts.get("weekly_hours_sequences")
    hourly = facts.get("hourly_wage_hkd")
    mpf_ermc = float(facts.get("employer_mandatory_mpf_hkd") or 0.0)
    leave_days = float(facts.get("unused_annual_leave_days") or 0.0)
    dismissal_nature = facts.get("dismissal_nature")
    is_new_468 = facts.get("is_new_employment_468")
    prior_3w = facts.get("prior_3w_hours_468")
    has_var = bool(facts.get("has_variable_pay_or_disregarded_periods"))

    # Detect whether this is a PURE HK 468/SMW hours check (NOT a dismissal/exit query — 07 Sec. 03 & 08 Item 1!)
    has_exit_intent = bool(
        term_str
        or dismissal_nature is not None
        or re.search(r"(?:离职|離職|裁员|裁員|辞退|辭退|解雇|解僱|遣散|辞职|辭職|长服金|長服金|代通知金|resign|redundan|dismiss)", story, re.IGNORECASE)
    )
    pure_hours_mode = bool((weekly_hrs or weekly_seqs) and not has_exit_intent)

    line_items: list[dict[str, Any]] = []
    excluded_items: list[dict[str, str]] = []
    proactive_discoveries: list[dict[str, Any]] = []
    unknown_facts: list[str] = []
    prioritized_questions: list[str] = []

    cont_check = None
    cont_comparisons: list[dict[str, Any]] = []
    smw_check = None
    ref_dt = date.fromisoformat(term_str or hire_str) if (term_str or hire_str) else business_date

    # Always run week-by-week 468 check whenever weekly_hours (or multiple sequences!) are given
    if weekly_seqs and len(weekly_seqs) >= 2:
        sums = [round(sum(seq), 2) for seq in weekly_seqs]
        for idx, seq in enumerate(weekly_seqs, 1):
            label = f"记录 {chr(64 + idx)}（{'/'.join(f'{x:g}' for x in seq)}，合计 {sum(seq):g} 小时）"
            res_seq = evaluate_continuous_contract(
                seq,
                ref_dt,
                is_new_employment=is_new_468,
                prior_3w_hours=prior_3w,
            )
            cont_comparisons.append({"label": label, "weekly_hours": seq, "total_hours": round(sum(seq), 2), "result": res_seq})
        cont_check = cont_comparisons[0]["result"]

        # Dynamic summary of totals (NEVER hardcode "同为 70 小时" when totals are 68 and 75! — fixes test_hk_totals_are_dynamic!)
        if len(set(sums)) == 1:
            totals_phrase = f"两组记录 4 周总工时均为 {sums[0]:g} 小时"
        else:
            totals_phrase = "各组记录 4 周总工时分别为 " + " 与 ".join(f"{s:g} 小时" for s in sums)

        seq_lines = []
        for comp in cont_comparisons:
            r = comp["result"]
            wbw_parts = []
            for w in (r.get("week_by_week") or []):
                res_code = str(w.get("result", ""))
                tag = (
                    "单周≥17h达标"
                    if res_code == "PASS_17H"
                    else ("借4周≥68h达标" if res_code == "PASS_ROLLING_68H" else ("未达标" if res_code.startswith("FAIL") else "待补前3周"))
                )
                wbw_parts.append(f"第{w['week_index']}周({w['hours']:g}h)={tag}")
            seq_lines.append(f"{comp['label']}：{'；'.join(wbw_parts)} → {r['detail']}")

        proactive_discoveries.append({
            "key": "hk_468_compare",
            "title": f"香港「468」连续性合约逐周对比（{cont_check['rule_applied']}）",
            "impact": "HIGH",
            "status": "已核实" if all(c["result"]["is_continuous"] is not None for c in cont_comparisons) else "待补资料",
            "detail": (
                f"{totals_phrase}。依香港 2026-01-18 生效的《2025 年僱傭（修訂）條例》「468」规则，"
                "须先确认属同一雇主及已计入应计缺勤；新入职第 1–3 周仍须逐周 ≥17 小时（不可借 4 周合计 68 小时替代），"
                "第 4 周若本身已 ≥17 小时即满足单周门槛，仅在第 4 周 <17 小时时才需回看紧接前 3 周合计 ≥68 小时。"
                + " | ".join(seq_lines)
                + " " + cont_check["benefit_eligibility_note"]
            ),
            "next_step": "核实是否受雇于同一雇主、是否含法定病假/年假等应计缺勤，以及对应法定福利的受雇期门槛（如年假满 12 个月、遣散费满 24 个月）。",
        })
        for comp in cont_comparisons:
            if comp["result"].get("missing_history_questions"):
                unknown_facts.extend(comp["result"]["missing_history_questions"])
                if not prioritized_questions:
                    prioritized_questions.append(comp["result"]["missing_history_questions"][0])
    elif weekly_hrs:
        cont_check = evaluate_continuous_contract(
            weekly_hrs,
            ref_dt,
            is_new_employment=is_new_468,
            prior_3w_hours=prior_3w,
        )
        proactive_discoveries.append({
            "key": "hk_468_continuous",
            "title": f"香港连续性合约逐周核对（{cont_check['rule_applied']}）",
            "impact": "HIGH",
            "status": "已核实" if cont_check["is_continuous"] is not None else "待补资料",
            "detail": cont_check["detail"] + " " + cont_check["benefit_eligibility_note"],
            "next_step": (cont_check["missing_history_questions"][0] if cont_check.get("missing_history_questions") else "请同步核对是否同一雇主、应计缺勤及各项具体福利的受雇期门槛。"),
        })
        if cont_check.get("missing_history_questions"):
            unknown_facts.extend(cont_check["missing_history_questions"])
            prioritized_questions.append(cont_check["missing_history_questions"][0])

    if hourly is not None or (wage is not None and not pure_hours_mode):
        smw_check = evaluate_smw(hourly, wage, ref_dt)
        proactive_discoveries.append({
            "key": "hk_smw_screen",
            "title": f"香港最低工资（Cap.608 · 标准 HKD {smw_check['applicable_smw_hkd']:.1f}/时）",
            "impact": "HIGH" if smw_check["compliant"] is False else "MEDIUM",
            "status": "条件性估算" if smw_check["compliant"] is False else "待补资料",
            "detail": smw_check["detail"],
            "next_step": "请保留工资期完整打卡总工时及工资单（剔除休息日/假日/年假薪酬等非工作时数款项）。",
        })

    # Pure HK 468 hours query returns cleanly WITHOUT asking for departure/termination dates! (07 Sec. 03 + 08 Item 1)
    if pure_hours_mode:
        if not prioritized_questions:
            if not re.search(r"同一雇主|同一僱主|同一個僱主|same employer", story, re.I):
                prioritized_questions.append("这些周工时是否均受雇于同一雇主，且是否已计入法定病假、年假或休息日等应计缺勤？")
            else:
                prioritized_questions.append("如需进一步核对年假、有薪病假或法定假日资格，请补充您的累计受雇月数与时薪/工资期记录。")
        overall_st = (
            "待补资料"
            if (cont_check and cont_check["is_continuous"] is None) or any(c["result"]["is_continuous"] is None for c in cont_comparisons)
            else "已核实"
        )
        return {
            "jurisdiction": "HK",
            "city": None,
            "currency": "HKD",
            "policy_version": check_policy_freshness("HK", today=ref_dt)["policy_version"],
            "exact_engine_used": False,
            "hours_only": True,
            "overall_status": overall_st,
            "what_we_can_judge_now": "当前已完成香港「468」逐周连续性合约工时门槛核对（独立工时核对，不涉及离职测算）。",
            "highest_value_missing_item": (unknown_facts[0] if unknown_facts else "同一雇主确认、应计缺勤与对应福利的受雇期门槛"),
            "company_offer_amount": None,
            "offer_assessment": None,
            "total_estimated_or_verified": None,
            "mpf_offset_applied": None,
            "pre_transition_sp_lsp": None,
            "post_transition_sp_lsp": None,
            "payment_due_date": None,
            "continuous_contract_check": cont_check,
            "continuous_contract_comparisons": cont_comparisons,
            "smw_check": smw_check,
            "line_items": [],
            "excluded_items": [],
            "proactive_discoveries": proactive_discoveries,
            "unknown_key_facts": list(dict.fromkeys(unknown_facts)),
            "prioritized_questions": prioritized_questions[:2],
            "official_aid_channels": [
                "香港劳工处劳资关系科（免费调解与咨询热线：2717 1771）",
                "香港劳工处「468」连续性合约官方说明（labour.gov.hk）",
            ],
        }

    # --- HK Departure / Separation Rights ---
    excluded_items.append({
        "item": "遣散费（SP）与长期服务金（LSP）互斥不累加",
        "reason": "依香港《僱傭條例》Cap.57，同一段服务年资不可同时申索遣散费及长期服务金，只能按终止原因与年资择一适用。",
    })

    exact_hk_used = False
    hk_res = None

    # A1 FIX: Voluntary resignation in HK -> ZERO SP/LSP, ZERO employer notice pay!
    if dismissal_nature == "voluntary_resignation":
        excluded_items.append({
            "item": "遣散费（SP）与长期服务金（LSP）— 主动辞职不适用（HKD 0）",
            "reason": "依香港《僱傭條例》Cap.57 s.31B / s.31R，雇员主动辞职不构成裁员或非因严重过失遭解雇，依法不享有遣散费或长期服务金。",
        })
        excluded_items.append({
            "item": "雇主支付代通知金 — 主动辞职默认不适用",
            "reason": "主动辞职须由雇员按雇佣合约或法定通知期通知雇主（除非雇主主动豁免或提前终止），不存在雇主应付代通知金；反而须核对雇员自身通知期是否已足额履行。",
        })
        if leave_days > 0 and (avg_12m or wage) and not has_var:
            adw_base = float(avg_12m or wage) * 12.0 / 365.0
            lv_amt = round(adw_base * leave_days, 2)
            line_items.append({
                "code": "HK_ANNUAL_LEAVE_VOLUNTARY_EST",
                "name": f"未休法定年假薪酬（{leave_days:g} 天 · 条件性估算）",
                "amount": lv_amt,
                "currency": "HKD",
                "verification_status": "条件性估算",
                "formula": f"(HKD {float(avg_12m or wage):,.2f} × 12 / 365) × {leave_days:g}天 = HKD {lv_amt:,.2f}",
                "statute_basis": "香港《僱傭條例》Cap.57 s.41AA / s.41D（713 平均日薪口径）",
                "notes": "主动辞职仍可结算已累积但未休之法定年假（按完整 12 个月平均日薪 ADW 核算，须核实是否含变动薪酬或剔除期）。",
            })
        unknown_facts.extend([
            "合约约定辞职通知期及您是否已按期提交书面辞职通知（避免反向须向雇主支付代通知金）",
            "截至最后工作日的未结算工资天数、剩余法定/合约年假天数及过去 12 个月平均工资（713 口径）",
        ])
        proactive_discoveries.append({
            "key": "hk_voluntary_resignation_check",
            "title": "香港主动辞职结算重点（无遣散费/长服金，聚焦尾薪、年假与通知期）",
            "impact": "HIGH",
            "status": "已核实",
            "detail": (
                "您已说明为「自己主动辞职」，依法不享有遣散费（SP）或长期服务金（LSP）。"
                "当前应重点核对：① 截至最后工作日的应得工资；② 已累积未休法定年假薪酬（受雇满 3 个月以上按比例或满 12 个月整年）；"
                "③ 您自身是否已给足合约/法定通知期；④ 雇主须在终止合约日起 7 天内付清应得尾薪与年假薪酬（Cap.57 s.25）。"
            ),
            "next_step": "书面确认最后工作日与剩余年假天数，保留辞职邮件/函件副本。",
        })
        prioritized_questions.extend([
            "您目前已提前多久提交书面辞职通知？合约约定的辞职通知期是多久？",
            "截至最后工作日，您还有几天未休年假以及未结算的当月工作日数/合约年终双粮？",
        ])
    elif dismissal_nature in ("redundancy", "unilateral_illegal", "summary_dismissal", "mutual_agreement") and hire_str and term_str and (wage or avg_12m):
        if date.fromisoformat(term_str) < date.fromisoformat(hire_str):
            unknown_facts.insert(0, f"入职日期（{hire_str}）晚于最后工作日（{term_str}），疑似日期顺序有误，请先核对后再按 Cap.57 精算。")
            prioritized_questions.insert(0, f"检测到入职日期（{hire_str}）晚于离职日期（{term_str}），请问哪一天是入职日、哪一天是最后工作日？")
        else:
            reason_map = {
                "redundancy": "redundancy",
                "unilateral_illegal": "dismissal_other",
                "summary_dismissal": "summary_dismissal",
                "mutual_agreement": "dismissal_other",
            }
            # Only assume employer owes 1 month notice pay if user didn't say notice was worked — and flag it clearly as conditional!
            notice_worked = bool(re.search(r"(?:提前通知|已给通知期|已給通知期|做满通知期|做滿通知期|已完成通知期|返足通知期|worked\s+(?:(?:my|the|full)\s+){0,2}notice|served\s+(?:(?:my|the|full)\s+){0,2}notice)", story, re.IGNORECASE))
            if re.search(r"未做滿通知期|冇做滿通知期|未完成通知期|沒有提前通知|没有提前通知|(?:did not|didn't|never)\s+(?:work|serve)\b.{0,16}\bnotice", story, re.I):
                notice_worked = False
            hk_inp = HKCaseInput(
                hire_date=date.fromisoformat(hire_str),
                termination_date=date.fromisoformat(term_str),
                termination_reason=reason_map[dismissal_nature],
                last_monthly_wage_hkd=float(wage or avg_12m),
                avg_monthly_wage_12m_hkd=float(avg_12m) if avg_12m else None,
                notice_period_months=0.0 if notice_worked else 1.0,
                employer_mandatory_mpf_hkd=mpf_ermc,
                unused_annual_leave_days=leave_days,
                weekly_hours_history=weekly_hrs,
                is_new_employment_468=is_new_468,
                prior_3w_hours_468=prior_3w,
                hourly_wage_hkd=hourly,
                has_variable_pay_or_disregarded_periods=has_var,
                employer_attempts_post_mpf_offset=bool(re.search(r"(?:对冲|對沖|冲掉|扣光|抵销|抵銷|ERMC)", story)),
            )
            hk_res = compute_hk_cap57(hk_inp)
            exact_hk_used = True
            for it in hk_res["line_items"]:
                # Notice pay is conditional unless explicitly stated no notice was given!
                is_cond_notice = it.code == "HK_NOTICE_PAY" and not re.search(r"(?:即时|即時|没有通知|沒有通知|无通知|無通知|代通知金|冇通知|without notice|no notice)", story,re.I)
                v_stat = "条件性估算" if (it.is_preliminary_estimate or is_cond_notice or facts_sources.get("dismissal_nature") == "user_input") else "已核实"
                notes = it.notes + ("（前提：仅在雇主未给予足额通知期时适用代通知金；如已提前通知上班则不另付。）" if is_cond_notice else "")
                line_items.append({
                    "code": it.code,
                    "name": it.name_zh,
                    "amount": it.amount,
                    "currency": "HKD",
                    "verification_status": v_stat,
                    "formula": it.formula,
                    "statute_basis": ", ".join(it.statute_codes),
                    "notes": notes,
                })
            if hk_res.get("calculation_gaps"):
                unknown_facts.extend(hk_res["calculation_gaps"])
    else:
        # Unspecified HK termination reason OR missing dates/wages -> NEVER default to redundancy!
        asked_sp = bool(re.search(r"(?:遣散费|遣散費|长期服务金|長期服務金|长服金|長服金|severance\s+pay)", story, re.IGNORECASE))
        if not dismissal_nature:
            unknown_facts.append("终止雇佣的具体原因与发起方（裁员/雇主解雇/主动辞职/即时解雇——未确认前不默认按裁员算遣散费）")
            if asked_sp:
                proactive_discoveries.append({
                    "key": "hk_sp_eligibility_explainer",
                    "title": "香港遣散费（SP）法定前提说明（询问不等于已构成裁员）",
                    "impact": "HIGH",
                    "status": "待补资料",
                    "detail": (
                        "依香港《僱傭條例》Cap.57 s.31B，享有遣散费须同时满足：① 按连续性合约受雇不少于 24 个月；"
                        "② 因裁员（redundancy）遭雇主解雇、固定期限合约届满不获续约且属裁员，或遭停工（lay-off）。"
                        "如属本人主动辞职或因严重过失遭即时解雇，则不享有遣散费；在您确认实际离职原因与通知期安排前，系统暂不默认按裁员计算遣散费金额。"
                    ),
                    "next_step": "请先说明本次离职是公司裁员、其他雇主解雇、双方协商还是您主动辞职，以及是否已收到书面解雇通知。",
                })
        if not hire_str or not term_str:
            unknown_facts.append("入职日期与最后工作日（用于核定受雇年资及是否跨越 2025-05-01 取消强积金对冲转制日）")
        if not (wage or avg_12m):
            unknown_facts.append("月薪及过去 12 个月平均工资（Cap.57 713 条例）")

    if dismissal_nature != "voluntary_resignation":
        proactive_discoveries.extend([
            {
                "key": "hk_mpf_2025_split",
                "title": "2025-05-01 取消雇主强制性 MPF（ERMC）对冲分段核查",
                "impact": "HIGH",
                "status": "已核实" if exact_hk_used else "待补资料",
                "detail": (
                    f"已按转制日拆分：转制前 HKD {hk_res['pre_transition_sp_lsp']:,.2f}（可合法以雇主强制供款 ERMC 对冲 HKD {hk_res['ermc_offset_used']:,.2f}），"
                    f"转制后 HKD {hk_res['post_transition_sp_lsp']:,.2f}（严禁以雇主强制供款 ERMC 对冲；如雇主另设自愿供款 ERVC 或约满酬金等其他可抵销项，须凭强积金受托人结单单独核对）。"
                    if hk_res is not None
                    else "若受雇期跨越 2025-05-01，雇主不可再以强制性 MPF 供款（ERMC）抵销转制后部分的遣散费或长服金（其他如雇主自愿供款 ERVC 或约满酬金须另行核对）。"
                ),
                "next_step": "向强积金受托人下载最新结单，明确区分雇主强制供款（ERMC）与雇主自愿供款（ERVC）。",
            },
            {
                "key": "hk_deadlines_and_713",
                "title": "一般结薪 7 天死线（s.25）vs 遣散费申索时限（s.31N/O）及 713 基数",
                "impact": "HIGH",
                "status": "待补资料" if not avg_12m else "已核实",
                "detail": (
                    f"① 一般终止合约付款（应得工资、代通知金、未休年假薪酬）须于终止日起 7 天内（{hk_res['payment_due_date']} 前）支付（Cap.57 s.25）；"
                    if hk_res is not None
                    else "① 一般终止合约付款（应得工资、代通知金、未休年假薪酬）须于终止日起 7 天内支付（Cap.57 s.25）；"
                )
                + "② 遣散费则须由雇员在被解雇后 3 个月内向雇主发出书面申索通知，雇主须于接获通知后 2 个月内支付（Cap.57 s.31N–31O）；"
                + "③ 过去 12 个月若含固定津贴、佣金或非全薪病假/无薪假，须按 Cap.57 713 条例计算平均工资。",
                "next_step": "整理过去 12 个月银行发薪流水、工资单及报税表 IR56B，并留意分别对应的法定结薪与申索时限。",
            },
        ])

    if not exact_hk_used and not prioritized_questions:
        if not dismissal_nature:
            prioritized_questions.append("请问这次离职是公司裁员、雇主单方解雇、双方协商还是您主动辞职？有没有收到书面终止通知？")
        if not hire_str or not term_str or not (wage or avg_12m):
            prioritized_questions.append("请补充入职日期、最后工作日、月薪（HKD）及合约通知期安排，以便按对应法定口径核查。")
    elif exact_hk_used and not avg_12m and not prioritized_questions:
        prioritized_questions.append("过去 12 个月您是否有固定津贴、佣金或无薪/非全薪病假？如有，请提供 12 个月平均工资以复核代通知金与年假。")

    est_cash = round(sum(float(x["amount"]) for x in line_items), 2) if line_items else (hk_res["net_cash_payable"] if hk_res is not None else None)
    overall_st = (
        "待补资料"
        if (dismissal_nature != "voluntary_resignation" and (not exact_hk_used or (cont_check and cont_check["is_continuous"] is None)))
        else ("条件性估算" if any(x["verification_status"] == "条件性估算" for x in line_items) or not line_items else "已核实")
    )

    return {
        "jurisdiction": "HK",
        "city": None,
        "currency": "HKD",
        "policy_version": check_policy_freshness("HK", today=ref_dt)["policy_version"],
        "exact_engine_used": exact_hk_used,
        "overall_status": overall_st,
        "what_we_can_judge_now": (
            "已确认您为主动辞职，依法排除遣散费/长服金，聚焦未结尾薪、未休年假与通知期风险核对。"
            if dismissal_nature == "voluntary_resignation"
            else ("已按香港 Cap.57 规则完成分段测算，具体通知期与 713 均薪前提见各分项说明。" if exact_hk_used else "关键离职原因或日期尚待明确，系统不默认按裁员算遣散费。")
        ),
        "highest_value_missing_item": (unknown_facts[0] if unknown_facts else "12 个月平均工资（713 口径）与强积金 ERMC/ERVC 明细"),
        "company_offer_amount": facts.get("company_offer_amount"),
        "offer_assessment": None,
        "total_estimated_or_verified": est_cash,
        "mpf_offset_applied": hk_res["total_offset_applied"] if hk_res else None,
        "pre_transition_sp_lsp": hk_res["pre_transition_sp_lsp"] if hk_res else None,
        "post_transition_sp_lsp": hk_res["post_transition_sp_lsp"] if hk_res else None,
        "payment_due_date": hk_res["payment_due_date"] if hk_res else None,
        "continuous_contract_check": cont_check,
        "continuous_contract_comparisons": cont_comparisons,
        "smw_check": smw_check,
        "line_items": line_items,
        "excluded_items": excluded_items,
        "proactive_discoveries": proactive_discoveries,
        "unknown_key_facts": list(dict.fromkeys(unknown_facts)),
        "prioritized_questions": prioritized_questions[:2],
        "official_aid_channels": [
            "香港劳工处劳资关系科（免费调解与咨询热线：2717 1771）",
            "香港劳资审裁处（Labour Tribunal — 调解不果后的正式法定申索渠道）",
            "香港法律援助署 / 当值律师服务免费法律咨询计划",
        ],
    }


def _compute_fact_change_diff(
    prev_dep: dict[str, Any] | None,
    cur_dep: dict[str, Any],
    *,
    prev_facts: dict[str, Any] | None = None,
    cur_facts: dict[str, Any] | None = None,
    newly_added_labels: list[str] | None = None,
) -> dict[str, Any] | None:
    """Structured 5-part diff (08 Item 4 + A6): 原判断、补入证据、变化原因、未改变项（永不为空）、下一步."""
    if not prev_dep:
        return None
    changed: list[str] = []
    unchanged: list[str] = []

    p_tot = prev_dep.get("total_estimated_or_verified")
    c_tot = cur_dep.get("total_estimated_or_verified")
    cur = cur_dep.get("currency", "")
    prev_summary = (
        f"原判断（{prev_dep.get('overall_status', '待补资料')}）：参考合计 {cur} {p_tot:,.2f}"
        if p_tot is not None
        else f"原判断（{prev_dep.get('overall_status', '待补资料')}）：尚无确定金额"
    )

    if p_tot != c_tot:
        changed.append(
            f"主核查金额参考由 {cur} {p_tot:,.2f} 变为 {cur} {c_tot:,.2f}"
            if (p_tot is not None and c_tot is not None)
            else f"主核查金额状态更新：{p_tot} → {c_tot}"
        )
    else:
        unchanged.append("主核查金额参考基准维持不变")

    prev_items = {x["code"]: x for x in (prev_dep.get("line_items") or [])}
    cur_items = {x["code"]: x for x in (cur_dep.get("line_items") or [])}
    for code, it in cur_items.items():
        if code not in prev_items:
            changed.append(f"新增核查分项「{it['name']}」：{cur} {it['amount']:,.2f}（{it['verification_status']}）")
        elif abs(float(it["amount"]) - float(prev_items[code]["amount"])) >= 0.01:
            changed.append(f"分项「{it['name']}」由 {cur} {prev_items[code]['amount']:,.2f} 更新为 {cur} {it['amount']:,.2f}")
        else:
            unchanged.append(f"分项「{it['name']}」（{cur} {it['amount']:,.2f}）维持不变")

    for code, it in prev_items.items():
        if code not in cur_items:
            changed.append(f"原分项「{it['name']}」因新事实/互斥规则已切换或移除（绝不与新互斥项叠加）")

    if prev_dep.get("overall_status") != cur_dep.get("overall_status"):
        changed.append(f"整体核验状态由「{prev_dep.get('overall_status')}」变为「{cur_dep.get('overall_status')}」")

    # Compare stable facts & still-missing items so `unchanged_judgments` is NEVER empty (A6 fix!)
    pf = prev_facts or {}
    cf = cur_facts or {}
    fact_names = {
        "tenure_years": "陈述工作年限",
        "company_offer_amount": "公司原离职报价",
        "hire_date": "入职日期",
        "termination_date": "离职日期",
        "monthly_wage": "原陈述月薪",
    }
    for fk, flbl in fact_names.items():
        pv = pf.get(fk, {}).get("value") if isinstance(pf.get(fk), dict) else pf.get(fk)
        cv = cf.get(fk, {}).get("value") if isinstance(cf.get(fk), dict) else cf.get(fk)
        if pv is not None and cv == pv:
            unchanged.append(f"既有事实「{flbl}」（{cv}）维持不变")

    still_missing = cur_dep.get("unknown_key_facts") or []
    if still_missing:
        unchanged.append("仍待补齐核实的关键前提维持不变：" + "；".join(still_missing[:2]))

    if not changed:
        unchanged.append("本次补充未触发既有金额变动")

    return {
        "previous_judgment": prev_summary,
        "newly_added_evidence": newly_added_labels or ["本轮用户补充陈述/材料"],
        "changed_judgments": changed,
        "unchanged_judgments": list(dict.fromkeys(unchanged)),
        "remaining_missing_facts": still_missing,
        "next_step": (cur_dep.get("prioritized_questions") or ["核对全部凭证原件后决定下一步沟通或导出个人报告"])[0],
    }


_FACT_HUMAN_LABELS = {
    "hire_date": "入职日期",
    "termination_date": "最后工作日/离职日期",
    "tenure_years": "工作年限",
    "tenure_months": "工作总月数",
    "departure_initiator": "离职发起方",
    "separation_offer": "公司方案写法",
    "reported_reason": "陈述的岗位变动原因",
    "worker_goal": "本人诉求",
    "employer_request": "公司要求",
    "employee_response": "本人回应",
    "monthly_wage": "月薪基数",
    "avg_wage_12m": "过去 12 个月平均应发月薪",
    "company_offer_amount": "公司离职报价",
    "unused_annual_leave_days": "未休法定年假天数",
    "dismissal_nature": "离职/解除性质",
    "written_contract_status": "书面劳动合同状态",
    "weekly_hours": "逐周工时记录",
    "weekly_hours_sequences": "多组逐周工时对比",
    "is_new_employment_468": "是否新入职首四个完整周",
    "hourly_wage_hkd": "标称时薪（HKD）",
    "employer_mandatory_mpf_hkd": "雇主强制 MPF（ERMC）",
    "resolved_entity_jurisdiction": "人工确认适用地区",
}


def _human_field_name(field_key: str) -> str:
    return _FACT_HUMAN_LABELS.get(field_key, field_key)


def _detect_region_currency_mismatch(selected_juris: str, text: str) -> dict[str, Any] | None:
    """Detect strong mismatch between selected UI jurisdiction and the work location / currency stated in text (B02)."""
    s = text or ""
    if selected_juris not in ("HK", "PRC"):
        return None
    strong_hk = bool(
        re.search(
            r"(?:在香港|喺香港|香港工作|香港上班|香港公司|港币|港幣|港元|HKD|HK\$|强积金|強積金|MPF|Cap\.?\s*57|香港劳工处|香港勞工處|Hong\s+Kong)",
            s,
            re.IGNORECASE,
        )
    )
    strong_prc = bool(
        re.search(
            r"(?:喺(?:深圳|北京|上海|廣州|杭州)|在深圳|深圳工作|在上海|上海工作|在北京|北京工作|在广州|广州工作|在廣州|廣州工作|在杭州|杭州工作|"
            r"内地工作|內地工作|大陆工作|大陸工作|人民币|人民幣|CNY|RMB|社保|公积金|公積金|劳动仲裁|勞動仲裁|"
            r"Shenzhen|Shanghai|Beijing|Guangzhou|Hangzhou)",
            s,
            re.IGNORECASE,
        )
    )
    if selected_juris == "PRC" and strong_hk and not strong_prc:
        return {
            "code": "REGION_CURRENCY_MISMATCH",
            "selected_jurisdiction": "PRC",
            "detected_jurisdiction": "HK",
            "detected_currency": "HKD",
            "title": "页面所选地区（中国内地 / CNY）与您的描述（香港 / 港币 HKD）不一致",
            "detail": (
                "当前页面所选适用地区为「中国内地（CNY）」，但您的描述明确指向香港工作或港币（HKD）薪酬。"
                "为避免把港币错误代入内地法条或按人民币测算，系统已暂停金额计算与正式报告导出。"
                "请先确认您的实际工作地、签约主体与发薪币种，并切换至对应地区（香港）后再测算。"
            ),
            "suggested_jurisdiction": "HK",
            "followup_questions": [
                "您的实际工作地点、签约主体和发薪币种是否均在香港（港币 HKD）？如是，请先在顶部切换地区为「香港」后重新核对。",
                "如您同时涉及香港签约与内地实际工作，请一并说明，系统将为您转为跨境人工复核清单。",
            ],
        }
    if selected_juris == "HK" and strong_prc and not strong_hk:
        return {
            "code": "REGION_CURRENCY_MISMATCH",
            "selected_jurisdiction": "HK",
            "detected_jurisdiction": "PRC",
            "detected_currency": "CNY",
            "title": "页面所选地区（香港 / HKD）与您的描述（中国内地 / 人民币 CNY）不一致",
            "detail": (
                "当前页面所选适用地区为「香港（HKD）」，但您的描述明确指向中国内地城市工作或人民币（CNY）薪酬。"
                "为避免把人民币错误代入香港《僱傭條例》测算，系统已暂停金额计算与正式报告导出。"
                "请先确认实际工作城市、签约主体与发薪币种，并切换至对应内地城市后再测算。"
            ),
            "suggested_jurisdiction": "PRC",
            "followup_questions": [
                "您的实际工作城市与发薪币种是否均在中国内地（人民币 CNY）？如是，请先在顶部切换地区为「中国内地」并选择城市。",
                "如同时涉及内地工作与香港公司签约/发薪，请补充说明，系统将为您转为跨境人工复核清单。",
            ],
        }
    return None


def _reconcile_against_retained_docs(
    masked_story: str,
    retained_docs: list[dict[str, Any]],
    new_docs: list[EvidenceDocument],
    vault: EphemeralPrivacyVault,
    confirmed_overrides: dict[str, Any],
    base_flat: dict[str, Any],
    confirmation_records: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Reconcile narrative facts against ALL retained + newly uploaded documents in chronological order."""
    ev_docs: list[EvidenceDocument] = []
    seen_fps: set[tuple[str, str]] = set()
    for idx, rec in enumerate(retained_docs, 1):
        raw_t = rec.get("raw_masked_text") or rec.get("masked_preview") or ""
        fp = rec.get("fingerprint") or compute_doc_fingerprint(raw_t)
        fname = rec.get("filename") or "uploaded_evidence.txt"
        key = (fname, fp)
        if key in seen_fps:
            continue
        seen_fps.add(key)
        ev_docs.append(EvidenceDocument(
            doc_id=rec.get("doc_id") or f"ret_{idx}",
            doc_type=rec.get("doc_type") or "other",
            filename=fname,
            raw_text=raw_t,
            extracted_fields=dict(rec.get("extracted_fields") or {}),
        ))
    for nd in new_docs:
        fp = compute_doc_fingerprint(nd.raw_text)
        key = (nd.filename, fp)
        if key in seen_fps:
            continue
        seen_fps.add(key)
        ev_docs.append(nd)
    _, pending = reconcile_documents_and_narrative(
        masked_story=masked_story,
        documents=ev_docs,
        vault=vault,
        confirmed_overrides=confirmed_overrides,
        base_fields=base_flat,
        confirmation_records=confirmation_records,
    )
    return [c.model_dump() for c in pending]


def _all_doc_fingerprints(doc_records: list[dict[str, Any]], extra_docs: list[EvidenceDocument] | None = None) -> list[str]:
    fps: list[str] = []
    for d in doc_records:
        fp = d.get("fingerprint") or compute_doc_fingerprint(d.get("raw_masked_text") or d.get("masked_preview") or "")
        if fp and fp not in fps:
            fps.append(fp)
    for nd in (extra_docs or []):
        fp = compute_doc_fingerprint(nd.raw_text)
        if fp and fp not in fps:
            fps.append(fp)
    return fps


def run_worker_consultation(req: WorkerConsultRequest, *, case_turn=None) -> dict[str, Any]:
    """Unified Worker-First Consultation Orchestrator (v3.2 — B01-B15 & continuous-journey hardened)."""
    t0 = time.perf_counter()
    trace_id = f"w3-{uuid.uuid4().hex[:10]}"
    dossier = get_working_dossier(req.dossier_id)
    tools_invoked: list[str] = ["local_pii_privacy_vault"]

    # 1. Local PII Vault & Injection Shield FIRST
    vault = EphemeralPrivacyVault()
    masked_msg = vault.sanitize_and_mask(req.message)
    if req.file_text:
        vault.sanitize_and_mask(req.file_text[:8000])
    pii_count = sum(vault.counters.values())
    inj_blocked = bool(vault.injection_hits)

    # 2. Handle confirmation withdrawal cleanly (A3 FIX: restores pre-confirmation facts & reopens conflict!)
    if req.withdraw_confirmations:
        dossier = withdraw_dossier_confirmations(req.dossier_id, req.withdraw_confirmations)
        tools_invoked.append("withdraw_confirmations")

        # Re-check whether retained uploaded documents STILL conflict with restored narrative facts!
        facts_after_wd = dict(dossier.get("facts") or {})
        base_after_wd = {k: v["value"] for k, v in facts_after_wd.items() if isinstance(v, dict) and v.get("value") is not None}
        reopened = _reconcile_against_retained_docs(
            masked_story="",
            retained_docs=list(dossier.get("documents") or []),
            new_docs=[],
            vault=vault,
            confirmed_overrides=dict(dossier.get("confirmed_overrides") or {}),
            base_flat=base_after_wd,
            confirmation_records=dict(dossier.get("confirmation_records") or {}),
        )
        wd_labels = "、".join(_human_field_name(k) for k in req.withdraw_confirmations)
        # If any conflict reopened -> lock immediately, DO NOT compute stale money!
        if reopened:
            tools_invoked.append("hitl_conflict_reopened_on_withdrawal")
            pt = dossier.get("pending_task") or {
                "original_message": dossier.get("title") or "请核查离职权益",
                "focus": "departure",
                "file_name": None,
                "file_text": None,
                "use_sample": bool(dossier.get("is_sample_demo")),
            }
            updated = save_dossier_state(
                req.dossier_id,
                {
                    "active_conflicts": reopened,
                    "pending_task": pt,
                    "last_departure_check": None,
                    "last_response_status": "needs_confirmation",
                },
                bump_version=True,
                persist_to_archive=req.save_to_archive,
            )
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "trace_id": trace_id,
                "dossier_id": req.dossier_id,
                "dossier_version": updated["version"],
                "status": "needs_confirmation",
                "verification_status": "待补资料",
                "jurisdiction": updated["jurisdiction"],
                "city": updated["city"],
                "policy_version": updated["policy_version"],
                "reasoning_mode": "deterministic_rule_mode",
                "is_sample_demo": bool(updated.get("is_sample_demo")),
                "pii_redacted_count": pii_count,
                "injection_blocked": inj_blocked,
                "latency_ms": ms,
                "tools_invoked": tools_invoked,
                "pending_conflicts": reopened,
                "assistant_reply": (
                    f"↩️ **已撤回对「{wd_labels}」的确认并使旧金额失效**。\n\n"
                    f"由于已上传凭证与原陈述仍存在 {len(reopened)} 项口径冲突，系统已重新暂停金额测算、谈判教练与正式报告导出；"
                    "请重新核对确认，或先导出《待补证与核实清单》。"
                ),
                "cards": [{"card_type": "pending_conflicts", "title": "⚠️ 撤回确认后重新进入待核对冲突（已暂停计算）", "data": {"conflicts": reopened}}],
                "prioritized_questions": [c["resolution_hint"] for c in reopened[:2]],
                "can_export_formal_report": False,
                "can_export_missing_checklist": True,
            }

    # 3. Resolve & sync dossier region/city (decoupled from UI language; invalidate on change!)
    req_j = req.jurisdiction
    req_c = normalize_prc_city(req.city)
    if req_j in ("HK", "PRC"):
        if dossier["jurisdiction"] != req_j or (req_j == "PRC" and req_c and dossier["city"] != req_c):
            dossier = update_dossier_region(req.dossier_id, req_j, req_c, req.business_date)
            tools_invoked.append("sync_dossier_region")

    # 4. A2 FIX — PERSISTENT CONFLICT GUARD: If `active_conflicts` ALREADY exists on dossier!
    clean_overrides = _sanitize_overrides(req.confirmed_overrides)
    existing_conflicts: list[dict[str, Any]] = list(dossier.get("active_conflicts") or [])
    if existing_conflicts:
        merged_ov = dict(dossier.get("confirmed_overrides") or {})
        conf_recs = copy.deepcopy(dossier.get("confirmation_records") or {})
        facts_cur = dict(dossier.get("facts") or {})
        all_fps = _all_doc_fingerprints(list(dossier.get("documents") or []))
        if clean_overrides:
            for ck, cv in clean_overrides.items():
                merged_ov[ck] = cv
                facts_cur[ck] = {"value": cv, "source": "confirmed_by_user"}
                conf_recs[ck] = {
                    "value": cv,
                    "confirmed_at_utc": _now_iso(),
                    "confirmed_doc_hashes": all_fps,
                }
        remaining_cf = [c for c in existing_conflicts if c.get("field_key") not in merged_ov]
        if remaining_cf:
            # User asked a follow-up question (e.g., "现在需要我补哪些证明？") OR only confirmed part of conflicts!
            # NEVER wipe pending_task or unpause! Answer helpfully while keeping formal report & coach locked!
            tools_invoked.append("persistent_conflict_pause_guard")
            updated = save_dossier_state(
                req.dossier_id,
                {
                    "facts": facts_cur,
                    "confirmed_overrides": merged_ov,
                    "confirmation_records": conf_recs,
                    "active_conflicts": remaining_cf,
                    "last_departure_check": None,
                    "last_response_status": "needs_confirmation",
                },
                persist_to_archive=req.save_to_archive,
            )
            guidance_lines = []
            for cf in remaining_cf:
                fk = cf.get("field_key", "")
                if fk == "monthly_wage":
                    guidance_lines.append(
                        f"• **{cf.get('field_label', '月薪口径')}**（原侧 `{cf.get('narrative_value')}` vs 凭证侧 `{cf.get('document_value')}`）："
                        "建议向公司 HR/财务核对工资条拆分，并导出本人银行发薪流水与"
                        + ("香港报税表 IR56B / 强积金结单" if updated["jurisdiction"] == "HK" else "个人所得税 App「收入纳税明细」及书面劳动合同原件")
                        + "，核清应发工资、底薪与非工资报销款。"
                    )
                else:
                    guidance_lines.append(f"• **{cf.get('field_label', fk)}**：{cf.get('resolution_hint', '请核对书面原件后选择采信值。')}")
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "trace_id": trace_id,
                "dossier_id": req.dossier_id,
                "dossier_version": updated["version"],
                "status": "needs_confirmation",
                "verification_status": "待补资料",
                "jurisdiction": updated["jurisdiction"],
                "city": updated["city"],
                "policy_version": updated["policy_version"],
                "reasoning_mode": "deterministic_rule_mode",
                "is_sample_demo": bool(updated.get("is_sample_demo")),
                "pii_redacted_count": pii_count,
                "injection_blocked": inj_blocked,
                "latency_ms": ms,
                "tools_invoked": tools_invoked,
                "pending_conflicts": remaining_cf,
                "assistant_reply": (
                    f"⏸️ **当前仍有 {len(remaining_cf)} 项未确认的凭证冲突，金额测算、谈判教练与正式报告保持暂停**（不会自动沿用旧数字）。\n\n"
                    "📋 **针对未解决冲突，建议先核实并补齐以下证明**：\n"
                    + "\n".join(guidance_lines)
                    + "\n\n您可先点击「导出待补证清单 (.docx)」带去核对，核清后再在卡片中选择采信口径恢复原任务。"
                ),
                "cards": [{"card_type": "pending_conflicts", "title": "⚠️ 凭证冲突尚未确认（继续暂停金额与正式报告）", "data": {"conflicts": remaining_cf}}],
                "prioritized_questions": [c["resolution_hint"] for c in remaining_cf[:2]],
                "can_export_formal_report": False,
                "can_export_missing_checklist": True,
            }
        else:
            # ALL active conflicts are now resolved -> save overrides & confirmation records, then resume pending_task!
            dossier = save_dossier_state(
                req.dossier_id,
                {
                    "facts": facts_cur,
                    "confirmed_overrides": merged_ov,
                    "confirmation_records": conf_recs,
                    "active_conflicts": [],
                },
                persist_to_archive=req.save_to_archive,
            )

    # 5. Check pending task resume on confirmation
    pending_task = dossier.get("pending_task")
    resuming = bool(pending_task and clean_overrides and (req.resume_pending or "确认" in req.message or "恢复" in req.message))

    eff_msg = str(pending_task.get("original_message")) if (resuming and pending_task) else req.message
    eff_file_name = pending_task.get("file_name") if (resuming and pending_task and not req.file_name) else req.file_name
    eff_file_text = pending_task.get("file_text") if (resuming and pending_task and not req.file_text) else req.file_text
    eff_use_sample = bool(pending_task.get("use_sample")) if (resuming and pending_task) else req.use_sample
    eff_focus = str(pending_task.get("focus") or req.task_focus) if (resuming and pending_task) else req.task_focus

    # 6. Persistent Cross-Border / Cross-Entity Hold & Cross-Turn Narrative Accumulation (B01, J05, J06!)
    narrative_history: list[str] = list(dossier.get("narrative_history") or [])
    if not resuming and masked_msg.strip():
        if not narrative_history or narrative_history[-1] != masked_msg[:1500]:
            narrative_history.append(masked_msg[:1500])
            narrative_history = narrative_history[-12:]

    combined_entity_text = "\n".join(narrative_history + ([eff_msg] if eff_msg else []) + ([eff_file_text[:1200]] if eff_file_text else []))
    existing_hold = dossier.get("human_review_hold")
    reviewed_hold = existing_hold
    resolved_j = str(clean_overrides.pop("resolved_entity_jurisdiction", "")).upper()
    if existing_hold and resolved_j in ("HK", "PRC") and not eff_file_text and not detect_entity_jurisdiction_conflict(eff_msg):
        # The reviewed statements no longer participate in cross-turn detection.
        # Retain the confirmed scope and continue checking subsequent new facts.
        clean_overrides["resolved_entity_jurisdiction"] = resolved_j
        narrative_history = []
        if dossier["jurisdiction"] != resolved_j:
            dossier = update_dossier_region(req.dossier_id, resolved_j, req_c, req.business_date)
        dossier = save_dossier_state(
            req.dossier_id,
            {"human_review_hold": None, "narrative_history": [], "last_response_status": "ok"},
            persist_to_archive=req.save_to_archive,
        )
        existing_hold = None
        tools_invoked.append("human_review_hold_released")
    else:
        review_record = (dossier.get("confirmation_records") or {}).get("resolved_entity_jurisdiction") or {}
        detected_entity_conflict = detect_entity_jurisdiction_conflict(
            combined_entity_text, reviewed_jurisdiction=review_record.get("value")
        )
        active_hold = detected_entity_conflict or existing_hold
        if active_hold and not eff_use_sample:
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            updated = save_dossier_state(
                req.dossier_id,
                {
                    "human_review_hold": active_hold,
                    "narrative_history": narrative_history,
                    "last_response_status": "needs_human_legal_review",
                    "last_departure_check": None,
                },
                bump_version=True,
                persist_to_archive=req.save_to_archive,
            )
            ev_lines = "\n".join(f"• {ev}" for ev in (active_hold.get("required_evidence_for_human_review") or []))
            hold_reply = (
                f"⚠️ **{active_hold['title']}**\n\n"
                f"{active_hold['detail']}\n\n"
                "📋 **建议优先整理并向对应方索取以下人工复核材料**（未由持牌律师/官方机构确定适用法域前，金额测算、谈判教练与正式报告保持暂停）：\n"
                f"{ev_lines}\n\n"
                "您可直接点击「导出待补证与核实清单 (.docx)」携带去咨询香港劳工处（2717 1771）、内地 12348 或持牌劳动法律师。"
            )
            return {
                "trace_id": trace_id,
                "dossier_id": req.dossier_id,
                "dossier_version": updated["version"],
                "status": "needs_human_legal_review",
                "verification_status": "待专业复核",
                "jurisdiction": updated["jurisdiction"],
                "city": updated["city"],
                "policy_version": updated["policy_version"],
                "reasoning_mode": "deterministic_rule_mode",
                "is_sample_demo": eff_use_sample,
                "pii_redacted_count": pii_count,
                "injection_blocked": inj_blocked,
                "latency_ms": ms,
                "tools_invoked": tools_invoked + ["entity_jurisdiction_conflict_gate"],
                "entity_conflict": active_hold,
                "assistant_reply": hold_reply,
                "cards": [{"card_type": "entity_conflict", "title": "⚠️ 跨境/跨主体冲突拦截（保持暂停 · 转人工复核）", "data": active_hold}],
                "prioritized_questions": active_hold["followup_questions"],
                "can_export_formal_report": False,
                "can_export_missing_checklist": True,
            }

    # 7. Resolve jurisdiction if dossier is still UNSET
    active_juris = dossier["jurisdiction"]
    active_city = dossier["city"] or _detect_worker_city(eff_msg)
    if active_juris == "UNSET":
        has_hk = bool(HK_SIGNALS_RE.search(f"{eff_msg}\n{(eff_file_text or '')[:1200]}")) or ("hong kong" in eff_msg.lower())
        has_prc = bool(PRC_SIGNALS_RE.search(f"{eff_msg}\n{(eff_file_text or '')[:1200]}")) or bool(active_city)
        if has_hk and has_prc:
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "trace_id": trace_id,
                "dossier_id": req.dossier_id,
                "dossier_version": dossier["version"],
                "status": "need_region",
                "verification_status": "待补资料",
                "jurisdiction": "UNSET",
                "city": None,
                "policy_version": "UNSET",
                "reasoning_mode": "deterministic_rule_mode",
                "is_sample_demo": eff_use_sample,
                "pii_redacted_count": pii_count,
                "injection_blocked": inj_blocked,
                "latency_ms": ms,
                "tools_invoked": tools_invoked,
                "assistant_reply": "⚠️ 您的描述同时出现香港与内地线索，系统不自动选边。请先在页面顶部明确选择「香港」或「内地（及具体城市）」后再为您核查。",
                "cards": [],
                "prioritized_questions": ["请先确认您的实际工作地区是「香港」还是「中国内地（北京/上海/广州/深圳/杭州）」？"],
                "can_export_formal_report": False,
                "can_export_missing_checklist": True,
            }
        elif has_hk:
            dossier = update_dossier_region(req.dossier_id, "HK", None, req.business_date)
            active_juris = "HK"
        elif has_prc:
            dossier = update_dossier_region(req.dossier_id, "PRC", active_city, req.business_date)
            active_juris = "PRC"
            active_city = dossier["city"]
        else:
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "trace_id": trace_id,
                "dossier_id": req.dossier_id,
                "dossier_version": dossier["version"],
                "status": "need_region",
                "verification_status": "待补资料",
                "jurisdiction": "UNSET",
                "city": None,
                "policy_version": "UNSET",
                "reasoning_mode": "deterministic_rule_mode",
                "is_sample_demo": eff_use_sample,
                "pii_redacted_count": pii_count,
                "injection_blocked": inj_blocked,
                "latency_ms": ms,
                "tools_invoked": tools_invoked,
                "assistant_reply": "请先选择您工作的地区（**香港** 或 **内地：北京/上海/广州/深圳/杭州**），系统再按对应地区现行规则为您主动排查权益。",
                "cards": [],
                "prioritized_questions": ["您目前的工作地是香港，还是中国内地（具体哪座城市）？"],
                "can_export_formal_report": False,
                "can_export_missing_checklist": True,
            }
    elif active_juris == "PRC" and active_city and dossier["city"] != active_city:
        dossier = update_dossier_region(req.dossier_id, "PRC", active_city, req.business_date)

    # 7b. Region vs Statement Work-Location / Currency Mismatch Guard (B02 fix!)
    confirm_region = clean_overrides.pop("confirm_region_mismatch", None)
    if not eff_use_sample:
        reg_mismatch = _detect_region_currency_mismatch(active_juris, f"{eff_msg}\n{(eff_file_text or '')[:1200]}")
        if dossier.get("region_review_hold") and confirm_region in (True, "true") and not eff_file_text and not reg_mismatch:
            dossier = save_dossier_state(
                req.dossier_id, {"region_review_hold": None}, persist_to_archive=req.save_to_archive
            )
        reg_mismatch = reg_mismatch or dossier.get("region_review_hold")
        if reg_mismatch:
            updated = save_dossier_state(
                req.dossier_id,
                {
                    "narrative_history": narrative_history,
                    "last_departure_check": None,
                    "region_review_hold": reg_mismatch,
                    "last_response_status": "needs_region_confirmation",
                },
                bump_version=True,
                persist_to_archive=req.save_to_archive,
            )
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "trace_id": trace_id,
                "dossier_id": req.dossier_id,
                "dossier_version": updated["version"],
                "status": "needs_region_confirmation",
                "verification_status": "待补资料",
                "jurisdiction": active_juris,
                "city": active_city,
                "policy_version": updated["policy_version"],
                "reasoning_mode": "deterministic_rule_mode",
                "is_sample_demo": False,
                "pii_redacted_count": pii_count,
                "injection_blocked": inj_blocked,
                "latency_ms": ms,
                "tools_invoked": tools_invoked + ["region_currency_mismatch_guard"],
                "region_mismatch": reg_mismatch,
                "assistant_reply": f"⚠️ **{reg_mismatch['title']}**\n\n{reg_mismatch['detail']}",
                "cards": [{"card_type": "region_mismatch", "title": "⚠️ 地区与币种不一致（已暂停计算）", "data": reg_mismatch}],
                "prioritized_questions": reg_mismatch["followup_questions"],
                "can_export_formal_report": False,
                "can_export_missing_checklist": True,
            }

    has_active_dep = bool(dossier.get("last_departure_check") or (dossier.get("facts") or {}).get("company_offer_amount"))
    focus = _detect_stage_and_focus(eff_msg, eff_focus, eff_file_name, eff_file_text, has_active_departure=has_active_dep)
    business_dt = date.fromisoformat(dossier["business_date"])
    cards: list[dict[str, Any]] = []

    # ==================== ROUTE 1: Personal Pre-Sign Contract Check (P0-03 — Short Paste Supported!) ====================
    if focus == "contract":
        has_src = bool(eff_file_text and len(eff_file_text.strip()) > 12) or _has_substantive_contract_text(eff_msg)
        if not has_src and not eff_use_sample:
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "trace_id": trace_id,
                "dossier_id": req.dossier_id,
                "dossier_version": dossier["version"],
                "status": "need_more",
                "verification_status": "待补资料",
                "jurisdiction": active_juris,
                "city": active_city,
                "policy_version": dossier["policy_version"],
                "reasoning_mode": "deterministic_rule_mode",
                "is_sample_demo": False,
                "pii_redacted_count": pii_count,
                "injection_blocked": inj_blocked,
                "latency_ms": ms,
                "tools_invoked": tools_invoked,
                "assistant_reply": "请上传您的合同文件（`.docx / .pdf / .txt`）或直接粘贴需要体检的合同条款（支持短句节选）；系统不会自动代入示例合同。",
                "cards": [],
                "prioritized_questions": ["请上传合同文字版文件，或粘贴您最担心的薪资、试用期、社保、年假或解除条款。"],
                "can_export_formal_report": False,
                "can_export_missing_checklist": True,
            }
        src_txt = (
            eff_file_text
            if (eff_file_text and len(eff_file_text.strip()) > 12)
            else (eff_msg if _has_substantive_contract_text(eff_msg) else (SAMPLE_WORKER_CONTRACT_HK if active_juris == "HK" else SAMPLE_WORKER_CONTRACT_PRC))
        )
        fname = eff_file_name or ("内置示例合同_" + active_juris + ".txt" if (eff_use_sample and not _has_substantive_contract_text(eff_msg)) else "粘贴的合同条款节选.txt")
        is_demo_con = bool(eff_use_sample and not (eff_file_text and len(eff_file_text.strip()) > 12) and not _has_substantive_contract_text(eff_msg))
        cc = analyze_worker_contract(
            src_txt,
            filename=fname,
            jurisdiction=active_juris,
            city=active_city,
            use_sample=is_demo_con,
        )
        tools_invoked.append("personal_contract_health_check")
        cards.append({"card_type": "contract_check", "title": f"📄 个人签约前合同体检 · {fname}", "data": cc})
        updated = save_dossier_state(
            req.dossier_id,
            {
                "last_contract_check": cc,
                "last_response_status": "ok",
                "is_sample_demo": bool(dossier.get("is_sample_demo") or cc["is_sample_demo"]),
            },
            bump_version=True,
            persist_to_archive=req.save_to_archive,
        )
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        record_module_audit_event(
            workspace="V3_WORKER_CONTRACT_CHECK",
            role="worker_rights",
            jurisdiction=active_juris,
            module_name="->".join(tools_invoked),
            pii_redacted_count=pii_count + cc["pii_redacted_count"],
            status="OK",
            latency_ms=ms,
            masked_preview=f"dossier={req.dossier_id}, findings={len(cc['findings'])}",
            tenant_id="public_worker",
        )
        excerpt_note = "（注：本次仅覆盖您粘贴的节选片段，签约前仍请核对完整合同全文。）" if cc.get("is_excerpt") else ""
        return {
            "trace_id": trace_id,
            "dossier_id": req.dossier_id,
            "dossier_version": updated["version"],
            "status": "ok",
            "verification_status": cc["overall_status"],
            "jurisdiction": active_juris,
            "city": active_city,
            "policy_version": updated["policy_version"],
            "reasoning_mode": "deterministic_rule_mode",
            "is_sample_demo": updated["is_sample_demo"],
            "pii_redacted_count": pii_count + cc["pii_redacted_count"],
            "injection_blocked": inj_blocked,
            "latency_ms": ms,
            "tools_invoked": tools_invoked,
            "assistant_reply": (
                f"{'【内置示例】' if cc['is_sample_demo'] else ''}已完成《{fname}》个人签约前体检：**{cc['overall_label']}**。"
                f"共检出 {len(cc['findings'])} 条重点条款（含 {cc['manual_review_count']} 条标注「待专业复核」的复杂条款），"
                f"每条均已标注原文位置、大白话解释及可直接复制问 HR 的沟通话术。{excerpt_note}"
            ),
            "cards": cards,
            "prioritized_questions": ["需要把某条 HR 提问话术改得更委婉，或继续补充完整合同其余条款吗？"],
            "can_export_formal_report": True,
            "can_export_missing_checklist": True,
        }

    # ==================== ROUTE 2: Quick Paycheck Check inside Chat (P0-04) ====================
    if focus == "paycheck" and not any(k in eff_msg for k in ("468", "连续性合约", "連續性合約", "首四周", "首四週", "首四个完整周", "首四個完整星期")):
        parsed_pay = _extract_payslip_components_from_text(f"{eff_msg}\n{eff_file_text or ''}")
        if any(v is not None for v in parsed_pay.values()):
            m_per = re.search(r"(20\d{2}-\d{2})", f"{eff_msg} {eff_file_name or ''} {eff_file_text or ''}")
            wp = m_per.group(1) if m_per else None
            p_inp = PaycheckEntryInput(
                dossier_id=req.dossier_id,
                wage_period=wp,
                jurisdiction=active_juris,
                city=active_city,
                contract_basic_salary=parsed_pay.get("contract_basic_salary"),
                payslip_basic_salary=parsed_pay.get("payslip_basic_salary"),
                gross_pay=parsed_pay.get("gross_pay"),
                net_pay=parsed_pay.get("net_pay"),
                allowances=parsed_pay.get("allowances"),
                reimbursements=parsed_pay.get("reimbursements"),
                deductions=parsed_pay.get("deductions"),
                hours_worked=parsed_pay.get("hours_worked"),
                raw_document_text=eff_file_text,
                filename=eff_file_name,
                use_sample=eff_use_sample,
            )
            pc = run_personal_paycheck_check(p_inp, save_to_archive=req.save_to_archive)
            tools_invoked.append("personal_monthly_paycheck_check")
            cards.append({"card_type": "paycheck_check", "title": f"💰 每月工资体检 · {pc.get('wage_period') or '待确认工资期'}", "data": pc})
            ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "trace_id": trace_id,
                "dossier_id": req.dossier_id,
                "dossier_version": get_working_dossier(req.dossier_id)["version"],
                "status": "ok" if pc["overall_status"] != "待补资料" else "need_more",
                "verification_status": pc["overall_status"],
                "jurisdiction": active_juris,
                "city": active_city,
                "policy_version": dossier["policy_version"],
                "reasoning_mode": "deterministic_rule_mode",
                "is_sample_demo": bool(dossier.get("is_sample_demo") or eff_use_sample),
                "pii_redacted_count": pii_count + pc["pii_redacted_count"],
                "injection_blocked": inj_blocked,
                "latency_ms": ms,
                "tools_invoked": tools_invoked,
                "assistant_reply": (
                    f"已完成 **{pc.get('wage_period') or '待确认工资期'}** 工资核对（状态：**{pc['overall_status']}**）："
                    + "；".join(c["title"] for c in pc["checks"][:3])
                ),
                "cards": cards,
                "prioritized_questions": pc["next_questions"] or ["您可以继续上传其他月份工资单做跨月连续体检，或补充缺勤/调薪凭证重核。"],
                "can_export_formal_report": pc["overall_status"] != "待补资料",
                "can_export_missing_checklist": True,
            }

    # ==================== ROUTE 3: Proactive Rights Discovery & Departure Verification (P0-02 + P0-05) ====================
    prev_facts_snapshot = copy.deepcopy(dossier.get("facts") or {})
    facts_map: dict[str, dict[str, Any]] = copy.deepcopy(prev_facts_snapshot)
    narrative_facts: dict[str, dict[str, Any]] = copy.deepcopy(dossier.get("narrative_facts") or {})
    merged_overrides = dict(dossier.get("confirmed_overrides") or {})
    merged_overrides.update(clean_overrides)
    confirmation_records: dict[str, dict[str, Any]] = copy.deepcopy(dossier.get("confirmation_records") or {})

    docs: list[EvidenceDocument] = []
    single_month_payslip_note: str | None = None
    newly_added_labels: list[str] = []

    if eff_file_text and eff_file_text.strip():
        doc_type = "payslip" if re.search(r"工资|工資|流水|pay\s*slip|pay stub|薪|糧單", (eff_file_name or "") + eff_file_text[:300], re.I) else "other"
        masked_doc_txt = vault.sanitize_and_mask(eff_file_text[:8000])
        docs.append(EvidenceDocument(
            doc_id=f"doc_{len(dossier.get('documents') or []) + 1}",
            doc_type=doc_type,
            filename=eff_file_name or "uploaded_evidence.txt",
            raw_text=masked_doc_txt,
        ))
        newly_added_labels.append(f"上传材料《{eff_file_name or 'uploaded_evidence.txt'}》")
        if doc_type == "payslip":
            single_month_payslip_note = (
                f"您本次上传了单份工资单《{eff_file_name or '工资单'}》，仅可佐证该单月收入口径，不能直接替代离职前 12 个月法定平均工资，仍需补齐其余月份或个人所得税 App 近 12 个月明细。"
            )

    # Track retained documents with content fingerprint so identical re-uploads are idempotent (J02)
    # while revised documents trigger conflict reopening (B06, J01, J03)!
    doc_records = list(dossier.get("documents") or [])
    if docs:
        new_fp = compute_doc_fingerprint(docs[0].raw_text)
        if not any(
            d.get("filename") == docs[0].filename
            and (d.get("fingerprint") or compute_doc_fingerprint(d.get("raw_masked_text") or "")) == new_fp
            for d in doc_records
        ):
            doc_records.append({
                "doc_id": docs[0].doc_id,
                "filename": docs[0].filename,
                "doc_type": docs[0].doc_type,
                "fingerprint": new_fp,
                "masked_preview": docs[0].raw_text[:220],
                "raw_masked_text": docs[0].raw_text,
                "extracted_fields": extract_fields_from_text(docs[0].raw_text),
            })

    # If clean_overrides arrived on this turn directly (not just Step 4), snapshot covered doc hashes
    if clean_overrides:
        all_fps_now = _all_doc_fingerprints(doc_records, docs)
        for ck, cv in clean_overrides.items():
            confirmation_records[ck] = {
                "value": cv,
                "confirmed_at_utc": _now_iso(),
                "confirmed_doc_hashes": all_fps_now,
            }
            if ck == "resolved_entity_jurisdiction" and reviewed_hold:
                confirmation_records[ck]["reviewed_hold"] = copy.deepcopy(reviewed_hold)

    base_flat = {k: v["value"] for k, v in facts_map.items() if isinstance(v, dict) and v.get("value") is not None}
    masked_eff_msg = vault.sanitize_and_mask(eff_msg)
    newly_parsed = _extract_worker_numbers(eff_msg)
    if active_juris == "PRC":
        from .departure_context import supplement_facts

        previous_check = dossier.get("last_departure_check") or {}
        newly_parsed.update(supplement_facts(masked_eff_msg, base_flat, newly_parsed, previous_check))

    if case_turn is not None and not resuming:
        from .case_review import review_update

        review_update(case_turn, newly_parsed, base_flat)

    # A new personal correction can invalidate a prior choice just like a new
    # document. Never treat replay of a pending message as a second correction.
    if not resuming and not eff_use_sample and "monthly_wage" in newly_parsed and "monthly_wage" in merged_overrides:
        correction = re.search(
            r"更正|纠正|糾正|选错|選錯|说错|說錯|记错|記錯|填错|填錯|正确的|正確的|講錯|揀錯|應該係|其實係|實際係|实际是|實際是|其实是|其實是|应为|應為|改为|改為|"
            r"\b(?:correction|corrected|mistaken|actually|incorrect|actual|correct)\b", eff_msg, re.IGNORECASE,
        )
        hypothetical = re.search(r"假设|假設|如果|假如|假使|要是|\bif\b", eff_msg, re.IGNORECASE)
        if correction and not hypothetical and "monthly_wage" not in clean_overrides:
            if newly_parsed["monthly_wage"] != merged_overrides["monthly_wage"]:
                merged_overrides.pop("monthly_wage", None)
                confirmation_records.pop("monthly_wage", None)
                newly_added_labels.append("本人更正月薪，已将新陈述与原凭证重新核对")

    # Handle single unlabeled date cleanly without overwriting existing hire_date (B11 guard!)
    unlabeled_single = newly_parsed.pop("_unlabeled_single_date", None)
    if unlabeled_single:
        if "hire_date" not in base_flat:
            newly_parsed["hire_date"] = unlabeled_single

    # Handle explicit retraction of dismissal nature cleanly (B05 fix!)
    if newly_parsed.get("dismissal_nature") == "__RETRACT__":
        newly_parsed.pop("dismissal_nature", None)
        facts_map.pop("dismissal_nature", None)
        narrative_facts.pop("dismissal_nature", None)
        base_flat.pop("dismissal_nature", None)
        merged_overrides.pop("dismissal_nature", None)
        confirmation_records.pop("dismissal_nature", None)
        base_flat["_dismissal_retracted"] = True
        for mapping in (base_flat, facts_map, narrative_facts):
            for key in ("departure_initiator", "separation_offer", "reported_reason","employer_request","employee_response"):
                mapping.pop(key, None)
        newly_added_labels.append("更正/撤回此前辞退陈述（原解除定性与 2N 估算已作废）")

    if newly_parsed.get("dismissal_nature") in ("voluntary_resignation", "mutual_agreement") and not newly_parsed.get("employer_request"):
        for mapping in (base_flat, facts_map, narrative_facts):
            mapping.pop("employee_response", None)
            mapping.pop("employer_request", None)
            mapping.pop("worker_goal", None)
    # Handle replacing multi-sequence HK 468 comparison with a single corrected sequence (B12 & J15 fix!)
    if "weekly_hours" in newly_parsed and "weekly_hours_sequences" not in newly_parsed and "weekly_hours_sequences" in facts_map:
        facts_map.pop("weekly_hours_sequences", None)
        narrative_facts.pop("weekly_hours_sequences", None)
        base_flat.pop("weekly_hours_sequences", None)
        newly_added_labels.append("已按最新单组工时替换此前双组对比记录")

    for k, v in newly_parsed.items():
        if v is not None:
            src_tag = "sample_demo" if eff_use_sample else "user_input"
            entry = {"value": v, "source": src_tag, "source_quote": masked_eff_msg[:140]}
            facts_map[k] = entry
            narrative_facts[k] = copy.deepcopy(entry)
            base_flat[k] = v
            newly_added_labels.append(f"补充/更新「{_human_field_name(k)}」为 {v}")

    # Reconcile uploaded document(s) + retained documents against ORIGINAL narrative facts + confirmation records!
    reconcile_base = dict(base_flat)
    for nk, nv_meta in narrative_facts.items():
        if isinstance(nv_meta, dict) and nv_meta.get("value") is not None:
            reconcile_base[nk] = nv_meta["value"]

    cf_dicts = _reconcile_against_retained_docs(
        masked_story=masked_eff_msg,
        retained_docs=doc_records,
        new_docs=[],
        vault=vault,
        confirmed_overrides=merged_overrides,
        base_flat=reconcile_base,
        confirmation_records=confirmation_records,
    )
    if docs:
        tools_invoked.append("parse_and_reconcile_evidence")
        doc_parsed = _extract_worker_numbers(docs[0].raw_text)
        doc_parsed.pop("_unlabeled_single_date", None)
        if doc_parsed.get("dismissal_nature") == "__RETRACT__":
            doc_parsed.pop("dismissal_nature", None)
        conflict_keys = {c["field_key"] for c in cf_dicts}
        for k, v in doc_parsed.items():
            if k not in conflict_keys and k not in merged_overrides and v is not None:
                facts_map[k] = {"value": v, "source": "uploaded_document", "source_quote": docs[0].filename}
                base_flat[k] = v

    # Any field that just triggered a conflict has superseded any prior confirmation on that key (B06/J01/J03!)
    superseded_conflict_keys = {c["field_key"] for c in cf_dicts}
    for sk in superseded_conflict_keys:
        merged_overrides.pop(sk, None)
        confirmation_records.pop(sk, None)

    # Apply remaining active confirmed overrides with explicit `confirmed_by_user` provenance!
    for k, v in merged_overrides.items():
        facts_map[k] = {"value": v, "source": "confirmed_by_user"}
        base_flat[k] = v
        newly_added_labels.append(f"人工确认「{_human_field_name(k)}」为 {v}")

    # A5 FIX: Permanent sample dependency propagation whenever ANY active fact came from `sample_demo`!
    has_sample_dependency = bool(eff_use_sample) or any(
        isinstance(v, dict) and v.get("source") == "sample_demo" for v in facts_map.values()
    )

    # If unconfirmed conflicts exist -> PAUSE ALL dependent calculations, coach & formal report export!
    if cf_dicts:
        tools_invoked.append("hitl_conflict_pause_gate")
        pending_payload = {
            "original_message": eff_msg,
            "focus": focus,
            "file_name": eff_file_name,
            "file_text": eff_file_text,
            "use_sample": has_sample_dependency,
            "pre_conflict_departure_check": dossier.get("last_departure_check"),
        }
        updated = save_dossier_state(
            req.dossier_id,
            {
                "facts": facts_map,
                "narrative_facts": narrative_facts,
                "narrative_history": narrative_history,
                "confirmed_overrides": merged_overrides,
                "confirmation_records": confirmation_records,
                "active_conflicts": cf_dicts,
                "documents": doc_records,
                "pending_task": pending_payload,
                "last_departure_check": None,
                "last_response_status": "needs_confirmation",
                "is_sample_demo": has_sample_dependency,
            },
            bump_version=True,
            persist_to_archive=req.save_to_archive,
        )
        cards.append({"card_type": "pending_conflicts", "title": "⚠️ 凭证与陈述口径冲突（已暂停金额计算）", "data": {"conflicts": cf_dicts}})
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "trace_id": trace_id,
            "dossier_id": req.dossier_id,
            "dossier_version": updated["version"],
            "status": "needs_confirmation",
            "verification_status": "待补资料",
            "jurisdiction": active_juris,
            "city": active_city,
            "policy_version": updated["policy_version"],
            "reasoning_mode": "deterministic_rule_mode",
            "is_sample_demo": has_sample_dependency,
            "pii_redacted_count": pii_count,
            "injection_blocked": inj_blocked,
            "latency_ms": ms,
            "tools_invoked": tools_invoked,
            "pending_conflicts": cf_dicts,
            "assistant_reply": (
                f"⚠️ **发现 {len(cf_dicts)} 项数值或口径冲突**，为避免给您算错钱，系统已同步暂停金额测算、谈判教练与正式个人报告导出（可先导出《待补证与核实清单》）。"
                + (f"\n\n📌 {single_month_payslip_note}" if single_month_payslip_note else "")
                + "\n\n请在右侧卡片中逐项核对确认后，我将自动恢复原任务并更新全部受影响项目。"
            ),
            "cards": cards,
            "prioritized_questions": [c["resolution_hint"] for c in cf_dicts[:2]],
            "can_export_formal_report": False,
            "can_export_missing_checklist": True,
        }

    # Execute region-specific proactive rights & departure check!
    prev_dep = dossier.get("last_departure_check") or (pending_task.get("pre_conflict_departure_check") if isinstance(pending_task, dict) else None)
    facts_sources = {k: (v.get("source", "user_input") if isinstance(v, dict) else "user_input") for k, v in facts_map.items()}
    if active_juris == "HK":
        dep = _compute_hk_departure_rights(base_flat, facts_sources, business_dt, eff_msg, merged_overrides)
        tools_invoked.append("hk_cap57_608_proactive_rights_check")
    else:
        dep = _compute_prc_departure_rights(
            base_flat, facts_sources, active_city, business_dt, eff_msg, merged_overrides,
            single_month_payslip_note=single_month_payslip_note,
        )
        tools_invoked.append("prc_proactive_departure_rights_check")

    if case_turn is not None:
        from datetime import datetime, timezone
        from .case_review import ledger, review_amounts

        if active_juris == "PRC":
            review_amounts(dep, base_flat)
        dep["fact_history"] = ledger(prev_dep, prev_facts_snapshot, facts_map, dossier["version"] + 1,
                                     datetime.now(timezone.utc).isoformat(timespec="seconds"))
    fact_diff = _compute_fact_change_diff(
        prev_dep,
        dep,
        prev_facts=prev_facts_snapshot,
        cur_facts=facts_map,
        newly_added_labels=newly_added_labels,
    )
    dep["fact_change_diff"] = fact_diff
    dep["facts_with_provenance"] = facts_map
    dep["is_sample_demo"] = has_sample_dependency

    cards.append({"card_type": "departure_rights", "title": "🛡️ 主动权益排查与核查结果", "data": dep})
    if fact_diff:
        cards.append({"card_type": "fact_change_diff", "title": "🔄 补证/更正后的判断变化说明", "data": fact_diff})

    # Always update active working session; archive persistence strictly obeys save_consent & save_to_archive! (A4 FIX!)
    updated = save_dossier_state(
        req.dossier_id,
        {
            "title": (eff_msg[:18] + ("…" if len(eff_msg) > 18 else "")) if dossier["title"] == "个人劳动权益案卷" else dossier["title"],
            "facts": facts_map,
            "narrative_facts": narrative_facts,
            "narrative_history": narrative_history,
            "confirmed_overrides": merged_overrides,
            "confirmation_records": confirmation_records,
            "active_conflicts": [],
            "documents": doc_records,
            "pending_task": None,
            "last_departure_check": dep,
            "last_response_status": "ok" if dep["overall_status"] != "待补资料" else "need_more",
            "is_sample_demo": has_sample_dependency,
        },
        bump_version=True,
        persist_to_archive=req.save_to_archive,
    )

    reply_parts: list[str] = []
    if has_sample_dependency:
        reply_parts.append("【包含内置示例数据】本案卷含示例输入，仅用于功能演示，不作为真实个人结论。")
    if single_month_payslip_note:
        reply_parts.append(f"📎 **单月材料边界说明**：{single_month_payslip_note}")
    if fact_diff:
        diff_lines = [f"🔄 **已按新事实重核**（{fact_diff['previous_judgment']}）："]
        if fact_diff.get("changed_judgments"):
            diff_lines.append("- 变化项：" + "；".join(fact_diff["changed_judgments"]))
        if fact_diff.get("unchanged_judgments"):
            diff_lines.append("- 未改变项：" + "；".join(fact_diff["unchanged_judgments"][:3]))
        reply_parts.append("\n".join(diff_lines))
    if dep.get("offer_assessment"):
        reply_parts.append(f"**初步核对结论（{dep['overall_status']}）**：{dep['offer_assessment']}")
    elif dep.get("total_estimated_or_verified") is not None:
        reply_parts.append(
            f"**个人权益核查（{dep['overall_status']}）**：按当前已提供事实，可核查金额参考为 **{dep['currency']} {dep['total_estimated_or_verified']:,.2f}**（互斥项绝不重复累加）。"
        )
    elif dep.get("continuous_contract_comparisons"):
        comp_summary = "；".join(
            f"{c['label']} → {'符合 468 连续性合约' if c['result']['is_continuous'] is True else ('未达连续性合约' if c['result']['is_continuous'] is False else '待补前3周历史')}"
            for c in dep["continuous_contract_comparisons"]
        )
        reply_parts.append(f"**香港「468」逐周对比结果（{dep['overall_status']}）**：{comp_summary}。")
    elif dep.get("continuous_contract_check"):
        cc_hk = dep["continuous_contract_check"]
        seq_vals = cc_hk.get("recent_4w_hours") or base_flat.get("weekly_hours") or []
        seq_str = "/".join(f"{x:g}" for x in seq_vals)
        tot_h = cc_hk.get("total_4w_hours", sum(seq_vals) if seq_vals else 0)
        reply_parts.append(
            f"**香港连续性合约核对（{dep['overall_status']} · {seq_str}，合计 {tot_h:g} 小时）**：{cc_hk['detail']}"
        )
    else:
        reply_parts.append(f"**当前状态（{dep['overall_status']}）**：{dep.get('what_we_can_judge_now') or '关键事实尚不完整，系统绝不猜算金额，已为您列出主动排查项与待补清单。'}")

    if dep.get("highest_value_missing_item"):
        reply_parts.append(f"🎯 **最值得先补的一项**：{dep['highest_value_missing_item']}")

    # Concise English mirror line when UI language is English or input is predominantly English (11 Sec. 2)
    is_en_input = (req.ui_lang == "en") or (
        bool(re.search(r"[A-Za-z]{4,}", eff_msg)) and not bool(re.search(r"[\u4e00-\u9fff]", eff_msg))
    )
    if is_en_input:
        en_status = {"待补资料":"More information needed", "已核实":"Checked against the information supplied", "条件性估算":"Conditional estimate", "待专业复核":"Professional review required"}.get(dep["overall_status"], "Review needed")
        en_tot = dep.get("total_estimated_or_verified")
        en_summary = (
            f"{en_status} · {dep['currency']} {en_tot:,.2f}. Check the pay records and written reason for leaving before relying on this figure."
            if en_tot is not None
            else f"{en_status}. See the weekly breakdown." if dep.get("continuous_contract_check") else f"{en_status}. Confirm the missing facts before estimating payment."
        )
        reply_parts.append(f"🌐 **English Summary**: {en_summary}")

    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    record_module_audit_event(
        workspace="V3_WORKER_ADVISOR",
        role="worker_rights",
        jurisdiction=active_juris,
        module_name="->".join(tools_invoked),
        pii_redacted_count=pii_count,
        status=dep["overall_status"],
        latency_ms=ms,
        masked_preview=masked_eff_msg[:180],
        tenant_id="public_worker",
    )

    can_export = bool(dep["line_items"] or dep.get("continuous_contract_check") or dep.get("excluded_items"))
    return {
        "trace_id": trace_id,
        "dossier_id": req.dossier_id,
        "dossier_version": updated["version"],
        "status": "ok" if dep["overall_status"] != "待补资料" else "need_more",
        "verification_status": dep["overall_status"],
        "jurisdiction": active_juris,
        "city": active_city,
        "policy_version": dep["policy_version"],
        "reasoning_mode": "deterministic_rule_mode",
        "is_sample_demo": has_sample_dependency,
        "pii_redacted_count": pii_count,
        "injection_blocked": inj_blocked,
        "latency_ms": ms,
        "tools_invoked": tools_invoked,
        "assistant_reply": "\n\n".join(reply_parts),
        "cards": cards,
        "prioritized_questions": dep["prioritized_questions"],
        "can_export_formal_report": can_export,
        "can_export_missing_checklist": True,
    }
