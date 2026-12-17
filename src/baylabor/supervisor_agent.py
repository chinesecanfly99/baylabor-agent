"""Autonomous Supervisor / Planner Agent & Pre-Payroll Compliance Firewall (BayLabor Guard v2.3 Agent-Native).

BL-FIX-01 hardened behavior:
  1. Strict sample isolation: built-in sample data (`SAMPLE_ROSTER_CSV`, `SAMPLE_HK_LEGACY_CONTRACT`,
     demo payslip, sample HK/PRC dates & wages) are ONLY used when `use_sample=True` is explicitly requested.
  2. Full HITL pause & task resume: when `analyze_case` returns `needs_confirmation`, `need_more`, `blocked`,
     or `out_of_scope`, ALL downstream money estimates, war-room ZOPA, and exports pause cleanly; once
     confirmed, the original task & evidence resume with the exact same verified facts.
  3. Clean jurisdiction & date handling: honors explicit jurisdiction, asks on HK/PRC dual-signal conflict,
     distinguishes tenant preference from verified case facts, and removes hardcoded PRC reference dates.
  4. Unified canonical HR decision fields (`health_label`, `title`, `estimated_total_cost`,
     `effective_employer_outlay`, `risk_notes`, `subsidy_note`).
"""
from __future__ import annotations

import math
import re
import time
import uuid
from datetime import date
from typing import Any

from .audit_store import record_module_audit_event
from .contract_redliner import SAMPLE_HK_LEGACY_CONTRACT, analyze_and_redline_contract
from .crossborder_tco import build_hr_compliance_calendar, compare_hk_vs_sz_tco
from .guardrails import evaluate_guardrails
from .llm_router import call_chat_json, resolve_llm_config
from .orchestrator import HK_SIGNALS_RE, PRC_SIGNALS_RE, analyze_case
from .platform_settings import get_tenant_settings
from .privacy_vault import EphemeralPrivacyVault
from .roster_radar import SAMPLE_ROSTER_CSV, scan_roster_csv
from .schemas import AnalyzeRequest, EvidenceDocument, HKCaseInput
from .thread_store import get_thread_state, save_thread_state
from .war_room import run_three_agent_war_room


def _extract_number(pattern: str, text: str, default: float) -> float:
    m = re.search(pattern, text, re.IGNORECASE)
    if not m:
        return default
    raw = m.group(1).replace(",", "")
    try:
        return float(raw)
    except ValueError:
        return default


def _extract_optional_number(pattern: str, text: str) -> float | None:
    m = re.search(pattern, text, re.IGNORECASE)
    if not m:
        return None
    try:
        val = float(m.group(1).replace(",", ""))
        if math.isnan(val) or math.isinf(val):
            return None
        return val
    except ValueError:
        return None


def _extract_dates(text: str) -> list[date]:
    found: list[date] = []
    for m in re.finditer(r"(20\d{2})[-年/.](\d{1,2})[-月/.](\d{1,2})", text):
        try:
            found.append(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            pass
    return found


def _extract_weekly_hours(text: str) -> list[float] | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*[,，、/]\s*(\d+(?:\.\d+)?)\s*[,，、/]\s*(\d+(?:\.\d+)?)\s*[,，、/]\s*(\d+(?:\.\d+)?)", text)
    if not m:
        return None
    return [float(m.group(i)) for i in range(1, 5)]


def _sanitize_overrides(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Reject None, empty strings, NaN, or Infinity in confirmation overrides."""
    clean: dict[str, Any] = {}
    for k, v in (raw or {}).items():
        if v is None:
            continue
        if isinstance(v, str):
            sv = v.strip()
            if not sv or sv.lower() in ("nan", "undefined", "null"):
                continue
            clean[k] = sv
        elif isinstance(v, (int, float)):
            fv = float(v)
            if math.isnan(fv) or math.isinf(fv):
                continue
            clean[k] = fv
        else:
            clean[k] = v
    return clean


def _detect_intents(message: str, file_name: str | None, file_text: str | None) -> list[str]:
    """Autonomous multi-intent router deciding which verifiable MCP tools to invoke."""
    low_fn = (file_name or "").lower()
    txt = f"{message}\n{(file_text or '')[:1500]}"
    intents: list[str] = []

    # 1. File-type driven automatic routing (zero manual tab switching!)
    if low_fn.endswith(".csv") or (file_text and "emp_code,jurisdiction" in file_text):
        intents.append("roster_radar")
    elif file_text and any(k in file_text for k in ("雇佣合约", "EMPLOYMENT CONTRACT", "第2条", "强积金与遣散费对冲", "连续性合约")):
        intents.append("contract_redline")

    # 2. Natural-language intent routing (supports chaining multiple tools in one turn!)
    if any(k in txt for k in ("发薪", "打款", "网关", "HSIP", "拦截", "哨兵")):
        if "payroll_firewall" not in intents:
            intents.append("payroll_firewall")

    if any(k in txt for k in ("审合同", "合同体检", "红笔", "老合同", "旧合同", "合同合规", "霸王条款", "改合同")):
        if "contract_redline" not in intents:
            intents.append("contract_redline")

    if any(k in txt for k in ("花名册", "考勤表", "排班表", "批量扫", "全员扫", "排班雷达", "csv")):
        if "roster_radar" not in intents:
            intents.append("roster_radar")

    if any(k in txt for k in ("TCO", "tco", "对比香港", "港深对比", "招人成本", "扩编", "预算对比", "合规日历", "死线日历")):
        if "tco_calendar" not in intents:
            intents.append("tco_calendar")

    if any(k in txt for k in ("裁员", "辞退", "解雇", "遣散", "MPF", "强积金", "对冲", "年假", "仲裁", "468", "最低工资", "时薪", "兼职", "高管", "期权", "双重合同", "老板审批", "算一下", "测算", "能拿多少", "赔多少")):
        if "dismissal_triage" not in intents:
            intents.append("dismissal_triage")

    if any(k in txt for k in ("谈判", "辩论", "沙盘", "ZOPA", "zopa", "怎么谈", "和解", "底线", "过招")):
        if "war_room" not in intents:
            intents.append("war_room")

    if not intents:
        intents.append("dismissal_triage")
    return intents


def _infer_termination_reason(message: str) -> str | None:
    if re.search(r"(?:即时解雇|即時解僱|严重过失|summary\s+dismissal)", message, re.IGNORECASE):
        return "summary_dismissal"
    if re.search(r"(?:裁员|裁員|架构重组|架構重組|精简|精簡|遣散|redundan|layoff)", message, re.IGNORECASE):
        return "redundancy"
    if re.search(r"(?:辞退|辭退|解雇|解僱|开除|開除|终止雇佣|終止僱傭|长期服务金|LSP)", message, re.IGNORECASE):
        return "dismissal_other"
    if re.search(r"(?:自愿辞职|自願辭職|个人辞职|主動離職|主动离职)", message, re.IGNORECASE):
        return "resignation_normal"
    return None


def _build_hk_input_from_text(
    message: str,
    is_worker: bool = False,
    prior_hk: dict[str, Any] | None = None,
    use_sample: bool = False,
    confirmed_overrides: dict[str, Any] | None = None,
) -> tuple[HKCaseInput | None, list[str], list[str]]:
    """Build HKCaseInput strictly from user facts (or thread memory); NEVER fabricate sample fields unless `use_sample=True`."""
    dates = _extract_dates(message)
    hrs = _extract_weekly_hours(message)
    updates_note: list[str] = []
    overrides = confirmed_overrides or {}

    if prior_hk and not any(k in message for k in ("兼职", "468", "高管", "新员工")) and len(dates) == 0:
        merged = dict(prior_hk)
        new_leave = _extract_optional_number(r"(?:年假.{0,4}?|改成|改为)\s*(\d+(?:\.\d+)?)\s*天", message)
        if new_leave is None:
            new_leave = _extract_optional_number(r"(\d+(?:\.\d+)?)\s*天(?:未休)?年假", message)
        if new_leave is not None:
            updates_note.append(f"未休年假 {merged.get('unused_annual_leave_days', 0)}天 → {new_leave}天")
            merged["unused_annual_leave_days"] = new_leave

        new_notice = _extract_optional_number(r"(?:通知期.{0,4}?|改成|改为)\s*(\d+(?:\.\d+)?)\s*(?:个)?月", message)
        if new_notice is not None:
            updates_note.append(f"通知期 {merged.get('notice_period_months', 1.0)}个月 → {new_notice}个月")
            merged["notice_period_months"] = new_notice

        new_wage = _extract_optional_number(r"(?:月薪|薪资|工资).{0,6}?(?:HKD|HK\$|港币)?\s*([\d,]+(?:\.\d+)?)", message)
        if new_wage is not None:
            updates_note.append(f"月薪 HKD {merged.get('last_monthly_wage_hkd', 0):,.0f} → HKD {new_wage:,.0f}")
            merged["last_monthly_wage_hkd"] = new_wage

        new_mpf = _extract_optional_number(r"(?:MPF|强积金|ERMC).{0,6}?(?:HKD|HK\$|港币)?\s*([\d,]+(?:\.\d+)?)", message)
        if new_mpf is not None:
            updates_note.append(f"雇主强制MPF → HKD {new_mpf:,.0f}")
            merged["employer_mandatory_mpf_hkd"] = new_mpf

        if isinstance(merged.get("hire_date"), str):
            merged["hire_date"] = date.fromisoformat(merged["hire_date"])
        if isinstance(merged.get("termination_date"), str):
            merged["termination_date"] = date.fromisoformat(merged["termination_date"])
        return HKCaseInput(**merged), updates_note, []

    is_part_time = bool(hrs) or any(k in message for k in ("兼职", "468", "时薪", "餐厅", "餐饮"))

    # Explicit sample demo presets ONLY
    if use_sample:
        if is_part_time:
            hire = dates[0] if len(dates) >= 1 else date(2026, 2, 1)
            term = dates[1] if len(dates) >= 2 else date(2026, 8, 31)
            wage = _extract_number(r"(?:月薪|工资)\s*(?:HKD|HK\$|港币)?\s*([\d,]+(?:\.\d+)?)", message, 11500.0)
            hourly = _extract_number(r"(?:时薪|每小时)\s*(?:HKD|HK\$|港币)?\s*([\d,]+(?:\.\d+)?)", message, 41.0)
            leave = _extract_number(r"(\d+(?:\.\d+)?)\s*天(?:未休)?年假", message, 3.0)
            return HKCaseInput(
                hire_date=hire,
                termination_date=term,
                termination_reason=_infer_termination_reason(message) or "dismissal_other",
                last_monthly_wage_hkd=wage,
                weekly_hours_history=hrs or [18.0, 18.0, 20.0, 14.0],
                is_new_employment_468=None,
                hourly_wage_hkd=hourly,
                unused_annual_leave_days=leave,
                notice_period_months=1.0,
            ), [], []

        is_exec = any(k in message for k in ("高管", "总监", "期权", "RSU", "双重合同"))
        hire = dates[0] if len(dates) >= 1 else (date(2021, 1, 1) if is_exec else date(2022, 5, 1))
        term = dates[1] if len(dates) >= 2 else (date(2026, 12, 1) if is_exec else date(2026, 11, 1))
        default_wage = 65000.0 if is_exec else (32000.0 if is_worker else 28000.0)
        wage = _extract_number(r"(?:合同月薪|基本工资|底薪|月薪|薪资)\s*(?:HKD|HK\$|港币)?\s*([\d,]+(?:\.\d+)?)", message, default_wage)
        pre_wage = 58000.0 if is_exec else min(wage, 25000.0)
        ermc = _extract_number(r"(?:MPF|强积金|ERMC)\s*(?:HKD|HK\$|港币)?\s*([\d,]+(?:\.\d+)?)", message, 90000.0 if is_exec else 60000.0)
        leave = _extract_number(r"(\d+(?:\.\d+)?)\s*天(?:未休)?年假", message, 8.0 if is_exec else 5.0)
        try_offset = any(k in message for k in ("对冲", "冲掉", "扣光", "抵销", "MPF", "强积金"))
        ts = get_tenant_settings()
        notice_mo = float(ts.get("company_notice_months", 1.0))
        return HKCaseInput(
            hire_date=hire,
            termination_date=term,
            termination_reason=_infer_termination_reason(message) or "redundancy",
            last_monthly_wage_hkd=wage,
            pre_transition_monthly_wage_hkd=pre_wage,
            employer_mandatory_mpf_hkd=ermc,
            unused_annual_leave_days=leave,
            notice_period_months=notice_mo,
            employer_attempts_post_mpf_offset=try_offset,
        ), [], []

    # --- Normal real user request: NEVER fabricate missing dates, wages, hours, or dismissal reasons ---
    missing: list[str] = []
    hire_dt = date.fromisoformat(str(overrides["hire_date"])) if overrides.get("hire_date") else (dates[0] if len(dates) >= 1 else None)
    term_dt = date.fromisoformat(str(overrides["termination_date"])) if overrides.get("termination_date") else (dates[1] if len(dates) >= 2 else None)
    wage = (
        float(overrides["monthly_wage"])
        if overrides.get("monthly_wage") is not None
        else _extract_optional_number(r"(?:合同月薪|基本工资|底薪|月薪|薪资|工资)\s*(?:HKD|HK\$|港币)?\s*([\d,]+(?:\.\d+)?)", message)
    )
    hourly = _extract_optional_number(r"(?:时薪|每小时)\s*(?:HKD|HK\$|港币)?\s*([\d,]+(?:\.\d+)?)", message)
    ermc = (
        float(overrides["employer_mandatory_mpf_hkd"])
        if overrides.get("employer_mandatory_mpf_hkd") is not None
        else (_extract_optional_number(r"(?:MPF|强积金|ERMC)\s*(?:HKD|HK\$|港币)?\s*([\d,]+(?:\.\d+)?)", message) or 0.0)
    )
    leave = (
        float(overrides["unused_annual_leave_days"])
        if overrides.get("unused_annual_leave_days") is not None
        else (_extract_optional_number(r"(\d+(?:\.\d+)?)\s*天(?:未休)?年假", message) or 0.0)
    )
    reason = _infer_termination_reason(message)

    if hire_dt is None:
        missing.append("入职日期（用于核定服务年资及是否跨越 2025-05-01 转制日）")
    if term_dt is None:
        missing.append("离职/终止雇佣日期（用于核定适用法条版本与 7 天结薪死线）")
    if wage is None:
        missing.append("已核实月薪基数（HKD，请注明属固定底薪或 12 个月平均工资）")
    if reason is None:
        missing.append("离职/解除原因（裁员/普通解雇/即时解雇/自愿离职）")
    if is_part_time and not hrs:
        missing.append("同一雇主下逐周工时记录（用于核验 2026-01-18「468」连续性合约）")

    if missing:
        return None, [], missing

    is_new_468: bool | None = True if any(k in message for k in ("新入职", "首四周", "刚入职")) else None
    has_var = bool(re.search(r"(?:不规律佣金|浮动佣金|浮動佣金|无薪假|病假剔除|产假剔除|工伤假)", message, re.IGNORECASE))
    try_offset = any(k in message for k in ("对冲", "冲掉", "扣光", "抵销", "全额对冲"))
    ts = get_tenant_settings()
    notice_mo = _extract_optional_number(r"通知期\s*(\d+(?:\.\d+)?)\s*(?:个)?月", message)
    if notice_mo is None:
        notice_mo = float(ts.get("company_notice_months", 1.0))

    assert hire_dt is not None and term_dt is not None and wage is not None and reason is not None
    return HKCaseInput(
        hire_date=hire_dt,
        termination_date=term_dt,
        termination_reason=reason,
        last_monthly_wage_hkd=wage,
        employer_mandatory_mpf_hkd=ermc,
        unused_annual_leave_days=leave,
        weekly_hours_history=hrs,
        is_new_employment_468=is_new_468,
        hourly_wage_hkd=hourly,
        notice_period_months=notice_mo,
        has_variable_pay_or_disregarded_periods=has_var,
        employer_attempts_post_mpf_offset=try_offset,
    ), [], []


def run_pre_payroll_gateway(
    csv_text: str | None = None,
    batch_name: str = "港深跨境发薪合规复核批次",
    use_sample: bool = False,
    ref_date: date | None = None,
) -> dict[str, Any]:
    """Pre-Payroll Compliance Firewall (strictly isolates user CSV from built-in sample data)."""
    t0 = time.perf_counter()
    review_dt = ref_date or date.today()
    effective_csv = (csv_text or "").strip()

    if not effective_csv and not use_sample:
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "batch_name": batch_name,
            "is_sample_demo": False,
            "data_source": "missing_user_input",
            "gateway_verdict": "MISSING_INPUT",
            "message": "尚未提供真实发薪/考勤 CSV 数据；请上传 CSV 文件后核验，或显式开启内置示例模式演示。",
            "latency_ms": ms,
            "review_date": review_dt.isoformat(),
            "total_staff_checked": 0,
            "batch_totals_by_currency": {},
            "total_batch_amount_hkd": 0.0,
            "blocked_count": 0,
            "review_reminder_count": 0,
            "estimated_penalty_prevented_hkd": None,
            "gov_subsidy_discovered_hkd": None,
            "intercepted_payments": [],
            "review_reminders": [],
            "proactive_sentinel_pings": [],
            "upcoming_deadlines": build_hr_compliance_calendar(today=review_dt)[:3],
        }

    is_sample_run = (not effective_csv) and use_sample
    scan = scan_roster_csv(SAMPLE_ROSTER_CSV if is_sample_run else effective_csv, ref_date=review_dt)
    calendar = build_hr_compliance_calendar(today=review_dt)

    if scan["scanned_count"] == 0:
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "batch_name": batch_name,
            "is_sample_demo": is_sample_run,
            "data_source": "user_csv_empty",
            "gateway_verdict": "EMPTY_ROSTER",
            "message": scan.get("message") or "当前无可处理员工记录。",
            "latency_ms": ms,
            "review_date": review_dt.isoformat(),
            "total_staff_checked": 0,
            "batch_totals_by_currency": {},
            "total_batch_amount_hkd": 0.0,
            "blocked_count": 0,
            "review_reminder_count": 0,
            "estimated_penalty_prevented_hkd": None,
            "gov_subsidy_discovered_hkd": None,
            "intercepted_payments": [],
            "review_reminders": [],
            "proactive_sentinel_pings": [],
            "upcoming_deadlines": [],
        }

    intercepted: list[dict[str, Any]] = []
    reminders: list[dict[str, Any]] = []
    totals_by_cur: dict[str, float] = {}
    juris_present: set[str] = set()

    for emp in scan["employees"]:
        cur = "HKD" if emp["jurisdiction"] == "HK" else ("CNY" if emp["jurisdiction"] == "PRC" else "UNKNOWN")
        juris_present.add(emp["jurisdiction"])
        totals_by_cur[cur] = round(totals_by_cur.get(cur, 0.0) + float(emp.get("monthly_pay") or 0.0), 2)

        if emp.get("payroll_block_recommended"):
            intercepted.append({
                "emp_code": emp["emp_code"],
                "jurisdiction": emp["jurisdiction"],
                "currency": cur,
                "severity": "P0_BLOCKED",
                "amount_preview": emp["monthly_pay"],
                "reasons": emp["alerts"],
                "one_click_fix": "请核对工资期总工时与可计工资，确认并补足最低工资差额后再放行（前端按钮仅模拟状态切换）。",
            })
        elif emp["severity"] in ("RED", "AMBER"):
            reminders.append({
                "emp_code": emp["emp_code"],
                "jurisdiction": emp["jurisdiction"],
                "currency": cur,
                "severity": "P1_REVIEW_REQUIRED" if emp["severity"] == "RED" else "INFO_REMINDER",
                "amount_preview": emp["monthly_pay"],
                "reasons": emp["alerts"],
                "one_click_fix": (
                    "核查「468」前序工时及后续法定福利资格配置（达到工时门槛本身不等于违法或应拦款）。"
                    if emp["jurisdiction"] == "HK"
                    else "核实实际用工日、书面合同签约凭证与法定例外情形（非自动触发赔付或拦款）。"
                ),
            })

    # Sample departing employee ONLY in explicit built-in sample mode (NEVER injected into real user input!)
    extra_sample_count = 0
    sample_subsidy_est: float | None = None
    sample_penalty_est: float | None = None
    if is_sample_run:
        extra_sample_count = 1
        sample_subsidy_est = 19500.0
        sample_penalty_est = 138000.0
        totals_by_cur["HKD"] = round(totals_by_cur.get("HKD", 0.0) + 54500.0, 2)
        intercepted.append({
            "emp_code": "HK-EX-008（内置示例离职员工）",
            "jurisdiction": "HK",
            "currency": "HKD",
            "severity": "P0_DEADLINE_AND_SUBSIDY",
            "amount_preview": 54500.0,
            "is_sample_demo": True,
            "reasons": [
                "【内置示例】离职第 6 天：临近香港 Cap.57 s.25「7天结薪死线」，不应顺延至下月发薪日。",
                "【内置示例·资助估算】转制后不可对冲遣散费 HKD 22,500：依法先足额付给员工后，可另行按香港政府 25 年资助计划情景估算申领约 HKD 19,500（以审批为准）。",
            ],
            "one_click_fix": "【模拟演示】标记优先核放尾薪，并提醒事后申领政府资助。",
        })

    total_checked = scan["scanned_count"] + extra_sample_count
    sentinel_pings: list[dict[str, str]] = []
    if intercepted or reminders:
        sentinel_pings.append({
            "channel": "发薪前合规风控摘要（模拟推送卡片）",
            "trigger": "批次提交复核事件",
            "message": (
                f"{'【内置示例模式】' if is_sample_run else ''}本次共核查《{batch_name}》{total_checked} 名员工："
                f"建议拦截复核 {len(intercepted)} 笔，另生成合规/台账核实提醒 {len(reminders)} 条（不自动拦款）。"
            ),
        })
    for rem in reminders[:2]:
        sentinel_pings.append({
            "channel": "台账核实待办（基于本次实际输入）",
            "trigger": f"员工 {rem['emp_code']} ({rem['jurisdiction']})",
            "message": f"{rem['emp_code']}：{rem['reasons'][0]}",
        })

    if intercepted:
        verdict = "INTERCEPTED_HIGH_RISK_DISBURSEMENTS"
    elif reminders:
        verdict = "REVIEW_REMINDERS_ONLY"
    else:
        verdict = "ALL_CHECKED_NO_BLOCKERS"

    filtered_cal = [c for c in calendar if c["jurisdiction"] in juris_present] if juris_present else calendar[:3]
    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    record_module_audit_event(
        workspace="GATEWAY_PRE_PAYROLL_HSIP",
        role="hr_compliance",
        jurisdiction="+".join(sorted(juris_present)) or "UNKNOWN",
        module_name="pre_payroll_compliance_firewall",
        pii_redacted_count=0,
        status=f"{verdict}_BLOCKED_{len(intercepted)}",
        latency_ms=ms,
        masked_preview=f"batch={batch_name}, sample={is_sample_run}, scanned={total_checked}, blocked={len(intercepted)}",
    )

    return {
        "batch_name": batch_name,
        "is_sample_demo": is_sample_run,
        "data_source": "built_in_sample_demo" if is_sample_run else "user_csv_input",
        "gateway_verdict": verdict,
        "latency_ms": ms,
        "review_date": review_dt.isoformat(),
        "total_staff_checked": total_checked,
        "batch_totals_by_currency": totals_by_cur,
        "total_batch_amount_hkd": totals_by_cur.get("HKD", 0.0),
        "blocked_count": len(intercepted),
        "review_reminder_count": len(reminders),
        "estimated_penalty_prevented_hkd": sample_penalty_est,
        "gov_subsidy_discovered_hkd": sample_subsidy_est,
        "employees": scan["employees"],
        "intercepted_payments": intercepted,
        "review_reminders": reminders,
        "proactive_sentinel_pings": sentinel_pings,
        "upcoming_deadlines": filtered_cal[:3],
    }


def _resolve_supervisor_jurisdiction(
    requested_jurisdiction: str,
    message: str,
    file_text: str | None,
    prior_juris: str | None,
    intents: list[str],
    use_sample: bool,
) -> tuple[str, str | None]:
    """Return (resolved_jurisdiction, ambiguity_reason_or_none)."""
    if requested_jurisdiction in ("HK", "PRC"):
        return requested_jurisdiction, None
    combined = f"{message}\n{(file_text or '')[:1500]}"
    has_hk = bool(HK_SIGNALS_RE.search(combined))
    has_prc = bool(PRC_SIGNALS_RE.search(combined))

    # Intentionally cross-border tools don't block on dual mentions
    cross_border_only = set(intents).issubset({"tco_calendar", "roster_radar", "payroll_firewall"})
    if has_hk and has_prc and not cross_border_only and not use_sample:
        return "UNKNOWN", "检测到本次输入同时包含香港与内地两地法域信号，系统不自动选边，请先明确本案适用法域（香港 Cap.57 或 中国内地）后再计算。"
    if has_prc and not has_hk:
        return "PRC", None
    if has_hk:
        return "HK", None
    if prior_juris in ("HK", "PRC"):
        return prior_juris, None
    pref = get_tenant_settings().get("default_jurisdiction", "HK")
    if use_sample or cross_border_only:
        return pref, None
    return "UNKNOWN", f"当前输入未指明适用法域（系统租户偏好为 {pref}，但设置偏好不等于本案已核实事实），请明确指定香港或中国内地（及具体城市）。"


def run_supervisor_turn(
    *,
    message: str,
    mode: str = "enterprise_copilot",  # "enterprise_copilot" | "worker_chat"
    role: str = "hr_compliance",  # "hr_compliance" | "worker_rights"
    jurisdiction: str = "AUTO",  # "AUTO" | "HK" | "PRC"
    file_name: str | None = None,
    file_text: str | None = None,
    confirmed_overrides: dict[str, Any] | None = None,
    tenant_id: str = "demo_sme_hk",
    thread_id: str | None = None,
    use_sample: bool = False,
    resume_pending: bool = False,
    city: str | None = None,
    today_override: date | None = None,
) -> dict[str, Any]:
    """Single-Entry Autonomous Multi-Agent Planner returning chat summary + Generative Canvas artifacts."""
    t0 = time.perf_counter()
    trace_id = f"sup-{uuid.uuid4().hex[:10]}"
    is_worker = (mode == "worker_chat") or (role == "worker_rights")
    effective_role = "worker_rights" if is_worker else "hr_compliance"
    prior_state = get_thread_state(tenant_id, thread_id)
    clean_new_overrides = _sanitize_overrides(confirmed_overrides)

    # ---- Pending HITL Task Resume (Item 02: NEVER treat confirmation button phrase as a brand-new case!) ----
    pending_task = prior_state.get("pending_task")
    resuming_task = bool(
        pending_task
        and clean_new_overrides
        and (resume_pending or message.startswith("确认") or "确认采信" in message or "确认冲突" in message)
    )

    effective_message = message
    effective_file_name = file_name
    effective_file_text = file_text
    effective_use_sample = use_sample
    effective_city = city
    effective_today = today_override
    restored_docs: list[EvidenceDocument] | None = None
    restored_hk: dict[str, Any] | None = None
    restored_intents: list[str] | None = None

    if resuming_task and pending_task:
        effective_message = str(pending_task.get("original_message") or message)
        restored_intents = list(pending_task.get("intents") or [])
        if jurisdiction == "AUTO" and pending_task.get("jurisdiction") in ("HK", "PRC"):
            jurisdiction = pending_task["jurisdiction"]
        effective_use_sample = bool(pending_task.get("is_sample_demo", False))
        effective_city = pending_task.get("city") or effective_city
        if pending_task.get("today_override") and effective_today is None:
            effective_today = date.fromisoformat(pending_task["today_override"])
        restored_docs = [EvidenceDocument(**d) for d in (pending_task.get("documents") or [])]
        restored_hk = pending_task.get("hk_input")

    # 1. Local PII Vault & Indirect Injection Shield FIRST
    vault = EphemeralPrivacyVault()
    masked_msg = vault.sanitize_and_mask(effective_message)
    if effective_file_text:
        vault.sanitize_and_mask(effective_file_text[:8000])
    pii_count = sum(vault.counters.values())
    inj_blocked = bool(vault.injection_hits)

    plan_steps: list[dict[str, str]] = [
        {
            "step": "本地隐私金库与防注入门禁",
            "tool": "local_pii_privacy_vault",
            "status": "ok",
            "detail": f"自动脱敏 {pii_count} 项 PII（原始姓名/身份证/手机号零出域）；提示词注入检测：{'已拦截' if inj_blocked else '安全'}",
        }
    ]
    if resuming_task:
        plan_steps.append({
            "step": "恢复原待确认任务与原始证据",
            "tool": "hitl_task_resume",
            "status": "ok",
            "detail": f"已合并人工确认字段（{', '.join(clean_new_overrides.keys())}），恢复原始任务与证据继续执行。",
        })

    tools_invoked: list[str] = ["local_pii_privacy_vault"]
    artifacts: list[dict[str, Any]] = []
    summary_lines: list[str] = []
    followups: list[str] = []

    intents = restored_intents if restored_intents else _detect_intents(effective_message, effective_file_name, effective_file_text)
    juris, juris_ambiguity = _resolve_supervisor_jurisdiction(
        jurisdiction, effective_message, effective_file_text, prior_state.get("jurisdiction"), intents, effective_use_sample
    )

    if juris_ambiguity is not None:
        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        plan_steps.append({
            "step": "法域冲突/缺失拦截（不自动选边）",
            "tool": "jurisdiction_guard",
            "status": "need_more",
            "detail": juris_ambiguity,
        })
        return {
            "trace_id": trace_id,
            "mode": mode,
            "jurisdiction": "UNKNOWN",
            "status": "need_more",
            "is_sample_demo": effective_use_sample,
            "pii_redacted_count": pii_count,
            "injection_blocked": inj_blocked,
            "llm_polish_mode": "deterministic_local",
            "latency_ms": ms,
            "tools_invoked": tools_invoked,
            "plan_steps": plan_steps,
            "assistant_reply": f"⚠️ {juris_ambiguity}",
            "artifacts": [],
            "suggested_followups": ["按香港《僱傭條例》Cap.57 核验本案", "按中国内地《劳动合同法》（深圳）核验本案"],
        }

    # Incremental parameter update phrasing inside an existing thread (e.g. "改成10天年假重算")
    if (
        not resuming_task
        and prior_state.get("hk_input")
        and any(k in effective_message for k in ("改成", "改为", "重算", "再算", "通知期", "年假"))
        and "dismissal_triage" not in intents
    ):
        intents.insert(0, "dismissal_triage")

    # ---- Intent A: Pre-Payroll Compliance Firewall ----
    if "payroll_firewall" in intents:
        csv_for_gw = effective_file_text if (effective_file_name or "").lower().endswith(".csv") else None
        gw = run_pre_payroll_gateway(csv_text=csv_for_gw, use_sample=effective_use_sample, ref_date=effective_today)
        tools_invoked.append("pre_payroll_compliance_firewall")
        plan_steps.append({
            "step": "发薪前合规风控闸门",
            "tool": "pre_payroll_compliance_firewall",
            "status": "ok" if gw["gateway_verdict"] not in ("MISSING_INPUT", "EMPTY_ROSTER") else "need_more",
            "detail": (
                gw.get("message", "缺少真实发薪 CSV 数据")
                if gw["gateway_verdict"] in ("MISSING_INPUT", "EMPTY_ROSTER")
                else f"核查 {gw['total_staff_checked']} 人：建议拦截复核 {gw['blocked_count']} 笔，核实提醒 {gw['review_reminder_count']} 条"
            ),
        })
        artifacts.append({"artifact_type": "payroll_firewall", "title": "🏦 发薪前合规风控网关报告", "data": gw})
        if gw["gateway_verdict"] in ("MISSING_INPUT", "EMPTY_ROSTER"):
            summary_lines.append(f"⚠️ {gw.get('message')}")
        else:
            tag = "【内置示例模式】" if gw.get("is_sample_demo") else ""
            summary_lines.append(
                f"{tag}已核查 **{gw['total_staff_checked']} 名员工**：建议拦截复核 **{gw['blocked_count']} 笔**，台账/工时核实提醒 **{gw['review_reminder_count']} 条**（所有统计仅来自本次输入；达到工时门槛不自动拦款）。"
            )

    # ---- Intent B: Contract X-Ray Redliner ----
    if "contract_redline" in intents:
        has_user_contract = bool(effective_file_text and len(effective_file_text.strip()) > 30)
        if not has_user_contract and not effective_use_sample:
            plan_steps.append({
                "step": "合同红笔体检（等待上传合同）",
                "tool": "redline_employment_contract",
                "status": "need_more",
                "detail": "未检测到上传的合同文本或文件，系统不自动代入示例合同。",
            })
            summary_lines.append("⚠️ 请上传您的 `.docx / .pdf / .txt` 合同文件（或粘贴合同条款正文），我将按适用法域逐条体检；如需体验内置样例请点击「上传老合同红笔 X 光」示例按钮。")
        else:
            contract_src = effective_file_text if has_user_contract else SAMPLE_HK_LEGACY_CONTRACT
            fname = effective_file_name or "2023_HK_Legacy_Employment_Contract.txt"
            rl = analyze_and_redline_contract(contract_src, filename=fname, jurisdiction=juris)
            rl["is_sample_demo"] = (not has_user_contract) and effective_use_sample
            tools_invoked.append("redline_employment_contract")
            plan_steps.append({
                "step": f"合同红笔 X 光逐条体检（法域：{rl['jurisdiction']}）",
                "tool": "redline_employment_contract",
                "status": "ok",
                "detail": f"检出 P0 严重违法 {rl['p0_critical_count']} 处、P1 瑕疵 {rl['p1_high_count']} 处，合规分 {rl['compliance_score']}/100",
            })
            artifacts.append({"artifact_type": "contract_redline", "title": f"🔍 合同红笔体检 · {fname}", "data": rl})
            hit_titles = [f["title"] for c in rl["clauses"] for f in c.get("findings", [])][:3]
            hit_note = f"（主要命中：{'；'.join(hit_titles)}）" if hit_titles else "（按已检查规则未见高危命中）"
            summary_lines.append(
                f"{'【内置示例】' if rl['is_sample_demo'] else ''}已完成《{fname}》（法域 `{rl['jurisdiction']}`）逐条审计：合规分 **{rl['compliance_score']}/100**，检出 🔴P0 **{rl['p0_critical_count']} 处**、🟡P1 **{rl['p1_high_count']} 处**{hit_note}。"
            )

    # ---- Intent C: Monthly Roster 468 & SMW CSV Radar ----
    if "roster_radar" in intents:
        has_user_csv = bool(effective_file_text and "," in effective_file_text)
        if not has_user_csv and not effective_use_sample:
            plan_steps.append({
                "step": "考勤花名册批量扫描（等待上传 CSV）",
                "tool": "scan_roster_468_smw",
                "status": "need_more",
                "detail": "未检测到上传的 CSV 花名册，系统不自动代入示例花名册。",
            })
            summary_lines.append("⚠️ 请上传包含员工数据的 `.csv` 考勤花名册（支持 UTF-8 / GBK 与中文表头），或点击内置示例按钮体验。")
        else:
            csv_src = effective_file_text if has_user_csv else SAMPLE_ROSTER_CSV
            rr = scan_roster_csv(csv_src, ref_date=effective_today, default_jurisdiction=juris if jurisdiction in ("HK", "PRC") else None)
            rr["is_sample_demo"] = (not has_user_csv) and effective_use_sample
            tools_invoked.append("scan_roster_468_smw")
            plan_steps.append({
                "step": "全员考勤 CSV「468」/ 最低工资 / 合同期限雷达",
                "tool": "scan_roster_468_smw",
                "status": "ok" if rr["scanned_count"] > 0 else "need_more",
                "detail": (
                    rr.get("message", "无有效数据行")
                    if rr["scanned_count"] == 0
                    else f"扫描 {rr['scanned_count']} 人（复核日 {rr['review_date']}）：🔴高危 {rr['red_alerts']} 人 / 🟡待核实提醒 {rr['amber_warnings']} 人 / 🟢无异常 {rr['green_compliant']} 人"
                ),
            })
            artifacts.append({"artifact_type": "roster_radar", "title": "📡 考勤 468 / 最低工资 / 签约状态雷达", "data": rr})
            if rr["scanned_count"] == 0:
                summary_lines.append(f"⚠️ {rr.get('message')}")
            else:
                flagged_codes = [e["emp_code"] for e in rr["employees"] if e["severity"] != "GREEN"][:4]
                code_note = f"（关注工号：{', '.join(flagged_codes)}）" if flagged_codes else ""
                summary_lines.append(
                    f"{'【内置示例】' if rr['is_sample_demo'] else ''}已按复核日 **{rr['review_date']}** 扫描本次输入的 **{rr['scanned_count']} 名员工**：🔴高危 **{rr['red_alerts']} 人**、🟡待核实/提醒 **{rr['amber_warnings']} 人**、🟢无异常 **{rr['green_compliant']} 人**{code_note}。"
                )

    # ---- Intent D: Cross-Border TCO & HR Compliance Calendar ----
    if "tco_calendar" in intents:
        ts = get_tenant_settings()
        wage = _extract_number(r"(?:月薪|薪资)\s*(?:HKD|HK\$|港币)?\s*([\d,]+)", effective_message, 30000.0)
        heads = int(_extract_number(r"(\d+)\s*(?:名|个|位)?人", effective_message, 5.0))
        years = _extract_number(r"(\d+(?:\.\d+)?)\s*年", effective_message, 3.0)
        tco = compare_hk_vs_sz_tco(
            monthly_gross_hkd=wage,
            headcount=max(1, heads),
            planned_tenure_years=max(0.5, years),
            hkd_to_cny=float(ts.get("fx_hkd_to_cny", 0.92)),
        )
        cal = build_hr_compliance_calendar(today=effective_today)
        tools_invoked.append("crossborder_tco_and_calendar")
        plan_steps.append({
            "step": "港深用工 TCO 估算 & 企业法定死线日历",
            "tool": "crossborder_tco_and_calendar",
            "status": "ok",
            "detail": f"对比 {heads} 人团队（月薪 HKD {wage:,.0f}）港深年度估算成本与 5 项合规日历",
        })
        artifacts.append({
            "artifact_type": "tco_and_calendar",
            "title": "💼 港深用工成本(TCO) & 合规死线日历",
            "data": {"tco": tco, "calendar": cal},
        })
        summary_lines.append(tco["cfo_insight"])

    # ---- Intent E: Dismissal Risk / Worker Rights Triage (Cap.57 / PRC) ----
    last_analyze: dict[str, Any] | None = None
    active_hk_inp: HKCaseInput | None = None
    pause_downstream_money = False

    if "dismissal_triage" in intents:
        docs: list[EvidenceDocument] = list(restored_docs) if restored_docs is not None else []
        merged_overrides = _sanitize_overrides(prior_state.get("confirmed_overrides")) if (resuming_task or not effective_file_text) else {}
        if clean_new_overrides:
            merged_overrides.update(clean_new_overrides)

        if not docs:
            if effective_file_text and "contract_redline" not in intents and "roster_radar" not in intents:
                docs.append(EvidenceDocument(doc_id="up1", doc_type="payslip", filename=effective_file_name or "evidence.txt", raw_text=effective_file_text[:4000]))
            elif effective_use_sample and (not is_worker) and juris == "HK" and ("流水" in effective_message or "陈大文" in effective_message):
                # Demo bank slip ONLY in explicit built-in sample mode!
                docs.append(EvidenceDocument(
                    doc_id="sample_slip",
                    doc_type="payslip",
                    filename="sample_bank_payslip_2026.png（内置示例凭证）",
                    raw_text="银行流水实发月薪 HKD 32,000（含固定岗位津贴 HKD 4,000），未休年假 5 天",
                ))

        updates_note: list[str] = []
        missing_hk_fields: list[str] = []
        if juris == "HK":
            base_hk = restored_hk if resuming_task else prior_state.get("hk_input")
            if resuming_task and restored_hk:
                merged_hk = dict(restored_hk)
                if merged_overrides.get("monthly_wage") is not None:
                    merged_hk["last_monthly_wage_hkd"] = float(merged_overrides["monthly_wage"])
                if merged_overrides.get("employer_mandatory_mpf_hkd") is not None:
                    merged_hk["employer_mandatory_mpf_hkd"] = float(merged_overrides["employer_mandatory_mpf_hkd"])
                if merged_overrides.get("unused_annual_leave_days") is not None:
                    merged_hk["unused_annual_leave_days"] = float(merged_overrides["unused_annual_leave_days"])
                if merged_overrides.get("hire_date"):
                    merged_hk["hire_date"] = date.fromisoformat(str(merged_overrides["hire_date"]))
                if merged_overrides.get("termination_date"):
                    merged_hk["termination_date"] = date.fromisoformat(str(merged_overrides["termination_date"]))
                if isinstance(merged_hk.get("hire_date"), str):
                    merged_hk["hire_date"] = date.fromisoformat(merged_hk["hire_date"])
                if isinstance(merged_hk.get("termination_date"), str):
                    merged_hk["termination_date"] = date.fromisoformat(merged_hk["termination_date"])
                active_hk_inp = HKCaseInput(**merged_hk)
            else:
                active_hk_inp, updates_note, missing_hk_fields = _build_hk_input_from_text(
                    effective_message,
                    is_worker=is_worker,
                    prior_hk=base_hk,
                    use_sample=effective_use_sample,
                    confirmed_overrides=merged_overrides,
                )
                if active_hk_inp and merged_overrides.get("monthly_wage") and not any("月薪" in u for u in updates_note):
                    active_hk_inp.last_monthly_wage_hkd = float(merged_overrides["monthly_wage"])

        if updates_note:
            plan_steps.append({
                "step": "多轮事件上下文记忆继承（Thread Memory）",
                "tool": "thread_case_state",
                "status": "ok",
                "detail": "自动继承本事件原案情并增量修改：" + "；".join(updates_note),
            })

        # Notice: NO hardcoded `today_override=date(2024, 6, 1)` for normal PRC requests!
        req_today = effective_today
        if req_today is None and effective_use_sample and juris == "PRC" and "2024年5月20日" in effective_message:
            req_today = date(2024, 6, 1)

        req = AnalyzeRequest(
            tenant_id=tenant_id,
            role=effective_role,
            jurisdiction=juris,
            city=effective_city,
            story=effective_message if len(effective_message) > 22 or not prior_state.get("last_story_masked") else prior_state["last_story_masked"],
            hk_input=active_hk_inp,
            documents=docs,
            confirmed_overrides=merged_overrides,
            today_override=req_today,
        )
        res = analyze_case(req)
        last_analyze = res.model_dump()
        last_analyze["is_sample_demo"] = effective_use_sample
        if missing_hk_fields and res.status == "need_more":
            last_analyze["missing_fields"] = missing_hk_fields
            last_analyze["headline_summary"] = "缺少以下必要事实，系统暂不猜算金额，请补充：" + "；".join(missing_hk_fields)

        if res.status == "needs_confirmation":
            pause_downstream_money = True
            save_thread_state(tenant_id, thread_id, {
                "jurisdiction": juris,
                "hk_input": active_hk_inp.model_dump(mode="json") if active_hk_inp else prior_state.get("hk_input"),
                "confirmed_overrides": merged_overrides,
                "last_story_masked": masked_msg,
                "pending_task": {
                    "original_message": effective_message,
                    "intents": intents,
                    "jurisdiction": juris,
                    "documents": [d.model_dump() for d in docs],
                    "hk_input": active_hk_inp.model_dump(mode="json") if active_hk_inp else None,
                    "is_sample_demo": effective_use_sample,
                    "city": effective_city,
                    "today_override": req_today.isoformat() if req_today else None,
                },
            })
        elif res.status != "ok":
            pause_downstream_money = True
            save_thread_state(tenant_id, thread_id, {
                "jurisdiction": juris,
                "hk_input": active_hk_inp.model_dump(mode="json") if active_hk_inp else prior_state.get("hk_input"),
                "confirmed_overrides": merged_overrides,
                "last_story_masked": masked_msg,
                "pending_task": None,
            })
        else:
            save_thread_state(tenant_id, thread_id, {
                "jurisdiction": juris,
                "hk_input": active_hk_inp.model_dump(mode="json") if active_hk_inp else None,
                "confirmed_overrides": merged_overrides,
                "last_prc_total_cny": res.net_cash_payable if juris == "PRC" else prior_state.get("last_prc_total_cny"),
                "last_story_masked": masked_msg,
                "pending_task": None,
            })

        tools_invoked.extend(["check_jurisdiction_and_gates", "calculate_statutory_claim"])
        plan_steps.append({
            "step": f"{'香港 Cap.57/608' if juris == 'HK' else '内地 519 法条库'} 神经符号确定性精算",
            "tool": "calculate_statutory_claim",
            "status": res.status,
            "detail": (
                f"触发 HITL 待确认门禁（拦截 {len(res.pending_conflicts)} 项事实冲突/待核实读数，已暂停所有依赖金额）"
                if res.status == "needs_confirmation"
                else f"法定净现金 {res.currency} {res.net_cash_payable:,.2f}（政策版本 {res.audit.policy_version}）"
                if res.net_cash_payable is not None
                else last_analyze["headline_summary"]
            ),
        })
        artifacts.append({
            "artifact_type": "worker_triage" if is_worker else "dismissal_decision",
            "title": "📱 个人维权大白话结果卡" if is_worker else "⚖️ 合规决策与离职精算报告",
            "data": last_analyze,
            "source_request": req.model_dump(mode="json") if res.status == "ok" else None,
        })

        if res.status == "needs_confirmation":
            conflict_labels = "、".join(f"{c.field_label}（{c.document_source}）" for c in res.pending_conflicts)
            summary_lines.append(
                f"⚠️ **触发 HITL 人机确认门禁**：检测到 {len(res.pending_conflicts)} 项待核实事实或口径冲突（{conflict_labels}）。"
                "为防止生成无依据金额，**所有依赖该事实的测算、老板预算对比、三方谈判沙盘及 Word 导出均已暂停**——请在右侧画布逐项核对确认后，系统将自动恢复原任务继续执行。"
            )
        elif res.status != "ok":
            summary_lines.append(f"⚠️ {last_analyze['headline_summary']}")
        elif is_worker and res.worker_guidance:
            wg = res.worker_guidance
            verdict = wg.get("eligibility_plain") or res.headline_summary
            where_txt = wg.get("where_to_file", "香港劳工处 / 劳动仲裁委")
            summary_lines.append(
                f"**{verdict}** 当前核算净现金参考 **{res.currency} {res.net_cash_payable:,.2f}**（受理机构：{where_txt}）。下方已整理核证清单供核对。"
                if res.net_cash_payable is not None
                else verdict
            )
        elif res.hr_decision:
            hr = res.hr_decision
            headline = hr.get("health_label") or res.headline_summary
            opt_b = hr.get("option_b_compliant") or {}
            stat_cash = float(opt_b.get("statutory_net_cash", res.net_cash_payable or 0.0))
            eff_outlay = float(opt_b.get("effective_employer_outlay", stat_cash))
            savings = float(hr.get("estimated_total_savings", 0.0))
            if juris == "HK":
                sub_est = float(opt_b.get("gov_subsidy_estimate", 0.0))
                summary_lines.append(
                    f"**{headline}** 法定对员工净应付基准 **{res.currency} {stat_cash:,.2f}**；"
                    f"另按香港政府 25 年资助情景估算事后可申领约 **{res.currency} {sub_est:,.2f}**（雇主假设净支出参考 **{res.currency} {eff_outlay:,.2f}**，情景风险差额估算 **{res.currency} {savings:,.2f}**，非法定额）。"
                )
            else:
                summary_lines.append(
                    f"**{headline}** 内地法定测算基准合计 **{res.currency} {stat_cash:,.2f}**；"
                    f"协商解除情景假设参考支出 **{res.currency} {eff_outlay:,.2f}**（与单方辞退风险情景差额估算 **{res.currency} {savings:,.2f}**，属管理层预算假设，非固定法定值）。"
                )
            if res.complexity_escalation and res.complexity_escalation.get("triggered"):
                summary_lines.append(f"🟣 **高复杂度疑难案件升级提示**：{res.complexity_escalation.get('message', '')}")
        else:
            summary_lines.append(res.headline_summary)

        if res.status == "ok":
            if not is_worker:
                followups.extend([
                    "把本案未休年假改成 10 天重算一下",
                    "针对本案启动三方庭前辩论沙盘算出 ZOPA 和解区间",
                ])
            else:
                followups.extend(["帮我算一下和公司谈判的底线与推荐和解区间"])

    # ---- Intent F: 3-Agent Adversarial War-Room + ZOPA (STRICTLY PAUSED if dismissal is unconfirmed/incomplete!) ----
    if "war_room" in intents:
        if pause_downstream_money:
            plan_steps.append({
                "step": "三方庭前辩论沙盘 & ZOPA（已随待确认门禁同步暂停）",
                "tool": "three_agent_war_room_zopa",
                "status": "paused",
                "detail": "因前置事实尚未确认或缺失，暂停输出任何 ZOPA 金额区间；确认完成后将按同一核实事实自动恢复。",
            })
        else:
            hk_for_wr = active_hk_inp
            if hk_for_wr is None and juris == "HK" and prior_state.get("hk_input"):
                phk = dict(prior_state["hk_input"])
                if isinstance(phk.get("hire_date"), str):
                    phk["hire_date"] = date.fromisoformat(phk["hire_date"])
                if isinstance(phk.get("termination_date"), str):
                    phk["termination_date"] = date.fromisoformat(phk["termination_date"])
                hk_for_wr = HKCaseInput(**phk)
            prc_amt = (
                last_analyze["net_cash_payable"]
                if (last_analyze and juris == "PRC" and last_analyze.get("status") == "ok" and last_analyze.get("net_cash_payable") is not None)
                else prior_state.get("last_prc_total_cny")
            )
            wr = run_three_agent_war_room(
                jurisdiction=juris,
                user_side=effective_role,
                story=effective_message,
                hk_input=hk_for_wr,
                prc_total_cny=prc_amt,
                use_sample=effective_use_sample,
            )
            tools_invoked.append("three_agent_war_room_zopa")
            if wr.get("status") != "ok" or not wr.get("zopa"):
                plan_steps.append({
                    "step": "三方庭前辩论沙盘（缺少事实暂不出金额）",
                    "tool": "three_agent_war_room_zopa",
                    "status": "need_more",
                    "detail": "缺少已核实的入职/离职日期与月薪基数，请先完成案情测算。",
                })
                summary_lines.append("⚠️ 启动谈判沙盘前须先完成案情事实核实与法定测算：" + "；".join(wr.get("missing_facts") or []))
            else:
                plan_steps.append({
                    "step": "神经符号三方庭前辩论沙盘 & ZOPA 锚定",
                    "tool": "three_agent_war_room_zopa",
                    "status": "ok",
                    "detail": f"基于本次已核实事实锚定基准 {wr['currency']} {wr['zopa']['statutory_anchor']:,.2f}；情景参考区间 {wr['currency']} {wr['zopa']['sweet_spot_low']:,.0f}–{wr['zopa']['sweet_spot_high']:,.0f}",
                })
                artifacts.append({"artifact_type": "war_room", "title": "⚔️ 三方庭前辩论沙盘 & ZOPA 谈判底牌", "data": wr})
                z = wr["zopa"]
                summary_lines.append(
                    f"三方多智能体沙盘推演完成：基于同一已核实事实，法定参考基准 **{wr['currency']} {z['statutory_anchor']:,.2f}**，情景和解区间（ZOPA 假设估算）为 **{wr['currency']} {z['sweet_spot_low']:,.0f} – {z['sweet_spot_high']:,.0f}**。"
                )

    deterministic_reply = "\n\n".join(summary_lines)
    final_reply = deterministic_reply
    llm_polish_mode = "deterministic_local"

    # Optional Live-LLM Executive Polish when BYOK / SCNet.AI key is configured (skip when paused on HITL!)
    if resolve_llm_config("fast") is not None and deterministic_reply and not pause_downstream_money:
        ts_lang = get_tenant_settings().get("ui_lang", "zh-CN")
        expected_num = (
            last_analyze.get("net_cash_payable")
            if (last_analyze and last_analyze.get("status") == "ok")
            else None
        )
        sys_p = (
            f"You are BayLabor Guard, a senior HK & GBA labor compliance advisor responding in {ts_lang}. "
            "Rewrite the verified deterministic findings below into concise, natural executive prose. "
            "HARD RULES: (1) NEVER alter any monetary figure, date, or statute citation; "
            "(2) NEVER predict win rates or coach evidence fabrication; (3) Return JSON {\"reply\": \"...\"}."
        )
        usr_p = f"<masked_request>{masked_msg[:600]}</masked_request>\n<verified_findings>{deterministic_reply}</verified_findings>"
        live_obj, call_mode = call_chat_json(sys_p, usr_p, tier="fast", timeout=10)
        if call_mode == "live" and isinstance(live_obj, dict) and str(live_obj.get("reply", "")).strip():
            cand = str(live_obj["reply"]).strip()
            _, gv = evaluate_guardrails(cand, expected_total=expected_num, vault=vault, allow_rewrite_budget=0)
            if gv.passed and not vault.contains_raw_pii(cand):
                final_reply = cand
                llm_polish_mode = "live_llm_verified"
                plan_steps.append({
                    "step": "真大模型自然语言润色 + 双层护栏锁数字校验",
                    "tool": "live_llm_guarded_polish",
                    "status": "ok",
                    "detail": "远端模型润色已通过 Layer-1 金额锁死与 Layer-2 语义蕴含核验（0 幻觉）",
                })
            else:
                llm_polish_mode = "fail_closed_fallback"
                plan_steps.append({
                    "step": "双层输出护栏 Fail-Closed 熔断保护",
                    "tool": "dual_layer_guardrail",
                    "status": "fail_closed",
                    "detail": "拦截远端模型潜在偏差，已自动安全回退至 100% 确定性核验原文",
                })

    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    overall_status = (
        last_analyze["status"]
        if (last_analyze and last_analyze.get("status") != "ok")
        else "ok"
    )
    record_module_audit_event(
        workspace="AGENT_NATIVE_CANVAS" if not is_worker else "C_END_WHATSAPP_CHAT",
        role=effective_role,
        jurisdiction=juris,
        module_name="->".join(tools_invoked),
        pii_redacted_count=pii_count,
        status=f"ORCHESTRATED_{overall_status.upper()}",
        latency_ms=ms,
        masked_preview=masked_msg[:180],
        tenant_id=tenant_id,
    )

    return {
        "trace_id": trace_id,
        "mode": mode,
        "jurisdiction": juris,
        "status": overall_status,
        "is_sample_demo": effective_use_sample,
        "pii_redacted_count": pii_count,
        "injection_blocked": inj_blocked,
        "llm_polish_mode": llm_polish_mode,
        "latency_ms": ms,
        "tools_invoked": tools_invoked,
        "plan_steps": plan_steps,
        "assistant_reply": final_reply,
        "artifacts": artifacts,
        "suggested_followups": followups[:3],
    }
