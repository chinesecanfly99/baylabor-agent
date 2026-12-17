"""Executive-Grade Formatted Word (.docx) Exporter for BayLabor Guard v2.3.

Generates real commercial deliverables ready for CEO sign-off, HR filing, or tribunal prep:
  1. `build_approval_sheet_docx`: 1-Page Executive Boss Approval Sheet (Option A vs B + Gov Subsidy + Sign-off block)
  2. `build_termination_letter_docx`: Compliant Termination Notice Draft (HK Cap.57 s.25/31IA or PRC Labor Contract Law)
  3. `build_revised_contract_docx`: 2026 Compliant Revised Employment Contract with Audit Summary cover

Every exported Word document automatically embeds:
  - Policy Version & Trace ID audit metadata
  - Mandatory bilingual Legal Information & Non-Lawyer Disclaimer footer (protecting commercial compliance)
"""
from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


NAVY = RGBColor(0x0F, 0x17, 0x2A)
BLUE = RGBColor(0x1D, 0x4E, 0xD8)
TEAL = RGBColor(0x0F, 0x76, 0x6E)
ROSE = RGBColor(0xBE, 0x12, 0x3C)
MUTED = RGBColor(0x64, 0x74, 0x8B)
INK = RGBColor(0x1E, 0x29, 0x3B)


def _set_cell_bg(cell, hex_color: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _style_doc_base() -> docx.Document:
    d = docx.Document()
    for sec in d.sections:
        sec.top_margin = Inches(0.75)
        sec.bottom_margin = Inches(0.75)
        sec.left_margin = Inches(0.8)
        sec.right_margin = Inches(0.8)
    normal = d.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal.font.size = Pt(10)
    normal.font.color.rgb = INK
    return d


def _add_banner_title(d: docx.Document, title: str, subtitle: str) -> None:
    p = d.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(title)
    r.bold = True
    r.font.size = Pt(16)
    r.font.color.rgb = NAVY

    p2 = d.add_paragraph()
    p2.paragraph_format.space_after = Pt(8)
    r2 = p2.add_run(subtitle)
    r2.font.size = Pt(9.5)
    r2.font.color.rgb = MUTED


def _add_section_heading(d: docx.Document, text: str, color: RGBColor = BLUE) -> None:
    p = d.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(11.5)
    r.font.color.rgb = color


def _add_legal_disclaimer_footer(d: docx.Document, trace_id: str, policy_version: str) -> None:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    p = d.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(2)
    r_hd = p.add_run("【法定合规免责与审计声明 / Statutory Compliance & Non-Lawyer Disclaimer】\n")
    r_hd.bold = True
    r_hd.font.size = Pt(8.5)
    r_hd.font.color.rgb = MUTED

    r_bd = p.add_run(
        f"1. 本文件由 BayLabor Guard（湾劳智核）确定性精算内核基于已公开生效法条自动生成，仅供企业内部合规测算与文档起草参考，"
        f"不构成香港《法律执业者条例》或内地《律师法》项下之正式执业律师法律意见。\n"
        f"2. 涉及高管期权/RSU、工伤竞合、跨境双重雇佣或重大诉讼争议（约占 10% 复杂情形），请将本脱敏简报移交持牌劳动法律师复核签发。\n"
        f"3. 审计留痕：Trace ID = {trace_id}  |  生效政策口径 = {policy_version}  |  生成时间 = {now_str}  |  原始隐私已本地脱敏（Zero Raw PII）。"
    )
    r_bd.font.size = Pt(8.0)
    r_bd.font.color.rgb = MUTED


def _to_bytes(d: docx.Document) -> bytes:
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def build_approval_sheet_docx(analysis: dict[str, Any]) -> bytes:
    """Export a clean 1-page Executive Boss Compliance Approval Sheet (.docx)."""
    d = _style_doc_base()
    cur = analysis.get("currency", "HKD")
    juris = analysis.get("jurisdiction", "HK")
    audit = analysis.get("audit", {})
    trace_id = audit.get("trace_id", "N/A")
    pol_ver = audit.get("policy_version", "HK-CAP57-2026.2")
    hr = analysis.get("hr_decision") or {}

    _add_banner_title(
        d,
        "BayLabor Guard｜离职与用工合规老板决策审批单",
        f"Executive Pre-Dismissal Compliance Approval Sheet  |  适用法域：{juris}  |  币种：{cur}",
    )

    # Headline Risk Box
    p_hl = d.add_paragraph()
    r_hl = p_hl.add_run(f"体检结论：{hr.get('health_headline') or analysis.get('headline_summary', '合规测算完成')}")
    r_hl.bold = True
    r_hl.font.size = Pt(11)
    r_hl.font.color.rgb = ROSE if hr.get("health_level") == "RED" else TEAL

    # Option A vs Option B Comparison Table
    if hr.get("option_a_draft") and hr.get("option_b_compliant"):
        _add_section_heading(d, "一、老板财务对比：原草案风险 vs 合规省钱方案")
        a = hr["option_a_draft"]
        b = hr["option_b_compliant"]
        tbl = d.add_table(rows=4, cols=3)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.style = "Table Grid"
        headers = ["对比维度", f"❌ {a.get('label', '原草案方案')}", f"✅ {b.get('label', '合规推荐方案')}"]
        for ci, h in enumerate(headers):
            cell = tbl.cell(0, ci)
            _set_cell_bg(cell, "0F172A")
            r = cell.paragraphs[0].add_run(h)
            r.bold = True
            r.font.size = Pt(9.5)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        rows = [
            ("预计总现金/敞口", f"{cur} {float(a.get('total_exposure', 0)):,.2f}", f"{cur} {float(b.get('net_cash_after_subsidy', 0)):,.2f}"),
            ("香港政府 25 年资助估算", "HKD 0.00（违规无法申领）", f"可申领减负 {cur} {float(b.get('gov_subsidy_estimate', 0)):,.2f}"),
            ("核心说明", str(a.get("notes", "")), str(b.get("notes", ""))),
        ]
        for ri, rdata in enumerate(rows, 1):
            for ci, val in enumerate(rdata):
                cell = tbl.cell(ri, ci)
                if ci == 2:
                    _set_cell_bg(cell, "ECFDF5")
                elif ci == 1:
                    _set_cell_bg(cell, "FFF1F2")
                r = cell.paragraphs[0].add_run(val)
                r.font.size = Pt(9.0)
                if ri == 1 and ci > 0:
                    r.bold = True

        p_sav = d.add_paragraph()
        p_sav.paragraph_format.space_before = Pt(6)
        r_sav = p_sav.add_run(f"💰 采纳合规方案预计净省支出与诉讼敞口：{cur} {float(hr.get('estimated_total_savings', 0)):,.2f}")
        r_sav.bold = True
        r_sav.font.size = Pt(11)
        r_sav.font.color.rgb = TEAL

    # Line Items Table
    items = analysis.get("line_items") or []
    if items:
        _add_section_heading(d, "二、法定精算科目明细（确定性零幻觉内核）")
        tbl2 = d.add_table(rows=len(items) + 1, cols=3)
        tbl2.style = "Table Grid"
        for ci, h in enumerate(["法定科目", "计算公式与生效法条", f"金额 ({cur})"]):
            cell = tbl2.cell(0, ci)
            _set_cell_bg(cell, "1D4ED8")
            r = cell.paragraphs[0].add_run(h)
            r.bold = True
            r.font.size = Pt(9.0)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for ri, it in enumerate(items, 1):
            tbl2.cell(ri, 0).paragraphs[0].add_run(str(it.get("label", ""))).bold = True
            tbl2.cell(ri, 1).paragraphs[0].add_run(f"{it.get('formula', '')}\n法条：{it.get('statute_ref', '')}").font.size = Pt(8.5)
            r_amt = tbl2.cell(ri, 2).paragraphs[0].add_run(f"{float(it.get('amount', 0)):,.2f}")
            r_amt.bold = True

    # HR Action Checklist & 90/10 Escalation
    esc = analysis.get("complexity_escalation") or {}
    if esc.get("triggered"):
        _add_section_heading(d, "三、高复杂度疑难案件提示（10% 律所协同建档）", color=ROSE)
        d.add_paragraph(f"{esc.get('banner_title', '')}：{esc.get('banner_detail', '')}")

    checklist = hr.get("boss_action_checklist") or []
    if checklist:
        _add_section_heading(d, "四、HR 落地执行与合规核对清单")
        for idx, ck in enumerate(checklist, 1):
            d.add_paragraph(f"☐ {idx}. {ck}")

    # Sign-off Block
    _add_section_heading(d, "五、管理层审批签核栏（Approval Sign-Off）")
    sig = d.add_table(rows=2, cols=3)
    sig.style = "Table Grid"
    for ci, lbl in enumerate(["HR 负责人核对签名", "法务/财务复核签名", "老板 / CEO 最终批准"]):
        _set_cell_bg(sig.cell(0, ci), "F1F5F9")
        sig.cell(0, ci).paragraphs[0].add_run(lbl).bold = True
        sig.cell(1, ci).paragraphs[0].add_run("\n签字：_____________\n日期：____-__-__")

    _add_legal_disclaimer_footer(d, trace_id, pol_ver)
    return _to_bytes(d)


def build_termination_letter_docx(analysis: dict[str, Any]) -> bytes:
    """Export a clean Compliant Termination Notice Draft (.docx)."""
    d = _style_doc_base()
    cur = analysis.get("currency", "HKD")
    juris = analysis.get("jurisdiction", "HK")
    audit = analysis.get("audit", {})
    trace_id = audit.get("trace_id", "N/A")
    pol_ver = audit.get("policy_version", "HK-CAP57-2026.2")
    net_cash = float(analysis.get("net_cash_payable") or 0.0)

    _add_banner_title(
        d,
        "终止雇佣关系通知书及法定结算确认函（合规草稿）",
        f"Compliant Notice of Termination & Final Settlement Confirmation  |  法域：{juris}",
    )

    d.add_paragraph("致：_____________________（员工姓名 / 工号：[EMP_01]）\n发文方：_____________________（雇主法定全称）\n日期：____ 年 __ 月 __ 日")

    _add_section_heading(d, "一、雇佣关系终止安排")
    if juris == "HK":
        d.add_paragraph(
            "本公司兹根据香港《僱傭條例》（第 57 章）及双方雇佣合约之相关条款，正式通知阁下之雇佣关系将于上述最后工作日终止。"
            "本公司严格遵守 2025 年 5 月 1 日生效之取消强积金（MPF）对冲安排：转制后服务年资产生之遣散费/长期服务金绝不使用雇主强制性供款（ERMC）抵销。"
        )
    else:
        d.add_paragraph(
            "根据《中华人民共和国劳动合同法》及相关司法解释，经用人单位与劳动者充分沟通并履行法定程序，双方劳动关系于最后工作日正式解除，并依法办理社保、公积金转移及离职证明出具手续。"
        )

    _add_section_heading(d, "二、法定结算总额与发放时限承诺")
    d.add_paragraph(f"经核对，本公司依法向阁下支付之净现金结算金额合计：{cur} {net_cash:,.2f}（具体分项见下表）：")
    items = analysis.get("line_items") or []
    if items:
        tbl = d.add_table(rows=len(items) + 1, cols=3)
        tbl.style = "Table Grid"
        for ci, h in enumerate(["结算项目", "依据与口径", f"金额 ({cur})"]):
            _set_cell_bg(tbl.cell(0, ci), "0F766E")
            r = tbl.cell(0, ci).paragraphs[0].add_run(h)
            r.bold = True
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for ri, it in enumerate(items, 1):
            tbl.cell(ri, 0).paragraphs[0].add_run(str(it.get("label", ""))).bold = True
            tbl.cell(ri, 1).paragraphs[0].add_run(str(it.get("statute_ref", ""))).font.size = Pt(8.5)
            tbl.cell(ri, 2).paragraphs[0].add_run(f"{float(it.get('amount', 0)):,.2f}").bold = True

    if juris == "HK":
        p_due = d.add_paragraph()
        p_due.paragraph_format.space_before = Pt(6)
        r_due = p_due.add_run("⏰ 法定结薪承诺（Cap.57 s.25）：本公司确保于终止雇佣日起计 7 天内将上述法定应得工资、代通知金及未休年假薪酬足额转入阁下指定发薪账户。")
        r_due.bold = True
        r_due.font.color.rgb = TEAL

    _add_section_heading(d, "三、双方签收确认")
    sig = d.add_table(rows=2, cols=2)
    sig.style = "Table Grid"
    sig.cell(0, 0).paragraphs[0].add_run("雇主授权代表签章").bold = True
    sig.cell(0, 1).paragraphs[0].add_run("雇员签收确认（已阅悉结算明细）").bold = True
    sig.cell(1, 0).paragraphs[0].add_run("\n签章：_________________\n日期：____-__-__")
    sig.cell(1, 1).paragraphs[0].add_run("\n签字：_________________\n日期：____-__-__")

    _add_legal_disclaimer_footer(d, trace_id, pol_ver)
    return _to_bytes(d)


def build_revised_contract_docx(redline: dict[str, Any]) -> bytes:
    """Export a clean 2026 Compliant Revised Employment Contract (.docx) with Audit Summary."""
    d = _style_doc_base()
    fname = redline.get("filename", "Employment_Contract.docx")
    score = redline.get("compliance_score", 0)
    p0 = redline.get("p0_critical_count", 0)
    p1 = redline.get("p1_high_count", 0)
    pii = redline.get("pii_redacted_count", 0)

    _add_banner_title(
        d,
        "2026 合规修订版雇佣合约（BayLabor Guard 红笔自动改写稿）",
        f"2026 Compliant Employment Contract Revision  |  源文件：{fname}",
    )

    p_meta = d.add_paragraph()
    r_m = p_meta.add_run(
        f"原合同合规评分：{score}/100  |  已自动修复 🔴P0 严重违法条款 {p0} 处 · 🟡P1 瑕疵 {p1} 处  |  🔒 已自动本地脱敏隐私 {pii} 项"
    )
    r_m.bold = True
    r_m.font.color.rgb = TEAL

    _add_section_heading(d, "修订后合规正文（已全面适配 2025 取消 MPF 对冲 / 2026「468」/ 最低工资 HKD 43.1 / s.25 7天结薪）")
    full_txt = str(redline.get("full_compliant_contract_2026") or "").strip()
    for block in full_txt.split("\n\n"):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        p = d.add_paragraph()
        p.paragraph_format.space_after = Pt(5)
        for i, ln in enumerate(lines):
            r = p.add_run(ln + ("\n" if i < len(lines) - 1 else ""))
            if i == 0 or ln.startswith("【2026 合规修订条款】"):
                r.bold = True
                if ln.startswith("【2026 合规修订条款】"):
                    r.font.color.rgb = TEAL

    _add_legal_disclaimer_footer(d, "redline-docx-2026", "HK-CAP57-2026.2 + PRC-2026")
    return _to_bytes(d)
