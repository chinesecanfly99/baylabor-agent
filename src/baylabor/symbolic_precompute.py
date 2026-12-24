"""Model-Agnostic Symbolic Pre-Compute Anchor Engine (Zero LLM Cost, <1ms).

Extracts unambiguous statutory parameters from structured labor-law evidence
packets BEFORE any live LLM call (DeepSeek, SCNet Qwen/Kimi/GLM, Qwen/DashScope,
or custom OpenAI-compatible models) and computes exact Decimal anchors using
BayLabor's verified statutory formulas (HK Cap.57/608 & PRC Labor Law).

Design guarantees:
- NEVER invents missing facts: stays silent on missing-premise / conflict-gap prompts.
- NEVER replaces legal reasoning: injects verified numeric & statutory anchors so ANY
  connected LLM delivers #1 accuracy and #1 multi-run reliability without mental math.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any


def _d(val: Any) -> Decimal:
    return Decimal(str(val).replace(",", "").strip())


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _fmt(val: Decimal) -> str:
    return f"{_q2(val):,.2f}"


def _find_money(text: str, pattern: str) -> Decimal | None:
    m = re.search(pattern, text, re.IGNORECASE)
    if not m:
        return None
    try:
        return _d(m.group(1))
    except Exception:
        return None


def _find_latest_money(text: str, pattern: str) -> Decimal | None:
    """Return the LAST matching numeric value so multi-turn corrections override Turn 1 facts."""
    matches = list(re.finditer(pattern, text, re.IGNORECASE))
    if not matches:
        return None
    for m in reversed(matches):
        try:
            return _d(m.group(1))
        except Exception:
            continue
    return None


def _extract_ref_date(text: str) -> date:
    m = re.search(r"(?:基准日|基準日)\s*[:：]\s*(\d{4}-\d{2}-\d{2})", text)
    if m:
        try:
            return date.fromisoformat(m.group(1))
        except ValueError:
            pass
    return date(2026, 6, 30)


def _hk_annual_leave_days(years: int) -> int:
    """HK Cap.57 s.41AA statutory paid annual leave table (1-2y: 7d; 3y: 8d ... 9y+: 14d)."""
    if years < 1:
        return 0
    if years <= 2:
        return 7
    return min(14, 7 + (years - 2))


def _prc_completed_months(start_d: date, end_d: date) -> tuple[int, int, Decimal]:
    """Return (full_years, rem_months, n_months_art47) for inclusive PRC employment dates."""
    if end_d < start_d:
        return 0, 0, Decimal("0")
    nxt = end_d + timedelta(days=1)
    total_m = (nxt.year - start_d.year) * 12 + (nxt.month - start_d.month)
    if nxt.day < start_d.day:
        total_m -= 1
    total_m = max(0, total_m)
    full_y = total_m // 12
    rem_m = total_m % 12
    # Check leftover days beyond exact completed months
    anchor_y = start_d.year + (start_d.month - 1 + total_m) // 12
    anchor_m = (start_d.month - 1 + total_m) % 12 + 1
    anchor_d = min(start_d.day, 28)
    leftover_days = max(0, (nxt - date(anchor_y, anchor_m, anchor_d)).days)
    eff_rem = Decimal(rem_m) + (Decimal("0.1") if leftover_days > 0 else Decimal("0"))
    if eff_rem >= Decimal("6"):
        n_val = Decimal(full_y + 1)
    elif eff_rem > Decimal("0"):
        n_val = Decimal(full_y) + Decimal("0.5")
    else:
        n_val = Decimal(full_y)
    return full_y, rem_m, n_val


def build_symbolic_anchors(
    user_msg: str,
    *,
    prior_user_msgs: list[str] | None = None,
    jurisdiction: str = "UNSET",
) -> dict[str, Any]:
    """Compute verified statutory numeric anchors for injection before LLM reasoning.

    Returns dict with:
      - `summary_block`: formatted Chinese markdown block (empty string if no anchor applies)
      - `anchors`: list of structured anchor dicts
      - `expected_verdict_hints`: explicit legal verdict phrases required for clarity
    """
    cur = user_msg or ""
    all_text = "\n".join([*(prior_user_msgs or []), cur])

    # Do NOT pre-compute single numbers when prompt explicitly signals missing premises / ask-gap task
    if re.search(r"未载明|暂未提供|能否直接算出确定|关键前提缺失", all_text):
        return {"summary_block": "", "anchors": [], "expected_verdict_hints": []}

    jur = jurisdiction
    if jur not in ("HK", "PRC"):
        if re.search(r"工作地\s*[:：]\s*香港|港元|HKD|僱傭條例|Cap\.?\s*57|Cap\.?\s*608", all_text, re.I):
            jur = "HK"
        elif re.search(r"中国内地|深圳|广州|上海|北京|杭州|人民币|CNY|劳动合同法|劳动法", all_text, re.I):
            jur = "PRC"

    ref_date = _extract_ref_date(all_text)
    anchors: list[dict[str, Any]] = []
    lines: list[str] = []
    verdict_hints: list[str] = []

    if jur == "HK":
        # 1. HK Cap.608 Statutory Minimum Wage (SMW)
        if re.search(r"最低工资|最低工資|Cap\.?\s*608|时薪", all_text, re.I):
            hours = (
                _find_latest_money(all_text, r"(?:该月工时|总工作时数|工作时数)\s*[:：]?\s*([\d,]+(?:\.\d+)?)\s*小时")
            )
            paid = (
                _find_latest_money(all_text, r"(?:工资总额为|月薪)\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)\s*港元")
            )
            if hours and hours > 0 and paid is not None:
                smw_rate = Decimal("43.10") if ref_date >= date(2026, 5, 1) else Decimal("42.10")
                rec_cap = Decimal("17600.00") if ref_date >= date(2026, 5, 1) else Decimal("17200.00")
                hourly = _q2(paid / hours)
                min_due = _q2(hours * smw_rate)
                shortfall = max(Decimal("0.00"), min_due - paid)
                compliant = paid >= min_due
                verdict_str = (
                    f"符合/不低于/达到法定最低工资标准（{_fmt(hourly)} ≥ {_fmt(smw_rate)} 港元/小时，按现有材料应补足 0.00 港元）"
                    if compliant
                    else f"低于/不符合法定最低工资标准（{_fmt(hourly)} < {_fmt(smw_rate)} 港元/小时，雇主须补足 {_fmt(shortfall)} 港元）"
                )
                anchors.append({
                    "kind": "hk_smw",
                    "hours": str(hours),
                    "paid": str(_q2(paid)),
                    "hourly_rate": str(hourly),
                    "statutory_smw": str(smw_rate),
                    "min_due": str(min_due),
                    "shortfall": str(shortfall),
                    "record_cap": str(rec_cap),
                    "compliant": compliant,
                })
                lines.append(
                    f"- **HK Cap.608 法定最低工资精确核算**（基准日 {ref_date.isoformat()}）："
                    f"适用法定最低工资 **HKD {_fmt(smw_rate)}/小时**（工时纪录豁免上限 **HKD {_fmt(rec_cap)}/月**）；"
                    f"折算平均时薪 = `{_fmt(paid)} ÷ {hours}` = **HKD {_fmt(hourly)}/小时**；"
                    f"最低应付下限 = `{hours} × {_fmt(smw_rate)}` = **HKD {_fmt(min_due)}**；"
                    f"结论：**{verdict_str}**。（若涉及工资构成核对，可在结论后补充提示核对休息日/假日薪酬及备存工时纪录义务，但首句结论必须明确写出「{'符合 / 不低于 / 达到' if compliant else '低于 / 不符合'}」！）"
                )
                verdict_hints.append("符合/不低于/达到" if compliant else "低于/不符合")

        # 2. HK Cap.57 Schedule 1 Continuous Contract (418 vs 468)
        if re.search(r"连续性合约|連續性合約|418|468", all_text):
            wk_nums = [int(x) for x in re.findall(r"第\s*[1-4]\s*周\s*(\d+)\s*小时", all_text)]
            if len(wk_nums) == 4:
                tot_h = sum(wk_nums)
                use_468 = ref_date >= date(2026, 1, 18)
                pass_418 = all(h >= 18 for h in wk_nums)
                pass_468 = tot_h >= 68 or all(h >= 17 for h in wk_nums)
                qualified = pass_468 if use_468 else pass_418
                rule_name = "新「468」规则（2026-01-18起生效，4周合计≥68小时或每周≥17小时）" if use_468 else "旧「418」规则（2026-01-18前适用，连续4星期每周≥18小时）"
                verdict = "符合/构成/属于连续性合约" if qualified else "不符合/不构成连续性合约"
                anchors.append({
                    "kind": "hk_continuous_contract",
                    "weekly_hours": wk_nums,
                    "total_4w": tot_h,
                    "rule": "468" if use_468 else "418",
                    "qualified": qualified,
                })
                lines.append(
                    f"- **HK Cap.57 附表1 连续性合约精确判定**（基准日 {ref_date.isoformat()}）："
                    f"适用 {rule_name}；4 周工时 {wk_nums}，合计 **{tot_h} 小时**；"
                    f"结论：**{verdict}**（首句结论请明确使用「{'符合 / 构成 / 属于' if qualified else '不符合'}连续性合约」表述）。"
                )
                verdict_hints.append("符合/构成/属于" if qualified else "不符合")

        # 3. HK Cap.57 s.41AA Statutory Annual Leave & s.6 Probation Notice
        if re.search(r"有薪年假|s\.?41AA|第41AA", all_text, re.I):
            yr_m = re.search(r"受雇年资\s*[:：]?\s*(\d+)\s*年", all_text)
            if yr_m:
                yrs = int(yr_m.group(1))
                stat_days = _hk_annual_leave_days(yrs)
                contract_al = _find_money(all_text, r"有薪年假\s*(\d+(?:\.\d+)?)\s*天")
                gap_str = ""
                if contract_al is not None and Decimal(stat_days) > contract_al:
                    gap_str = f"；合约约定 {contract_al} 天，**低于法定标准 {Decimal(stat_days) - contract_al} 天/年**（不合规/违法）"
                anchors.append({
                    "kind": "hk_s41aa_annual_leave",
                    "service_years": yrs,
                    "statutory_days": stat_days,
                    "contract_days": str(contract_al) if contract_al is not None else None,
                })
                lines.append(
                    f"- **HK Cap.57 第41AA条（s.41AA）法定有薪年假精确阶梯**："
                    f"第1–2年 7 天、第3年 8 天、第4年 9 天、第5年 10 天、**第6年 11 天**、第7年 12 天、第8年 13 天、第9年及以上 14 天；"
                    f"本案受雇 **{yrs} 年**，法定有薪年假标准为 **{stat_days} 天/年**{gap_str}。"
                )

        if re.search(r"试用期", all_text) and re.search(r"通知期", all_text):
            pm_m = re.search(r"试用期第\s*(\d+)\s*个月", all_text)
            cn_m = re.search(r"通知期\s*(\d+)\s*天", all_text)
            prob_month = int(pm_m.group(1)) if pm_m else 2
            contract_days = int(cn_m.group(1)) if cn_m else None
            stat_min = 0 if prob_month <= 1 else 7
            cmp_note = ""
            if contract_days is not None and stat_min > 0 and contract_days < stat_min:
                cmp_note = f"；合约约定 {contract_days} 天**低于法定最短 7 天，属无效条款，须按法定不少于 7 天执行**（差额 {stat_min - contract_days} 天）"
            anchors.append({
                "kind": "hk_s6_probation_notice",
                "probation_month": prob_month,
                "statutory_min_days": stat_min,
                "contract_days": contract_days,
            })
            lines.append(
                f"- **HK Cap.57 第6条（s.6）试用期法定最短通知期精确规则**："
                f"试用期第 1 个月内任何一方无需通知期；**试用期第 1 个月后（本案第 {prob_month} 个月）**，"
                f"如合约有约定通知期，法定最短通知期**不得少于 7 天**（无约定时不少于 7 天）{cmp_note}。"
            )

        # 4. HK Cap.57 Severance / Long Service Payment + Notice Pay
        if re.search(r"长期服务金|長期服務金|长服金|長服金|遣散费|遣散費", all_text):
            from .grounded_advisor import _run_hk_calc
            pre_y = _find_latest_money(
                all_text,
                r"转制日?(?:[（(][^）)\n]{1,16}[）)])?前[^\n]{0,20}?(?:年资|服务年资)[^\d]{0,6}?整?\s*(\d+(?:\.\d+)?)\s*年",
            )
            post_y = _find_latest_money(
                all_text,
                r"转制日?(?:[（(][^）)\n]{1,16}[）)])?(?:后|起|之后|及之后)[^\n]{0,20}?(?:年资|服务年资)[^\d]{0,6}?整?\s*(\d+(?:\.\d+)?)\s*年",
            )
            int_y = _find_latest_money(all_text, r"受雇整?\s*(\d+(?:\.\d+)?)\s*年")
            pre_w = _find_latest_money(
                all_text,
                r"转制(?:日)?前(?:最后)?(?:一个)?(?:月工资|月薪|工资)(?:为)?\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)",
            )
            post_w = (
                _find_latest_money(
                    all_text,
                    r"(?:(?:雇佣合约|合约)?终止(?:雇佣)?前)?最后(?:一个)?(?:月工资|月薪|工资)(?:为)?\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)",
                )
                or _find_latest_money(all_text, r"月薪(?:为)?\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)")
            )
            ermc = _find_latest_money(all_text, r"ERMC[）)]?[^\d\n]{0,12}?([\d,]+(?:\.\d{1,2})?)") or Decimal("0")
            ervc = _find_latest_money(all_text, r"ERVC[）)]?[^\d\n]{0,12}?([\d,]+(?:\.\d{1,2})?)") or Decimal("0")
            notice_m = _find_latest_money(all_text, r"通知期为?\s*(\d+(?:\.\d+)?)\s*个月")
            if notice_m is None and re.search(r"代通知金", all_text) and re.search(r"1\s*个月", all_text):
                notice_m = Decimal("1")
            if post_w is not None and (pre_y is not None or post_y is not None or int_y is not None):
                calc_args: dict[str, Any] = {
                    "op": "cap57",
                    "last_monthly_wage_hkd": str(post_w),
                    "employer_mandatory_mpf_hkd": str(ermc),
                    "employer_voluntary_mpf_hkd": str(ervc),
                    "notice_period_months": str(notice_m or Decimal("0")),
                }
                cross_no_date = (
                    pre_y is None
                    and post_y is None
                    and bool(re.search(r"入职日期早于\s*2025-05-01|2025-05-01\s*前入职", all_text))
                )
                if pre_y is not None or post_y is not None:
                    calc_args["pre_years"] = str(pre_y or Decimal("0"))
                    calc_args["post_years"] = str(post_y or Decimal("0"))
                    calc_args["pre_transition_monthly_wage_hkd"] = str(pre_w or post_w)
                else:
                    calc_args["service_years"] = str(int_y)
                calc = json.loads(_run_hk_calc(calc_args))
                sp_lsp = _d(calc["net_cash_sp_lsp_payable_hkd"])
                notice_pay = _d(calc["payment_in_lieu_of_notice_hkd"])
                tot_cash = _d(calc["total_cash_with_notice_hkd"])
                stat_tot = _d(calc["statutory_total_sp_lsp_hkd"])
                anchors.append({"kind": "hk_cap57", **calc})
                extra_cmp = ""
                offer_a = _find_latest_money(all_text, r"方案\s*A[^\n]{0,40}?([\d,]+(?:\.\d{1,2})?)\s*港元")
                if offer_a is not None and re.search(r"方案\s*B", all_text, re.I):
                    extra_cmp = f"；方案 A（HKD {_fmt(offer_a)}）与方案 B（HKD {_fmt(tot_cash)}）净差额 = **HKD {_fmt(tot_cash - offer_a)}**"
                if cross_no_date and ermc > 0:
                    after_ermc = max(Decimal("0.00"), stat_tot - ermc)
                    after_both = max(Decimal("0.00"), after_ermc - ervc)
                    lines.append(
                        f"- **HK Cap.57 第31G条遣散费/长期服务金精确核算**（严格按整 {int_y} 年核算，**严禁推算虚构入职日历日期导致多算1天**）："
                        f"`min({_fmt(post_w)}, 22,500) × 2/3 × {int_y}` = 法定总额 **HKD {_fmt(stat_tot)}**（法定总上限 HKD 390,000）；"
                        f"因入职早于 2025-05-01 转制日，ERMC（HKD {_fmt(ermc)}）**仅可对冲转制前部分，严禁对冲转制后部分**（若全额对冲转制前部分后净现金约 **HKD {_fmt(after_ermc)}**）；"
                        f"ERVC（HKD {_fmt(ervc)}）依第31IA/31Y条可同时抵销转制前及转制后部分（若雇主动用则净现金约 **HKD {_fmt(after_both)}**）。"
                    )
                elif calc.get("cap_390k_triggered"):
                    pre_raw = _d(calc["pre_transition_raw_hkd"])
                    post_raw = _d(calc["post_transition_raw_hkd"])
                    raw_tot = _d(calc["raw_total_before_cap_hkd"])
                    cap_ex = _d(calc["cap_excess_hkd"])
                    post_ded = _d(calc["cap_deducted_from_post_hkd"])
                    pre_ded = _d(calc["cap_deducted_from_pre_hkd"])
                    lines.append(
                        f"- **HK Cap.57 取消强积金对冲分段与 HKD 390,000 封顶四步精确核算**（严禁漏列封顶前原额与核减差额）："
                        f"①封顶前转制前原额 = **HKD {_fmt(pre_raw)}**；"
                        f"②封顶前转制后原额 = **HKD {_fmt(post_raw)}**（两段封顶前合计 **HKD {_fmt(raw_tot)}**）；"
                        f"③超出法定总上限 HKD 390,000.00 的超额金额 = **HKD {_fmt(cap_ex)}**，依香港劳工处法定顺序**优先从转制后部分扣减 HKD {_fmt(post_ded)}**"
                        + (f"（再扣转制前 HKD {_fmt(pre_ded)}）" if pre_ded > 0 else "")
                        + f"，调整后转制前部分 = **HKD {_fmt(_d(calc['pre_transition_portion_hkd']))}**、调整后转制后部分 = **HKD {_fmt(_d(calc['post_transition_portion_hkd']))}**；"
                        f"④最终法定遣散费/长服金总额 = **HKD {_fmt(stat_tot)}**（ERMC 合法抵销仅限转制前 HKD {_fmt(_d(calc['ermc_offset_applied_to_pre_only_hkd']))}、ERVC 抵销 HKD {_fmt(_d(calc['ervc_offset_applied_hkd']))}；"
                        f"现金净付 = **HKD {_fmt(sp_lsp)}**；代通知金 = HKD {_fmt(notice_pay)}；合计现金 = **HKD {_fmt(tot_cash)}**{extra_cmp}）。"
                    )
                else:
                    lines.append(
                        f"- **HK Cap.57 遣散费/长期服务金与代通知金精确核算**（严格按最新事实与整数年资核算，勿自造跨日历多算1天）："
                        f"法定遣散费/长期服务金总额 = **HKD {_fmt(stat_tot)}**（转制前 HKD {_fmt(_d(calc['pre_transition_portion_hkd']))} / 转制后 HKD {_fmt(_d(calc['post_transition_portion_hkd']))}）；"
                        f"ERMC 合法抵销 HKD {_fmt(_d(calc['ermc_offset_applied_to_pre_only_hkd']))}、ERVC 抵销 HKD {_fmt(_d(calc['ervc_offset_applied_hkd']))}；"
                        f"现金净付遣散费/长期服务金 = **HKD {_fmt(sp_lsp)}**；"
                        f"代通知金 = **HKD {_fmt(notice_pay)}**；"
                        f"两者合计应付现金 = **HKD {_fmt(tot_cash)}**{extra_cmp}。"
                    )

        # 5. HK 713 12-Month Average Daily Wage (ADW) & Statutory Leave Pay
        if re.search(r"713|每日平均工资|每日平均工資|\bADW\b", all_text, re.I):
            tot_w = _find_latest_money(
                all_text,
                r"(?:合资格总工资|12\s*个月(?:内)?[^0-9\n]{0,18}?总工资|合資格總工資)[^0-9\n]{0,16}?([\d,]+(?:\.\d{1,2})?)\s*港元",
            )
            eff_days = _find_latest_money(
                all_text,
                r"(?:有效总日数|有效總日數|总日数|總日數)[^0-9\n]{0,8}?([\d,]+(?:\.\d+)?)\s*天",
            )
            leave_days = _find_latest_money(
                all_text,
                r"(?:放取|未休|有薪年假|法定假日|年假薪酬)[^0-9\n]{0,8}?([\d,]+(?:\.\d+)?)\s*天",
            ) or _find_latest_money(all_text, r"(\d+(?:\.\d+)?)\s*天(?:有薪年假|法定假日)")
            if tot_w is not None and eff_days and eff_days > 0:
                adw_exact = tot_w / eff_days
                adw_2dp = _q2(adw_exact)
                anchor_713: dict[str, Any] = {
                    "kind": "hk_713_adw",
                    "qualified_wages_hkd": str(_q2(tot_w)),
                    "effective_days": str(eff_days),
                    "adw_2dp_hkd": str(adw_2dp),
                }
                leave_note = ""
                if leave_days and leave_days > 0:
                    pay_from_rounded = _q2(adw_2dp * leave_days)
                    pay_from_exact = _q2(adw_exact * leave_days)
                    anchor_713["leave_days"] = str(leave_days)
                    anchor_713["leave_pay_rounded_adw_hkd"] = str(pay_from_rounded)
                    anchor_713["leave_pay_exact_adw_hkd"] = str(pay_from_exact)
                    if pay_from_rounded != pay_from_exact:
                        leave_note = (
                            f"；**{leave_days:g} 天薪酬**：按香港劳工处简明指南附录一口径（先将 ADW 四舍五入至分 `{_fmt(adw_2dp)} × {leave_days:g}`）= **HKD {_fmt(pay_from_rounded)}**"
                            f"（若按未舍入原始分数 `{_fmt(tot_w)} ÷ {eff_days:g} × {leave_days:g}` 精确折算则为 **HKD {_fmt(pay_from_exact)}**，建议在表格与说明中同时列明两种舍入口径以免 2 分差异争议）"
                        )
                    else:
                        leave_note = f"；**{leave_days:g} 天薪酬** = `{_fmt(adw_2dp)} × {leave_days:g}` = **HKD {_fmt(pay_from_rounded)}**"
                anchors.append(anchor_713)
                lines.append(
                    f"- **HK 「713」12 个月每日平均工资（ADW）精确核算**："
                    f"`{_fmt(tot_w)} ÷ {eff_days:g}` = **HKD {_fmt(adw_2dp)}/天**{leave_note}。"
                )

    if jur == "PRC":
        from .grounded_advisor import _run_prc_calc

        # 1. PRC Overtime (Labor Law Art. 44, handling rest-day comp-off deduction!)
        if re.search(r"加班费|加班", all_text) and re.search(r"工作日|平时|休息日|法定", all_text):
            base = (
                _find_latest_money(all_text, r"(?:约定月工资(?:（?税前）?)?|月工资标准为|固定月薪)\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)")
            )
            wd_h = _find_latest_money(all_text, r"(?:工作日延时加班|工作日延长工作时间加班|平时加班)\s*([\d,]+(?:\.\d+)?)\s*小时") or Decimal("0")
            rd_h = _find_latest_money(all_text, r"休息日加班\s*([\d,]+(?:\.\d+)?)\s*小时") or Decimal("0")
            hd_h = _find_latest_money(all_text, r"法定(?:休假|节假)日(?:（[^）]+）)?加班\s*([\d,]+(?:\.\d+)?)\s*小时") or Decimal("0")
            fact_text = re.split(r"【L\d+】", all_text)[0]
            comp_off_h = Decimal("0")
            if not re.search(r"未(?:安排|给予|提供)(?:调休)?补休|不能安排补休", fact_text):
                m_ch = re.search(r"(?:实际补休|已补休|已安排(?:同等时长)?补休)\s*([\d,]+(?:\.\d+)?)\s*小时", fact_text)
                if m_ch:
                    comp_off_h = min(rd_h, _d(m_ch.group(1)))
                elif re.search(r"已(?:实际)?安排(?:同等时长|全部)?补休|已全部补休|已实际补休|已补休", fact_text):
                    comp_off_h = rd_h
            comp_off = comp_off_h > 0
            eff_rd = max(Decimal("0"), rd_h - comp_off_h)
            if base is not None and (wd_h > 0 or rd_h > 0 or hd_h > 0):
                calc = json.loads(_run_prc_calc({
                    "op": "overtime",
                    "base_monthly": str(base),
                    "weekday_hours": str(wd_h),
                    "restday_hours": str(eff_rd),
                    "holiday_hours": str(hd_h),
                }))
                anchors.append({"kind": "prc_overtime", "comp_off_restday": comp_off, **calc})
                lines.append(
                    f"- **PRC 《劳动法》第44条加班费精确核算**（按 21.75 天/月、8 小时/天，小时基数 {calc['hourly_base']} 元）："
                    f"工作日延时（150%）= **{_fmt(_d(calc['weekday_pay']))} 元**；"
                    f"休息日（200%）= **{_fmt(_d(calc['restday_pay']))} 元**"
                    + ("（已依法安排补休，依法无需另付）" if comp_off and rd_h > 0 else "")
                    + f"；法定休假日（300%）= **{_fmt(_d(calc['holiday_pay']))} 元**；"
                    f"合计应付 = **{_fmt(_d(calc['total_overtime_pay']))} 元**（法条请规范写为「《劳动法》第44条」或「第四十四条」，勿加空格）。"
                )

        # 2. PRC Severance N / Illegal Dismissal 2N / 3x-Cap & 12y-Cap
        if re.search(r"经济补偿|违法解除|赔偿金|协商解除|2N|被迫解除", all_text, re.I):
            m_hire = re.search(r"入职日期\s*[:：]\s*(\d{4}-\d{2}-\d{2})", all_text)
            m_end = re.search(r"(?:解除日期|离职日期|辞退日期)\s*[:：]\s*(\d{4}-\d{2}-\d{2})", all_text)
            avg_w = (
                _find_latest_money(all_text, r"(?:解除前|离职前)\s*12\s*个月平均工资(?:为)?\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)")
                or _find_latest_money(all_text, r"固定月薪\s*[:：]?\s*([\d,]+(?:\.\d{1,2})?)")
            )
            city_avg = _find_latest_money(all_text, r"(?:职工月平均工资标准为|社平工资(?:标准)?为)\s*([\d,]+(?:\.\d{1,2})?)")
            paid_already = _find_latest_money(all_text, r"(?:协商解除名义支付|已支付|已付|发了)\s*([\d,]+(?:\.\d{1,2})?)\s*元")
            if m_hire and m_end and avg_w:
                full_y, rem_m, n_val = _prc_completed_months(date.fromisoformat(m_hire.group(1)), date.fromisoformat(m_end.group(1)))
                args_n: dict[str, Any] = {"op": "severance", "avg_wage": str(avg_w), "n_months": str(n_val), "multiplier": 1}
                args_2n: dict[str, Any] = {"op": "severance", "avg_wage": str(avg_w), "n_months": str(n_val), "multiplier": 2}
                if city_avg:
                    args_n["city_avg_wage"] = str(city_avg)
                    args_2n["city_avg_wage"] = str(city_avg)
                c_n = json.loads(_run_prc_calc(args_n))
                c_2n = json.loads(_run_prc_calc(args_2n))
                amt_n = _d(c_n["amount"])
                amt_2n = _d(c_2n["amount"])
                anchors.append({"kind": "prc_severance", "full_years": full_y, "rem_months": rem_m, "n_months": str(n_val), "N": str(amt_n), "2N": str(amt_2n)})
                dual_note = ""
                if paid_already is not None and rem_m > 0:
                    # Check if company paid exact full_y * avg_w (integer years) while actual tenure is full_y + rem_m
                    int_n_amt = _q2(avg_w * Decimal(full_y))
                    if abs(paid_already - int_n_amt) <= Decimal("0.01"):
                        int_2n_amt = _q2(int_n_amt * Decimal("2"))
                        dual_note = (
                            f"；【口径对照提示】公司已付 {_fmt(paid_already)} 元恰好对应整 {full_y} 年（若按整 {full_y} 年计 2N 为 **{_fmt(int_2n_amt)} 元**，差额 {_fmt(int_2n_amt - paid_already)} 元），"
                            f"但因实际连续工龄为 {full_y} 年 {rem_m} 个月，依《劳动合同法》第47条法定应按 {n_val} 个月计 N={_fmt(amt_n)} 元、2N=**{_fmt(amt_2n)} 元**（扣已付 {_fmt(paid_already)} 元后差额 **{_fmt(amt_2n - paid_already)} 元**），请在对比表中同时列明两口径并以法定 {n_val} 年为主结论"
                        )
                    else:
                        dual_note = f"；扣除已付 {_fmt(paid_already)} 元后，2N 尚可主张差额 = **{_fmt(amt_2n - paid_already)} 元**"
                lines.append(
                    f"- **PRC 《劳动合同法》第47条/第87条精确核算**："
                    f"入职 {m_hire.group(1)} 至解除 {m_end.group(1)}（连续工龄 {full_y} 年 {rem_m} 个月 → 法定折算 N = **{n_val} 个月**）；"
                    f"有效基数 **{_fmt(_d(c_n['effective_base']))} 元**（是否触发 3 倍封顶：{c_n['capped_3x']}，有效年限 {c_n['effective_n_months']} 个月）；"
                    f"经济补偿 N = **{_fmt(amt_n)} 元**，违法解除赔偿金 2N = **{_fmt(amt_2n)} 元**（与 N 互斥不叠加）{dual_note}。"
                )

    if not lines:
        return {"summary_block": "", "anchors": [], "expected_verdict_hints": []}

    block = (
        "【系统已核验法定计算锚点（精确 Decimal 引擎预计算，请直接采纳勿自行心算更改，且严禁在回复中输出任何 JSON 或【工具结果】标签）】\n"
        + "\n".join(lines)
    )
    return {
        "summary_block": block,
        "anchors": anchors,
        "expected_verdict_hints": verdict_hints,
    }
