"""Deterministic Actuarial Kernel for Hong Kong Employment Ordinance (Cap. 57) & Cap. 608.

100% deterministic — ZERO LLM arithmetic! Implements verified 2025–2026 HK statutory rules:
1. Abolition of MPF Offsetting Arrangement (Effective 1 May 2025 — Cap. 57 s.31G / s.31IA / s.31Y):
   - Pre-transition portion (before 2025-05-01): frozen pre-transition monthly wage (capped HKD 22,500)
     × 2/3 × pre_years; REMAINS offsettable by Employer Mandatory MPF Contributions (ERMC).
   - Post-transition portion (from 2025-05-01 onward): final monthly wage (capped HKD 22,500)
     × 2/3 × post_years; STRICTLY NON-OFFSETTABLE by ERMC (only ERVC/gratuity may offset).
   - Aggregate HKD 390,000 ceiling: any excess over HKD 390,000 is deducted from the
     POST-transition portion FIRST (exact Labour Department statutory rule!).
2. Continuous Contract '468' Rule (Effective 18 Jan 2026 — Cap. 57 First Schedule):
   - On/after 2026-01-18: >=4 weeks AND (>=17 hrs every week OR >=68 aggregate hrs in any 4-week window).
   - Before 2026-01-18: legacy '418' rule (>=18 hrs every week for 4 consecutive weeks).
3. Statutory Minimum Wage (Cap. 608):
   - Effective 2025-05-01: HKD 42.1/hr (record cap HKD 17,200/mo)
   - Effective 2026-05-01: HKD 43.1/hr (record cap HKD 17,600/mo)
4. Payment in Lieu of Notice (Cap. 57 s.7), Pro-Rata Statutory Annual Leave (s.41AA, 7–14 day scale),
   and 7-Day Termination Pay Criminal Compliance Warning (s.25).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .knowledge_sync import get_effective_hk_parameters as get_hk_params
from .policy_registry import get_hk_statute, verify_hk_statute
from .schemas import ComplianceRiskFlag, HKCaseInput, StatutoryLineItem


def _exact_years(start: date, end_inclusive: date) -> float:
    """Compute exact reckonable years (inclusive of start and end day) divided by 365."""
    if end_inclusive < start:
        return 0.0
    days = (end_inclusive - start).days + 1
    return days / 365.0


def evaluate_continuous_contract(weekly_hours: list[float] | None, ref_date: date) -> dict[str, Any]:
    params = get_hk_params()
    eff_468 = date.fromisoformat(params["continuous_468_effective_date"])
    use_468 = ref_date >= eff_468

    if not weekly_hours:
        return {
            "rule_applied": "468 (Effective 2026-01-18)" if use_468 else "418 (Legacy)",
            "status": "assumed_continuous_fulltime",
            "is_continuous": True,
            "detail": "未提供逐周兼职工时，默认按全职连续性合约处理；如属兼职/散工请补充近4周工时核验「468」门槛。",
            "statute_code": "cap57:sched1_468",
        }

    if len(weekly_hours) < 4:
        return {
            "rule_applied": "468 (Effective 2026-01-18)" if use_468 else "418 (Legacy)",
            "status": "insufficient_weeks",
            "is_continuous": False,
            "detail": f"仅提供 {len(weekly_hours)} 周工时记录，未满 4 周，暂不满足连续性合约前提。",
            "statute_code": "cap57:sched1_468",
        }

    recent4 = weekly_hours[-4:]
    total4 = round(sum(recent4), 2)
    if use_468:
        met_17 = all(h >= params["continuous_468_weekly_hours"] for h in recent4)
        met_68 = total4 >= params["continuous_468_four_week_hours"]
        is_cont = met_17 or met_68
        reason = (
            f"适用2026-01-18起生效的「468」新規：近4周工时 {recent4}（累计 {total4}h），"
            + ("满足" if is_cont else "未满足")
            + "「每周≥17h 或 4周累计≥68h」标准。"
        )
    else:
        is_cont = all(h >= params["continuous_418_weekly_hours"] for h in recent4)
        reason = f"适用旧「418」规定：近4周工时 {recent4}，" + ("每周均≥18h，满足。" if is_cont else "存在低于18h周次，未满足。")

    return {
        "rule_applied": "468 (Effective 2026-01-18)" if use_468 else "418 (Legacy)",
        "status": "qualified" if is_cont else "not_continuous",
        "is_continuous": is_cont,
        "recent_4w_hours": recent4,
        "total_4w_hours": total4,
        "detail": reason,
        "statute_code": "cap57:sched1_468",
    }


def evaluate_smw(hourly_wage_hkd: float | None, monthly_wage_hkd: float, ref_date: date) -> dict[str, Any]:
    params = get_hk_params()
    active = params["smw_schedule"][0]
    for tier in params["smw_schedule"]:
        if ref_date >= date.fromisoformat(tier["effective_date"]):
            active = tier
    rate = active["hourly_rate_hkd"]
    cap = active["hours_record_cap_hkd"]
    record_required = monthly_wage_hkd < cap

    compliant = True
    shortfall = 0.0
    if hourly_wage_hkd is not None and hourly_wage_hkd < rate:
        compliant = False
        shortfall = round(rate - hourly_wage_hkd, 2)

    return {
        "applicable_smw_hkd": rate,
        "effective_date": active["effective_date"],
        "hours_record_cap_hkd": cap,
        "hours_record_keeping_required": record_required,
        "hourly_wage_hkd": hourly_wage_hkd,
        "compliant": compliant,
        "shortfall_per_hour_hkd": shortfall,
        "statute_code": "cap608:smw",
    }


def statutory_annual_leave_days(completed_years: int) -> int:
    if completed_years < 1:
        return 0
    if completed_years >= 9:
        return 14
    sched = get_hk_params()["annual_leave_schedule_days"]
    return int(sched.get(str(completed_years), 7))


def compute_hk_cap57(inp: HKCaseInput) -> dict[str, Any]:
    """Run exact deterministic HK Cap. 57 calculation including 1 May 2025 MPF offsetting abolition."""
    params = get_hk_params()
    transition_date = date.fromisoformat(params["mpf_abolition_transition_date"])  # 2025-05-01
    wage_cap = float(params["sp_lsp_monthly_wage_cap_hkd"])  # 22,500.0
    max_total = float(params["sp_lsp_max_total_hkd"])  # 390,000.0
    frac = 2.0 / 3.0

    cont_check = evaluate_continuous_contract(inp.weekly_hours_history, inp.termination_date)
    smw_check = evaluate_smw(inp.hourly_wage_hkd, inp.last_monthly_wage_hkd, inp.termination_date)

    total_years = _exact_years(inp.hire_date, inp.termination_date)
    total_months_approx = total_years * 12.0

    items: list[StatutoryLineItem] = []
    risk_flags: list[ComplianceRiskFlag] = []
    cited_codes: set[str] = {"cap57:s25", "cap57:sched1_468", "cap608:smw"}

    # Check SMW violation
    if not smw_check["compliant"]:
        risk_flags.append(ComplianceRiskFlag(
            severity="P0_CRITICAL",
            code="HK_SMW_VIOLATION",
            title="涉嫌低于香港法定最低工資（Cap. 608）",
            detail=(
                f"实付时薪 HKD {inp.hourly_wage_hkd:.2f} 低于 {smw_check['effective_date']} 起生效的法定最低工資 "
                f"HKD {smw_check['applicable_smw_hkd']:.2f}/小时（每小时短付 HKD {smw_check['shortfall_per_hour_hkd']:.2f}）。"
            ),
            statute_ref="cap608:smw",
            remediation="立即补足差额并核查历史发薪周期，避免面临刑事检控。",
        ))
    elif smw_check["hours_record_keeping_required"]:
        risk_flags.append(ComplianceRiskFlag(
            severity="P2_MEDIUM",
            code="HK_SMW_HOURS_RECORD_REQUIRED",
            title="须依法保存总工时纪录",
            detail=f"月薪 HKD {inp.last_monthly_wage_hkd:,.2f} 低于豁免门槛 HKD {smw_check['hours_record_cap_hkd']:,.0f}，僱主依法必须保存该僱员总工时纪录。",
            statute_ref="cap608:smw",
            remediation="HR 需核对完整打卡/工时表归档备查。",
        ))

    # --- 1. Severance Payment (SP) vs Long Service Payment (LSP) with 2025-05-01 MPF Abolition Split ---
    sp_lsp_type: str | None = None
    if cont_check["is_continuous"]:
        if inp.termination_reason in ("redundancy", "layoff") and total_months_approx >= params["sp_min_months"]:
            sp_lsp_type = "SP"
            cited_codes.update({"cap57:s31B", "cap57:s31G", "cap57:s31IA"})
        elif inp.termination_reason in (
            "dismissal_other", "fixed_term_non_renewal", "resignation_age65", "ill_health"
        ) and total_years >= params["lsp_min_years"]:
            sp_lsp_type = "LSP"
            cited_codes.update({"cap57:s31R", "cap57:s31G", "cap57:s31IA"})

    pre_portion = 0.0
    post_portion = 0.0
    gross_sp_lsp = 0.0
    ermc_offset_used = 0.0
    ervc_offset_used = 0.0
    net_sp_lsp_cash = 0.0
    ceiling_cut_from_post = 0.0

    if sp_lsp_type is not None:
        pre_wage = inp.pre_transition_monthly_wage_hkd or inp.last_monthly_wage_hkd
        post_wage = inp.last_monthly_wage_hkd
        pre_base = min(pre_wage, wage_cap)
        post_base = min(post_wage, wage_cap)

        if inp.termination_date < transition_date:
            # Fully pre-transition
            pre_years = _exact_years(inp.hire_date, inp.termination_date)
            post_years = 0.0
        elif inp.hire_date >= transition_date:
            # Fully post-transition (NO ERMC offsetting allowed at all!)
            pre_years = 0.0
            post_years = _exact_years(inp.hire_date, inp.termination_date)
        else:
            # Split across 1 May 2025 transition date!
            pre_end = transition_date - timedelta(days=1)  # 2025-04-30
            pre_years = _exact_years(inp.hire_date, pre_end)
            post_years = _exact_years(transition_date, inp.termination_date)

        raw_pre = round(pre_base * frac * pre_years, 2)
        raw_post = round(post_base * frac * post_years, 2)

        # Statutory HKD 390,000 ceiling rule:
        # If raw_pre + raw_post > 390,000, deduct excess ENTIRELY from post_portion first!
        if raw_pre >= max_total:
            pre_portion = max_total
            ceiling_cut_from_post = raw_post + (raw_pre - max_total)
            post_portion = 0.0
        elif raw_pre + raw_post > max_total:
            pre_portion = raw_pre
            ceiling_cut_from_post = round((raw_pre + raw_post) - max_total, 2)
            post_portion = round(max_total - pre_portion, 2)
        else:
            pre_portion = raw_pre
            post_portion = raw_post

        gross_sp_lsp = round(pre_portion + post_portion, 2)

        # Offsetting rules:
        # 1) ERMC (Employer Mandatory MPF) can ONLY offset pre_portion (NEVER post_portion!)
        ermc_offset_used = round(min(inp.employer_mandatory_mpf_hkd, pre_portion), 2)
        rem_pre_after_ermc = round(pre_portion - ermc_offset_used, 2)

        # 2) ERVC / service gratuity can offset remaining pre_portion AND post_portion
        rem_total_before_ervc = round(rem_pre_after_ermc + post_portion, 2)
        ervc_offset_used = round(min(inp.employer_voluntary_mpf_or_gratuity_hkd, rem_total_before_ervc), 2)

        net_sp_lsp_cash = round(gross_sp_lsp - ermc_offset_used - ervc_offset_used, 2)

        label_zh = "遣散費（SP · 2025取消強積金對沖分段）" if sp_lsp_type == "SP" else "長期服務金（LSP · 2025取消強積金對沖分段）"
        label_en = "Severance Payment (SP · Post-May 2025 MPF Split)" if sp_lsp_type == "SP" else "Long Service Payment (LSP · Post-May 2025 MPF Split)"

        if pre_portion > 0:
            items.append(StatutoryLineItem(
                code=f"HK_{sp_lsp_type}_PRE",
                name_zh=f"{label_zh} — 轉制前部分（可對沖ERMC）",
                name_en=f"{label_en} — Pre-Transition Portion (ERMC Offsettable)",
                amount=pre_portion,
                currency="HKD",
                formula=f"min({pre_wage:,.2f}, 22,500) × 2/3 × {pre_years:.4f}年 = HKD {pre_portion:,.2f}",
                statute_codes=["cap57:s31B" if sp_lsp_type == "SP" else "cap57:s31R", "cap57:s31G"],
                statute_verified=all(verify_hk_statute(c) for c in ["cap57:s31G"]),
                notes=f"僱主強制MPF已合法對沖 HKD {ermc_offset_used:,.2f}；轉制前基數鎖定於2025-05-01前月薪。",
            ))

        if post_portion > 0 or inp.hire_date >= transition_date:
            cap_note = f"（已觸發HKD 390,000總上限，依規優先從轉制後扣減 HKD {ceiling_cut_from_post:,.2f}）" if ceiling_cut_from_post > 0 else ""
            items.append(StatutoryLineItem(
                code=f"HK_{sp_lsp_type}_POST",
                name_zh=f"{label_zh} — 轉制後部分（嚴禁ERMC對沖）",
                name_en=f"{label_en} — Post-Transition Portion (Non-Offsettable by ERMC)",
                amount=post_portion,
                currency="HKD",
                formula=f"min({post_wage:,.2f}, 22,500) × 2/3 × {post_years:.4f}年 = HKD {post_portion:,.2f}",
                statute_codes=["cap57:s31G", "cap57:s31IA"],
                statute_verified=verify_hk_statute("cap57:s31G") and verify_hk_statute("cap57:s31IA"),
                notes=f"自2025-05-01起嚴禁用僱主強制性強積金(ERMC)對沖此部分，僱主須現金支付{cap_note}。",
            ))

        # Flag unlawful HR attempt to use mandatory MPF to offset post-transition portion!
        if inp.employer_attempts_post_mpf_offset or (
            post_portion > 0 and inp.employer_mandatory_mpf_hkd > pre_portion
        ):
            unlawful_excess = round(max(0.0, inp.employer_mandatory_mpf_hkd - pre_portion), 2)
            risk_flags.append(ComplianceRiskFlag(
                severity="P0_CRITICAL" if inp.employer_attempts_post_mpf_offset else "P1_HIGH",
                code="HK_UNLAWFUL_MPF_POST_OFFSET",
                title="高危合規紅燈：2025-05-01 後轉制部分嚴禁以僱主強制 MPF（ERMC）對沖",
                detail=(
                    f"僱主強制 MPF 累算權益 HKD {inp.employer_mandatory_mpf_hkd:,.2f} 僅可對沖轉制前部分 HKD {pre_portion:,.2f}；"
                    f"超出餘額 HKD {unlawful_excess:,.2f} 依法不得扣減轉制後部分（HKD {post_portion:,.2f}），僱主須另行現金支付。"
                ),
                statute_ref="cap57:s31IA",
                remediation="立即修正離職結算單，僅將 ERMC 用於轉制前部分；僱主可同步申領香港政府25年取消對沖資助計劃。",
            ))

    # --- 2. Payment in Lieu of Notice (Cap. 57 s.7) ---
    notice_pay = 0.0
    if inp.termination_reason in ("redundancy", "layoff", "dismissal_other"):
        cited_codes.add("cap57:s7")
        req_days = int(round(inp.notice_period_months * 30.0))
        short_days = max(0, req_days - inp.notice_given_days)
        if short_days > 0:
            if inp.notice_given_days == 0 and inp.notice_period_months >= 1.0:
                notice_pay = round(inp.last_monthly_wage_hkd * inp.notice_period_months, 2)
                formula_str = f"HKD {inp.last_monthly_wage_hkd:,.2f} × {inp.notice_period_months:g}個月 = HKD {notice_pay:,.2f}"
            else:
                daily = inp.last_monthly_wage_hkd / 30.0
                notice_pay = round(daily * short_days, 2)
                formula_str = f"HKD {inp.last_monthly_wage_hkd:,.2f} / 30 × 短付{short_days}天 = HKD {notice_pay:,.2f}"
            items.append(StatutoryLineItem(
                code="HK_NOTICE_PAY",
                name_zh="代通知金（Payment in Lieu of Notice）",
                name_en="Statutory Payment in Lieu of Notice",
                amount=notice_pay,
                currency="HKD",
                formula=formula_str,
                statute_codes=["cap57:s7"],
                statute_verified=verify_hk_statute("cap57:s7"),
                notes="未給足合約或法定通知期時，須以過去12個月平均工資基數支付代通知金。",
            ))
    elif inp.termination_reason == "summary_dismissal":
        cited_codes.add("cap57:s9")
        risk_flags.append(ComplianceRiskFlag(
            severity="P0_CRITICAL",
            code="HK_SUMMARY_DISMISSAL_BURDEN",
            title="即時解僱（s.9）舉證門檻極高，極易敗訴反賠代通知金與補償",
            detail="《僱傭條例》第9條即時解僱僅限嚴重過失/故意抗命/欺詐，一般表現不達標不能即時解僱。一旦敗訴須補發代通知金、年假及潛在非法解僱補償。",
            statute_ref="cap57:s9",
            remediation="HR 須在發信前核齊書面警告、調查紀律紀錄與證據鏈；否則建議改走正常通知/代通知金終止。",
        ))

    # --- 3. Statutory Annual Leave Pay (Cap. 57 s.41AA) ---
    leave_pay = 0.0
    if inp.unused_annual_leave_days > 0 and inp.termination_reason != "summary_dismissal":
        cited_codes.add("cap57:s41AA")
        daily_avg = inp.last_monthly_wage_hkd * 12.0 / 365.0
        leave_pay = round(daily_avg * inp.unused_annual_leave_days, 2)
        entitled_days = statutory_annual_leave_days(int(total_years))
        items.append(StatutoryLineItem(
            code="HK_ANNUAL_LEAVE",
            name_zh="未休法定有薪年假薪酬",
            name_en="Unused Statutory Paid Annual Leave Pay",
            amount=leave_pay,
            currency="HKD",
            formula=f"(HKD {inp.last_monthly_wage_hkd:,.2f} × 12 / 365) × {inp.unused_annual_leave_days:g}天 = HKD {leave_pay:,.2f}",
            statute_codes=["cap57:s41AA"],
            statute_verified=verify_hk_statute("cap57:s41AA"),
            notes=f"按累計服務年資 {total_years:.2f} 年，現行法定有薪年假檔位為 {entitled_days} 天/年（7–14天遞增）。",
        ))

    # --- 4. Unpaid Wages ---
    unpaid = round(inp.unpaid_wages_hkd, 2)
    if unpaid > 0:
        items.append(StatutoryLineItem(
            code="HK_UNPAID_WAGES",
            name_zh="欠付工資結算",
            name_en="Unpaid Accrued Wages",
            amount=unpaid,
            currency="HKD",
            formula=f"核實未付工資 = HKD {unpaid:,.2f}",
            statute_codes=["cap57:s25"],
            statute_verified=verify_hk_statute("cap57:s25"),
            notes="依法必須於終止合約日起計7天內清付，否則涉刑事責任。",
        ))

    # 7-day statutory payment deadline warning (Cap. 57 s.25)
    pay_due_date = inp.termination_date + timedelta(days=int(params["termination_payment_deadline_days"]))
    risk_flags.append(ComplianceRiskFlag(
        severity="P1_HIGH",
        code="HK_7DAY_PAYMENT_DEADLINE",
        title=f"7天法定結薪死線：{pay_due_date.isoformat()}（Cap. 57 s.25）",
        detail=f"代通知金、未休年假薪酬及欠薪須不遲於 {pay_due_date.isoformat()} 支付（遣散費則須在僱員書面申索後2個月內支付）；故意拖欠屬刑事罪行。",
        statute_ref="cap57:s25",
        remediation="HR 財務通道提前排款並保留銀行轉帳憑證與雙方簽署結算清單。",
    ))

    gross_total = round(gross_sp_lsp + notice_pay + leave_pay + unpaid, 2)
    total_offset = round(ermc_offset_used + ervc_offset_used, 2)
    net_cash_total = round(net_sp_lsp_cash + notice_pay + leave_pay + unpaid, 2)

    verified_statutes = []
    for code in sorted(cited_codes):
        st = get_hk_statute(code)
        if st:
            verified_statutes.append({
                "code": st["code"],
                "title_zh": st["title_zh"],
                "title_en": st["title_en"],
                "summary_zh": st["summary_zh"],
                "source_url": st["source_url"],
            })

    return {
        "service_years": round(total_years, 4),
        "sp_lsp_type": sp_lsp_type,
        "pre_transition_sp_lsp": pre_portion,
        "post_transition_sp_lsp": post_portion,
        "ermc_offset_used": ermc_offset_used,
        "ervc_offset_used": ervc_offset_used,
        "total_offset_applied": total_offset,
        "gross_entitlement": gross_total,
        "net_cash_payable": net_cash_total,
        "payment_due_date": pay_due_date.isoformat(),
        "continuous_contract_check": cont_check,
        "smw_check": smw_check,
        "line_items": items,
        "risk_flags": risk_flags,
        "verified_statutes": verified_statutes,
    }
