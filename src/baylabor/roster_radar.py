"""Monthly Part-Time '468', HK SMW & PRC Contract Period Batch CSV Compliance Radar (Module 3).

Strict statutory boundaries:
- HK 2026-01-18 '468': Week-by-week verification (same employer, reckonable absences; first 3 weeks of
  new employment must each be >=17h; rolling 68h applies only from week 4 onward with 3 preceding weeks).
  Reaching '468' threshold triggers a statutory benefit-configuration reminder, NOT an automatic violation
  or payroll block!
- HK Cap.608 SMW: Distinguishes verified wage-period calculation from nominal hourly preliminary screen;
  missing wage-period hours/reckonable wages never displays "all compliant".
- PRC Written Contract (Implementation Regs Art. 6–7 & SPC Interp. II Art. 6–7): Uses exact 1 calendar
  month from actual employment start date (NOT fixed 30 days!), and strictly separates 5 evidence states:
  `signed`, `missing_record`, `reminded`, `exception_pending_review`, `confirmed_unsigned`.
"""
from __future__ import annotations

import calendar
import csv
import io
from datetime import date
from typing import Any

from .hk_calc import evaluate_continuous_contract, evaluate_smw


SAMPLE_ROSTER_CSV = """emp_code,jurisdiction,role_type,w1_hrs,w2_hrs,w3_hrs,w4_hrs,is_new_employment,hourly_rate_hkd,monthly_pay,employment_start_date,contract_status,prc_days_without_contract
HK-PT-001,HK,part_time,18,18,20,14,true,41.0,11500,2026-11-16,signed,0
HK-PT-002,HK,part_time,16,15,17,16,false,45.0,12200,2026-06-01,signed,0
HK-PT-003,HK,part_time,12,12,10,12,false,50.0,9200,2026-05-01,signed,0
HK-FT-004,HK,full_time,40,40,40,40,false,125.0,22000,2024-03-01,signed,0
HK-PT-005,HK,part_time,18,17,17,19,true,43.5,13100,2026-11-16,signed,0
SZ-FT-006,PRC,full_time,40,40,40,40,false,0,16000,2026-11-21,,26
SZ-FT-007,PRC,full_time,40,40,40,40,false,0,18500,2025-02-01,signed,0
"""


def decode_csv_bytes(raw_bytes: bytes) -> str:
    """Auto-decode real enterprise Excel CSV exports (UTF-8-BOM, UTF-8, or Mainland GB18030/GBK)."""
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def _col(row: dict[str, Any], aliases: tuple[str, ...], default: Any = "") -> Any:
    for a in aliases:
        if a in row and row[a] not in (None, ""):
            return row[a]
    return default


def _parse_float_opt(val: Any) -> float | None:
    s = str(val if val is not None else "").strip().replace(",", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _parse_bool_opt(val: Any) -> bool | None:
    s = str(val if val is not None else "").strip().lower()
    if s in ("true", "1", "yes", "y", "是", "新入职", "首四周"):
        return True
    if s in ("false", "0", "no", "n", "否", "老员工", "非新入职"):
        return False
    return None


def _parse_date_opt(val: Any) -> date | None:
    s = str(val if val is not None else "").strip()
    if not s:
        return None
    norm = s.replace("/", "-").replace(".", "-").replace("年", "-").replace("月", "-").replace("日", "")
    parts = [p for p in norm.split("-") if p.isdigit()]
    if len(parts) != 3:
        return None
    try:
        return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError:
        return None


def add_one_calendar_month(start_dt: date) -> date:
    """Exact PRC statutory 'one calendar month' from employment start date (NOT fixed 30 days)."""
    y = start_dt.year + (1 if start_dt.month == 12 else 0)
    m = 1 if start_dt.month == 12 else start_dt.month + 1
    last_day = calendar.monthrange(y, m)[1]
    return date(y, m, min(start_dt.day, last_day))


def add_one_calendar_year(start_dt: date) -> date:
    y = start_dt.year + 1
    last_day = calendar.monthrange(y, start_dt.month)[1]
    return date(y, start_dt.month, min(start_dt.day, last_day))


def _normalize_prc_contract_status(raw_status: str, raw_days: int | None) -> str:
    s = (raw_status or "").strip().lower()
    if s in ("signed", "已签", "已簽", "已签署", "已簽署", "ok", "yes"):
        return "signed"
    if s in ("reminded", "已提醒", "已书面催签", "已催签"):
        return "reminded"
    if any(k in s for k in ("exception", "例外", "拒签", "不可抗力", "非全日制", "待审")):
        return "exception_pending_review"
    if s in ("confirmed_unsigned", "unsigned", "确定未签", "確定未簽", "未签", "未簽"):
        return "confirmed_unsigned"
    if s in ("missing_record", "缺证", "台账缺证", "空白", "未知", "pending"):
        return "missing_record"
    # Blank status column: NEVER declare confirmed unsigned liability!
    if raw_days is not None and raw_days > 0:
        return "missing_record"
    return "missing_record"


def scan_roster_csv(
    csv_text: str,
    ref_date: date | None = None,
    default_jurisdiction: str | None = None,
) -> dict[str, Any]:
    review_date = ref_date or date.today()
    cleaned = (csv_text or "").strip()
    if not cleaned:
        return {
            "status": "empty_roster",
            "message": "当前无可处理员工记录，请上传含有效数据行的 CSV 花名册。",
            "scanned_count": 0,
            "red_alerts": 0,
            "amber_warnings": 0,
            "green_compliant": 0,
            "review_date": review_date.isoformat(),
            "reference_date": review_date.isoformat(),
            "employees": [],
        }

    reader = csv.DictReader(io.StringIO(cleaned))
    rows_out: list[dict[str, Any]] = []
    red_count = 0
    amber_count = 0
    green_count = 0

    for row in reader:
        if not any(str(v or "").strip() for v in row.values()):
            continue
        emp_code = str(_col(row, ("emp_code", "员工工号", "工号", "编号", "employee_id"), "")).strip() or f"EMP-{len(rows_out)+1:03d}"
        raw_juris = str(_col(row, ("jurisdiction", "法域", "地区", "城市"), "")).strip().upper()
        if any(k in raw_juris for k in ("PRC", "CN", "SZ", "GZ", "BJ", "SH", "HZ", "深圳", "广州", "内地", "北京", "上海")):
            juris = "PRC"
        elif any(k in raw_juris for k in ("HK", "HONG", "香港")):
            juris = "HK"
        elif default_jurisdiction in ("HK", "PRC"):
            juris = default_jurisdiction
        else:
            juris = "UNKNOWN"

        raw_role = str(_col(row, ("role_type", "用工类型", "类型", "合同类型"), "")).strip().lower()
        if any(k in raw_role for k in ("part", "兼职", "兼職", "小时", "pt", "非全日制")):
            role_type = "part_time"
        elif raw_role:
            role_type = "full_time"
        else:
            role_type = "unspecified"

        w_vals = [
            _parse_float_opt(_col(row, ("w1_hrs", "第1周工时", "第一周", "w1"), "")),
            _parse_float_opt(_col(row, ("w2_hrs", "第2周工时", "第二周", "w2"), "")),
            _parse_float_opt(_col(row, ("w3_hrs", "第3周工时", "第三周", "w3"), "")),
            _parse_float_opt(_col(row, ("w4_hrs", "第4周工时", "第四周", "w4"), "")),
        ]
        has_all_4w = all(v is not None for v in w_vals)
        hrs: list[float] | None = [float(v) for v in w_vals] if has_all_4w else None
        total_4w = round(sum(hrs), 1) if hrs is not None else None

        is_new_emp = _parse_bool_opt(_col(row, ("is_new_employment", "新入职首月", "首四周"), ""))
        hourly = _parse_float_opt(_col(row, ("hourly_rate_hkd", "时薪", "時薪", "hourly_rate"), ""))
        monthly = _parse_float_opt(_col(row, ("monthly_pay", "月薪", "工资", "薪资"), ""))
        wp_hours = _parse_float_opt(_col(row, ("wage_period_total_hours", "工资期总工时"), ""))
        wp_wages = _parse_float_opt(_col(row, ("wage_period_reckonable_wages", "工资期可计工资"), ""))
        wp_excl = _parse_bool_opt(_col(row, ("non_working_pay_excluded", "已剔除非工作时数款项"), "")) or False
        wage_period_date = _parse_date_opt(_col(row, ("wage_period_date", "工资期日期", "发薪月"), ""))
        start_dt = _parse_date_opt(_col(row, ("employment_start_date", "入职日期", "用工日期", "start_date"), ""))
        raw_contract_status = str(_col(row, ("contract_status", "合同状态", "签约状态", "书面合同状态"), "")).strip()
        raw_days_no_contract = _parse_float_opt(_col(row, ("prc_days_without_contract", "未签合同天数", "未簽合約天數", "no_contract_days"), ""))
        prc_days_int = int(raw_days_no_contract) if raw_days_no_contract is not None else None

        alerts: list[str] = []
        severity = "GREEN"
        payroll_block_recommended = False
        evidence_status = ""
        cont_detail: dict[str, Any] | None = None
        smw_detail: dict[str, Any] | None = None

        if juris == "UNKNOWN":
            severity = "AMBER"
            alerts.append("🟡 缺少法域/地区信息：请补充香港（HK）或内地（PRC/城市）后再作适用规则核对，暂不默认通过。")
        elif juris == "HK":
            smw_ref = wage_period_date or review_date
            cont_detail = evaluate_continuous_contract(hrs, smw_ref, is_new_employment=is_new_emp)
            smw_detail = evaluate_smw(
                hourly if (hourly is not None and hourly > 0) else None,
                monthly if (monthly is not None and monthly > 0) else None,
                smw_ref,
                total_hours_worked=wp_hours,
                reckonable_wages_hkd=wp_wages,
                non_working_pay_excluded=wp_excl,
            )

            # 1. SMW screen / verification
            if smw_detail["compliant"] is False:
                severity = "RED"
                payroll_block_recommended = True
                if smw_detail["verification_level"] == "verified_wage_period":
                    alerts.append(
                        f"🔴 已核实低于法定最低工资：平均时薪 HKD {smw_detail['effective_wage_period_hourly_hkd']:.2f} < HKD {smw_detail['applicable_smw_hkd']:.1f}（工资期核定）"
                    )
                else:
                    alerts.append(
                        f"🔴 标称时薪初筛低于法定最低工资（HKD {hourly:.1f} < HKD {smw_detail['applicable_smw_hkd']:.1f}）：须立即核对工资期总工时与可计工资确认是否违法与欠款！"
                    )
            elif smw_detail["verification_level"] != "verified_wage_period":
                if severity == "GREEN":
                    severity = "AMBER"
                alerts.append(
                    f"🟡 最低工资仅完成初筛（缺工资期总工时与剔除非工作时数款项后的可计工资，不得视为 Cap.608 全项合规）。"
                )

            # 2. Continuous contract '468' week-by-week check (reaching threshold != violation or payment block!)
            if role_type == "part_time":
                if hrs is None:
                    if severity == "GREEN":
                        severity = "AMBER"
                    alerts.append("🟡 兼职员工缺少连续 4 周逐周工时，暂无法核验香港「468」连续性合约资格（请补充）。")
                elif cont_detail["is_continuous"] is True:
                    if severity == "GREEN":
                        severity = "AMBER"
                    alerts.append(
                        f"ℹ️ 已达香港「468」连续性合约工时门槛（4周 {hrs}，合计 {total_4w}h）：达到工时门槛本身不构成违法或应拦款，请核查后续法定假日/年假/病假资格配置（各项福利受雇期要求另计）。"
                    )
                elif cont_detail["status"] == "needs_history_followup":
                    if severity == "GREEN":
                        severity = "AMBER"
                    alerts.append(
                        f"🟡 「468」前序工时待核实（当前 4 周 {hrs}）：首三周存在低于 17 小时周次且缺此前 3 周工时记录，请补充前序工时或确认是否属新入职首四周。"
                    )
                elif total_4w is not None and 60.0 <= total_4w < 68.0:
                    if severity == "GREEN":
                        severity = "AMBER"
                    alerts.append(f"🟡 接近 68 小时滚动门槛（当前 4 周合计 {total_4w}h，差 {round(68.0 - total_4w, 1)}h）：如属排班用工请提前规划福利预算。")

            if smw_detail["hours_record_keeping_required"] is True:
                if severity == "GREEN":
                    severity = "AMBER"
                alerts.append(f"🟡 月薪低于 HKD {smw_detail['hours_record_cap_hkd']:,.0f}，依法须保存该员工工资期总工时纪录。")
            elif smw_detail["hours_record_keeping_required"] is None:
                if severity == "GREEN":
                    severity = "AMBER"
                alerts.append("🟡 缺少月薪金额，无法判断是否豁免 Cap.608 总工时纪录保存义务。")
        else:
            # PRC Mainland: exact 1 calendar month from actual employment start date + 5 evidence states!
            evidence_status = _normalize_prc_contract_status(raw_contract_status, prc_days_int)
            if evidence_status == "signed":
                alerts.append("🟢 书面劳动合同台账状态：已签（按现有台账未见未签合同异常）。")
            elif evidence_status == "missing_record":
                severity = "AMBER"
                if start_dt is not None:
                    one_m = add_one_calendar_month(start_dt)
                    days_left = (one_m - review_date).days
                    deadline_note = (
                        f"按实际用工日 {start_dt.isoformat()} 起满一个自然月截止日为 {one_m.isoformat()}（距复核日 {days_left} 天）"
                        if days_left >= 0
                        else f"按实际用工日 {start_dt.isoformat()} 已逾一个自然月截止日 {one_m.isoformat()}"
                    )
                    alerts.append(
                        f"🟡 台账缺证（签约栏为空/未核实）：{deadline_note}。请先核实是否已签纸质/电子合同及是否存在法定例外，暂不宣告二倍工资赔付。"
                    )
                elif prc_days_int is not None and prc_days_int > 0:
                    alerts.append(
                        f"🟡 台账缺证（入职约 {prc_days_int} 天、签约栏为空）：须补充实际用工日期以按自然月核对（不同月份不统一按 30 天），并核实是否已签或存在例外，仅提醒核实、暂不宣告赔付。"
                    )
                else:
                    alerts.append("🟡 台账缺少书面合同签约状态与用工日期，请补充核实（缺资料不默认合规）。")
            elif evidence_status == "reminded":
                severity = "AMBER"
                alerts.append(
                    "🟡 已提醒补签：请保留书面催签通知、送达凭证及员工反馈记录（《最高法劳动争议司法解释（二）》第 7 条涉及劳动者故意或重大过失未订立之举证）。"
                )
            elif evidence_status == "exception_pending_review":
                severity = "AMBER"
                alerts.append(
                    "🟡 例外待审（不可抗力/劳动者原因拒签/非全日制或法定续延等）：须结合《实施条例》第六、七条与《司法解释（二）》第七条逐项复核，暂不宣告确定赔付。"
                )
            elif evidence_status == "confirmed_unsigned":
                if role_type == "part_time":
                    severity = "AMBER"
                    alerts.append("🟡 标注非全日制/兼职用工：依《劳动合同法》第六十九条可订立口头协议，请核实是否符合非全日制法定工时标准，暂不套用全日制二倍工资结论。")
                elif start_dt is not None:
                    one_m = add_one_calendar_month(start_dt)
                    one_y = add_one_calendar_year(start_dt)
                    if review_date >= one_y:
                        severity = "RED"
                        alerts.append(
                            f"🔴 确定未签书面合同且自用工日 {start_dt.isoformat()} 已满一年（{one_y.isoformat()}）：依《实施条例》第七条视为已订立无固定期限劳动合同，须立即补订并复核满一月次日起至满一年前一日之按月二倍工资敞口（仍须排查《司法解释（二）》第七条例外及仲裁时效）。"
                        )
                    elif review_date > one_m:
                        severity = "RED"
                        alerts.append(
                            f"🔴 确定未签书面合同且已超过用工日起一个自然月（用工日 {start_dt.isoformat()}，满一月截止 {one_m.isoformat()}）：存在按月计算二倍工资高危敞口（《实施条例》第六条、《司法解释（二）》第六、七条）；请立即补签并核查是否存在不可抗力或劳动者故意/重大过失等法定例外，未查明前不宣告确定赔付。"
                        )
                    else:
                        rem = (one_m - review_date).days
                        severity = "AMBER"
                        alerts.append(
                            f"🟡 确定未签书面合同（仍在法定一个月宽限期内）：用工日 {start_dt.isoformat()}，满一个自然月截止 {one_m.isoformat()}（余 {rem} 天），请尽快完成签署并留痕。"
                        )
                else:
                    severity = "AMBER"
                    alerts.append(
                        f"🟡 确定未签书面合同但缺少实际用工日期（当前仅记录约 {prc_days_int or '未知'} 天）：因不同自然月天数不同，须补充实际用工日起算满一个月并核查适用例外，暂不宣告确定赔付。"
                    )

        if severity == "RED":
            red_count += 1
        elif severity == "AMBER":
            amber_count += 1
        else:
            green_count += 1

        rows_out.append({
            "emp_code": emp_code,
            "jurisdiction": juris,
            "role_type": role_type,
            "four_week_hours": hrs or [],
            "total_4w_hours": total_4w,
            "hourly_rate": hourly or 0.0,
            "monthly_pay": monthly or 0.0,
            "employment_start_date": start_dt.isoformat() if start_dt else None,
            "wage_period_date": wage_period_date.isoformat() if wage_period_date else None,
            "contract_evidence_status": evidence_status or ("n/a" if juris == "HK" else "missing_record"),
            "payroll_block_recommended": payroll_block_recommended,
            "continuous_contract_check": cont_detail,
            "smw_check": smw_detail,
            "severity": severity,
            "alerts": alerts,
        })

    if not rows_out:
        return {
            "status": "empty_roster",
            "message": "表头下无可处理员工记录，请补充至少一条员工数据后再扫描。",
            "scanned_count": 0,
            "red_alerts": 0,
            "amber_warnings": 0,
            "green_compliant": 0,
            "review_date": review_date.isoformat(),
            "reference_date": review_date.isoformat(),
            "employees": [],
        }

    return {
        "status": "ok",
        "scanned_count": len(rows_out),
        "red_alerts": red_count,
        "amber_warnings": amber_count,
        "green_compliant": green_count,
        "review_date": review_date.isoformat(),
        "reference_date": review_date.isoformat(),
        "employees": rows_out,
    }
