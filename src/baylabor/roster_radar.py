"""Monthly Part-Time '468' & SMW Batch CSV Compliance Radar (Module 3 — High-Frequency B-End Retention).

Scans an entire company's monthly attendance/payroll CSV in <20ms:
- Detects HK employees who ALREADY crossed or are ABOUT TO cross the 18 Jan 2026 '468' continuous contract
  threshold (>=17h every week OR >=68h aggregate over 4 consecutive weeks)!
- Detects HK Cap.608 Statutory Minimum Wage violations (< HKD 43.1/hr effective May 2026) and mandatory
  hours record-keeping thresholds (< HKD 17,600/month)!
- Detects PRC staff onboarded >=20 days without a signed written contract (preventing 11-month double-wage liability!).
"""
from __future__ import annotations

import csv
import io
from datetime import date
from typing import Any

from .hk_calc import evaluate_continuous_contract, evaluate_smw


SAMPLE_ROSTER_CSV = """emp_code,jurisdiction,role_type,w1_hrs,w2_hrs,w3_hrs,w4_hrs,hourly_rate_hkd,monthly_pay,prc_days_without_contract
HK-PT-001,HK,part_time,14,18,20,18,41.0,11500,0
HK-PT-002,HK,part_time,16,15,17,16,45.0,12200,0
HK-PT-003,HK,part_time,12,12,10,12,50.0,9200,0
HK-FT-004,HK,full_time,40,40,40,40,125.0,22000,0
HK-PT-005,HK,part_time,18,17,17,19,43.5,13100,0
SZ-FT-006,PRC,full_time,40,40,40,40,0,16000,26
SZ-FT-007,PRC,full_time,40,40,40,40,0,18500,0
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


def scan_roster_csv(csv_text: str, ref_date: date | None = None) -> dict[str, Any]:
    today = ref_date or date(2026, 12, 17)
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    rows_out: list[dict[str, Any]] = []
    red_count = 0
    amber_count = 0
    green_count = 0

    for row in reader:
        emp_code = str(_col(row, ("emp_code", "员工工号", "工号", "编号", "employee_id"), "EMP")).strip()
        raw_juris = str(_col(row, ("jurisdiction", "法域", "地区", "城市"), "HK")).strip().upper()
        juris = "PRC" if any(k in raw_juris for k in ("PRC", "CN", "SZ", "GZ", "BJ", "SH", "HZ", "深圳", "广州", "内地", "北京", "上海")) else "HK"
        raw_role = str(_col(row, ("role_type", "用工类型", "类型", "合同类型"), "part_time")).strip().lower()
        role_type = "part_time" if any(k in raw_role for k in ("part", "兼职", "兼職", "小时", "pt")) else "full_time"
        hrs = [
            float(_col(row, ("w1_hrs", "第1周工时", "第一周", "w1"), 0)),
            float(_col(row, ("w2_hrs", "第2周工时", "第二周", "w2"), 0)),
            float(_col(row, ("w3_hrs", "第3周工时", "第三周", "w3"), 0)),
            float(_col(row, ("w4_hrs", "第4周工时", "第四周", "w4"), 0)),
        ]
        total_4w = round(sum(hrs), 1)
        hourly = float(_col(row, ("hourly_rate_hkd", "时薪", "時薪", "hourly_rate"), 0))
        monthly = float(_col(row, ("monthly_pay", "月薪", "工资", "薪资"), 0))
        prc_no_contract_days = int(float(_col(row, ("prc_days_without_contract", "未签合同天数", "未簽合約天數", "no_contract_days"), 0)))

        alerts: list[str] = []
        severity = "GREEN"

        if juris == "HK":
            cont = evaluate_continuous_contract(hrs, today)
            smw = evaluate_smw(hourly if hourly > 0 else None, monthly, today)

            if not smw["compliant"]:
                severity = "RED"
                alerts.append(f"🔴 低于 2026 法定最低工资：时薪 HKD {hourly:.1f} < HKD {smw['applicable_smw_hkd']:.1f}（涉刑事风险！）")

            if role_type == "part_time":
                if cont["is_continuous"]:
                    if severity != "RED":
                        severity = "RED"
                    alerts.append(f"🔴 已触发香港「468」连续性合约（4周累计 {total_4w}h ≥ 68h 或周均≥17h）：须立即配置法定假日/有薪年假/病假！")
                elif 60.0 <= total_4w < 68.0:
                    if severity == "GREEN":
                        severity = "AMBER"
                    alerts.append(f"🟡 逼近「468」预警线（当前 4 周累计 {total_4w}h，仅差 {round(68.0 - total_4w, 1)}h 即触发连续性合约）")

            if smw["hours_record_keeping_required"]:
                if severity == "GREEN":
                    severity = "AMBER"
                alerts.append(f"🟡 月薪低于 HKD {smw['hours_record_cap_hkd']:,.0f}，依法须强制保存总工时打卡纪录")
        else:
            if prc_no_contract_days >= 30:
                severity = "RED"
                alerts.append(f"🔴 内地入职已满 {prc_no_contract_days} 天未签书面合同：已触发《劳动合同法》第82条二倍工资赔付！")
            elif prc_no_contract_days >= 20:
                severity = "RED"
                alerts.append(f"🔴 内地未签合同高危倒计时：入职已 {prc_no_contract_days} 天，距 30 天二倍工资红线仅剩 {30 - prc_no_contract_days} 天！立即补签！")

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
            "four_week_hours": hrs,
            "total_4w_hours": total_4w,
            "hourly_rate": hourly,
            "monthly_pay": monthly,
            "severity": severity,
            "alerts": alerts or ["🟢 工时、最低工资及签约状态全部合规"],
        })

    return {
        "scanned_count": len(rows_out),
        "red_alerts": red_count,
        "amber_warnings": amber_count,
        "green_compliant": green_count,
        "reference_date": today.isoformat(),
        "employees": rows_out,
    }
