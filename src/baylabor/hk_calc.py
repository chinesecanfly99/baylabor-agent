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
   - On/after 2026-01-18: test each week. A short week can use only the preceding three weeks.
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


BENEFIT_SEPARATION_NOTE = (
    "【门槛与福利资格分列】满足连续性合约工时门槛仅确立「连续性合约」身份前提；"
    "具体各项法定福利仍须分别满足法定受雇期与条件（如法定有薪年假须连续受雇满 12 个月、遣散费须满 24 个月、长期服务金须满 5 年、疾病津贴按月累积等）。"
)


def evaluate_continuous_contract(
    weekly_hours: list[float] | None,
    ref_date: date,
    *,
    is_new_employment: bool | None = None,
    same_employer: bool = True,
    reckonable_absences_included: bool = True,
    prior_3w_hours: list[float] | None = None,
) -> dict[str, Any]:
    """Week-by-week verification under HK Labour Department 2026-01-18 '468' rule (or legacy '418').

    Official rule (effective 2026-01-18):
    - Same employer, continuous employment >= 4 weeks (including statutory reckonable absences).
    - Weeks 1–3 of a new employment MUST EACH individually have >= 17 hours (rolling 68h cannot apply
      because there are no 3 immediately preceding weeks!).
    - From Week 4 onward (or any week with 3 immediately preceding weeks with the same employer):
      if a week has < 17 hours, check whether that week + the immediately preceding 3 weeks total >= 68 hours.
    - If only "recent 4 weeks" are provided without prior 3-week history and any of the first 3 weeks is < 17h,
      DO NOT guess: return `status='needs_history_followup'` and `is_continuous=None`.
    """
    params = get_hk_params()
    eff_468 = date.fromisoformat(params["continuous_468_effective_date"])
    use_468 = ref_date >= eff_468
    rule_label = "468 (Effective 2026-01-18)" if use_468 else "418 (Legacy pre-2026-01-18)"

    if not same_employer:
        return {
            "rule_applied": rule_label,
            "status": "different_employer_not_continuous",
            "is_continuous": False,
            "verified_from_hours": True,
            "detail": "非同一雇主之零散受雇周次不可合并计算，不满足香港《僱傭條例》连续性合约前提。",
            "benefit_eligibility_note": BENEFIT_SEPARATION_NOTE,
            "missing_history_questions": [],
            "statute_code": "cap57:sched1_468",
        }

    if not weekly_hours:
        return {
            "rule_applied": rule_label,
            "status": "assumed_continuous_fulltime",
            "is_continuous": True,
            "verified_from_hours": False,
            "detail": "未提供逐周工时记录，暂按全职连续性合约前提处理；如属兼职/排班用工，须补充同一雇主下逐周工时（含应计缺勤）核验「468」门槛。",
            "benefit_eligibility_note": BENEFIT_SEPARATION_NOTE,
            "missing_history_questions": ["如属兼职/非固定工时员工，请补充同一雇主下逐周工时及是否包含法定应计缺勤。"],
            "statute_code": "cap57:sched1_468",
        }

    if len(weekly_hours) < 4:
        return {
            "rule_applied": rule_label,
            "status": "insufficient_weeks",
            "is_continuous": False,
            "verified_from_hours": True,
            "detail": f"仅提供 {len(weekly_hours)} 周工时记录，未满 4 个完整周，暂不满足连续性合约门槛。",
            "benefit_eligibility_note": BENEFIT_SEPARATION_NOTE,
            "missing_history_questions": ["请补充完整连续 4 周及以上之逐周工时记录。"],
            "statute_code": "cap57:sched1_468",
        }

    recent4 = [float(h) for h in weekly_hours[-4:]]
    total4 = round(sum(recent4), 2)

    if not use_468:
        w_min_old = float(params["continuous_418_weekly_hours"])
        week_checks = [
            {
                "week_index": idx + 1,
                "hours": h,
                "result": "PASS_18H" if h >= w_min_old else "FAIL_BELOW_18H",
            }
            for idx, h in enumerate(recent4)
        ]
        is_cont = all(h >= w_min_old for h in recent4)
        reason = (
            f"适用 2026-01-18 前生效的旧「418」规则（复核日 {ref_date.isoformat()}）：近 4 周工时 {recent4}，"
            + ("每周均 ≥18 小时，满足连续性合约工时门槛。" if is_cont else "存在低于 18 小时周次，未满足旧「418」标准。")
        )
        return {
            "rule_applied": rule_label,
            "status": "qualified" if is_cont else "not_continuous",
            "is_continuous": is_cont,
            "verified_from_hours": True,
            "recent_4w_hours": recent4,
            "total_4w_hours": total4,
            "week_by_week": week_checks,
            "detail": reason,
            "benefit_eligibility_note": BENEFIT_SEPARATION_NOTE,
            "missing_history_questions": [],
            "statute_code": "cap57:sched1_468",
        }

    # --- Official 2026-01-18 '468' week-by-week verification ---
    w_min = float(params["continuous_468_weekly_hours"])       # 17.0
    w4_min = float(params["continuous_468_four_week_hours"])   # 68.0
    prefix = [float(h) for h in (prior_3w_hours or [])]
    full_series = prefix + [float(h) for h in weekly_hours]
    eval_start = len(full_series) - 4

    week_checks: list[dict[str, Any]] = []
    missing_questions: list[str] = []
    missing_week_offsets: set[int] = set()
    has_fail = False
    has_unknown = False

    for offset in range(4):
        idx = eval_start + offset
        wk_no = offset + 1
        hrs = full_series[idx]
        if hrs >= w_min:
            week_checks.append({
                "week_index": wk_no,
                "hours": hrs,
                "result": "PASS_17H",
                "rolling_4w_sum": round(sum(full_series[idx - 3 : idx + 1]), 2) if idx >= 3 else None,
            })
        elif idx >= 3:
            # Week has 3 immediately preceding weeks with the same employer -> rolling 68h rule applies!
            from decimal import Decimal
            exact = sum(Decimal(str(v)) for v in full_series[idx - 3 : idx + 1])
            rolling_sum = float(exact)
            if exact >= Decimal(str(w4_min)):
                week_checks.append({
                    "week_index": wk_no,
                    "hours": hrs,
                    "result": "PASS_ROLLING_68H",
                    "rolling_4w_sum": rolling_sum,
                })
            else:
                has_fail = True
                week_checks.append({
                    "week_index": wk_no,
                    "hours": hrs,
                    "result": "FAIL_ROLLING_BELOW_68H",
                    "rolling_4w_sum": rolling_sum,
                })
        elif is_new_employment is True:
            # Confirmed weeks 1–3 of new employment -> NO 3 preceding weeks -> rolling 68h CANNOT apply!
            has_fail = True
            week_checks.append({
                "week_index": wk_no,
                "hours": hrs,
                "result": "FAIL_FIRST_3W_BELOW_17H",
                "rolling_4w_sum": None,
            })
        else:
            # Only contiguous leading weeks may be absent. Never request an
            # already known week or use a later week to fill an earlier gap.
            from decimal import Decimal
            known = sum(Decimal(str(v)) for v in full_series[:idx+1])
            if is_new_employment is False and known >= Decimal(str(w4_min)):
                week_checks.append({"week_index": wk_no, "hours": hrs,
                                    "result": "PASS_ROLLING_68H_LOWER_BOUND",
                                    "rolling_4w_sum": None, "known_minimum": float(known)})
                continue
            has_unknown = True
            offsets = list(range(offset - 3, -eval_start))
            missing_week_offsets.update(offsets)
            week_checks.append({
                "week_index": wk_no, "hours": hrs, "result": "NEEDS_PRIOR_3W_HISTORY",
                "rolling_4w_sum": None, "missing_week_offsets": offsets,
            })

    if missing_week_offsets:
        count = len(missing_week_offsets)
        reference = "现有最早记录" if eval_start else "最近四周"
        employment = "您是否新入职，如此前已在岗，" if is_new_employment is None else ""
        missing_questions.append(
            f"{employment}紧接{reference}之前的{count}周，您在同一雇主处每周分别工作了多少小时？"
        )

    if not reckonable_absences_included:
        has_unknown = True
        missing_questions.append("尚未确认是否已计入《僱傭條例》第一附表规定的应计缺勤（如病假、工伤假或法定假期）。")

    if has_fail:
        is_cont: bool | None = False
        status = "not_continuous"
        failed_wks = [str(w["week_index"]) for w in week_checks if w["result"].startswith("FAIL")]
        reason = (
            f"按 2026-01-18 生效之「468」逐周核对规则：4 周工时 {recent4}（合计 {total4}h），"
            f"但第 {', '.join(failed_wks)} 周未达标（新入职首三周须逐周 ≥17 小时，不能套用滚动 68 小时门槛；或滚动 4 周不足 68 小时），"
            "故该 4 周暂不构成连续性合约。"
        )
    elif has_unknown:
        is_cont = None
        status = "needs_history_followup"
        reason = (
            f"仅提供最近 4 周工时 {recent4}（合计 {total4}h），其中前 3 周存在低于 17 小时的周次且缺少部分前序工时（或未确认是否属新入职首四周及应计缺勤），"
            "依劳工处「468」逐周规则须补充前序工时后方可下最终结论。"
        )
    else:
        is_cont = True
        status = "qualified"
        used_rolling = any(w["result"] == "PASS_ROLLING_68H" for w in week_checks)
        reason = (
            f"按 2026-01-18 生效之「468」逐周核对规则：同一雇主连续 4 周工时 {recent4}（合计 {total4}h），"
            + ("首三周均 ≥17 小时且后续低于 17 小时周次结合紧接前三周 ≥68 小时，满足连续性合约工时门槛。" if used_rolling else "四周逐周均 ≥17 小时，满足连续性合约工时门槛。")
        )

    return {
        "rule_applied": rule_label,
        "status": status,
        "is_continuous": is_cont,
        "verified_from_hours": True,
        "recent_4w_hours": recent4,
        "total_4w_hours": total4,
        "week_by_week": week_checks,
        "detail": reason,
        "benefit_eligibility_note": BENEFIT_SEPARATION_NOTE,
        "missing_week_offsets": sorted(missing_week_offsets),
        "missing_history_questions": missing_questions,
        "statute_code": "cap57:sched1_468",
    }


def evaluate_smw(
    hourly_wage_hkd: float | None,
    monthly_wage_hkd: float | None,
    ref_date: date,
    *,
    total_hours_worked: float | None = None,
    reckonable_wages_hkd: float | None = None,
    non_working_pay_excluded: bool = False,
) -> dict[str, Any]:
    """Screen or verify HK Cap. 608 Statutory Minimum Wage with strict applicability conditions.

    Cap. 608 Basic Principle: SMW compliance is verified per wage period via
    `reckonable_wages (excluding non-working-hour payments) / total_hours_worked >= applicable_smw`.
    A nominal hourly rate or last monthly wage alone is ONLY a preliminary screen, never a final verdict!
    """
    params = get_hk_params()
    active = params["smw_schedule"][0]
    for tier in params["smw_schedule"]:
        if ref_date >= date.fromisoformat(tier["effective_date"]):
            active = tier
    rate = float(active["hourly_rate_hkd"])
    cap = float(active["hours_record_cap_hkd"])
    record_required = (monthly_wage_hkd < cap) if (monthly_wage_hkd is not None and monthly_wage_hkd > 0) else None

    # Mode 1: Full statutory wage-period verification
    if total_hours_worked is not None and total_hours_worked > 0 and reckonable_wages_hkd is not None and non_working_pay_excluded:
        # Only round display values. Assess compliance on the entire wage period.
        from decimal import Decimal, ROUND_HALF_UP
        hours = Decimal(str(total_hours_worked))
        paid = Decimal(str(reckonable_wages_hkd))
        minimum = Decimal(str(rate)) * hours
        gap = max(Decimal("0"), minimum - paid)
        avg_hr = float((paid / hours).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        compliant: bool | None = paid >= minimum
        shortfall = float(gap / hours)
        total_arrears = float(gap.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        return {
            "applicable_smw_hkd": rate,
            "effective_date": active["effective_date"],
            "hours_record_cap_hkd": cap,
            "hours_record_keeping_required": record_required,
            "hourly_wage_hkd": hourly_wage_hkd,
            "effective_wage_period_hourly_hkd": avg_hr,
            "compliant": compliant,
            "verification_level": "verified_wage_period",
            "status": "compliant_verified" if compliant else "non_compliant_verified",
            "shortfall_per_hour_hkd": shortfall,
            "estimated_period_shortfall_hkd": total_arrears,
            "missing_requirements": [],
            "detail": (
                f"已按工资期总工时（{total_hours_worked:g}h）与剔除非工作时数款项后的可计工资（HKD {reckonable_wages_hkd:,.2f}）核定："
                f"本期最低工资总额 HKD {minimum:,f}，按未舍入总额核对，{'达标' if compliant else '未达标'}。"
            ),
            "statute_code": "cap608:smw",
        }

    # Mode 2: Preliminary screen only (insufficient wage-period data for final determination)
    missing: list[str] = []
    if total_hours_worked is None or total_hours_worked <= 0:
        missing.append("工资期起止与该工资期总工作时数（Total Hours Worked）")
    if reckonable_wages_hkd is None:
        missing.append("该工资期可计入最低工资的工资总额（Reckonable Wages）")
    if not non_working_pay_excluded:
        missing.append("确认已剔除非工作时数款项（休息日薪酬、法定假日薪酬、年假/病假/产假薪酬等）")

    if hourly_wage_hkd is not None and hourly_wage_hkd < rate:
        shortfall = round(rate - hourly_wage_hkd, 2)
        return {
            "applicable_smw_hkd": rate,
            "effective_date": active["effective_date"],
            "hours_record_cap_hkd": cap,
            "hours_record_keeping_required": record_required,
            "hourly_wage_hkd": hourly_wage_hkd,
            "effective_wage_period_hourly_hkd": None,
            "compliant": False,
            "verification_level": "preliminary_nominal_screen",
            "status": "preliminary_below_smw_risk",
            "shortfall_per_hour_hkd": shortfall,
            "estimated_period_shortfall_hkd": None,
            "missing_requirements": missing,
            "detail": (
                f"【初筛预警·非最终违法认定】标称时薪 HKD {hourly_wage_hkd:.2f} 低于 {active['effective_date']} 起生效的法定最低工资 "
                f"HKD {rate:.2f}/小时（标称差额 HKD {shortfall:.2f}/h）；最终是否违法及精确欠款须补充工资期总工时与可计工资核定。"
            ),
            "statute_code": "cap608:smw",
        }

    return {
        "applicable_smw_hkd": rate,
        "effective_date": active["effective_date"],
        "hours_record_cap_hkd": cap,
        "hours_record_keeping_required": record_required,
        "hourly_wage_hkd": hourly_wage_hkd,
        "effective_wage_period_hourly_hkd": None,
        "compliant": None,
        "preliminary_nominal_ok": (hourly_wage_hkd is not None and hourly_wage_hkd >= rate),
        "verification_level": "insufficient_data_preliminary",
        "status": "needs_wage_period_verification",
        "shortfall_per_hour_hkd": None,
        "estimated_period_shortfall_hkd": None,
        "missing_requirements": missing,
        "detail": (
            f"【初筛信息不足·不可视为全项合规】尚未提供工资期总工时与剔除非工作时数款项后的可计工资；"
            f"仅凭单一标称时薪/月薪不能作出 Cap.608 最终合规判定（当前生效标准 HKD {rate:.2f}/小时）。"
        ),
        "statute_code": "cap608:smw",
    }


def evaluate_smw_segments(
    segments: list[tuple[date, float | None]],
    reckonable_wages_hkd: float | None,
    *,
    non_working_pay_excluded: bool = False,
) -> dict[str, Any]:
    """Check a single wage period split into dated work segments (Cap. 608).

    Each date identifies the hours worked under that day's rate. The caller
    must split hours at every rate change. Never sum deficits across segments.
    """
    from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

    def number(raw: Any) -> Decimal:
        try:
            value = Decimal(str(raw))
        except InvalidOperation as exc:
            raise ValueError("invalid hours or wages") from exc
        if not value.is_finite() or not 0 <= value <= 10_000_000:
            raise ValueError("invalid hours or wages")
        return value

    if not segments:
        raise ValueError("missing dated segments")
    tiers = sorted(get_hk_params()["smw_schedule"], key=lambda t: t["effective_date"])
    minimum = Decimal(0)
    hours_total = Decimal(0)
    missing: list[str] = []
    lines = []
    for day, raw_hours in segments:
        if type(day) is not date:
            raise ValueError("expected a work date")
        tier = next((t for t in reversed(tiers) if t["effective_date"] <= day.isoformat()), None)
        if not tier:
            raise ValueError("rate unavailable for work date")
        rate = number(tier["hourly_rate_hkd"])
        hours = number(raw_hours) if raw_hours is not None else None
        amount = None
        if hours is None:
            missing.append(f"请补充 {day.isoformat()} 所属分段的工作时数。")
        else:
            hours_total += hours
            amount = rate * hours
            minimum += amount
        lines.append({"work_date": day.isoformat(), "effective_date": tier["effective_date"],
                      "hours": hours, "rate_hkd": rate, "minimum_hkd": amount})
    if not missing and hours_total == 0:
        missing.append("请核实该工资期的工作时数。")
    total = None if missing else minimum
    paid = None if reckonable_wages_hkd is None else number(reckonable_wages_hkd)
    if paid is None:
        missing.append("请补充该工资期内的可计工资总额。")
    if not non_working_pay_excluded:
        missing.append("请确认是否已剔除非工作时间款项。")
    gap = None
    if not missing and paid is not None:
        gap = max(Decimal(0), minimum - paid)
    return {
        "statute_code": "cap608:smw",
        "segments": lines,
        "minimum_hkd": total,
        "missing_requirements": missing,
        "compliant": None if gap is None else gap == 0,
        "estimated_period_shortfall_hkd": (
            None if gap is None else gap.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        ),
        "source_url": "https://www.labour.gov.hk/eng/erb/smw_cal/smw_cal.html",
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

    cont_check = evaluate_continuous_contract(
        inp.weekly_hours_history,
        inp.termination_date,
        is_new_employment=inp.is_new_employment_468,
        same_employer=inp.same_employer_468,
        reckonable_absences_included=inp.reckonable_absences_included_468,
        prior_3w_hours=inp.prior_3w_hours_468,
    )
    smw_check = evaluate_smw(
        inp.hourly_wage_hkd,
        inp.last_monthly_wage_hkd,
        inp.termination_date,
        total_hours_worked=inp.wage_period_total_hours,
        reckonable_wages_hkd=inp.wage_period_reckonable_wages_hkd,
        non_working_pay_excluded=inp.wage_period_non_working_pay_excluded,
    )

    total_years = _exact_years(inp.hire_date, inp.termination_date)
    total_months_approx = total_years * 12.0

    items: list[StatutoryLineItem] = []
    risk_flags: list[ComplianceRiskFlag] = []
    calculation_gaps: list[str] = []
    cited_codes: set[str] = {"cap57:s25", "cap57:sched1_468", "cap608:smw"}

    if cont_check["status"] == "needs_history_followup":
        calculation_gaps.extend(cont_check.get("missing_history_questions") or [])
        risk_flags.append(ComplianceRiskFlag(
            severity="P1_HIGH",
            code="HK_468_HISTORY_REQUIRED",
            title="连续性合约「468」前序工时待补充（暂不宣告最终资格）",
            detail=cont_check["detail"],
            statute_ref="cap57:sched1_468",
            remediation="请补充低于 17 小时周次紧接前三周在同一雇主处的工时及应计缺勤记录，再核定各项连续性合约福利资格。",
        ))

    # Check SMW status (strictly distinguish verified wage-period violation vs preliminary nominal screen vs missing data)
    if smw_check["compliant"] is False:
        is_verified_smw = smw_check["verification_level"] == "verified_wage_period"
        risk_flags.append(ComplianceRiskFlag(
            severity="P0_CRITICAL" if is_verified_smw else "P1_HIGH",
            code="HK_SMW_VIOLATION",
            title="已核实低于香港法定最低工資（Cap. 608）" if is_verified_smw else "初筛低于香港法定最低工資风险（待核工资期总工时与可计工资）",
            detail=smw_check["detail"],
            statute_ref="cap608:smw",
            remediation=(
                "立即补足差额并核查历史发薪周期，避免面临刑事检控。"
                if is_verified_smw
                else "请核对工资期总工作时数与剔除非工作时数款项后的可计工资总额，再确认最终违法与精确欠款。"
            ),
        ))
        if not is_verified_smw:
            calculation_gaps.extend(smw_check.get("missing_requirements") or [])
    elif smw_check["hours_record_keeping_required"]:
        risk_flags.append(ComplianceRiskFlag(
            severity="P2_MEDIUM",
            code="HK_SMW_HOURS_RECORD_REQUIRED",
            title="须依法保存总工时纪录（且单凭标称月薪不可作最低工资全项合规结论）",
            detail=f"月薪 HKD {inp.last_monthly_wage_hkd:,.2f} 低于豁免门槛 HKD {smw_check['hours_record_cap_hkd']:,.0f}，僱主依法必须保存该僱员总工时纪录，并按工资期核对可计工资。",
            statute_ref="cap608:smw",
            remediation="HR 需核对完整打卡/工时表与非工作时数款项剔除明细归档备查。",
        ))

    # --- 1. Severance Payment (SP) vs Long Service Payment (LSP) with 2025-05-01 MPF Abolition Split ---
    sp_lsp_type: str | None = None
    if cont_check["is_continuous"] is True:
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

    # --- 2. Payment in Lieu of Notice (Cap. 57 s.7 — 12-Month Average Wage / 713 Ordinance) ---
    notice_pay = 0.0
    if inp.termination_reason in ("redundancy", "layoff", "dismissal_other"):
        cited_codes.add("cap57:s7")
        req_days = int(round(inp.notice_period_months * 30.0))
        short_days = max(0, req_days - inp.notice_given_days)
        if short_days > 0:
            has_verified_amw = inp.avg_monthly_wage_12m_hkd is not None
            has_verified_adw = inp.avg_daily_wage_12m_hkd is not None
            if inp.has_variable_pay_or_disregarded_periods and not (has_verified_amw or has_verified_adw):
                gap_msg = (
                    "代通知金（Cap.57 s.7）暂停确定性出数：存在浮动佣金/津贴或 713 不予计算日数（病假/无薪假/产假/工伤等），"
                    "须补充通知/终止日前 12 个月完整工资总额与剔除日数后按平均月薪/平均日薪核算。"
                )
                calculation_gaps.append(gap_msg)
                risk_flags.append(ComplianceRiskFlag(
                    severity="P1_HIGH",
                    code="HK_713_NOTICE_DATA_MISSING",
                    title="代通知金缺少 713 平均工资及剔除期资料（已停止简化估算）",
                    detail=gap_msg,
                    statute_ref="cap57:s7",
                    remediation="请补充过去 12 个月工资明细及需剔除的未支取全薪日数与对应款项。",
                ))
            else:
                is_prelim_notice = not (has_verified_amw or has_verified_adw or inp.wage_fixed_no_713_exclusions)
                notice_gaps = (
                    [
                        "尚未核实通知/终止日前 12 个月平均月薪/平均日薪（Cap.57 s.7 / 713 条例）",
                        "尚未核实是否存在浮动佣金、津贴或须剔除的不予计算期间及对应款项",
                    ]
                    if is_prelim_notice
                    else []
                )
                if inp.notice_given_days == 0 and inp.notice_period_months >= 1.0:
                    base_amw = inp.avg_monthly_wage_12m_hkd or inp.last_monthly_wage_hkd
                    notice_pay = round(base_amw * inp.notice_period_months, 2)
                    basis_tag = "12个月平均月薪" if has_verified_amw else ("已确认固定月薪" if inp.wage_fixed_no_713_exclusions else "最后月薪初筛（未核713平均工资）")
                    formula_str = f"HKD {base_amw:,.2f}（{basis_tag}）× {inp.notice_period_months:g}個月 = HKD {notice_pay:,.2f}"
                else:
                    daily_base = inp.avg_daily_wage_12m_hkd or (
                        (inp.avg_monthly_wage_12m_hkd or inp.last_monthly_wage_hkd) * 12.0 / 365.0
                    )
                    notice_pay = round(daily_base * short_days, 2)
                    basis_tag = "12个月平均日薪" if has_verified_adw else "年化日薪初筛（须按12个月平均日薪复核）"
                    formula_str = f"HKD {daily_base:,.2f}/日（{basis_tag}）× 短付{short_days}天 = HKD {notice_pay:,.2f}"
                items.append(StatutoryLineItem(
                    code="HK_NOTICE_PAY",
                    name_zh="代通知金（Payment in Lieu of Notice）",
                    name_en="Statutory Payment in Lieu of Notice",
                    amount=notice_pay,
                    currency="HKD",
                    formula=formula_str,
                    statute_codes=["cap57:s7"],
                    statute_verified=verify_hk_statute("cap57:s7"),
                    is_preliminary_estimate=is_prelim_notice,
                    applicability_gaps=notice_gaps,
                    notes=(
                        "依 Cap.57 s.7 须按通知/终止日前 12 个月平均月薪（按月计通知期）或平均日薪（按日计通知期）并剔除不予计算期间与工资；"
                        + ("当前以单一最后月薪作初筛估算，未核实 713 剔除项前不作最终法定定论。" if is_prelim_notice else "已按确认的 12 个月平均工资/固定月薪口径核算。")
                    ),
                ))
                if is_prelim_notice:
                    calculation_gaps.extend(notice_gaps)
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

    # --- 3. Statutory Annual Leave Pay (Cap. 57 s.41AA — 12-Month Average Daily Wage / 713 Ordinance) ---
    leave_pay = 0.0
    if inp.unused_annual_leave_days > 0 and inp.termination_reason != "summary_dismissal":
        cited_codes.add("cap57:s41AA")
        if cont_check["is_continuous"] is False:
            calculation_gaps.append("未满足连续性合约门槛，依法不产生 Cap.57 s.41AA 法定有薪年假（合约另行约定福利除外）。")
        elif cont_check["is_continuous"] is None:
            calculation_gaps.append("连续性合约「468」前序工时待核实，暂不给出法定有薪年假确定金额。")
        elif inp.has_variable_pay_or_disregarded_periods and inp.avg_daily_wage_12m_hkd is None:
            gap_msg = (
                "未休年假薪酬（Cap.57 s.41AA）暂停确定性出数：存在浮动佣金/津贴或 713 不予计算日数，"
                "须补充终止/放假日前 12 个月可计工资总额与剔除日数以计算法定平均日薪（ADW）。"
            )
            calculation_gaps.append(gap_msg)
            risk_flags.append(ComplianceRiskFlag(
                severity="P1_HIGH",
                code="HK_713_LEAVE_DATA_MISSING",
                title="年假薪酬缺少 713 平均日薪及剔除期资料（已停止简化估算）",
                detail=gap_msg,
                statute_ref="cap57:s41AA",
                remediation="请补充终止日前 12 个月工资与剔除日数明细。",
            ))
        else:
            has_verified_adw = inp.avg_daily_wage_12m_hkd is not None
            is_prelim_leave = not (has_verified_adw or inp.wage_fixed_no_713_exclusions)
            leave_gaps = (
                [
                    "尚未核实终止日前 12 个月平均日薪（ADW）及 713 剔除日数/工资",
                    "法定有薪年假须连续受雇满 12 个月（未满 12 个月须核对满 3 个月按比例年假适用条件）",
                ]
                if is_prelim_leave
                else []
            )
            daily_avg = inp.avg_daily_wage_12m_hkd or (inp.last_monthly_wage_hkd * 12.0 / 365.0)
            leave_pay = round(daily_avg * inp.unused_annual_leave_days, 2)
            entitled_days = statutory_annual_leave_days(int(total_years))
            formula_str = (
                f"HKD {daily_avg:,.2f}（12个月ADW）× {inp.unused_annual_leave_days:g}天 = HKD {leave_pay:,.2f}"
                if has_verified_adw
                else f"(HKD {inp.last_monthly_wage_hkd:,.2f} × 12 / 365 初筛日薪) × {inp.unused_annual_leave_days:g}天 = HKD {leave_pay:,.2f}"
            )
            items.append(StatutoryLineItem(
                code="HK_ANNUAL_LEAVE",
                name_zh="未休法定有薪年假薪酬",
                name_en="Unused Statutory Paid Annual Leave Pay",
                amount=leave_pay,
                currency="HKD",
                formula=formula_str,
                statute_codes=["cap57:s41AA"],
                statute_verified=verify_hk_statute("cap57:s41AA"),
                is_preliminary_estimate=is_prelim_leave,
                applicability_gaps=leave_gaps,
                notes=(
                    f"按累计服务年资 {total_years:.2f} 年，法定年假档位参考 {entitled_days} 天/年（7–14天递增）；"
                    + ("当前以最后月薪折算初筛，须按终止日前 12 个月平均日薪（剔除不予计算期间与工资）复核。" if is_prelim_leave else "已按确认的 12 个月平均日薪口径核算。")
                ),
            ))
            if is_prelim_leave:
                calculation_gaps.extend(leave_gaps)

    if any(it.is_preliminary_estimate for it in items):
        risk_flags.append(ComplianceRiskFlag(
            severity="P2_MEDIUM",
            code="HK_713_AVERAGE_WAGE_UNVERIFIED",
            title="部分项目以单一月薪初筛（须按 713 条例 12 个月平均工资与剔除项复核）",
            detail="代通知金（s.7）及未休年假薪酬（s.41AA）依法应按相关 12 个月平均工资并剔除不予计算期间及对应款项；若存在浮动佣金、津贴或病假/无薪假等，请补充 12 个月薪资明细后复核。",
            statute_ref="cap57:s7",
            remediation="核对过去 12 个月完整工资单及出勤表，区分固定月薪与变动薪酬及剔除日数。",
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
        "calculation_gaps": list(dict.fromkeys(calculation_gaps)),
        "line_items": items,
        "risk_flags": risk_flags,
        "verified_statutes": verified_statutes,
    }
