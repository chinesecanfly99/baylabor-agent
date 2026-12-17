"""B-End Employer Compliance Decision Engine, Complex-Case Escalation Detector & Document Generators.

Strictly differentiates B-End Enterprise HR SaaS from C-End Worker Triage:
1. Boss Cost & Risk Comparison (`Option A: Current HR Draft Risk Exposure` vs `Option B: BayLabor Compliant Plan`):
   quantifies unlawful penalty exposure, legal defense overhead, indicative HK Gov MPF abolition subsidy,
   and exact net savings achieved by fixing compliance violations BEFORE termination!
2. 90/10 Complex Edge-Case Detector: autonomously closes 90% of standard statutory cases; flags the ~10%
   high-complexity non-standard legal triggers (dual employment, stock options/RSU, non-compete, work injury
   overlap, irregular commission 713 exclusions) and packages a structured anonymized brief for specialist review.
3. 1-Click Printable B-End Deliverables:
   - Executive Termination Cost & Risk Approval Sheet (for CEO / Finance sign-off)
   - Compliant Termination Notice & Final Settlement Acknowledgement Draft
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from .schemas import ComplianceRiskFlag, HKCaseInput


COMPLEX_TRIGGERS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "DUAL_EMPLOYMENT",
        re.compile(r"(?:双重雇佣|雙重僱傭|双合同|兩地合同|dual\s+employment|港深两份合同|跨境派驻协议)", re.IGNORECASE),
        "涉及港深双重雇佣合同/跨境派驻管辖权冲突，须结合实际工作地与合同准据法复核。",
    ),
    (
        "EQUITY_RSU_OPTION",
        re.compile(r"(?:期权|期權|RSU|股权激励|股權激勵|stock\s+option|ESOP)", re.IGNORECASE),
        "涉及未归属股权/期权/RSU 加速或回购条款，属合同商事与劳动法交叉高复杂争议。",
    ),
    (
        "NON_COMPETE",
        re.compile(r"(?:竞业限制|競業限制|竞业协议|競業協議|non[- ]?compete|garden\s+leave)", re.IGNORECASE),
        "涉及竞业限制补偿金或花园假期效力评估，须核查地域/期限合理性。",
    ),
    (
        "WORK_INJURY_OVERLAP",
        re.compile(r"(?:工伤|工傷|职业病|職業病|work\s+injury|EC\s+claim).{0,20}(?:解雇|解僱|辞退|辭退|裁员|裁員)", re.IGNORECASE),
        "涉及工伤停工留薪期/病假保护期解雇法定禁区（香港 Cap.282 s.48 属刑事罪行），强烈建议法务复核。",
    ),
    (
        "COMPLEX_713_COMMISSION",
        re.compile(r"(?:不规律佣金|浮動佣金|浮动佣金|无薪假剔除|產假剔除|713\s*disregarded|irregular\s+commission)", re.IGNORECASE),
        "涉及香港 713 条例复杂浮动佣金及不予计算日数剔除，建议补充过去 12 个月完整出勤与佣金明细复核。",
    ),
]


def detect_complex_escalation(masked_story: str) -> dict[str, Any]:
    hits = []
    for code, pat, reason in COMPLEX_TRIGGERS:
        if pat.search(masked_story):
            hits.append({"code": code, "reason": reason})
    if not hits:
        return {
            "triggered": False,
            "ai_resolution_tier": "AUTONOMOUS_90PCT_STANDARD",
            "message": "本案属标准高频法定场景，确定性精算引擎已 100% 独立闭环完成核验，无需额外付费律师介入。",
            "triggers": [],
        }
    return {
        "triggered": True,
        "ai_resolution_tier": "HYBRID_10PCT_COMPLEX_ESCALATION",
        "message": (
            f"检测到 {len(hits)} 项高复杂非标法务因子，系统已按确定性法定底线给出保守核算，"
            "并自动打包脱敏结构化案情卷宗，可供企业法务或合作执业律师 15 分钟快速复核（省去 80% 人工梳理费）。"
        ),
        "triggers": hits,
    }


def build_hr_decision_comparison(
    jurisdiction: str,
    currency: str,
    gross_entitlement: float,
    mpf_offset_applied: float,
    net_cash_payable: float,
    post_transition_sp_lsp: float | None,
    risk_flags: list[ComplianceRiskFlag],
    hk_input: HKCaseInput | None = None,
) -> dict[str, Any]:
    """Generate B-End Boss Decision Comparison: Current HR Draft vs. Compliant Optimized Plan."""
    p0_codes = {f.code for f in risk_flags if f.severity == "P0_CRITICAL"}
    p1_codes = {f.code for f in risk_flags if f.severity == "P1_HIGH"}

    unlawful_exposure = 0.0
    exposure_items: list[str] = []

    if jurisdiction == "HK":
        post_sp = float(post_transition_sp_lsp or 0.0)
        if "HK_UNLAWFUL_MPF_POST_OFFSET" in p0_codes:
            # Illustrative scenario assumption (NOT statutory fine): post-transition SP + assumed tribunal/defense overhead
            extra_penalty = round(max(15000.0, post_sp * 0.5) + 25000.0, 2)
            unlawful_exposure += extra_penalty
            exposure_items.append(
                f"【情景假设估算·非法定罚单】违规以 ERMC 对冲 2025-05-01 后转制遣散费（HKD {post_sp:,.2f}）：须全额补付且可能产生抗辩与检控成本（假设情景额外敞口 HKD {extra_penalty:,.2f}，仅作管理层风险参考）"
            )
        if "HK_SUMMARY_DISMISSAL_BURDEN" in p0_codes and hk_input:
            wrongful_extra = round(hk_input.last_monthly_wage_hkd * 1.5 + 30000.0, 2)
            unlawful_exposure += wrongful_extra
            exposure_items.append(
                f"【情景假设估算】无充分书证贸然即时解雇（Cap.57 s.9）：败诉可能须补发代通知金、年假及潜在不合理解雇赔偿与律费（假设敞口 HKD {wrongful_extra:,.2f}，非确定法定额）"
            )
        if "HK_SMW_VIOLATION" in p0_codes:
            unlawful_exposure += 30000.0
            exposure_items.append("【情景假设估算】如经工资期总工时核实确低于法定最低工资（Cap.608）：存在补差额及刑事检控风险（假设抗辩敞口 HKD 30,000，非确定罚款额）")

        # Indicative HK Government 25-year Subsidy Scheme for Abolition of MPF Offsetting (post-payment reimbursement estimate; employer still pays employee statutory_net_cash in full!)
        gov_subsidy_est = 0.0
        if post_sp > 0:
            # Official Years 1-3 indicative formula (within annual HKD 500k SME threshold): employer bears 50% capped at HKD 3,000 -> Gov subsidizes remainder!
            employer_cap_y1_3 = min(post_sp * 0.5, 3000.0)
            gov_subsidy_est = round(max(0.0, post_sp - employer_cap_y1_3), 2)

        compliant_effective_cash = round(max(0.0, net_cash_payable - gov_subsidy_est), 2)
        draft_risk_total = round(net_cash_payable + unlawful_exposure, 2)
        total_savings = round(max(0.0, draft_risk_total - compliant_effective_cash), 2)

        health_level = "RED" if p0_codes else ("AMBER" if p1_codes else "GREEN")
        health_label = (
            "🔴 高危红灯：当前拟定方案存在明确法定违规项，严禁直接发出解雇函！"
            if health_level == "RED"
            else ("🟡 黄色提醒：核心金额尚须盯紧 7 天结薪死线、适用口径与凭证留档。" if health_level == "AMBER" else "🟢 绿色初检：按当前已核实资料符合香港 Cap.57 口径，可提交审批。")
        )

        return {
            "health_level": health_level,
            "health_label": health_label,
            "currency": currency,
            "is_scenario_estimate": True,
            "assumption_disclaimer": (
                "说明：法定对员工应付净现金（statutory_net_cash）与情景风险敞口/政府事后资助估算/预计净省额严格分列；"
                "诉讼抗辩成本与节省额为管理层情景假设，不构成法定应付额或已实现节省。"
            ),
            "option_a_draft": {
                "title": "方案 A · 当前草拟做法（含情景风险敞口假设）",
                "estimated_total_cost": draft_risk_total,
                "unlawful_exposure": round(unlawful_exposure, 2),
                "risk_notes": exposure_items or ["当前草稿未发现 P0 硬违规；以下对比仅叠加政府资助情景估算。"],
            },
            "option_b_compliant": {
                "title": "方案 B · BayLabor 合规方案（法定对员工应付 + 政府资助分列估算）",
                "statutory_net_cash": net_cash_payable,
                "gov_subsidy_estimate": gov_subsidy_est,
                "effective_employer_outlay": compliant_effective_cash,
                "subsidy_note": (
                    f"【资助估算·非抵扣对员工付款】雇主须先依法向员工足额支付法定净现金 HKD {net_cash_payable:,.2f}；"
                    f"另按香港政府「取消强积金对冲25年资助计划」第1–3年首 HKD 500,000 门槛条件估算，事后预计可申领政府资助约 HKD {gov_subsidy_est:,.2f}（以政府审批实核为准）。"
                    if gov_subsidy_est > 0
                    else "本案无转制后遣散费/长服金部分，不适用香港取消强积金对冲政府资助。"
                ),
            },
            "estimated_total_savings": total_savings,
        }

    # PRC Mainland Employer Comparison (keep statutory_net_cash distinct from illustrative 55% negotiated scenario & 15,000 defense assumption!)
    mutual_scenario_est = round(net_cash_payable * 0.55, 2)
    litigation_overhead = 15000.0
    draft_total = round(net_cash_payable + litigation_overhead, 2)
    savings = round(max(0.0, draft_total - mutual_scenario_est), 2)
    return {
        "health_level": "RED" if net_cash_payable > 0 else "GREEN",
        "health_label": "🔴 内地高危提醒：单方解除如被认定违法将面临 2N 等法定主张敞口，建议核验程序并评估合规协商解除。",
        "currency": currency,
        "is_scenario_estimate": True,
        "assumption_disclaimer": (
            "说明：方案 A 中 CNY 15,000 仲裁抗辩成本及方案 B 中按测算基准 55% 折算的协商情景值均为管理层预算假设，"
            "绝非法定应付额或已实现节省；实际协商金额须由双方平等自愿签署书面协议确定。"
        ),
        "option_a_draft": {
            "title": "方案 A · 单方辞退风险情景（法定测算基准 + 假设仲裁抗辩费 CNY 15,000）",
            "estimated_total_cost": draft_total,
            "unlawful_exposure": round(max(0.0, net_cash_payable - mutual_scenario_est) + litigation_overhead, 2),
            "risk_notes": [
                "【法定测算基准】当前按内地法定口径测算的仲裁主张合计为 " + f"{currency} {net_cash_payable:,.2f}。",
                "【情景假设】另叠加假设仲裁/诉讼抗辩成本 CNY 15,000（仅为管理层估算，非法定罚金）。",
            ],
        },
        "option_b_compliant": {
            "title": "方案 B · 协商一致解除情景假设（法定基准分列 + 假设按 55% 协商达成）",
            "statutory_net_cash": net_cash_payable,
            "negotiated_scenario_estimate": mutual_scenario_est,
            "gov_subsidy_estimate": 0.0,
            "effective_employer_outlay": mutual_scenario_est,
            "subsidy_note": (
                f"【情景假设说明】本案法定测算基准为 {currency} {net_cash_payable:,.2f}；"
                f"若双方依法达成平等自愿协商一致解除协议（《司法解释（一）》第35条），按假设 55% 协商水平测算参考支出约 {currency} {mutual_scenario_est:,.2f}（非固定法定值，也不涉及香港政府资助）。"
            ),
        },
        "estimated_total_savings": savings,
    }


def render_hr_approval_sheet(analysis: dict[str, Any]) -> str:
    """Generate a ready-to-sign Executive Termination Cost & Risk Approval Sheet for CEO / Finance."""
    today_str = date.today().isoformat()
    cur = analysis.get("currency", "HKD")
    hr = analysis.get("hr_decision") or {}
    opt_a = hr.get("option_a_draft") or {}
    opt_b = hr.get("option_b_compliant") or {}
    items = analysis.get("line_items") or []
    flags = analysis.get("risk_flags") or []

    lines = [
        "========================================================================",
        "               企业离职成本精算与合规风控审批单（管理层签批版）",
        "          EXECUTIVE TERMINATION COST & COMPLIANCE APPROVAL SHEET",
        "========================================================================",
        f"生成日期：{today_str}   |   适用法域：{analysis.get('jurisdiction')}   |   核验口径：{analysis.get('audit', {}).get('policy_version', '-')}",
        f"合规体检等级：{hr.get('health_label', '-')}",
        "",
        "一、管理层决策对比（财务预算与避坑价值）",
        f"  • {opt_a.get('title', '当前草拟方案')}：{cur} {opt_a.get('estimated_total_cost', 0):,.2f}（含潜在违规/诉讼敞口 {cur} {opt_a.get('unlawful_exposure', 0):,.2f}）",
        f"  • {opt_b.get('title', 'BayLabor 合规方案')}：法定净现金 {cur} {opt_b.get('statutory_net_cash', 0):,.2f}",
        f"    - 预计可申领政府资助（如适用）：{cur} {opt_b.get('gov_subsidy_estimate', 0):,.2f}",
        f"    - 企业预计实际净支出：{cur} {opt_b.get('effective_employer_outlay', 0):,.2f}",
        f"  ★ 本次事前合规审计预计为企业规避损失/节省预算：{cur} {hr.get('estimated_total_savings', 0):,.2f}",
        "",
        "二、法定结算明细（100% 确定性精算核，逐项可审计）",
    ]
    for idx, it in enumerate(items, 1):
        lines.append(f"  {idx}. {it['name_zh']}：{cur} {it['amount']:,.2f}")
        lines.append(f"     公式：{it['formula']}  |  法条：{', '.join(it.get('statute_codes') or [])}")

    lines += ["", "三、强制整改与合规红线清单"]
    for f in flags:
        lines.append(f"  - [{f['severity']}] {f['title']}：{f['remediation'] or f['detail']}")

    lines += [
        "",
        "四、签批栏",
        "  HR 经办人：______________   法务复核：______________   财务/负责人审批：______________",
        "",
        "（本审批单由 BayLabor Guard 确定性精算引擎生成，所有个人敏感身份信息已在本地隐私金库隔离保护。）",
    ]
    return "\n".join(lines)


def render_termination_notice_draft(analysis: dict[str, Any]) -> str:
    """Generate a compliant Termination Notice & Final Settlement Acknowledgement Draft."""
    today_str = date.today().isoformat()
    cur = analysis.get("currency", "HKD")
    juris = analysis.get("jurisdiction", "HK")
    items = analysis.get("line_items") or []

    if juris == "HK":
        lines = [
            "终止雇佣通知书及最终结算确认书（草稿 · 适用香港《僱傭條例》Cap. 57）",
            "NOTICE OF TERMINATION OF EMPLOYMENT & FINAL SETTLEMENT (DRAFT — HK Cap. 57)",
            "------------------------------------------------------------------------",
            f"日期 / Date: {today_str}",
            "致 / To: [雇员姓名 / Employee Name]   职位 / Position: [职位]",
            "",
            "1. 终止雇佣安排：本公司因业务架构调整，谨通知阁下之雇佣合约将于 [最后工作日] 正式终止。",
            "2. 法定结算款项明细（严格遵守 2025 年 5 月 1 日取消强积金对冲新规及 Cap. 57）：",
        ]
        for it in items:
            lines.append(f"   - {it['name_zh']}: {cur} {it['amount']:,.2f} ({it['formula']})")
        lines += [
            f"   * 合法强积金（仅限转制前 ERMC / ERVC）对冲金额：{cur} {analysis.get('mpf_offset_applied') or 0:,.2f}",
            f"   * 雇主净应付现金总额：{cur} {analysis.get('net_cash_payable') or 0:,.2f}",
            "3. 支付时限承诺（Cap. 57 s.25）：本公司将于终止雇佣日起 7 天内将上述代通知金、未休年假薪酬及应得工资存入阁下指定薪资银行账户；遣散费将依法于法定限期内结清，且绝不使用雇主强制性 MPF 供款对冲 2025 年 5 月 1 日后之转制后部分。",
            "4. 雇员确认签署：本人已核对上述法定结算明细并确认无误。",
            "",
            "公司授权签署 / Company Chop: _________________   雇员签署 / Employee: _________________",
        ]
        return "\n".join(lines)

    lines = [
        "协商解除劳动合同协议书及费用结清确认单（草稿 · 适用内地《劳动合同法》）",
        "------------------------------------------------------------------------",
        f"日期：{today_str}",
        "甲方（用人单位）：[公司全称]     乙方（员工）：[员工姓名]",
        "",
        "一、经甲乙双方平等协商一致，同意于 [离职日期] 解除双方劳动合同。",
        "二、法定款项核算参考明细：",
    ]
    for it in items:
        lines.append(f"   - {it['name_zh']}：{cur} {it['amount']:,.2f}（依据：{', '.join(it.get('statute_codes') or [])}）")
    lines += [
        f"   * 合计参考基准：{cur} {analysis.get('net_cash_payable') or 0:,.2f}（具体协商金额以双方签字确认为准）",
        "三、双方确认本协议系真实意思表示，不存在欺诈、胁迫或乘人之危情形（《最高人民法院劳动争议司法解释（一）》第35条）。",
        "",
        "甲方盖章：_________________     乙方签字：_________________",
    ]
    return "\n".join(lines)
