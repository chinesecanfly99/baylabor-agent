"""Multimodal Evidence Parser & Cross-Document Contradiction Auditor + HITL Gate.

Design:
- Parses uploaded contracts, payslips, attendance sheets, and chat screenshots.
- Supports live VLM extraction when SCNet.AI/OpenAI vision credentials are configured,
  and deterministic structured parsing for text/OCR payloads so tests & offline demos
  are 100% reproducible.
- Cross-checks narrative claims against document evidence and quarantines ALL unconfirmed
  or conflicting fields in `pending_conflicts` until explicit human confirmation.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date
from typing import Any

from .privacy_vault import EphemeralPrivacyVault
from .schemas import EvidenceDocument, PendingConflict


def compute_doc_fingerprint(raw_text: str) -> str:
    """Stable content fingerprint so duplicate uploads of identical text are idempotent,
    while revised documents with different text/values cleanly trigger re-verification."""
    norm = re.sub(r"\s+", " ", (raw_text or "").strip())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


WAGE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?:基本工资|基本工資|基本薪金|基本底薪|basic\s+(?:pay|salary)|base\s+pay|合同月薪|合約月薪|底薪|base\s+salary|basic\s+wage)\s*[:：=]?\s*(?:约为|大约为|大约|约|係|為|是|为|is|of)?\s*(?:HKD|HK\$|RMB|CNY|¥|￥|\$|港幣|港币|港元|人民幣|人民币)?\s*([\d,]{4,9}(?:\.\d{1,2})?)", re.IGNORECASE),
        "基本底薪/合同月薪口径（未核实是否含固定津贴/佣金）",
    ),
    (
        re.compile(r"(?:實收薪金|實發薪金|实发月薪|實發月薪|实发工资|實發工資|银行流水.{0,12}?实发|銀行流水.{0,12}?實發|net\s+pay)\s*[:：=]?\s*(?:约为|大约为|大约|约|係|為|是|为|is|of)?\s*(?:HKD|HK\$|RMB|CNY|¥|￥|\$|港幣|港币|港元|人民幣|人民币)?\s*([\d,]{4,9}(?:\.\d{1,2})?)", re.IGNORECASE),
        "实发金额/流水口径（可能含津贴、加班费、报销或扣税/强积金，非自动等同法定计薪基数）",
    ),
    (
        re.compile(r"(?:應發薪金|应发合计|應發合計|gross\s+pay)\s*[:：=]?\s*(?:约为|大约为|大约|约|係|為|是|为|is|of)?\s*(?:HKD|HK\$|RMB|CNY|¥|￥|\$|港幣|港币|港元|人民幣|人民币)?\s*([\d,]{4,9}(?:\.\d{1,2})?)", re.IGNORECASE),
        "应发合计口径（须核实是否含非工资性质之实报实销或恩恤性款项）",
    ),
    (
        re.compile(r"(?:月薪|月入|每月薪金|月工资|月工資|monthly\s+(?:salary|wage)|salary)\s*[:：=]?\s*(?:约为|大约为|大约|约|係|為|是|为|is|of)?\s*(?:HKD|HK\$|RMB|CNY|¥|￥|\$|港幣|港币|港元|人民幣|人民币)?\s*([\d,]{4,9}(?:\.\d{1,2})?)", re.IGNORECASE),
        "标称月薪口径（请确认是否与法定计薪口径一致）",
    ),
    (
        re.compile(r"(?:HKD|HK\$|RMB|CNY|¥|￥)\s*([\d,]{4,9}(?:\.\d{1,2})?)\s*(?:/月|每月|per\s+month|/mo)", re.IGNORECASE),
        "文本标称月薪口径",
    ),
]
REIMBURSEMENT_NEAR_RE = re.compile(r"(?:报销|報銷|实报实销|實報實銷|reimbursement|expense\s+claim)", re.IGNORECASE)
UNVERIFIED_WAGE_QUALIFIER_RE = re.compile(r"(?:实发|實發|报销|報銷|津贴|津貼|补贴|補貼|奖金|獎金|實收薪金|實報實銷|net\s+pay|allowance|reimbursement)", re.IGNORECASE)
DATE_HIRE_RE = re.compile(r"(?:入职日期|入職日期|受雇日期|受僱日期|commencement\s+date|start\s+date|hire\s+date)\s*[:：=]?\s*(\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2})", re.IGNORECASE)
DATE_TERM_RE = re.compile(r"(?:离职日期|離職日期|终止日期|終止日期|最后工作日|最後工作日|termination\s+date|last\s+day)\s*[:：=]?\s*(\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2})", re.IGNORECASE)
MPF_ERMC_RE = re.compile(r"(?:僱主強制性?強積金|雇主强制性?强积金|ERMC|employer\s+mandatory\s+MPF)\s*[:：=]?\s*(?:HKD|HK\$|\$)?\s*([\d,]{3,9}(?:\.\d{1,2})?)", re.IGNORECASE)
LEAVE_RE = re.compile(r"(?:未休年假|剩餘年假|剩余年假|unused\s+annual\s+leave)\s*[:：=]?\s*(\d+(?:\.\d)?)\s*(?:天|日|days?)", re.IGNORECASE)

FIELD_VALUE_TYPES: dict[str, str] = {
    "monthly_wage": "money",
    "hire_date": "date",
    "termination_date": "date",
    "employer_mandatory_mpf_hkd": "money",
    "unused_annual_leave_days": "number",
    "termination_signal": "text",
}


def _norm_date(raw: str) -> str | None:
    s = raw.replace("年", "-").replace("月", "-").replace("日", "").replace("/", "-").replace(".", "-")
    parts = [p for p in s.split("-") if p.isdigit()]
    if len(parts) != 3:
        return None
    try:
        return date(int(parts[0]), int(parts[1]), int(parts[2])).isoformat()
    except ValueError:
        return None


def _parse_money(raw: str) -> float | None:
    try:
        return round(float(raw.replace(",", "")), 2)
    except ValueError:
        return None


def extract_wage_candidates_with_basis(text: str) -> list[tuple[float, str, bool]]:
    """Extract wage figures alongside their basis label and whether the basis requires verification (net pay/allowance/reimbursement)."""
    candidates: list[tuple[float, str, bool]] = []
    seen_vals: set[float] = set()
    for pat, basis_label in WAGE_PATTERNS:
        for m in pat.finditer(text):
            # Guard: never treat explicit reimbursement amount as monthly wage
            window_start = max(0, m.start() - 16)
            window_end = min(len(text), m.end() + 18)
            nearby = text[window_start:window_end]
            if REIMBURSEMENT_NEAR_RE.search(nearby) and not re.search(r"(?:基本工资|基本工資|基本薪金|底薪|合同月薪|月薪|basic\s+(?:salary|pay|wage)|base\s+(?:salary|pay))", m.group(0)):
                continue
            if re.search(r"\b(?:annual|yearly|annualised|annualized)\s+(?:base\s+)?$", text[max(0,m.start()-24):m.start()],re.I) or re.match(
                r"\s*(?:per\s+year|a\s+year|annually|/year|p\.a\.)", text[m.end():], re.I
            ):
                continue
            val = _parse_money(m.group(1))
            if val and val >= 1000 and val not in seen_vals:
                seen_vals.add(val)
                needs_basis_verify = bool(UNVERIFIED_WAGE_QUALIFIER_RE.search(nearby))
                candidates.append((val, basis_label, needs_basis_verify))
    return candidates


def extract_fields_from_text(text: str) -> dict[str, Any]:
    """Deterministic structured field extraction from masked narrative or OCR text."""
    out: dict[str, Any] = {}
    wage_cands = extract_wage_candidates_with_basis(text)
    if wage_cands:
        out["monthly_wage"] = wage_cands[0][0]

    m_h = DATE_HIRE_RE.search(text)
    if m_h:
        d = _norm_date(m_h.group(1))
        if d:
            out["hire_date"] = d

    m_t = DATE_TERM_RE.search(text)
    if m_t:
        d = _norm_date(m_t.group(1))
        if d:
            out["termination_date"] = d

    m_mpf = MPF_ERMC_RE.search(text)
    if m_mpf:
        val = _parse_money(m_mpf.group(1))
        if val is not None:
            out["employer_mandatory_mpf_hkd"] = val

    m_lv = LEAVE_RE.search(text)
    if m_lv:
        out["unused_annual_leave_days"] = float(m_lv.group(1))

    neg_dismiss = bool(re.search(r"(?:并没有|並沒有|没有|沒有|并非|並非|不是|不算|未曾|并未|並未|没|沒)\s*(?:无故|無故|强行|強行|单方|單方|违法|違法|口头|口頭)?(?:辞退|辭退|解雇|解僱|开除|開除|裁员|裁員)", text))
    m_vol = re.search(r"(?:自己主动辞职|主动辞职|主動辭職|本人辞职|本人辭職|个人原因辞职|個人原因辭職|自愿离职|自願離職|voluntary\s+resignation|resigned\s+voluntarily)", text, re.IGNORECASE)
    vol_negated = False
    if m_vol:
        pre_vol = re.split(r"[，,。；;！？!?\n]", text[:m_vol.start()])[-1]
        vol_negated = bool(re.search(r"(?:并不是|並不是|不是|并非|並非|没有|沒有|没|沒|绝非|絕非|非|not|never|didn'?t|did\s+not)\s*$", pre_vol.strip(), re.IGNORECASE))
    if m_vol and not vol_negated:
        out["termination_signal"] = "employee_resigned"
    elif not neg_dismiss and re.search(r"(?:口头辞退|口頭辭退|裁员|裁員|redundan|layoff|laid\s+off|公司辞退|因裁员|解雇|解僱)", text, re.IGNORECASE):
        out["termination_signal"] = "employer_initiated"

    return out


FIELD_LABELS = {
    "monthly_wage": "月薪基数 (Monthly Wage)",
    "hire_date": "入职日期 (Commencement Date)",
    "termination_date": "离职/终止日期 (Termination Date)",
    "employer_mandatory_mpf_hkd": "雇主强制MPF累算权益 (ERMC)",
    "unused_annual_leave_days": "未休年假天数 (Unused Annual Leave)",
    "termination_signal": "解除/离职性质 (Termination Reason)",
}


def _values_equal(a: Any, b: Any) -> bool:
    if a is None or b is None:
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 0.01
    try:
        return abs(float(a) - float(b)) < 0.01
    except (TypeError, ValueError):
        return str(a).strip() == str(b).strip()


def reconcile_documents_and_narrative(
    masked_story: str,
    documents: list[EvidenceDocument],
    vault: EphemeralPrivacyVault,
    confirmed_overrides: dict[str, Any],
    base_fields: dict[str, Any] | None = None,
    confirmation_records: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[PendingConflict]]:
    """Parse uploaded documents (safely masked via vault) and detect cross-doc contradictions.

    Rules:
    1. Every document text is sanitized & PII-masked before parsing (prevents indirect injection).
    2. If a document field conflicts with the narrative or another document AND is NOT covered by
       a valid confirmation, it is quarantined as a `PendingConflict` (`cross_doc_conflict`) with
       ALL distinct candidate readings listed for user choice.
    3. Re-uploading an IDENTICAL document (same content fingerprint or same value as confirmed)
       is idempotent and NEVER re-triggers a duplicate conflict.
    4. Uploading a NEW document with a DIFFERENT value after an earlier confirmation SUPERSEDES
       the old confirmation, reopens the conflict with ALL competing candidates (original narrative,
       earlier confirmed doc, and newly uploaded doc), and pauses dependent calculations.
    5. If a document introduces a new numeric/date reading absent from the narrative AND not
       explicitly confirmed, it is quarantined as `unconfirmed_ocr` (HITL Gate).
    """
    narrative_fields = dict(base_fields or {})
    parsed_story = extract_fields_from_text(masked_story)
    story_wage_cands = extract_wage_candidates_with_basis(masked_story)
    narrative_wage_basis = story_wage_cands[0][1] if story_wage_cands else "合同/口述月薪"
    for k, v in parsed_story.items():
        if k not in narrative_fields or narrative_fields[k] is None:
            narrative_fields[k] = v

    doc_readings: list[tuple[str, str, dict[str, Any], str, bool]] = []
    for doc in documents:
        masked_doc_txt = vault.sanitize_and_mask(doc.raw_text)
        fp = compute_doc_fingerprint(masked_doc_txt)
        extracted = dict(doc.extracted_fields)
        auto = extract_fields_from_text(masked_doc_txt)
        doc_wages = extract_wage_candidates_with_basis(masked_doc_txt)
        doc_wage_basis = doc_wages[0][1] if doc_wages else f"凭证 {doc.filename} 读数"
        doc_wage_unverified = doc_wages[0][2] if doc_wages else bool(UNVERIFIED_WAGE_QUALIFIER_RE.search(masked_doc_txt))
        for k, v in auto.items():
            extracted.setdefault(k, v)
        doc_readings.append((f"{doc.doc_type}:{doc.filename}", fp, extracted, doc_wage_basis, doc_wage_unverified))

    pending: list[PendingConflict] = []
    pending_keys: set[str] = set()
    superseded_keys: set[str] = set()
    merged = dict(narrative_fields)
    conf_recs = confirmation_records or {}

    # 0. Narrative self-conflict detection (e.g., user states "合同月薪 28,000 但银行流水含固定津贴实发 32,000" without uploading a file)
    if len(story_wage_cands) >= 2 and "monthly_wage" not in confirmed_overrides and not documents:
        v1, b1, _ = story_wage_cands[0]
        v2, b2, _ = story_wage_cands[1]
        if abs(v1 - v2) >= 0.01:
            pending_keys.add("monthly_wage")
            pending.append(PendingConflict(
                field_key="monthly_wage",
                field_label=FIELD_LABELS["monthly_wage"],
                value_type="money",
                narrative_value=v1,
                document_value=v2,
                document_source="用户陈述内多口径对比（请核对是否为同一计薪口径）",
                narrative_basis_note=b1,
                document_basis_note=b2,
                candidates=[
                    {"label": "陈述口径 1", "value": v1, "source": "narrative", "basis": b1},
                    {"label": "陈述口径 2", "value": v2, "source": "narrative", "basis": b2},
                ],
                confidence=0.92,
                reason="narrative_conflict",
                resolution_hint=(
                    f"检测到陈述中存在两个不同工资口径数值：{v1:,.2f}（{b1}）与 {v2:,.2f}（{b2}）。"
                    "未核实的报销、实发额或津贴不会自动当作法定计薪基数，请人工核对口径并确认最终采信值。"
                ),
            ))

    # Group all document readings per field so multi-document contradictions (e.g., 3rd revised payslip!) are evaluated holistically
    field_doc_entries: dict[str, list[dict[str, Any]]] = {}
    for source_label, fp, reading, doc_wage_basis, doc_wage_unverified in doc_readings:
        for k, doc_val in reading.items():
            if doc_val is None:
                continue
            field_doc_entries.setdefault(k, []).append({
                "source": source_label,
                "fingerprint": fp,
                "value": doc_val,
                "basis": doc_wage_basis if k == "monthly_wage" else f"凭证 [{source_label}] 抽取读数",
                "unverified": doc_wage_unverified if k == "monthly_wage" else False,
            })

    for k, entries in field_doc_entries.items():
        if k in pending_keys:
            continue
        vtype = FIELD_VALUE_TYPES.get(k, "text")
        narr_val = narrative_fields.get(k)
        narr_basis = narrative_wage_basis if k == "monthly_wage" else "口述陈述/既有案卷字段"

        # Build deduplicated candidate list across narrative + all docs
        candidates: list[dict[str, Any]] = []
        if narr_val is not None:
            candidates.append({"label": "本人原陈述", "value": narr_val, "source": "narrative", "basis": narr_basis})
        for e in entries:
            if not any(c["source"] == e["source"] and _values_equal(c["value"], e["value"]) for c in candidates):
                candidates.append({
                    "label": e["source"],
                    "value": e["value"],
                    "source": e["source"],
                    "basis": e["basis"],
                    "fingerprint": e["fingerprint"],
                })

        # Case 1: User previously confirmed this field — check whether a NEW unseen document contradicts it!
        if k in confirmed_overrides and confirmed_overrides[k] not in (None, ""):
            conf_val = confirmed_overrides[k]
            rec = conf_recs.get(k) or {}
            confirmed_hashes = set(rec.get("confirmed_doc_hashes") or [])

            # A newly uploaded document contradicts the confirmed value ONLY if:
            #   (a) its value differs from `conf_val`, AND
            #   (b) its fingerprint was NOT already part of the set seen when user confirmed (when confirmation_records is tracked).
            new_contradictions = [
                e for e in entries
                if not _values_equal(e["value"], conf_val)
                and (bool(conf_recs) and e["fingerprint"] not in confirmed_hashes)
            ]
            if not new_contradictions:
                merged[k] = conf_val
                continue

            # Superseded confirmation! Reopen conflict with ALL competing candidates (original, old confirmed, new doc)
            latest_new = new_contradictions[-1]
            superseded_keys.add(k)
            pending_keys.add(k)
            cand_summary = " / ".join(
                f"{c['label']}={c['value']:,.2f}" if isinstance(c["value"], (int, float)) else f"{c['label']}={c['value']}"
                for c in candidates
            )
            pending.append(PendingConflict(
                field_key=k,
                field_label=FIELD_LABELS.get(k, k),
                value_type=vtype,
                narrative_value=conf_val,
                document_value=latest_new["value"],
                document_source=latest_new["source"],
                narrative_basis_note=f"此前已确认口径（{conf_val}）；原陈述侧为 {narr_val if narr_val is not None else '未提供'}",
                document_basis_note=latest_new["basis"],
                candidates=candidates,
                confidence=0.96,
                reason="cross_doc_conflict",
                resolution_hint=(
                    f"检测到新上传凭证 [{latest_new['source']}] 给出的 {FIELD_LABELS.get(k, k)} 为 {latest_new['value']}，"
                    f"与此前已确认值 {conf_val} 不一致（当前全部候选口径：{cand_summary}）。"
                    "请确认新上传凭证是否替代原单据，并重新选择最终采信值后恢复计算。"
                ),
            ))
            continue

        # Case 2: Field NOT currently confirmed
        # Deduplicate distinct values across all uploaded documents
        distinct_doc_entries: list[dict[str, Any]] = []
        for e in entries:
            if not any(_values_equal(x["value"], e["value"]) for x in distinct_doc_entries):
                distinct_doc_entries.append(e)

        if narr_val is None:
            if len(distinct_doc_entries) >= 2:
                first_e, latest_e = distinct_doc_entries[0], distinct_doc_entries[-1]
                pending_keys.add(k)
                pending.append(PendingConflict(
                    field_key=k,
                    field_label=FIELD_LABELS.get(k, k),
                    value_type=vtype,
                    narrative_value=first_e["value"],
                    document_value=latest_e["value"],
                    document_source=latest_e["source"],
                    narrative_basis_note=f"先前凭证 [{first_e['source']}] 读数",
                    document_basis_note=latest_e["basis"],
                    candidates=candidates,
                    confidence=0.95,
                    reason="cross_doc_conflict",
                    resolution_hint=(
                        f"多份凭证对 {FIELD_LABELS.get(k, k)} 给出不同读数：{first_e['source']} 为 {first_e['value']}，"
                        f"而 {latest_e['source']} 为 {latest_e['value']}。请确认哪份凭证为最终有效口径。"
                    ),
                ))
            else:
                only_e = distinct_doc_entries[0]
                pending_keys.add(k)
                reason_code = "unverified_wage_basis" if (k == "monthly_wage" and only_e["unverified"]) else "unconfirmed_ocr"
                pending.append(PendingConflict(
                    field_key=k,
                    field_label=FIELD_LABELS.get(k, k),
                    value_type=vtype,
                    narrative_value=None,
                    document_value=only_e["value"],
                    document_source=only_e["source"],
                    narrative_basis_note="",
                    document_basis_note=only_e["basis"],
                    candidates=candidates,
                    confidence=0.92,
                    reason=reason_code,
                    resolution_hint=(
                        f"凭证 [{only_e['source']}] 抽取到 {FIELD_LABELS.get(k, k)} = {only_e['value']}（{only_e['basis']}）。"
                        + ("未核实的实发额/津贴/报销不自动作为计薪基数，请核对口径后确认。" if reason_code == "unverified_wage_basis" else "请核对无误后确认纳入测算。")
                    ),
                ))
        else:
            contradicting = [e for e in distinct_doc_entries if not _values_equal(e["value"], narr_val)]
            if contradicting:
                latest_e = contradicting[-1]
                pending_keys.add(k)
                cand_summary = " / ".join(
                    f"{c['label']}={c['value']:,.2f}" if isinstance(c["value"], (int, float)) else f"{c['label']}={c['value']}"
                    for c in candidates
                )
                pending.append(PendingConflict(
                    field_key=k,
                    field_label=FIELD_LABELS.get(k, k),
                    value_type=vtype,
                    narrative_value=narr_val,
                    document_value=latest_e["value"],
                    document_source=latest_e["source"],
                    narrative_basis_note=narr_basis,
                    document_basis_note=latest_e["basis"],
                    candidates=candidates,
                    confidence=0.95,
                    reason="cross_doc_conflict",
                    resolution_hint=(
                        f"跨文档数值/事实冲突：当前候选口径包括 {cand_summary}。"
                        "请核对哪份凭证为最终有效法定口径（剔除实报实销等非工资项），并人工确认最终采信值。"
                    ),
                ))

    # Apply any non-empty confirmed overrides that were NOT superseded by newer conflicting evidence
    for k, v in confirmed_overrides.items():
        if v not in (None, "") and k not in superseded_keys:
            merged[k] = v

    return merged, pending
