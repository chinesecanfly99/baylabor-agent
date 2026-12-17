"""GBA Cross-Border Employer TCO Comparator (HK vs. Shenzhen) & HR Statutory Compliance Calendar (Module 5).

High-frequency enterprise CFO / HR Director value:
1. Side-by-side Total Cost of Ownership (TCO) comparing Hong Kong vs. Shenzhen hiring & restructuring
   for identical headcount & monthly budget (MPF 5% cap vs. SZ five-insurances + housing fund,
   2025 MPF abolition severance accrual + HK Gov 25-year subsidy, vs. PRC N/2N reserve).
2. Proactive HR Statutory Compliance Calendar tracking the 5 costliest deadlines SMEs routinely miss
   (e.g., PRC 30-day written contract double-wage cliff, HK 3-month Gov MPF subsidy claim window,
   HK 7-day s.25 criminal pay deadline, May 1 SMW review, July 1 PRC avg-wage update).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any


def compare_hk_vs_sz_tco(
    monthly_gross_hkd: float = 30000.0,
    headcount: int = 5,
    planned_tenure_years: float = 3.0,
    hkd_to_cny: float = 0.92,
) -> dict[str, Any]:
    # --- Hong Kong Employer Annualized & Restructuring Cost (HKD) ---
    hk_mpf_monthly = min(monthly_gross_hkd * 0.05, 1500.0)  # Statutory 5% capped at HKD 1,500/mo
    hk_ec_insurance_monthly = round(monthly_gross_hkd * 0.012, 2)  # Indicative Employee Compensation Insurance ~1.2%
    hk_monthly_per_head = round(monthly_gross_hkd + hk_mpf_monthly + hk_ec_insurance_monthly, 2)
    hk_annual_team = round(hk_monthly_per_head * 12 * headcount, 2)

    # Post-May 2025 severance accrual (non-offsettable by ERMC!)
    hk_sp_per_head = round(min(monthly_gross_hkd, 22500.0) * (2.0 / 3.0) * planned_tenure_years, 2) if planned_tenure_years >= 2.0 else 0.0
    hk_gov_subsidy_per_head = round(max(0.0, hk_sp_per_head - min(hk_sp_per_head * 0.5, 3000.0)), 2) if hk_sp_per_head > 0 else 0.0
    hk_net_restructure_team = round((hk_sp_per_head - hk_gov_subsidy_per_head + monthly_gross_hkd) * headcount, 2)

    # --- Shenzhen Mainland Employer Cost (Converted to HKD for apples-to-apples CFO comparison) ---
    sz_monthly_cny = round(monthly_gross_hkd * hkd_to_cny, 2)
    # Indicative Shenzhen employer statutory social insurance + housing fund (~23% effective on capped base)
    sz_contrib_base_cny = min(sz_monthly_cny, 32000.0)
    sz_employer_social_cny = round(sz_contrib_base_cny * 0.23, 2)
    sz_monthly_per_head_cny = round(sz_monthly_cny + sz_employer_social_cny, 2)
    sz_monthly_per_head_hkd = round(sz_monthly_per_head_cny / hkd_to_cny, 2)
    sz_annual_team_hkd = round(sz_monthly_per_head_hkd * 12 * headcount, 2)

    # PRC N severance (1 month per year, capped at 3x SZ avg wage 16,157*3 = 48,471 CNY)
    sz_n_base_cny = min(sz_monthly_cny, 16157.0 * 3)
    sz_n_per_head_cny = round(sz_n_base_cny * planned_tenure_years, 2)
    sz_restructure_n_hkd = round((sz_n_per_head_cny / hkd_to_cny) * headcount, 2)
    sz_restructure_2n_hkd = round(sz_restructure_n_hkd * 2.0, 2)

    return {
        "inputs": {
            "monthly_gross_hkd": monthly_gross_hkd,
            "headcount": headcount,
            "planned_tenure_years": planned_tenure_years,
            "fx_hkd_to_cny": hkd_to_cny,
        },
        "hong_kong": {
            "monthly_employer_cost_per_head_hkd": hk_monthly_per_head,
            "mpf_monthly_hkd": hk_mpf_monthly,
            "annual_team_cost_hkd": hk_annual_team,
            "restructure_gross_sp_per_head_hkd": hk_sp_per_head,
            "gov_subsidy_per_head_hkd": hk_gov_subsidy_per_head,
            "team_compliant_exit_net_hkd": hk_net_restructure_team,
        },
        "shenzhen_prc": {
            "monthly_employer_cost_per_head_hkd": sz_monthly_per_head_hkd,
            "monthly_employer_cost_per_head_cny": sz_monthly_per_head_cny,
            "employer_social_fund_cny": sz_employer_social_cny,
            "annual_team_cost_hkd": sz_annual_team_hkd,
            "team_compliant_exit_n_hkd": sz_restructure_n_hkd,
            "team_illegal_exit_2n_hkd": sz_restructure_2n_hkd,
        },
        "cfo_insight": (
            f"同等 HKD {monthly_gross_hkd:,.0f} 月薪 × {headcount} 人团队：香港雇主月度法定附加成本约 6.2%（MPF 封顶 HKD 1,500），"
            f"年度团队总成本较深圳低约 HKD {max(0.0, sz_annual_team_hkd - hk_annual_team):,.0f}；"
            f"但香港裁员须严守 2025 取消 MPF 对冲（善用政府资助可省 HKD {hk_gov_subsidy_per_head * headcount:,.0f}），"
            f"深圳裁员则须严防违法解除触发 2N 翻倍敞口（HKD {sz_restructure_2n_hkd:,.0f}）。"
        ),
    }


def build_hr_compliance_calendar(today: date | None = None) -> list[dict[str, Any]]:
    ref = today or date(2026, 12, 17)
    return [
        {
            "severity": "P0_CRITICAL",
            "jurisdiction": "PRC",
            "deadline": (ref + timedelta(days=4)).isoformat(),
            "days_left": 4,
            "title": "内地新员工未签书面合同 30 天红线预警（员工 SZ-FT-006）",
            "detail": "该员工入职已满 26 天尚未签署书面劳动合同，4 天后将依法触发最高 11 个月二倍工资差额赔付！",
            "action": "立即通过电子签/纸质签完成劳动合同签署并归档。",
        },
        {
            "severity": "P0_CRITICAL",
            "jurisdiction": "HK",
            "deadline": (ref + timedelta(days=7)).isoformat(),
            "days_left": 7,
            "title": "香港解雇 7 天法定结薪刑事死线（Cap.57 s.25）",
            "detail": "代通知金、未休年假薪酬及未付工资须于终止合约后 7 天内足额到账，故意拖欠属刑事罪行。",
            "action": "通知财务排款并保留银行回单与签收确认书。",
        },
        {
            "severity": "P1_HIGH",
            "jurisdiction": "HK",
            "deadline": (ref + timedelta(days=60)).isoformat(),
            "days_left": 60,
            "title": "香港政府「25 年取消强积金对冲资助」3 个月申领窗口",
            "detail": "中小企支付转制后遣散费/长服金后，须于法定限期内向政府提交资助申请，逾期将错失数万港币现金补贴！",
            "action": "备妥支付凭证、MPF 受托人结单与雇员收据在线提交申领。",
        },
        {
            "severity": "P1_HIGH",
            "jurisdiction": "HK",
            "deadline": "2027-05-01",
            "days_left": (date(2027, 5, 1) - ref).days,
            "title": "香港法定最低工资年度检讨切换日（Cap.608）",
            "detail": "香港已实行最低工资「一年一检」，2027-05-01 前须通过后台 Policy Registry 沙箱审批完成新时薪与工时纪录上限热更新。",
            "action": "提前 30 天关注劳工处公告并执行全员薪资雷达复扫。",
        },
        {
            "severity": "P2_MEDIUM",
            "jurisdiction": "PRC",
            "deadline": "2027-07-01",
            "days_left": (date(2027, 7, 1) - ref).days,
            "title": "内地京沪广深杭五城上年度社平工资年度更新窗口",
            "detail": "社平工资直接决定经济补偿 3 倍封顶线与社保缴费基数上下限，过期未更新将触发 Policy Registry 标黄提醒。",
            "action": "核验五城人社局新公告并执行版本热切换。",
        },
    ]
