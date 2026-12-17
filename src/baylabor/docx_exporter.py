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


def _validate_exportable_analysis(analysis: dict[str, Any]) -> None:
    """Enforce HITL & completeness boundary: refuse exporting Word docs for unconfirmed, incomplete, or blocked analyses."""
    st = str(analysis.get("status") or "")
    if st != "ok":
        raise ValueError(f"当前案卷状态为 {st or 'UNKNOWN'}（待确认冲突/缺少关键事实/已阻断），禁止生成正式审批或解雇文档。")
    if analysis.get("pending_conflicts"):
        raise ValueError("存在尚未确认的跨文档冲突项，必须完成人工确认后方可导出文档。")
    if analysis.get("net_cash_payable") is None:
        raise ValueError("当前案卷尚无有效法定精算结果，禁止导出空金额或默认兜底文档。")


def build_approval_sheet_docx(analysis: dict[str, Any]) -> bytes:
    """Export a clean 1-page Executive Boss Compliance Approval Sheet (.docx)."""
    _validate_exportable_analysis(analysis)
    d = _style_doc_base()
    cur = analysis.get("currency", "HKD")
    juris = analysis.get("jurisdiction", "HK")
    audit = analysis.get("audit", {})
    trace_id = audit.get("trace_id", "N/A")
    pol_ver = audit.get("policy_version", "HK-CAP57-2026.2" if juris == "HK" else "PRC-LABOR-2026")
    hr = analysis.get("hr_decision") or {}

    _add_banner_title(
        d,
        "BayLabor Guard｜离职与用工合规老板决策审批单",
        f"Executive Pre-Dismissal Compliance Approval Sheet  |  适用法域：{juris}  |  币种：{cur}",
    )

    # Headline Risk Box (canonical field: health_label)
    p_hl = d.add_paragraph()
    r_hl = p_hl.add_run(f"体检结论：{hr.get('health_label') or analysis.get('headline_summary', '合规测算完成')}")
    r_hl.bold = True
    r_hl.font.size = Pt(11)
    r_hl.font.color.rgb = ROSE if hr.get("health_level") == "RED" else TEAL

    # Option A vs Option B Comparison Table (canonical fields + separate statutory vs assumption estimates + jurisdiction-filtered!)
    if hr.get("option_a_draft") and hr.get("option_b_compliant"):
        _add_section_heading(d, "一、管理层预算情景对比（法定对员工应付款与情景估算严格分列）")
        a = hr["option_a_draft"]
        b = hr["option_b_compliant"]
        risk_notes_txt = "\n".join(a.get("risk_notes") or [])
        subsidy_note_txt = str(b.get("subsidy_note") or "")

        rows: list[tuple[str, str, str]] = [
            (
                "法定对员工净应付基准",
                f"{cur} {float(analysis.get('net_cash_payable') or 0):,.2f}",
                f"{cur} {float(b.get('statutory_net_cash', analysis.get('net_cash_payable') or 0)):,.2f}",
            ),
            (
                "情景估算总成本/净支出（假设值）",
                f"{cur} {float(a.get('estimated_total_cost', 0)):,.2f}",
                f"{cur} {float(b.get('effective_employer_outlay', 0)):,.2f}",
            ),
        ]
        if juris == "HK":
            rows.append((
                "香港政府 25 年资助估算（事后申领·独立于员工应付款）",
                "HKD 0.00（违规方案不适用）",
                f"预计可另行申领 {cur} {float(b.get('gov_subsidy_estimate', 0)):,.2f}",
            ))
        rows.append(("风险提示 / 口径与假设说明", risk_notes_txt, subsidy_note_txt))

        tbl = d.add_table(rows=len(rows) + 1, cols=3)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.style = "Table Grid"
        headers = ["对比维度", f"❌ {a.get('title', '方案 A · 当前草拟做法')}", f"✅ {b.get('title', '方案 B · 合规方案')}"]
        for ci, h in enumerate(headers):
            cell = tbl.cell(0, ci)
            _set_cell_bg(cell, "0F172A")
            r = cell.paragraphs[0].add_run(h)
            r.bold = True
            r.font.size = Pt(9.5)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for ri, rdata in enumerate(rows, 1):
            for ci, val in enumerate(rdata):
                cell = tbl.cell(ri, ci)
                if ci == 2:
                    _set_cell_bg(cell, "ECFDF5")
                elif ci == 1:
                    _set_cell_bg(cell, "FFF1F2")
                r = cell.paragraphs[0].add_run(val)
                r.font.size = Pt(8.8)
                if ri in (1, 2) and ci > 0:
                    r.bold = True

        p_sav = d.add_paragraph()
        p_sav.paragraph_format.space_before = Pt(6)
        r_sav = p_sav.add_run(
            f"💰 情景假设估算差额（非已实现节省/非法定额）：{cur} {float(hr.get('estimated_total_savings', 0)):,.2f}"
        )
        r_sav.bold = True
        r_sav.font.size = Pt(10.5)
        r_sav.font.color.rgb = TEAL
        if hr.get("assumption_disclaimer"):
            p_ad = d.add_paragraph()
            r_ad = p_ad.add_run(str(hr["assumption_disclaimer"]))
            r_ad.font.size = Pt(8.5)
            r_ad.font.color.rgb = MUTED

    # Line Items Table (canonical fields: name_zh / statute_codes)
    items = analysis.get("line_items") or []
    if items:
        _add_section_heading(d, "二、法定精算科目明细（确定性内核 · 附适用条件说明）")
        tbl2 = d.add_table(rows=len(items) + 1, cols=3)
        tbl2.style = "Table Grid"
        for ci, h in enumerate(["法定科目", "计算公式、法条与适用说明", f"金额 ({cur})"]):
            cell = tbl2.cell(0, ci)
            _set_cell_bg(cell, "1D4ED8")
            r = cell.paragraphs[0].add_run(h)
            r.bold = True
            r.font.size = Pt(9.0)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for ri, it in enumerate(items, 1):
            item_title = str(it.get("name_zh") or it.get("name_en") or it.get("code") or "")
            if it.get("is_preliminary_estimate"):
                item_title += "（初筛估算）"
            statutes = ", ".join(c for c in (it.get("statute_codes") or []) if c)
            extra = f"\n备注：{it.get('notes')}" if it.get("notes") else ""
            tbl2.cell(ri, 0).paragraphs[0].add_run(item_title).bold = True
            tbl2.cell(ri, 1).paragraphs[0].add_run(f"{it.get('formula', '')}\n法条：{statutes or '—'}{extra}").font.size = Pt(8.5)
            r_amt = tbl2.cell(ri, 2).paragraphs[0].add_run(f"{float(it.get('amount', 0)):,.2f}")
            r_amt.bold = True

    # HR Action Checklist & 90/10 Escalation (canonical fields: message / triggers)
    esc = analysis.get("complexity_escalation") or {}
    if esc.get("triggered"):
        _add_section_heading(d, "三、高复杂度疑难案件提示（10% 律所协同建档）", color=ROSE)
        d.add_paragraph(str(esc.get("message") or ""))
        for tr in esc.get("triggers") or []:
            d.add_paragraph(f"• [{tr.get('code', '')}] {tr.get('reason', '')}")

    checklist = analysis.get("action_checklist") or []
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
    _validate_exportable_analysis(analysis)
    d = _style_doc_base()
    cur = analysis.get("currency", "HKD")
    juris = analysis.get("jurisdiction", "HK")
    audit = analysis.get("audit", {})
    trace_id = audit.get("trace_id", "N/A")
    pol_ver = audit.get("policy_version", "HK-CAP57-2026.2" if juris == "HK" else "PRC-LABOR-2026")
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
            item_title = str(it.get("name_zh") or it.get("name_en") or it.get("code") or "")
            if it.get("is_preliminary_estimate"):
                item_title += "（初筛估算）"
            statutes = ", ".join(c for c in (it.get("statute_codes") or []) if c)
            tbl.cell(ri, 0).paragraphs[0].add_run(item_title).bold = True
            tbl.cell(ri, 1).paragraphs[0].add_run(f"{statutes or '—'} | {it.get('formula', '')}").font.size = Pt(8.5)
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
    juris = str(redline.get("jurisdiction") or "HK+PRC")
    score = redline.get("compliance_score", 0)
    p0 = redline.get("p0_critical_count", 0)
    p1 = redline.get("p1_high_count", 0)
    pii = redline.get("pii_redacted_count", 0)

    _add_banner_title(
        d,
        "2026 合规修订版雇佣合约（BayLabor Guard 红笔自动改写稿）" if juris != "PRC" else "2026 合规修订版劳动合同（BayLabor Guard 红笔改写稿）",
        f"2026 Compliant Employment Contract Revision  |  适用法域：{juris}  |  源文件：{fname}",
    )

    p_meta = d.add_paragraph()
    r_m = p_meta.add_run(
        f"原合同合规评分：{score}/100  |  已自动标注 🔴P0 严重违法条款 {p0} 处 · 🟡P1 瑕疵 {p1} 处  |  🔒 已自动本地脱敏隐私 {pii} 项"
    )
    r_m.bold = True
    r_m.font.color.rgb = TEAL

    if juris == "PRC":
        sec_title = "修订后合规正文（按中国内地《劳动合同法》《社会保险法》及司法解释修订）"
        pol_ver = "PRC-LABOR-2026"
    elif juris == "HK":
        sec_title = "修订后合规正文（按香港 Cap.57/Cap.608 2025取消MPF对冲 / 2026「468」 / 最低工资 / s.25 修订）"
        pol_ver = "HK-CAP57-2026.2"
    else:
        sec_title = "修订后合规正文（港深双法域适用规则修订）"
        pol_ver = "HK-CAP57-2026.2 + PRC-2026"

    _add_section_heading(d, sec_title)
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

    _add_legal_disclaimer_footer(d, "redline-docx-2026", pol_ver)
    return _to_bytes(d)


# ==================== v3.0 Worker-First Personal Reports (P0-05) ====================

def _add_personal_disclaimer_footer(
    d: docx.Document,
    dossier_id: str,
    version: int,
    policy_version: str,
    region_disp: str,
    business_date: str,
) -> None:
    """Dedicated worker-facing personal document disclaimer (ZERO enterprise wording, ZERO unverified ratios)."""
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    p = d.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(2)
    r_hd = p.add_run("【个人使用说明与非律师声明 / Personal Use & Non-Lawyer Notice】\n")
    r_hd.bold = True
    r_hd.font.size = Pt(8.5)
    r_hd.font.color.rgb = MUTED

    r_bd = p.add_run(
        "1. 本文件面向劳动者个人，用于梳理已知事实、待核实事项、沟通清单与公开法规参考，不构成香港《法律执业者条例》或内地《律师法》项下之正式执业律师法律意见，亦不代表仲裁或法庭最终裁决金额。\n"
        "2. 文中标为「条件性估算」或「待补资料」的金额仅在所列前提与凭证均核实成立时具参考意义；如涉及跨境双重雇佣、竞业限制、违约金、期权或工伤争议，请携带原始凭证咨询当地官方免费求助渠道或持牌劳动法律师。\n"
        f"3. 案卷与口径留痕：案卷号 = {dossier_id}  |  案卷版本 = v{version}  |  适用地区 = {region_disp}  |  业务日期 = {business_date}  |  政策口径 = {policy_version}  |  生成时间 = {now_str}  |  本地脱敏（Zero Raw PII）。"
    )
    r_bd.font.size = Pt(8.0)
    r_bd.font.color.rgb = MUTED


def _humanize_personal_fact_value(field_key: str, val: Any) -> str:
    if field_key == "resolved_entity_jurisdiction":
        return {"PRC": "中国内地", "HK": "香港特别行政区"}.get(str(val), "待核实")
    if field_key == "dismissal_nature":
        mapping = {
            "unilateral_illegal": "本人陈述：公司无合法依据单方解除（待补书面解除凭证核实）",
            "mutual_agreement": "双方协商一致解除",
            "mutual_agreement_proposed": "公司提出协商离职提议（尚未签署协议）",
            "redundancy": "公司裁员 / 遣散",
            "voluntary_resignation": "本人主动辞职",
            "summary_dismissal": "即时解雇 / 严重过失解除（须核实法定门槛）",
            "unverified_hypothetical": "假设性讨论（尚未实际发生）",
        }
        return mapping.get(str(val), str(val))
    if field_key == "written_contract_status":
        return {"signed": "已签署书面劳动合同", "confirmed_unsigned": "陈述未签署书面劳动合同（须核查法定例外）"}.get(str(val), str(val))
    if field_key == "is_new_employment_468":
        return "是（新入职首四个完整周）" if val is True else ("否（非新入职首四周）" if val is False else "待核实")
    if isinstance(val, list):
        return ", ".join(str(x) for x in val)
    return str(val)


def build_personal_rights_report_docx(
    dossier: dict[str, Any],
    *,
    ui_lang: str | None = None,
    expected_version: int | None = None,
    expected_jurisdiction: str | None = None,
    expected_business_date: str | None = None,
) -> bytes:
    """Export《个人劳动权益核查报告》(.docx) strictly for individual workers.

    Hard rules (BL-V3-01 + 07 A2/A3/A4/A5/A6):
    - ZERO boss approvals, ZERO enterprise wording, ZERO raw enum codes, ZERO cross-region template mix-up.
    - Refuses exporting formal monetary report while ANY active_conflicts, pending_task, withdrawal,
      region invalidation, or version/region/date drift exists!
    - Retains sample banner whenever `is_sample_demo` OR ANY fact came from `sample_demo`.
    """
    from .privacy_vault import EphemeralPrivacyVault

    cur_juris = str(dossier.get("jurisdiction") or "UNSET")
    paychecks_all = dossier.get("monthly_paychecks") or {}
    paychecks_in_region = {
        k: v for k, v in paychecks_all.items()
        if isinstance(v, dict) and (cur_juris == "UNSET" or v.get("jurisdiction") == cur_juris)
    }
    has_paycheck_conflicts = any(bool(v.get("field_conflicts")) for v in paychecks_in_region.values())

    if (
        dossier.get("active_conflicts")
        or dossier.get("human_review_hold")
        or dossier.get("region_review_hold")
        or dossier.get("pending_task")
        or has_paycheck_conflicts
        or dossier.get("last_response_status") in (
            "needs_confirmation",
            "needs_human_legal_review",
            "needs_region_confirmation",
            "invalidated_region_changed",
            "confirmation_withdrawn",
        )
    ):
        if ui_lang in ("en", "zh-HK"):
            raise ValueError("Report paused. Resolve outstanding checks first or download the evidence checklist."
                             if ui_lang == "en" else "報告暫停匯出。請先處理待核實事項，或下載補交資料清單。")
        raise ValueError(
            f"当前个人案卷存在未解决的冲突、工资单同月冲突、已撤回确认、跨境主体待复核或地区变更失效（状态：{dossier.get('last_response_status')}），"
            "暂停导出正式金额报告；请先完成核实确认，或改用「导出待补证与核实清单」。"
        )

    cur_ver = int(dossier.get("version") or 1)
    if expected_version is not None and int(expected_version) != cur_ver:
        if ui_lang in ("en", "zh-HK"):
            raise ValueError(f"Case updated from v{expected_version} to v{cur_ver}. Refresh before exporting." if ui_lang == "en" else f"個案已由 v{expected_version} 更新至 v{cur_ver}，請重新整理再匯出。")
        raise ValueError(f"当前页面案卷版本（v{expected_version}）已落后于最新状态（v{cur_ver}），禁止导出旧版报告，请先刷新核查结果。")
    if expected_jurisdiction and expected_jurisdiction != "UNSET" and dossier.get("jurisdiction") != expected_jurisdiction:
        if ui_lang in ("en", "zh-HK"):
            raise ValueError("The region has changed. Review the current case first." if ui_lang == "en" else "適用地區已更改，請重新核對個案。")
        raise ValueError("当前页面适用地区与案卷最新地区不一致，禁止导出旧地区报告。")
    if expected_business_date and dossier.get("business_date") != expected_business_date:
        if ui_lang in ("en", "zh-HK"):
            raise ValueError("The check date has changed. Run the check again." if ui_lang == "en" else "核對日期已更改，請重新核對。")
        raise ValueError("当前页面业务日期与案卷最新业务日期不一致，请重新核查后再导出。")

    dep = dossier.get("last_departure_check")
    cc = dossier.get("last_contract_check")
    paychecks = paychecks_in_region
    if not dep and not cc and not paychecks:
        if ui_lang in ("en", "zh-HK"):
            raise ValueError("Run a check before exporting a report." if ui_lang == "en" else "請先完成核對再匯出報告。")
        raise ValueError("当前个人案卷尚无有效核查结果，无法导出正式个人报告。")

    if ui_lang in ("en", "zh-HK"):
        from .worker_localized_documents import export_localized
        return export_localized(dossier, ui_lang, checklist=False)

    vault = EphemeralPrivacyVault()

    def _safe(txt: Any) -> str:
        return vault.sanitize_and_mask(str(txt if txt is not None else ""))

    juris = str(dossier.get("jurisdiction") or (dep or {}).get("jurisdiction") or "UNSET")
    city = dossier.get("city")
    pol_ver = str(dossier.get("policy_version") or (dep or {}).get("policy_version") or "UNSET")
    biz_date = str(dossier.get("business_date") or date.today().isoformat())
    cur = "HKD" if juris == "HK" else ("CNY" if juris == "PRC" else "")
    region_disp = "香港特别行政区（Cap. 57 / Cap. 608）" if juris == "HK" else (f"中国内地（{city or '城市待补'}）" if juris == "PRC" else "未指定地区")

    d = _style_doc_base()
    _add_banner_title(
        d,
        "BayLabor Guard v3.2｜个人劳动权益核查报告",
        f"Personal Labor Rights Verification Report  |  适用地区：{region_disp}  |  案卷版本：v{cur_ver}  |  政策口径：{pol_ver}",
    )

    facts = dossier.get("facts") or {}
    has_sample_dep = bool(dossier.get("is_sample_demo")) or any(
        isinstance(v, dict) and v.get("source") == "sample_demo" for v in facts.values()
    )
    if has_sample_dep:
        p_sm = d.add_paragraph()
        r_sm = p_sm.add_run("【包含内置示例数据 · 演示参考】本案卷包含内置示例输入，请勿当作本人真实正式测算依据；如需真实核查请新建个人案卷并录入本人实际材料。")
        r_sm.bold = True
        r_sm.font.color.rgb = ROSE

    # Section 1: Verified Facts & Provenance (Zero raw PII, Zero internal enum keys)
    _add_section_heading(d, "一、已收集事实与凭证来源（已本地脱敏保护个人隐私）")
    fact_labels = {
        "hire_date": "入职日期",
        "termination_date": "离职/最后工作日",
        "tenure_years": "陈述工作年限（年）",
        "tenure_months": "陈述工作总月数（月）",
        "resolved_entity_jurisdiction": "专业复核后选定的适用地区",
        "monthly_wage": "陈述月薪基数",
        "avg_wage_12m": "过去 12 个月平均应发月薪",
        "company_offer_amount": "公司提出离职报价",
        "unused_annual_leave_days": "未休法定年假天数",
        "dismissal_nature": "解除/离职性质（按本人陈述）",
        "written_contract_status": "书面劳动合同状态",
        "weekly_hours": "逐周工时记录",
        "weekly_hours_sequences": "多组逐周工时对比",
        "is_new_employment_468": "是否新入职首四个完整周",
        "hourly_wage_hkd": "标称时薪（HKD）",
        "employer_mandatory_mpf_hkd": "雇主强制 MPF（ERMC）",
    }
    src_labels = {
        "user_input": "本人陈述（未独立凭据核验）",
        "uploaded_document": "上传文件抽取",
        "confirmed_by_user": "本人核对确认",
        "sample_demo": "内置示例输入（非真实个人数据）",
    }
    if facts:
        t_f = d.add_table(rows=len(facts) + 1, cols=3)
        t_f.style = "Table Grid"
        for ci, h in enumerate(["事实字段", "当前记录值", "来源与核验口径"]):
            _set_cell_bg(t_f.cell(0, ci), "0F172A")
            r = t_f.cell(0, ci).paragraphs[0].add_run(h)
            r.bold = True
            r.font.size = Pt(9.0)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for ri, (k, meta) in enumerate(facts.items(), 1):
            val = meta.get("value") if isinstance(meta, dict) else meta
            src = meta.get("source", "user_input") if isinstance(meta, dict) else "user_input"
            t_f.cell(ri, 0).paragraphs[0].add_run(fact_labels.get(k, k)).bold = True
            t_f.cell(ri, 1).paragraphs[0].add_run(_safe(_humanize_personal_fact_value(k, val)))
            origin = src_labels.get(src, src)
            if k == "resolved_entity_jurisdiction" and src == "confirmed_by_user":
                origin = "本人转述专业复核结果，系统未独立核验"
            t_f.cell(ri, 2).paragraphs[0].add_run(origin)
    else:
        d.add_paragraph("当前仅录入合同或月度工资单数据（见下文分项）。")

    docs_list = dossier.get("documents") or []
    if docs_list:
        d.add_paragraph("已关联凭证文件：" + "、".join(_safe(x.get("filename", "")) for x in docs_list))

    # Section 2: Departure Rights / Monetary Breakdown + Mutual Exclusion
    if dep:
        _add_section_heading(d, f"二、离职/权益分项核查（整体状态：{dep.get('overall_status', '待补资料')}）")
        if dep.get("offer_assessment"):
            p_oa = d.add_paragraph()
            r_oa = p_oa.add_run("报价对照说明：" + _safe(dep["offer_assessment"]))
            r_oa.bold = True
            r_oa.font.color.rgb = BLUE

        items = dep.get("line_items") or []
        if items:
            t_i = d.add_table(rows=len(items) + 1, cols=4)
            t_i.style = "Table Grid"
            for ci, h in enumerate(["权益分项", "核验状态", "公式、依据与条件", f"参考金额 ({cur})"]):
                _set_cell_bg(t_i.cell(0, ci), "0F766E")
                r = t_i.cell(0, ci).paragraphs[0].add_run(h)
                r.bold = True
                r.font.size = Pt(8.8)
                r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            for ri, it in enumerate(items, 1):
                t_i.cell(ri, 0).paragraphs[0].add_run(_safe(it.get("name", ""))).bold = True
                t_i.cell(ri, 1).paragraphs[0].add_run(_safe(it.get("verification_status", "")))
                t_i.cell(ri, 2).paragraphs[0].add_run(
                    _safe(f"{it.get('formula', '')}\n依据：{it.get('statute_basis', '')}\n说明：{it.get('notes', '')}")
                ).font.size = Pt(8.2)
                t_i.cell(ri, 3).paragraphs[0].add_run(f"{float(it.get('amount', 0)):,.2f}").bold = True

        if dep.get("excluded_items"):
            p_ex_hd = d.add_paragraph()
            p_ex_hd.paragraph_format.space_before = Pt(6)
            p_ex_hd.add_run("【互斥项与不予累加说明】").bold = True
            for ex in dep["excluded_items"]:
                d.add_paragraph(f"• {_safe(ex.get('item', ''))}：{_safe(ex.get('reason', ''))}")

        if dep.get("proactive_discoveries"):
            _add_section_heading(d, "三、主动排查出的关键核查项（您可能未提及但影响结果）")
            for pd_item in dep["proactive_discoveries"]:
                d.add_paragraph(
                    f"• [{_safe(pd_item.get('status', ''))}] {_safe(pd_item.get('title', ''))}：{_safe(pd_item.get('detail', ''))}"
                    f"\n  建议下一步：{_safe(pd_item.get('next_step', ''))}"
                )

    # Optional Contract Check Summary
    if cc:
        _add_section_heading(d, f"合同签约前体检摘要（{_safe(cc.get('filename', ''))}）")
        d.add_paragraph(_safe(cc.get("overall_label", "")))
        for fnd in (cc.get("findings") or [])[:8]:
            d.add_paragraph(
                f"• [{_safe(fnd.get('verification_status', ''))}] {_safe(fnd.get('title', ''))}（{_safe(fnd.get('source_location', ''))}）\n"
                f"  说明：{_safe(fnd.get('plain_explanation', ''))}\n"
                f"  可向 HR 提问：{_safe(fnd.get('hr_question', ''))}"
            )

    # Optional Monthly Paycheck Summary (strictly current jurisdiction & currency — J13!)
    if paychecks:
        _add_section_heading(d, "个人月度工资体检摘要")
        for m_key in sorted(paychecks.keys()):
            rec = paychecks[m_key]
            if cur and rec.get("currency") and rec.get("currency") != cur:
                continue
            d.add_paragraph(
                f"• 工资期 {m_key}（{_safe(rec.get('overall_status', ''))}）："
                + "；".join(_safe(c.get("title", "")) for c in (rec.get("checks") or []))
            )

    # Official Aid Channels (Strictly region-matched!)
    _add_section_heading(d, "官方免费求助与调解渠道", color=TEAL)
    if juris == "HK":
        aids = [
            "香港劳工处劳资关系科（免费调解与咨询热线：2717 1771）",
            "香港劳资审裁处（Labour Tribunal）",
            "香港法律援助署 / 当值律师服务免费法律咨询计划",
        ]
    else:
        aids = [
            f"用工所在地或公司注册地劳动人事争议仲裁委员会（{city or '当地'}人社部门）",
            "全国公共法律服务免费热线：12348",
            "当地总工会职工法律援助中心",
        ]
    for a in aids:
        d.add_paragraph(f"• {a}")

    _add_personal_disclaimer_footer(d, str(dossier.get("dossier_id", "wrk")), cur_ver, pol_ver, region_disp, biz_date)
    return _to_bytes(d)


def build_missing_evidence_checklist_docx(dossier: dict[str, Any], *, ui_lang: str | None = None) -> bytes:
    """Export a personal《待补证与核实清单》(.docx) safely even when facts are incomplete or conflicts are active."""
    if ui_lang in ("en", "zh-HK"):
        from .worker_localized_documents import export_localized
        return export_localized(dossier, ui_lang, checklist=True)
    from .privacy_vault import EphemeralPrivacyVault

    vault = EphemeralPrivacyVault()
    _safe = lambda x: vault.sanitize_and_mask(str(x if x is not None else ""))

    juris = str(dossier.get("jurisdiction") or "UNSET")
    city = dossier.get("city")
    pol_ver = str(dossier.get("policy_version") or "UNSET")
    biz_date = str(dossier.get("business_date") or date.today().isoformat())
    cur_ver = int(dossier.get("version") or 1)
    region_disp = "香港特别行政区" if juris == "HK" else (f"中国内地（{city or '城市待补'}）" if juris == "PRC" else "未指定地区")

    d = _style_doc_base()
    _add_banner_title(
        d,
        "BayLabor Guard v3.2｜个人待补证与核实清单",
        f"Personal Missing Evidence & Verification Checklist  |  适用地区：{region_disp}  |  案卷版本：v{cur_ver}",
    )
    d.add_paragraph("说明：当前案卷存在待核实冲突、跨境主体待复核或关键缺失事实，系统已暂停正式金额测算；请优先按本清单核对并向对应方索取原件凭证：")

    # Priority Section 0A: Persistent Cross-Border / Multi-Entity Hold (J06 / B01!)
    hold_obj = dossier.get("human_review_hold")
    if isinstance(hold_obj, dict) and hold_obj:
        _add_section_heading(d, "零、最高优先级：跨境/跨主体法律适用人工复核（签约主体 · 实际履职地 · 发薪主体）", color=ROSE)
        d.add_paragraph(_safe(hold_obj.get("title", "检测到跨境/跨主体冲突")))
        d.add_paragraph(_safe(hold_obj.get("detail", "")))
        for diff_line in hold_obj.get("specific_differences") or []:
            d.add_paragraph(f"• 冲突线索：{_safe(diff_line)}")
        for idx, ev_line in enumerate(hold_obj.get("required_evidence_for_human_review") or [], 1):
            d.add_paragraph(f"☐ 复核材料 {idx}. {_safe(ev_line)}")

    # Priority Section 0B: Explicit Unresolved Conflicts (including ALL competing candidates — J01 / J03 / B06!)
    active_conflicts = dossier.get("active_conflicts") or []
    if active_conflicts:
        _add_section_heading(d, "零、最高优先级：须先核清的凭证与陈述口径冲突（未确认前暂停金额报告）", color=ROSE)
        for idx, cf in enumerate(active_conflicts, 1):
            fk = str(cf.get("field_key") or "")
            flbl = str(cf.get("field_label") or fk)
            nv = cf.get("narrative_value")
            dv = cf.get("document_value")
            dsrc = str(cf.get("document_source") or "上传凭证")
            hint = str(cf.get("resolution_hint") or "")
            cands = cf.get("candidates") or []
            cand_lines = ""
            if cands:
                parts = []
                for c in cands:
                    val_disp = f"{c['value']:,.2f}" if isinstance(c.get("value"), (int, float)) else str(c.get("value"))
                    parts.append(f"     - {_safe(c.get('label', '候选口径'))}：{_safe(val_disp)}（{_safe(c.get('basis', ''))}）")
                cand_lines = "\n   • 全部待选候选口径：\n" + "\n".join(parts)
            who_what = (
                "建议核对凭证：向公司 HR/财务索取过去 12 个月工资条明细，并自行导出银行发薪流水与"
                + ("香港报税表 IR56B / 强积金结单" if juris == "HK" else "个人所得税 App「收入纳税明细」及劳动合同原件")
                + "，核清应发工资、基本底薪、固定津贴与非工资报销款的边界。"
                if fk == "monthly_wage"
                else "建议向公司 HR/人事系统导出对应书面原件（如 OA 年假余额截图、入职/离职确认单或考勤明细）后回到系统确认。"
            )
            d.add_paragraph(
                f"☐ 冲突 {idx}｜{flbl}（凭证与陈述/原确认口径不一致）：\n"
                f"   • 陈述/原已确认侧：{_safe(nv if nv is not None else '未提供')}\n"
                f"   • 新凭证侧（{_safe(dsrc)}）：{_safe(dv)}"
                f"{cand_lines}\n"
                f"   • 冲突说明：{_safe(hint)}\n"
                f"   • {who_what}"
            )

    # Priority Section 0C: Unresolved Monthly Paycheck Field Conflicts (B08 / J10!)
    paycheck_conflicts_list: list[tuple[str, dict[str, Any]]] = []
    for m_key, rec in sorted((dossier.get("monthly_paychecks") or {}).items()):
        if isinstance(rec, dict) and (juris == "UNSET" or rec.get("jurisdiction") == juris):
            for fc in rec.get("field_conflicts") or []:
                paycheck_conflicts_list.append((m_key, fc))
    if paycheck_conflicts_list:
        _add_section_heading(d, "月度工资单未确认字段冲突（确认前暂停正式报告）", color=ROSE)
        for m_key, fc in paycheck_conflicts_list:
            d.add_paragraph(
                f"☐ 工资期 {m_key}｜{_safe(fc.get('field_label', ''))}："
                f"原记录 {_safe(fc.get('existing_value'))} vs 新凭证 {_safe(fc.get('uploaded_value'))} — {_safe(fc.get('hint', ''))}"
            )

    items: list[str] = []
    dep = dossier.get("last_departure_check") or {}
    items.extend(dep.get("unknown_key_facts") or [])
    for rec in (dossier.get("monthly_paychecks") or {}).values():
        if isinstance(rec, dict) and (juris == "UNSET" or rec.get("jurisdiction") == juris):
            items.extend(rec.get("missing_items") or [])
    if not items:
        if juris == "HK":
            items = [
                "雇佣合约原件与历次调薪/津贴确认通知（向 HR 索取或查本人签约副本）",
                "过去 12 个月完整工资单、银行发薪流水与报税表 IR56B（用于 713 平均工资核对）",
                "强积金受托人最新结单（区分雇主强制供款 ERMC 与自愿供款 ERVC）",
                "逐周打卡工时记录（兼职核对 2026-01-18「468」及 Cap.608 最低工资）",
                "书面解雇/裁员通知、邮件或 WhatsApp 沟通原始记录",
            ]
        else:
            items = [
                "书面劳动合同原件、入职通知书或工牌/工作证",
                "过去 12 个月银行工资流水、工资条及「个人所得税 App」收入纳税明细",
                "社保与公积金缴费明细记录（个人社保 App / 政务服务小程序导出）",
                "考勤打卡、请假/年假余额截图及加班审批记录",
                "解除/裁员书面通知、协商沟通记录或合法保存的文字/语音记录",
            ]

    _add_section_heading(d, "一、建议优先收集与核实的凭证清单")
    for idx, it in enumerate(dict.fromkeys(items), 1):
        d.add_paragraph(f"☐ {idx}. {_safe(it)}")

    _add_section_heading(d, "二、官方免费求助渠道", color=TEAL)
    if juris == "HK":
        d.add_paragraph("• 香港劳工处劳资关系科（免费调解与咨询热线：2717 1771）｜香港劳资审裁处｜法律援助署")
    else:
        d.add_paragraph(f"• {city or '当地'}劳动人事争议仲裁委员会 ｜ 全国公共法律服务免费热线 12348 ｜ 当地总工会职工法律援助中心")

    _add_personal_disclaimer_footer(d, str(dossier.get("dossier_id", "wrk")), cur_ver, pol_ver, region_disp, biz_date)
    return _to_bytes(d)
