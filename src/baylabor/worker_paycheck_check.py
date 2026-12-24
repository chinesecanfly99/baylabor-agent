"""P0-04: Personal Monthly Paycheck Health Check & Honest Document Extraction (v3.1).

Upgrades per 07 Sec. 03 & 08 Item 2:
- Same-dossier, same-month field merging by provenance: form input (`contract_basic=8000`) + subsequent
  payslip upload (`payslip_basic=7500`) merge seamlessly in EITHER upload order! If the SAME field has
  two conflicting values, flag explicit conflict requiring user confirmation.
- Missing wage_period (`None`) asks the user instead of silently fabricating `2026-04`.
- Explicit 3-state attendance (`unknown` / `full_attendance` / `has_absence`) and written adjustment
  (`unknown` / `none` / `has_proof`) cleanly distinguish "不清楚" vs "无凭证/全勤" vs "有凭证".
- Adjacent vs Non-Adjacent Month comparison: ONLY labels "对比上月" when exact month delta == 1;
  otherwise labels "对比上次记录（非相邻月份：YYYY-MM → YYYY-MM）".
- Uses working session layer (`get_working_dossier` / `save_dossier_state`) so export stays synced.
"""
from __future__ import annotations

import calendar
import copy
from pathlib import Path
import re
from datetime import date
from typing import Any

from .contract_redliner import parse_uploaded_file_bytes
from .hk_calc import evaluate_continuous_contract, evaluate_smw
from .privacy_vault import EphemeralPrivacyVault
from .roster_radar import add_one_calendar_month
from .worker_archive import get_working_dossier, save_dossier_state
from .worker_schemas import PaycheckEntryInput

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".heic")


def format_extracted_doc_as_packet(
    filename: str,
    raw_text: str,
    *,
    source_tag: str = "S1",
    max_lines: int = 80,
) -> dict[str, Any]:
    """Convert extracted PDF/DOCX/TXT/OCR text into a PII-masked, line-numbered 【S1】 packet.

    Enables exact `S1 第X行` evidence traceability for downstream neuro-symbolic analysis
    without ever exposing raw sensitive PII (IDs, phone numbers, bank accounts, addresses).
    """
    vault = EphemeralPrivacyVault()
    masked = vault.sanitize_and_mask(raw_text or "")
    raw_lines = [ln.strip() for ln in masked.splitlines() if ln.strip()]
    numbered: list[str] = []
    for ln in raw_lines:
        if len(numbered) >= max_lines:
            break
        # Split overly long OCR paragraphs at Chinese/English sentence boundaries for cleaner line citations
        if len(ln) > 180:
            parts = [p.strip() for p in re.split(r"(?<=[。！？；;])\s*", ln) if p.strip()]
        else:
            parts = [ln]
        for part in parts:
            if len(numbered) >= max_lines:
                break
            numbered.append(f"{source_tag} 第{len(numbered) + 1}行：{part}")
    safe_name = Path(filename or "document.txt").name if "/" in (filename or "") or "\\" in (filename or "") else (filename or "document.txt")
    header = f"【{source_tag}】{safe_name}"
    packet_text = header + ("\n" + "\n".join(numbered) if numbered else "")
    return {
        "source_tag": source_tag,
        "filename": safe_name,
        "line_count": len(numbered),
        "pii_redacted_count": sum(vault.counters.values()),
        "packet_text": packet_text,
    }


def extract_personal_document_honestly(filename: str, content_bytes: bytes) -> dict[str, Any]:
    """Extract text from .txt/.docx/text-PDF; NEVER pretend to read images or scanned PDFs!"""
    low = (filename or "").lower()
    if low.endswith(IMAGE_EXTENSIONS):
        return {
            "extraction_status": "unreadable_image_or_scan",
            "filename": filename,
            "extracted_text": "",
            "masked_preview": "",
            "pii_redacted_count": 0,
            "message": (
                f"当前本地版本尚未接入真实图片 OCR/视觉识别能力，因此无法读取图片文件《{filename}》。"
                "系统绝不假装已读取截图——请直接粘贴文字、上传带文字层的 PDF / DOCX / TXT，或在下方手动补录关键数字。"
            ),
        }
    if not (low.endswith(".txt") or low.endswith(".docx") or low.endswith(".pdf") or low.endswith(".csv")):
        return {
            "extraction_status": "unsupported_format",
            "filename": filename,
            "extracted_text": "",
            "masked_preview": "",
            "pii_redacted_count": 0,
            "message": f"暂不支持解析《{filename}》，请上传 .txt / .docx / 带文字层的 .pdf（或手动粘贴文本）。",
        }

    try:
        text = parse_uploaded_file_bytes(filename, content_bytes).strip()
    except Exception:
        text = ""
    if len(text) < 8:
        return {
            "extraction_status": "unreadable_image_or_scan",
            "filename": filename,
            "extracted_text": "",
            "masked_preview": "",
            "pii_redacted_count": 0,
            "message": (
                f"文件《{filename}》未能提取到有效文字层（可能为纯图片扫描件 PDF 或空白文档）。"
                "系统不会猜测扫描件内容，请改用可复制文字版文档，或直接粘贴关键条款/数字手动补录。"
            ),
        }

    vault = EphemeralPrivacyVault()
    masked = vault.sanitize_and_mask(text)
    packet = format_extracted_doc_as_packet(filename, text[:20000], source_tag="S1")
    return {
        "extraction_status": "extracted",
        "filename": filename,
        "extracted_text": text[:20000],
        "masked_preview": masked[:300],
        "pii_redacted_count": sum(vault.counters.values()),
        "evidence_packet": packet,
        "message": f"已从《{filename}》提取 {len(text)} 字文字内容（本地脱敏 {sum(vault.counters.values())} 项隐私，已编号 {packet['line_count']} 行证据）。",
    }


def _extract_payslip_components_from_text(text: str) -> dict[str, float | None]:
    """Parse structured payslip components cleanly without confusing reimbursements with wages."""
    def _num(pat: str) -> float | None:
        m = re.search(pat, text, re.IGNORECASE)
        if not m:
            return None
        try:
            return round(float(m.group(1).replace(",", "")), 2)
        except ValueError:
            return None

    # Canonicalise field labels in a transient copy only. Keep contractual
    # pay separate so it cannot populate the payslip column by itself.
    text = re.sub(r"\b(?:contract(?:ual)?|agreed)\s*[:\-]?\s*(?:basic|base)\s+(?:pay|salary|wage)\b|合約(?:訂明|列明)?(?:底薪|基本工資|基本薪金)", "合約基本薪金", text, flags=re.I)
    text = re.sub(r"\b(?:basic|base)\s+(?:pay|salary|wage)\b", "基本薪金", text, flags=re.I)
    text = re.sub(r"(?<=薪金)\s+(?:is|was)\s+", " ", text, flags=re.I)
    text = re.sub(r"\b(?:pay\s*slip|pay stub)\b|糧單", "payslip", text, flags=re.I)
    text = re.sub(r"(?:港幣|港元|人民幣|HK\$|\$)\s*(?=\d)", "", text, flags=re.I)
    explicit_payslip_basic = _num(r"(?:工资单|工資單|工资条|工資條|薪资单|粮单|payslip).{0,6}?(?:基本工资|基本工資|基本薪金|底薪)\s*[:：=]?\s*(?:HKD|HK\$|RMB|CNY|¥|￥)?\s*([\d,]+(?:\.\d{1,2})?)")
    fallback_payslip_basic = _num(r"(?<!合同)(?<!合約)(?:基本工资|基本工資|基本薪金|底薪)\s*[:：=]?\s*(?:HKD|HK\$|RMB|CNY|¥|￥)?\s*([\d,]+(?:\.\d{1,2})?)")
    return {
        "contract_basic_salary": _num(r"(?:合同.{0,6}?基本工资|合同底薪|合同月薪|合約基本薪金)\s*[:：=]?\s*(?:HKD|HK\$|RMB|CNY|¥|￥)?\s*([\d,]+(?:\.\d{1,2})?)"),
        "payslip_basic_salary": explicit_payslip_basic if explicit_payslip_basic is not None else fallback_payslip_basic,
        "gross_pay": _num(r"(?:應發薪金|應付薪金|应发合计|應發合計|应发工资|應發工資|应发|應發|gross\s*pay)\s*[:：=]?\s*(?:HKD|HK\$|RMB|CNY|¥|￥)?\s*([\d,]+(?:\.\d{1,2})?)"),
        "net_pay": _num(r"(?:實發薪金|實收薪金|實收|实发工资|實發工資|实发金额|實發金額|实发|實發|到手|net\s*pay)\s*[:：=]?\s*(?:HKD|HK\$|RMB|CNY|¥|￥)?\s*([\d,]+(?:\.\d{1,2})?)"),
        "allowances": _num(r"(?:津贴|津貼|补贴|補貼|allowances?)\s*[:：=]?\s*(?:HKD|HK\$|RMB|CNY|¥|￥)?\s*([\d,]+(?:\.\d{1,2})?)"),
        "reimbursements": _num(r"(?:报销|報銷|实报实销|實報實銷|reimbursements?)\s*[:：=]?\s*(?:HKD|HK\$|RMB|CNY|¥|￥)?\s*([\d,]+(?:\.\d{1,2})?)"),
        "deductions": _num(r"(?:扣款合计|扣款|扣除|扣減|deductions?)\s*[:：=]?\s*(?:HKD|HK\$|RMB|CNY|¥|￥)?\s*([\d,]+(?:\.\d{1,2})?)"),
        "hours_worked": _num(r"(?:总工时|總工時|工作时数|工作時數|總工作時數|total\s+hours|hours\s+worked)\s*[:：=]?\s*(\d+(?:\.\d+)?)\s*(?:小时|小時|h|hrs)?"),
    }


def _period_end_date(wage_period: str) -> date:
    parts = (wage_period or "").split("-")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        raise ValueError(f"无效工资期格式：{wage_period!r}，请使用 YYYY-MM（01–12 月）。")
    y, m = int(parts[0]), int(parts[1])
    if not (1 <= m <= 12):
        raise ValueError(f"工资期月份超出范围（{wage_period!r}），请填写 01 至 12 月。")
    return date(y, m, calendar.monthrange(y, m)[1])


def _extract_explicit_periods(text: str) -> list[str]:
    """Extract explicit YYYY-MM period mentions (e.g., '2026-10', '2026年10月') without matching full YYYY-MM-DD dates."""
    found: list[str] = []
    for m in re.finditer(r"(?<!\d)(20\d{2})-(0[1-9]|1[0-2])(?![-\d])", text or ""):
        p = f"{m.group(1)}-{m.group(2)}"
        if p not in found:
            found.append(p)
    for m in re.finditer(r"(?<!\d)(20\d{2})年(0?[1-9]|1[0-2])月(?![\d日号])", text or ""):
        p = f"{m.group(1)}-{int(m.group(2)):02d}"
        if p not in found:
            found.append(p)
    return found


def _month_delta(prev_period: str, cur_period: str) -> int:
    y1, m1 = [int(x) for x in prev_period.split("-")]
    y2, m2 = [int(x) for x in cur_period.split("-")]
    return (y2 * 12 + m2) - (y1 * 12 + m1)


def run_personal_paycheck_check(inp: PaycheckEntryInput, save_to_archive: bool = True) -> dict[str, Any]:
    """Run monthly paycheck check with same-month provenance merging, period mismatch guard,
    persistent conflict locking, attendance preservation & same-region cross-month diff (v3.2)."""
    dossier = get_working_dossier(inp.dossier_id)
    juris = inp.jurisdiction if inp.jurisdiction in ("HK", "PRC") else dossier.get("jurisdiction", "UNSET")
    city = inp.city or dossier.get("city")
    currency = "HKD" if juris == "HK" else ("CNY" if juris == "PRC" else "UNSET")

    vault = EphemeralPrivacyVault()
    pii_cnt = 0
    extracted_doc: dict[str, float | None] = {}
    detected_period: str | None = inp.wage_period
    doc_periods: list[str] = []
    if inp.raw_document_text:
        masked_doc = vault.sanitize_and_mask(inp.raw_document_text)
        pii_cnt += sum(vault.counters.values())
        extracted_doc = _extract_payslip_components_from_text(masked_doc)
        doc_periods = _extract_explicit_periods(f"{inp.filename or ''} {masked_doc}")
        if not detected_period and doc_periods:
            detected_period = doc_periods[0]
    if inp.absence_or_adjustment_note:
        vault.sanitize_and_mask(inp.absence_or_adjustment_note)
        pii_cnt = sum(vault.counters.values())

    # Guard B14: If user selected a wage_period (e.g. 2026-11) but uploaded file/text explicitly marks a DIFFERENT period (e.g. 2026-10),
    # NEVER silently archive October's payslip into November! Ask user to confirm earned period vs payout month first.
    confirmed_wp = inp.confirmed_overrides.get("wage_period")
    if confirmed_wp and re.match(r"^\d{4}-(0[1-9]|1[0-2])$", str(confirmed_wp)):
        detected_period = str(confirmed_wp)
    elif inp.wage_period and doc_periods and inp.wage_period not in doc_periods:
        doc_p = doc_periods[0]
        mismatch_hint = (
            f"页面所选工资期为 {inp.wage_period}，但上传文件《{inp.filename or '工资单'}》明确注明为 {doc_p}。"
            f"系统不会将 {doc_p} 工资单静默归入 {inp.wage_period}，请先确认这份工资单的「工资所属期」应归入 {doc_p}，还是确属 {inp.wage_period}（如发薪月与所属月不同）。"
        )
        return {
            "check_type": "personal_paycheck_check",
            "dossier_id": inp.dossier_id,
            "wage_period": None,
            "selected_wage_period": inp.wage_period,
            "detected_document_period": doc_p,
            "jurisdiction": juris,
            "city": city if juris == "PRC" else None,
            "currency": currency,
            "is_sample_demo": inp.use_sample,
            "pii_redacted_count": pii_cnt,
            "overall_status": "待补资料",
            "components": {},
            "field_conflicts": [{
                "field_key": "wage_period",
                "field_label": "工资期（月份）",
                "existing_value": inp.wage_period,
                "existing_source": "selected_period",
                "uploaded_value": doc_p,
                "uploaded_source": f"uploaded_document:{inp.filename or 'file'}",
                "hint": mismatch_hint,
            }],
            "checks": [{
                "code": "WAGE_PERIOD_MISMATCH",
                "title": f"工资期月份不一致（所选 {inp.wage_period} vs 文件注明 {doc_p}）— 暂未归档",
                "status": "待补资料",
                "detail": mismatch_hint,
            }],
            "month_over_month_diff": None,
            "hk_continuous_check": None,
            "hk_smw_check": None,
            "missing_items": [f"确认本份工资单的归属工资期（{doc_p} 还是 {inp.wage_period}）"],
            "next_questions": [f"上传文件注明为 {doc_p}，而当前所选月份为 {inp.wage_period}：请确认应按「{doc_p}」归档（工资所属期），还是确属「{inp.wage_period}」？"],
            "next_steps": [f"如属 {doc_p} 工资（仅在 {inp.wage_period} 发放），请先将工资期改为 {doc_p} 后重新归档；如确属 {inp.wage_period}，请显式确认后保存。"],
            "can_export_formal_report": False,
        }

    # Guard B13: Validate period cleanly so malformed month never causes HTTP 500
    if detected_period and not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", detected_period):
        detected_period = None

    # If wage_period is STILL missing -> ask user honestly instead of fabricating "2026-04"! (07 Sec. 03 + 08 Item 2)
    if not detected_period:
        return {
            "check_type": "personal_paycheck_check",
            "dossier_id": inp.dossier_id,
            "wage_period": None,
            "jurisdiction": juris,
            "city": city if juris == "PRC" else None,
            "currency": currency,
            "is_sample_demo": inp.use_sample,
            "pii_redacted_count": pii_cnt,
            "overall_status": "待补资料",
            "components": {},
            "field_conflicts": [],
            "checks": [{
                "code": "MISSING_WAGE_PERIOD",
                "title": "缺少工资期（YYYY-MM）— 请先确认后再归档与跨月对比",
                "status": "待补资料",
                "detail": "系统不会擅自将未标明月份的工资单归入固定月份，请先选择或填写本条记录对应的工资期（例如 2026-10 或 2026-11）。",
            }],
            "month_over_month_diff": None,
            "hk_continuous_check": None,
            "hk_smw_check": None,
            "missing_items": ["本工资单对应的工资期（YYYY-MM）"],
            "next_questions": ["请问这份工资单或记录对应哪一个工资期（YYYY-MM，如 2026-11）？"],
        }

    existing_months = dossier.get("monthly_paychecks") or {}
    prior_same_month = existing_months.get(detected_period) or {}
    # Only reuse prior same-month data if it belongs to the same jurisdiction/currency (B09!)
    if prior_same_month and prior_same_month.get("jurisdiction") not in (None, "UNSET", juris):
        prior_same_month = {}
    prior_same_comp = prior_same_month.get("components") or {}
    prior_conflicts_by_key = {
        fc["field_key"]: copy.deepcopy(fc)
        for fc in (prior_same_month.get("field_conflicts") or [])
        if isinstance(fc, dict) and fc.get("field_key")
    }

    # Merge same-dossier same-month fields cleanly by provenance (supports BOTH form->upload and upload->form!)
    # Unresolved field_conflicts PERSIST across partial updates (B08) & unconfirmed full-form resubmits (J10)
    # until explicitly resolved via `confirmed_overrides` (J11)!
    field_conflicts: list[dict[str, Any]] = []
    explicit_map = {
        "contract_basic_salary": inp.contract_basic_salary,
        "payslip_basic_salary": inp.payslip_basic_salary,
        "gross_pay": inp.gross_pay,
        "net_pay": inp.net_pay,
        "allowances": inp.allowances,
        "reimbursements": inp.reimbursements,
        "deductions": inp.deductions,
        "hours_worked": inp.hours_worked,
    }
    labels = {
        "contract_basic_salary": "合同约定基本工资",
        "payslip_basic_salary": "工资单列示基本工资",
        "gross_pay": "应发合计",
        "net_pay": "实发到手",
        "allowances": "津贴/补贴",
        "reimbursements": "报销款（非工资项）",
        "deductions": "扣款（社保/MPF/个税/缺勤等）",
        "hours_worked": "工资期总工时",
    }

    components: dict[str, dict[str, Any]] = {}
    for fk, lbl in labels.items():
        ov_val = inp.confirmed_overrides.get(fk)
        if ov_val not in (None, ""):
            prior_conflicts_by_key.pop(fk, None)
            components[fk] = {"value": round(float(ov_val), 2), "source": "confirmed_by_user", "label": lbl}
            continue

        new_u = round(float(explicit_map[fk]), 2) if explicit_map[fk] is not None else None
        new_d = extracted_doc.get(fk)
        old_entry = prior_same_comp.get(fk) or {}
        old_v = old_entry.get("value")
        old_s = old_entry.get("source") or "missing"

        # If this field ALREADY has an unresolved conflict from an earlier turn, DO NOT silently clear it
        # when user only supplements another field (B08) or resubmits the form without explicit confirmation (J10)!
        if fk in prior_conflicts_by_key:
            fc = prior_conflicts_by_key[fk]
            if new_d is not None and abs(float(new_d) - float(fc["uploaded_value"])) >= 0.01 and abs(float(new_d) - float(fc["existing_value"])) >= 0.01:
                extra = list(fc.get("additional_candidates") or [])
                if new_d not in extra:
                    extra.append(new_d)
                fc["additional_candidates"] = extra
                fc["hint"] = (
                    f"同月（{detected_period}）「{lbl}」存在多个未确认读数（原值 {fc['existing_value']:,.2f}、先前凭证 {fc['uploaded_value']:,.2f}、新凭证 {new_d:,.2f}），"
                    "请明确选择最终采信口径。"
                )
            field_conflicts.append(fc)
            components[fk] = {
                "value": old_v,
                "source": old_s,
                "label": lbl,
                "conflict_candidate": fc["uploaded_value"],
                "conflict_unresolved": True,
            }
            continue

        # Determine incoming candidate & provenance
        # When BOTH form input & uploaded file arrive in the same request (e.g., UI sends unsaved form + upload),
        # compare them directly if they differ on the same field!
        if new_u is not None and new_d is not None and abs(float(new_u) - float(new_d)) >= 0.01:
            fc_new = {
                "field_key": fk,
                "field_label": lbl,
                "existing_value": new_u,
                "existing_source": "user_input",
                "uploaded_value": new_d,
                "uploaded_source": f"uploaded_document:{inp.filename or 'file'}",
                "hint": f"同月（{detected_period}）「{lbl}」表单填写为 {new_u:,.2f}，而上传文件读数为 {new_d:,.2f}，请明确选择采信哪一口径。",
            }
            field_conflicts.append(fc_new)
            components[fk] = {
                "value": new_u,
                "source": "user_input",
                "label": lbl,
                "conflict_candidate": new_d,
                "conflict_unresolved": True,
            }
            continue

        incoming_v = new_u if new_u is not None else new_d
        incoming_s = "user_input" if new_u is not None else (f"uploaded_document:{inp.filename or 'file'}" if new_d is not None else "missing")

        if incoming_v is not None and old_v is not None and abs(float(incoming_v) - float(old_v)) >= 0.01:
            # If user explicitly edited via form (and there was no prior unresolved conflict), treat as intentional update;
            # if uploaded doc conflicts with prior entry -> flag conflict!
            if new_u is not None:
                components[fk] = {"value": incoming_v, "source": "user_input", "label": lbl, "previous_value": old_v}
            else:
                fc_doc = {
                    "field_key": fk,
                    "field_label": lbl,
                    "existing_value": old_v,
                    "existing_source": old_s,
                    "uploaded_value": incoming_v,
                    "uploaded_source": incoming_s,
                    "hint": f"同月（{detected_period}）「{lbl}」原记录为 {old_v:,.2f}，新上传文件读数为 {incoming_v:,.2f}，请明确选择采信哪一口径。",
                }
                field_conflicts.append(fc_doc)
                components[fk] = {
                    "value": old_v,
                    "source": old_s,
                    "label": lbl,
                    "conflict_candidate": incoming_v,
                    "conflict_unresolved": True,
                }
        elif incoming_v is not None:
            components[fk] = {"value": incoming_v, "source": incoming_s, "label": lbl}
        elif old_v is not None:
            # Preserves earlier same-month field (e.g., contract_basic=8000 entered before uploading payslip 7500!)
            components[fk] = {"value": old_v, "source": old_s, "label": lbl}
        else:
            components[fk] = {"value": None, "source": "missing", "label": lbl}

    conflicted_keys = {fc["field_key"] for fc in field_conflicts}

    contract_basic = components["contract_basic_salary"]["value"]
    payslip_basic = components["payslip_basic_salary"]["value"]
    gross_pay = components["gross_pay"]["value"]
    net_pay = components["net_pay"]["value"]
    reimbursements = components["reimbursements"]["value"]
    deductions = components["deductions"]["value"]
    hours_worked = components["hours_worked"]["value"]

    # Normalize & PERSIST 3-state attendance & written adjustment across partial month updates (B15 fix!)
    prior_att = {} if inp.clear_attendance else (prior_same_month.get("attendance_record") or {})
    eff_attendance_status = (
        inp.attendance_status
        if inp.attendance_status is not None
        else prior_att.get("attendance_status")
    )
    if inp.absence_days is not None:
        eff_absence_days: float | None = inp.absence_days
    elif inp.attendance_status == "full_attendance":
        eff_absence_days = 0.0
    elif inp.attendance_status == "unknown":
        eff_absence_days = None
    else:
        eff_absence_days = prior_att.get("absence_days")

    if eff_attendance_status == "full_attendance" and eff_absence_days is None:
        eff_absence_days = 0.0

    eff_written_adj_status = (
        inp.written_adjustment_status
        if inp.written_adjustment_status is not None
        else prior_att.get("written_adjustment_status")
    )
    if inp.has_written_adjustment_proof is not None:
        eff_has_written_adj: bool | None = inp.has_written_adjustment_proof
    elif eff_written_adj_status == "has_proof":
        eff_has_written_adj = True
    elif eff_written_adj_status == "none":
        eff_has_written_adj = False
    elif eff_written_adj_status == "unknown":
        eff_has_written_adj = None
    else:
        eff_has_written_adj = prior_att.get("has_written_adjustment_proof")

    eff_note = (
        inp.absence_or_adjustment_note
        if inp.absence_or_adjustment_note is not None
        else prior_att.get("absence_or_adjustment_note")
    )
    attendance_record = {
        "absence_days": eff_absence_days,
        "attendance_status": eff_attendance_status,
        "has_written_adjustment_proof": eff_has_written_adj,
        "written_adjustment_status": eff_written_adj_status,
        "absence_or_adjustment_note": eff_note,
    }

    checks: list[dict[str, Any]] = []
    missing_items: list[str] = []
    followups: list[str] = []

    if field_conflicts:
        for fc in field_conflicts:
            checks.append({
                "code": "PAYCHECK_FIELD_CONFLICT",
                "title": f"同月字段冲突：{fc['field_label']}（{fc['existing_value']:,.2f} vs {fc['uploaded_value']:,.2f}）",
                "status": "待补资料",
                "detail": fc["hint"],
            })
            followups.append(fc["hint"])

    if juris == "UNSET":
        missing_items.append("适用地区（香港或中国内地及具体城市）")
        followups.append("请先在页面顶部选择您的工作地区（香港或内地及城市），系统才能按对应法定口径核对工资单。")

    # --- Check 1: Contract basic salary vs Payslip basic salary difference (NEVER jump to "欠薪" & NEVER verify a conflicted field — B07!) ---
    if (
        contract_basic is not None
        and payslip_basic is not None
        and "contract_basic_salary" not in conflicted_keys
        and "payslip_basic_salary" not in conflicted_keys
    ):
        diff = round(contract_basic - payslip_basic, 2)
        if abs(diff) >= 0.01:
            if diff > 0:
                if eff_has_written_adj is True:
                    checks.append({
                        "code": "BASIC_SALARY_DIFF_EXPLAINED_ADJUSTMENT",
                        "title": f"基本工资差额 {diff:,.2f}（已提供书面调薪凭证）",
                        "status": "已核实",
                        "detail": (
                            f"合同基本工资 {contract_basic:,.2f} 与工资单基本工资 {payslip_basic:,.2f} 相差 {diff:,.2f}；"
                            "因您已确认存在双方签署的书面调薪/降薪协议，当前不直接认定为无故欠薪，请核对新协议生效日期是否与本工资期一致。"
                        ),
                    })
                elif eff_absence_days is not None and eff_absence_days > 0:
                    # Single-step rounding (8000 / 21.75 * 1.5 = 551.72 consistently across app, report & script!)
                    est_ded = (
                        round((contract_basic / 21.75) * eff_absence_days, 2)
                        if juris == "PRC"
                        else round((contract_basic * 12.0 / 365.0) * eff_absence_days, 2)
                    )
                    if est_ded > diff + 0.005:
                        excess = round(est_ded - diff, 2)
                        checks.append({
                            "code": "BASIC_SALARY_DIFF_ABSENCE_RECHECKED",
                            "pay_gap": diff, "absence_days": eff_absence_days, "estimated_deduction": est_ded,
                            "title": f"基本工资差额 {diff:,.2f}（结合 {eff_absence_days:g} 天缺勤重核：按该假设计算折减约 {est_ded:,.2f}，比实际差额多 {excess:,.2f}）",
                            "status": "条件性估算",
                            "detail": (
                                f"基本工资少了 {diff:,.2f}；按{'21.75 计薪日' if juris == 'PRC' else '年化日薪'}结合 {eff_absence_days:g} 天缺勤/无薪假估算折减约 {est_ded:,.2f}，"
                                f"比实际差额多出 {excess:,.2f}（说明本次少发幅度低于按全额无薪假折算的金额）。请核对请假性质（事假/带薪病假/年假）及公司具体折算方式。"
                            ),
                        })
                    else:
                        unexplained = round(max(0.0, diff - est_ded), 2)
                        checks.append({
                            "code": "BASIC_SALARY_DIFF_ABSENCE_RECHECKED",
                            "pay_gap": diff, "absence_days": eff_absence_days, "estimated_deduction": est_ded,
                            "title": f"基本工资差额 {diff:,.2f}（结合 {eff_absence_days:g} 天缺勤重核：可解释约 {est_ded:,.2f}，尚有 {unexplained:,.2f} 待核）",
                            "status": "条件性估算",
                            "detail": (
                                f"总差额 {diff:,.2f} 中，按{'21.75 计薪日' if juris == 'PRC' else '年化日薪'}结合 {eff_absence_days:g} 天缺勤/无薪假估算可解释约 {est_ded:,.2f}，"
                                f"尚有约 {unexplained:,.2f} 需结合公司考勤折算口径及是否属带薪病假/年假进一步核对，再决定是否向 HR 索要核算明细。"
                            ),
                        })
                elif eff_absence_days == 0 and eff_has_written_adj is False:
                    checks.append({
                        "code": "BASIC_SALARY_DIFF_SUSPECTED_SHORTPAY",
                        "title": f"基本工资差额 {diff:,.2f} — 全勤且确认无书面调薪（重点待向 HR 核清）",
                        "status": "条件性估算",
                        "detail": (
                            f"您已确认本工资期全勤（0 天缺勤）且不存在书面调薪协议，但工资单基本工资仍比合同少 {diff:,.2f}。"
                            "该差额存在明显单方少发嫌疑，建议保留考勤与合同原件，先书面礼貌向 HR 要求说明核算明细并确认补发安排。"
                        ),
                    })
                else:
                    checks.append({
                        "code": "BASIC_SALARY_DIFF_PENDING",
                        "title": f"发现基本工资差额 {diff:,.2f} — 标为「待核实」（不直接判定欠薪）",
                        "status": "待补资料",
                        "detail": (
                            f"合同约定基本工资为 {contract_basic:,.2f}，工资单列示基本工资为 {payslip_basic:,.2f}，存在 {diff:,.2f} 差额。"
                            "单凭数字差额不能直接判定为违法欠薪：可能源于本工资期缺勤/无薪假、首末月按日折算、工资结构拆分或书面调薪。"
                        ),
                    })
                    missing_items.extend(["本工资期考勤与缺勤/无薪假记录", "是否属入职/离职首末月折算", "是否存在双方签署的书面调薪凭证"])
                    followups.append(
                        f"关于基本工资相差 {diff:,.2f}：本工资期（{detected_period}）您是全勤、还是有缺勤天数，以及是否有书面调薪凭证？补充后我将重新判断。"
                    )
            else:
                checks.append({
                    "code": "BASIC_SALARY_HIGHER",
                    "title": f"工资单基本工资高于原合同 {abs(diff):,.2f}",
                    "status": "已核实",
                    "detail": f"工资单基本工资 {payslip_basic:,.2f} 高于合同基数 {contract_basic:,.2f}，请留存书面调薪通知以便后续作为计算基数凭证。",
                })
        else:
            checks.append({
                "code": "BASIC_SALARY_MATCH",
                "title": f"基本工资与合同一致（{payslip_basic:,.2f}）",
                "status": "已核实",
                "detail": "工资单基本工资与合同约定一致。",
            })
    elif payslip_basic is not None and contract_basic is None:
        missing_items.append("合同约定基本工资（用于核对工资单是否短发）")
        followups.append("您已录入工资单基本工资，建议同步补充「合同约定基本工资」以自动比对差额。")

    # --- Check 2: Reimbursements separation & Gross vs Net sanity ---
    if reimbursements is not None and reimbursements > 0:
        checks.append({
            "code": "REIMBURSEMENT_SEPARATED",
            "title": f"已将报销款 {reimbursements:,.2f} 与工资基数严格隔离",
            "status": "已核实",
            "detail": "实报实销费用不属于法定工资，已从最低工资、平均工资与离职补偿核算基数中剔除，避免高估或低估。",
        })

    if gross_pay is not None and net_pay is not None and net_pay > gross_pay + (reimbursements or 0.0) + 0.01:
        checks.append({
            "code": "NET_EXCEEDS_GROSS",
            "title": "实发金额高于应发合计（含报销）— 口径待核实",
            "status": "待补资料",
            "detail": f"实发 {net_pay:,.2f} 高于应发 {gross_pay:,.2f}（另报销 {reimbursements or 0:,.2f}），可能包含漏列补贴或退税，请核对工资条明细。",
        })
    elif gross_pay is not None and net_pay is not None and deductions is None:
        implied_ded = round(max(0.0, gross_pay - net_pay), 2)
        if implied_ded > 0:
            checks.append({
                "code": "IMPLIED_DEDUCTION_CHECK",
                "title": f"应发与实发差额 {implied_ded:,.2f}（缺少扣款明细）",
                "status": "待补资料",
                "detail": f"应发 {gross_pay:,.2f} 减实发 {net_pay:,.2f} 为 {implied_ded:,.2f}，尚未填写社保/公积金/MPF/个税扣款明细，暂不判断是否存在异常扣薪。",
            })
            missing_items.append("工资单扣款分项明细（社保/公积金/MPF/个税/其他扣款）")

    # --- Check 3: Region-specific statutory rules ---
    period_dt = _period_end_date(detected_period)
    cont_res: dict[str, Any] | None = None
    smw_res: dict[str, Any] | None = None

    if juris == "HK":
        reckonable = gross_pay if gross_pay is not None else payslip_basic
        smw_res = evaluate_smw(
            hourly_wage_hkd=None,
            monthly_wage_hkd=reckonable,
            ref_date=period_dt,
            total_hours_worked=hours_worked,
            reckonable_wages_hkd=reckonable,
            non_working_pay_excluded=inp.non_working_pay_excluded,
        )
        checks.append({
            "code": "HK_SMW_CHECK",
            "title": f"香港最低工资核对（Cap.608 · 标准 HKD {smw_res['applicable_smw_hkd']:.1f}/时）",
            "status": "已核实" if smw_res["compliant"] is True else ("条件性估算" if smw_res["compliant"] is False else "待补资料"),
            "detail": smw_res["detail"],
        })
        if smw_res["missing_requirements"]:
            missing_items.extend(smw_res["missing_requirements"])

        if inp.weekly_hours:
            cont_res = evaluate_continuous_contract(
                inp.weekly_hours,
                period_dt,
                is_new_employment=inp.is_new_employment_468,
                prior_3w_hours=inp.prior_3w_hours_468,
            )
            checks.append({
                "code": "HK_468_CHECK",
                "title": f"香港连续性合约核对（{cont_res['rule_applied']}）",
                "status": "已核实" if cont_res["is_continuous"] is not None else "待补资料",
                "detail": cont_res["detail"] + " " + cont_res["benefit_eligibility_note"],
            })
            if cont_res.get("missing_history_questions"):
                missing_items.extend(cont_res["missing_history_questions"])
                followups.append(cont_res["missing_history_questions"][0])
        else:
            missing_items.append("如属香港兼职/排班用工，建议补充逐周工时以核对「468」连续性合约")

    elif juris == "PRC":
        if inp.employment_start_date:
            try:
                st_dt = date.fromisoformat(inp.employment_start_date)
                one_m = add_one_calendar_month(st_dt)
                c_st = (inp.contract_status or "missing_record").strip().lower()
                if c_st in ("signed", "已签"):
                    checks.append({
                        "code": "PRC_CONTRACT_SIGNED",
                        "title": "内地书面劳动合同核对：已签",
                        "status": "已核实",
                        "detail": f"用工日 {st_dt.isoformat()}，已留存书面合同（请同步核对社保缴纳明细）。",
                    })
                elif c_st in ("confirmed_unsigned", "未签", "确定未签"):
                    past = period_dt > one_m
                    checks.append({
                        "code": "PRC_CONTRACT_UNSIGNED",
                        "title": "内地书面劳动合同核对：未签（须按自然月与例外核查）",
                        "status": "条件性估算" if past else "待补资料",
                        "detail": (
                            f"按实际用工日 {st_dt.isoformat()} 起满一个自然月截止日为 {one_m.isoformat()}。"
                            + (
                                "当前工资期末已逾一个月，存在按月计算二倍工资的法定敞口（《实施条例》第六条、《司法解释（二）》第六、七条），但仍须核查是否存在不可抗力、本人故意/重大过失或非全日制例外。"
                                if past
                                else "当前仍在法定一个月宽限期内，请尽快向公司书面催签并保留记录。"
                            )
                        ),
                    })
                else:
                    checks.append({
                        "code": "PRC_CONTRACT_MISSING_RECORD",
                        "title": "内地书面劳动合同状态待核实",
                        "status": "待补资料",
                        "detail": f"按实际用工日 {st_dt.isoformat()} 起满一个自然月截止日为 {one_m.isoformat()}；请核实是否已签书面合同并留存原件，暂不宣告二倍工资赔付。",
                    })
            except ValueError:
                missing_items.append("有效用工日期（YYYY-MM-DD）")

    # --- Check 4: Continuous Cross-Month Diff (Strictly same jurisdiction & currency — B09; ONLY call "上月" if delta == 1!) ---
    prior_months = sorted(
        m for m, rec in existing_months.items()
        if m < detected_period
        and isinstance(rec, dict)
        and rec.get("jurisdiction") == juris
        and rec.get("currency") == currency
    )
    mom_diff: dict[str, Any] | None = None
    if prior_months:
        prev_period = prior_months[-1]
        is_adjacent = _month_delta(prev_period, detected_period) == 1
        comp_label = f"对比上月（{prev_period} → {detected_period}）" if is_adjacent else f"对比上次记录（非相邻月份：{prev_period} → {detected_period}）"
        prev_rec = existing_months[prev_period]
        prev_comp = prev_rec.get("components") or {}
        added_items: list[str] = []
        changed_items: list[str] = []
        pending_items_diff: list[str] = []

        for key in ("payslip_basic_salary", "gross_pay", "net_pay", "allowances", "reimbursements", "deductions", "hours_worked"):
            cur_v = components[key]["value"]
            pre_v = (prev_comp.get(key) or {}).get("value")
            lbl = components[key]["label"]
            if cur_v is not None and pre_v is None:
                added_items.append(f"新增记录「{lbl}」：{cur_v:,.2f}")
            elif cur_v is None and pre_v is not None:
                pending_items_diff.append(f"{prev_period} 有「{lbl}」（{pre_v:,.2f}），{detected_period} 未填写，请核实是否取消或漏填")
            elif cur_v is not None and pre_v is not None and abs(cur_v - pre_v) >= 0.01:
                delta = round(cur_v - pre_v, 2)
                sign = "+" if delta > 0 else ""
                changed_items.append(f"「{lbl}」由 {pre_v:,.2f} 变为 {cur_v:,.2f}（{sign}{delta:,.2f}）")
                if key in ("payslip_basic_salary", "allowances", "deductions") and delta < 0:
                    pending_items_diff.append(f"「{lbl}」较 {prev_period} 减少 {abs(delta):,.2f}，请核实原因（缺勤/津贴调整/扣款变化）")

        mom_diff = {
            "compared_with_period": prev_period,
            "current_period": detected_period,
            "is_adjacent_month": is_adjacent,
            "comparison_label": comp_label,
            "added_items": added_items,
            "changed_items": changed_items,
            "pending_verify_items": pending_items_diff,
            "summary": f"{comp_label}：变化 {len(changed_items)} 项、新增 {len(added_items)} 项、待核实 {len(pending_items_diff)} 项。",
        }

    overall_status = (
        "待补资料"
        if any(c["status"] == "待补资料" for c in checks) or not checks
        else ("条件性估算" if any(c["status"] == "条件性估算" for c in checks) else "已核实")
    )

    record = {
        "check_type": "personal_paycheck_check",
        "dossier_id": inp.dossier_id,
        "wage_period": detected_period,
        "jurisdiction": juris,
        "city": city if juris == "PRC" else None,
        "currency": currency,
        "is_sample_demo": bool(dossier.get("is_sample_demo") or inp.use_sample),
        "pii_redacted_count": pii_cnt,
        "overall_status": overall_status,
        "components": components,
        "attendance_record": attendance_record,
        "field_conflicts": field_conflicts,
        "checks": checks,
        "month_over_month_diff": mom_diff,
        "hk_continuous_check": cont_res,
        "hk_smw_check": smw_res,
        "missing_items": list(dict.fromkeys(missing_items)),
        "next_questions": followups[:2],
        "can_export_formal_report": overall_status != "待补资料" and not field_conflicts,
    }

    mp = dict(existing_months)
    mp[detected_period] = record
    updated = save_dossier_state(
        inp.dossier_id,
        {
            "jurisdiction": juris,
            "city": city if juris == "PRC" else None,
            "monthly_paychecks": mp,
            "last_response_status": "needs_confirmation" if field_conflicts else overall_status,
            "is_sample_demo": record["is_sample_demo"],
        },
        bump_version=True,
        persist_to_archive=save_to_archive,
    )
    record["dossier_version"] = updated["version"]
    return record
