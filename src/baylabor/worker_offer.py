"""P1-2: Personal Offer Comparator (Worker-First perspective — NEVER treats employer TCO as take-home pay!).

Design rules (BL-V3-01):
- Compares Offer A vs. Offer B on worker-facing cash, working hours, statutory/company benefits,
  and user-entered housing & commuting costs.
- Explicitly displays original currency AND FX conversion assumption (`fx_hkd_to_cny`).
- Missing inputs remain `None` (displayed as blank/unfilled) — NEVER guessed or filled with sample numbers!
- Explicitly excludes employer-side statutory contributions from worker cash take-home!
"""
from __future__ import annotations

from typing import Any

from .worker_schemas import OfferCompareRequest, OfferItemInput


def _evaluate_single_offer(offer: OfferItemInput, fx_hkd_to_cny: float) -> dict[str, Any]:
    cur = offer.currency
    to_hkd = (lambda amt: round(amt / fx_hkd_to_cny, 2)) if cur == "CNY" else (lambda amt: round(amt, 2))
    to_cny = (lambda amt: round(amt * fx_hkd_to_cny, 2)) if cur == "HKD" else (lambda amt: round(amt, 2))

    missing: list[str] = []
    if offer.monthly_base_salary is None:
        missing.append("月薪（税前基本工资）")
    if offer.months_per_year is None:
        missing.append("发薪月数（如 12/13/14 薪）")
    if offer.weekly_hours is None:
        missing.append("每周实际工作时长")
    if offer.monthly_housing_cost is None:
        missing.append("个人预估每月房租/住房支出")
    if offer.monthly_commute_cost is None:
        missing.append("个人预估每月通勤支出")

    annual_gross = None
    if offer.monthly_base_salary is not None and offer.months_per_year is not None:
        annual_gross = round(offer.monthly_base_salary * offer.months_per_year + (offer.annual_bonus_target or 0.0), 2)

    # Employee-side statutory deduction indicative estimate ONLY (clearly distinct from employer TCO & income tax!)
    emp_statutory_ded_monthly = None
    deduction_note = ""
    if offer.monthly_base_salary is not None:
        if offer.jurisdiction == "HK":
            # Employee mandatory MPF: 5% capped at HKD 1,500/mo (0 if monthly < HKD 7,100)
            base_hkd = to_hkd(offer.monthly_base_salary)
            emp_mpf = 0.0 if base_hkd < 7100.0 else round(min(base_hkd * 0.05, 1500.0), 2)
            emp_statutory_ded_monthly = emp_mpf if cur == "HKD" else round(emp_mpf * fx_hkd_to_cny, 2)
            deduction_note = "仅估算雇员个人强制 MPF 供款（5%，封顶 HKD 1,500/月）；未扣香港薪俸税（因个人免税额因人而异，暂不代估）。"
        else:
            # PRC employee-side social insurance + housing fund varies by city & contribution base (indicative ~17.5% range)
            emp_statutory_ded_monthly = None
            deduction_note = "内地个人五险一金与个税扣除高度依赖参保城市基数及专项附加扣除，当前不硬编固定扣款比例，请按公司社保基数与个税试算确认。"

    # Effective pre-tax hourly rate (only when both salary & weekly hours are provided!)
    hourly_pretax = None
    if offer.monthly_base_salary is not None and offer.weekly_hours is not None and offer.weekly_hours > 0:
        monthly_hours = offer.weekly_hours * (52.0 / 12.0)
        hourly_pretax = round(offer.monthly_base_salary / monthly_hours, 2)

    # Post-housing & post-commute pre-tax monthly surplus: ONLY compute & rank when BOTH housing AND commute are filled!
    # Never silently treat an unfilled commute or rent field as 0! (07 Sec. 03 + 08 Item 5)
    monthly_living_cost = None
    partial_living_cost_note = None
    if offer.monthly_housing_cost is not None and offer.monthly_commute_cost is not None:
        monthly_living_cost = round(offer.monthly_housing_cost + offer.monthly_commute_cost, 2)
    elif offer.monthly_housing_cost is not None or offer.monthly_commute_cost is not None:
        entered = "住房" if offer.monthly_housing_cost is not None else "通勤"
        missing_item = "通勤" if offer.monthly_housing_cost is not None else "住房"
        partial_living_cost_note = f"仅填了月{entered}支出，未填月{missing_item}支出；系统不将缺填项按 0 计入完整结余与排名。"

    monthly_after_living_pretax = None
    if offer.monthly_base_salary is not None and monthly_living_cost is not None:
        monthly_after_living_pretax = round(offer.monthly_base_salary - monthly_living_cost - (emp_statutory_ded_monthly or 0.0), 2)

    return {
        "label": offer.label,
        "jurisdiction": offer.jurisdiction,
        "city": offer.city if offer.jurisdiction == "PRC" else "香港",
        "currency": cur,
        "monthly_base_salary": offer.monthly_base_salary,
        "monthly_base_in_hkd": to_hkd(offer.monthly_base_salary) if offer.monthly_base_salary is not None else None,
        "monthly_base_in_cny": to_cny(offer.monthly_base_salary) if offer.monthly_base_salary is not None else None,
        "months_per_year": offer.months_per_year,
        "annual_bonus_target": offer.annual_bonus_target,
        "annual_gross_original": annual_gross,
        "annual_gross_in_hkd": to_hkd(annual_gross) if annual_gross is not None else None,
        "annual_gross_in_cny": to_cny(annual_gross) if annual_gross is not None else None,
        "weekly_hours": offer.weekly_hours,
        "effective_hourly_pretax_original": hourly_pretax,
        "annual_leave_days": offer.annual_leave_days,
        "employee_statutory_deduction_monthly": emp_statutory_ded_monthly,
        "deduction_note": deduction_note,
        "monthly_housing_cost": offer.monthly_housing_cost,
        "monthly_commute_cost": offer.monthly_commute_cost,
        "monthly_living_cost": monthly_living_cost,
        "partial_living_cost_note": partial_living_cost_note,
        "monthly_pretax_after_living_original": monthly_after_living_pretax,
        "monthly_pretax_after_living_hkd": to_hkd(monthly_after_living_pretax) if monthly_after_living_pretax is not None else None,
        "benefits_note": offer.benefits_note,
        "missing_fields": missing,
    }


def compare_personal_offers(req: OfferCompareRequest) -> dict[str, Any]:
    a = _evaluate_single_offer(req.offer_a, req.fx_hkd_to_cny)
    b = _evaluate_single_offer(req.offer_b, req.fx_hkd_to_cny)

    highlights: list[str] = []
    if a["annual_gross_in_hkd"] is not None and b["annual_gross_in_hkd"] is not None:
        diff_hkd = round(a["annual_gross_in_hkd"] - b["annual_gross_in_hkd"], 2)
        higher = a["label"] if diff_hkd > 0 else b["label"]
        highlights.append(f"按汇率 1 HKD = {req.fx_hkd_to_cny} CNY 折算：税前年现金总包方面，{higher} 高出约 HKD {abs(diff_hkd):,.2f}。")
    else:
        highlights.append("至少一份 Offer 未填全月薪或发薪月数，税前年总包留空不代猜。")

    if a["monthly_pretax_after_living_hkd"] is not None and b["monthly_pretax_after_living_hkd"] is not None:
        diff_sur = round(a["monthly_pretax_after_living_hkd"] - b["monthly_pretax_after_living_hkd"], 2)
        higher = a["label"] if diff_sur > 0 else b["label"]
        highlights.append(f"扣除双方均已填全的住房与通勤支出（及香港雇员 MPF 估算）后，每月税前结余 {higher} 高出约 HKD {abs(diff_sur):,.2f}（均未扣个人所得税/内地个人五险一金）。")
    elif a["partial_living_cost_note"] or b["partial_living_cost_note"]:
        highlights.append("至少一份 Offer 仅填了房租或通勤其中一项，系统不将未填项默认按 0 计算，暂不做完整月度结余排名。")

    if a["effective_hourly_pretax_original"] is not None and b["effective_hourly_pretax_original"] is not None:
        highlights.append(
            f"折算税前时薪：{a['label']} = {a['currency']} {a['effective_hourly_pretax_original']:,.2f}/h；"
            f"{b['label']} = {b['currency']} {b['effective_hourly_pretax_original']:,.2f}/h。"
        )

    return {
        "fx_assumption": f"1 HKD = {req.fx_hkd_to_cny} CNY（仅用于跨币种参考换算，原币金额均已单独列明）",
        "worker_perspective_note": "本对比严格站在个人视角，绝不将「雇主侧社保/强积金/工伤保险总成本」当作您的个人到手收入；缺填字段均留空。",
        "offer_a": a,
        "offer_b": b,
        "comparison_highlights": highlights,
    }
