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

import re
from datetime import date
from typing import Any

from .privacy_vault import EphemeralPrivacyVault
from .schemas import EvidenceDocument, PendingConflict


WAGE_PATTERNS = [
    re.compile(r"(?:月薪|月工资|月工資|基本工资|底薪|实发工资|實發工資|应发合计|應發合計|monthly\s+(?:salary|wage)|net\s+pay|gross\s+pay|salary)\s*[:：=]?\s*(?:HKD|HK\$|RMB|CNY|¥|￥|\$)?\s*([\d,]{4,9}(?:\.\d{1,2})?)", re.IGNORECASE),
    re.compile(r"(?:HKD|HK\$|RMB|CNY|¥|￥)\s*([\d,]{4,9}(?:\.\d{1,2})?)\s*(?:/月|每月|per\s+month|/mo)", re.IGNORECASE),
]
DATE_HIRE_RE = re.compile(r"(?:入职日期|入職日期|受雇日期|受僱日期|commencement\s+date|start\s+date|hire\s+date)\s*[:：=]?\s*(\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2})", re.IGNORECASE)
DATE_TERM_RE = re.compile(r"(?:离职日期|離職日期|终止日期|終止日期|最后工作日|最後工作日|termination\s+date|last\s+day)\s*[:：=]?\s*(\d{4}[-/.年]\d{1,2}[-/.月]\d{1,2})", re.IGNORECASE)
MPF_ERMC_RE = re.compile(r"(?:僱主強制性?強積金|雇主强制性?强积金|ERMC|employer\s+mandatory\s+MPF)\s*[:：=]?\s*(?:HKD|HK\$|\$)?\s*([\d,]{3,9}(?:\.\d{1,2})?)", re.IGNORECASE)
LEAVE_RE = re.compile(r"(?:未休年假|剩餘年假|剩余年假|unused\s+annual\s+leave)\s*[:：=]?\s*(\d+(?:\.\d)?)\s*(?:天|日|days?)", re.IGNORECASE)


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


def extract_fields_from_text(text: str) -> dict[str, Any]:
    """Deterministic structured field extraction from masked narrative or OCR text."""
    out: dict[str, Any] = {}
    for pat in WAGE_PATTERNS:
        m = pat.search(text)
        if m:
            val = _parse_money(m.group(1))
            if val and val >= 1000:
                out["monthly_wage"] = val
                break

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

    if re.search(r"(?:口头辞退|口頭辭退|裁员|裁員|redundan|layoff|公司辞退|解雇|解僱)", text, re.IGNORECASE):
        out["termination_signal"] = "employer_initiated"
    elif re.search(r"(?:个人原因辞职|自愿离职|自願離職|voluntary\s+resignation)", text, re.IGNORECASE):
        out["termination_signal"] = "employee_resigned"

    return out


FIELD_LABELS = {
    "monthly_wage": "月薪基数 (Monthly Wage)",
    "hire_date": "入职日期 (Commencement Date)",
    "termination_date": "离职/终止日期 (Termination Date)",
    "employer_mandatory_mpf_hkd": "雇主强制MPF累算权益 (ERMC)",
    "unused_annual_leave_days": "未休年假天数 (Unused Annual Leave)",
    "termination_signal": "解除/离职性质 (Termination Reason)",
}


def reconcile_documents_and_narrative(
    masked_story: str,
    documents: list[EvidenceDocument],
    vault: EphemeralPrivacyVault,
    confirmed_overrides: dict[str, Any],
    base_fields: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[PendingConflict]]:
    """Parse uploaded documents (safely masked via vault) and detect cross-doc contradictions.

    Rules:
    1. Every document text is sanitized & PII-masked before parsing (prevents indirect injection).
    2. If a document field conflicts with the narrative or another document AND is NOT in
       `confirmed_overrides`, it is quarantined as a `PendingConflict` (`cross_doc_conflict`).
    3. If a document introduces a new numeric/date reading absent from the narrative AND not
       explicitly confirmed, it is quarantined as `unconfirmed_ocr` (HITL Gate).
    """
    narrative_fields = dict(base_fields or {})
    parsed_story = extract_fields_from_text(masked_story)
    for k, v in parsed_story.items():
        if k not in narrative_fields or narrative_fields[k] is None:
            narrative_fields[k] = v

    doc_readings: list[tuple[str, dict[str, Any]]] = []
    for doc in documents:
        masked_doc_txt = vault.sanitize_and_mask(doc.raw_text)
        extracted = dict(doc.extracted_fields)
        auto = extract_fields_from_text(masked_doc_txt)
        for k, v in auto.items():
            extracted.setdefault(k, v)
        doc_readings.append((f"{doc.doc_type}:{doc.filename}", extracted))

    pending: list[PendingConflict] = []
    merged = dict(narrative_fields)

    for source_label, reading in doc_readings:
        for k, doc_val in reading.items():
            if doc_val is None:
                continue
            # If user already confirmed this key, accept confirmed override cleanly
            if k in confirmed_overrides:
                merged[k] = confirmed_overrides[k]
                continue

            base_val = merged.get(k)
            if base_val is None:
                pending.append(PendingConflict(
                    field_key=k,
                    field_label=FIELD_LABELS.get(k, k),
                    narrative_value=None,
                    document_value=doc_val,
                    document_source=source_label,
                    confidence=0.92,
                    reason="unconfirmed_ocr",
                    resolution_hint=f"凭证 [{source_label}] 抽取到 {FIELD_LABELS.get(k, k)} = {doc_val}，请确认无误后纳入精算。",
                ))
            elif base_val != doc_val:
                # Numeric tolerance check (avoid noise like 28000 vs 28000.0)
                if isinstance(base_val, (int, float)) and isinstance(doc_val, (int, float)):
                    if abs(float(base_val) - float(doc_val)) < 0.01:
                        continue
                pending.append(PendingConflict(
                    field_key=k,
                    field_label=FIELD_LABELS.get(k, k),
                    narrative_value=base_val,
                    document_value=doc_val,
                    document_source=source_label,
                    confidence=0.95,
                    reason="cross_doc_conflict",
                    resolution_hint=(
                        f"跨文档数值/事实矛盾：已有陈述/前序凭证为 {base_val}，而 [{source_label}] 显示 {doc_val}。"
                        "系统绝不擅自择一，请人工核对并勾选确认最终采信值。"
                    ),
                ))

    # Apply any confirmed overrides directly
    for k, v in confirmed_overrides.items():
        merged[k] = v

    return merged, pending
