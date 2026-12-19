"""Build a private case pack on demand and return it without retaining the ZIP."""
import csv
import io
import math
import re
import zipfile

from docx import Document

from . import action_desk
from .docx_exporter import build_missing_evidence_checklist_docx
from .worker_guidance import ACTIONS, choose_action


def build_kit(case, lang):
    idx = {"zh-CN": 0, "zh-HK": 1, "en": 2}.get(lang, 0)

    def tr(cn, hk, en):
        return (cn, hk, en)[idx]

    rows = case.get("monthly_paychecks") or {}
    departure = case.get("last_departure_check")
    contract = case.get("last_contract_check")
    if not (rows or departure or contract):
        raise ValueError("empty")
    if (case.get("active_conflicts") or case.get("human_review_hold") or case.get("pending_task")
            or case.get("last_response_status") in {"needs_confirmation", "needs_human_legal_review",
                                                    "needs_region_confirmation", "confirmation_withdrawn"}
            or any(x.get("field_conflicts") for x in rows.values())):
        raise ValueError("pending")
    report = Document()
    report.add_heading(tr("我的沟通准备单", "我的溝通準備清單", "My conversation planner"), 0)
    if case.get("is_sample_demo"):
        report.add_paragraph(tr("示例案卷", "示例個案", "Sample case"))
    report.add_paragraph(tr("请核对原始记录后再发送。以下为沟通草稿，不能替代核算结果。",
                            "請核對原始紀錄後再發送。以下為溝通草稿，不能代替核算結果。",
                            "Check the source records before sending. These drafts are separate from the calculation."))
    tasks = {}
    data = io.StringIO(newline="")
    writer = csv.writer(data)
    writer.writerow(tr("工资期,币种,合同底薪,工资单底薪,应发,实发,扣款,报销,实发较上月变化,待核对",
                       "糧期,貨幣,合約底薪,糧單底薪,應發,實收,扣款,報銷,實收按月變動,待核對",
                       "Month,Currency,Agreed base,Payslip base,Gross,Net,Deductions,Expenses,Net change,Review").split(","))
    prev = None
    for month, entry in sorted(rows.items()):
        if not re.fullmatch(r"\d{4}-(?:0[1-9]|1[012])", month):
            continue
        values = []
        for k in ("contract_basic_salary", "payslip_basic_salary", "gross_pay", "net_pay", "deductions", "reimbursements"):
            raw = (entry.get("components", {}).get(k) or {}).get("value")
            values.append(raw if type(raw) in (int, float) and math.isfinite(raw) else None)
        currency = "HKD" if entry.get("jurisdiction") == "HK" else "CNY"
        serial = int(month[:4]) * 12 + int(month[5:])
        net = values[3]
        diff = None
        if prev and prev[0] == serial - 1 and prev[1] == currency and None not in (prev[2], net):
            diff = round(net - prev[2], 2)
        prev = (serial, currency, net)
        action = choose_action("paycheck_check", entry, [], "")
        writer.writerow([month, currency, *values, diff, ACTIONS[action][idx][0]])
        tasks.setdefault(action, []).append(month)
    if contract:
        tasks["contract"] = []
    if departure:
        tasks[choose_action("departure_rights", departure, case.get("facts", {}), "")] = []
    for task, periods in tasks.items():
        title, evidence, draft = ACTIONS[task][idx]
        report.add_heading(title, 1)
        if periods:
            report.add_paragraph(", ".join(periods))
        report.add_paragraph(evidence, "List Bullet")
        report.add_paragraph(draft)
    report.add_heading(tr("跟进记录", "跟進紀錄", "Follow-up log"), 1)
    table = report.add_table(rows=5, cols=4)
    table.style = "Table Grid"
    for cell, label in zip(table.rows[0].cells, tr("日期 事项 对方回复 待补材料", "日期 事項 對方回覆 待補文件",
                                                   "Date Topic Reply Evidence").split()):
        cell.text = label
    raw, pack = io.BytesIO(), io.BytesIO()
    report.save(raw)
    with zipfile.ZipFile(pack, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("01-evidence.docx", build_missing_evidence_checklist_docx(case, ui_lang=lang))
        z.writestr("02-HR-drafts.docx", raw.getvalue())
        if rows:
            z.writestr("03-monthly-pay.csv", data.getvalue().encode("utf-8-sig"))
        if action_desk.eligible(departure):
            z.writestr("04-exit-plan.docx", action_desk.render(case, lang or "zh-CN"))
    return pack.getvalue()
