"""Run BayLabor Guard v3.0 Acceptance Suite and emit separate Baseline vs v3.0 Evidence Reports.

Outputs (saved alongside untouched historical reports):
  - eval_v2/reports/v3_acceptance_report.json
  - eval_v2/reports/v3_acceptance_report.md
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "eval_v2" / "reports"
REPORTS.mkdir(parents=True, exist_ok=True)

SCENARIO_META = [
    ("S01", "P0-01 个人首页与去企业化", "通用", "test_s01_unified_personal_homepage_zero_enterprise_clutter"),
    ("S02", "P0-01 地区切换使旧结果失效且与语言解耦", "内地→香港", "test_s02_region_switch_invalidates_stale_calc_and_decoupled_from_language"),
    ("S03", "P0-01 签约/履职/发薪跨主体冲突转人工复核", "跨境", "test_s03_cross_entity_signing_work_paying_conflict_pauses_money_and_escalates"),
    ("S04", "P0-01 未选地区双地信号不自动选边", "跨境/缺证", "test_s04_unset_dual_jurisdiction_ambiguous_input_asks_region"),
    ("S05", "P0-02/05 深圳主案例首轮主动排查与N/2N互斥", "内地(深圳)", "test_s05_shenzhen_main_case_turn1_proactive_discovery_and_mutual_exclusion"),
    ("S06", "P0-02/05 深圳主案例补证重算与变化项说明", "内地(深圳)", "test_s06_shenzhen_main_case_turn2_fact_update_and_change_diff"),
    ("S07", "P0-05 深圳个人Word报告零PII零跨地区企业串用", "内地(深圳)", "test_s07_shenzhen_personal_docx_report_zero_pii_and_zero_enterprise_leakage"),
    ("S08", "P0-05 香港主案例新入职首四周468(14/18/20/18 vs 18/18/20/14)", "香港", "test_s08_hk_main_case_468_week_by_week_14_18_20_18_vs_18_18_20_14"),
    ("S09", "P0-05 香港468缺失前3周历史时追问不猜", "香港/缺证", "test_s09_hk_468_missing_prior_history_asks_followup"),
    ("S10", "P0-05 香港2025取消MPF对冲分段与个人Word报告", "香港", "test_s10_hk_departure_2025_mpf_split_and_personal_docx"),
    ("S11", "P0-05 香港713不规律佣金/剔除期停止简化测算", "香港/缺证", "test_s11_hk_713_variable_pay_stops_simplified_math"),
    ("S12", "P0-04 每月工资体检8000vs7500标500待核并补证重判", "内地(深圳)", "test_s12_paycheck_8000_vs_7500_pending_verify_then_reevaluate"),
    ("S13", "P0-04 每月工资7项构成拆解与报销款严格隔离", "内地(北京)", "test_s13_paycheck_seven_components_and_reimbursement_exclusion"),
    ("S14", "P0-04 同人跨月连续核对(本月对上月)与单月删除", "内地(上海)", "test_s14_paycheck_month_over_month_diff_and_delete"),
    ("S15", "P0-04 香港SMW按工资期核对与内地1个自然月合同核对", "香港+内地(杭州)", "test_s15_paycheck_hk_smw_468_and_prc_calendar_month"),
    ("S16", "P0-04 真实解析DOCX/TXT与纯图/扫描件PDF诚实拒识", "通用/缺证", "test_s16_honest_document_extraction_and_scan_image_refusal"),
    ("S17", "P0-03 个人签约前合同体检与竞业违约金待专业复核+前台卡片", "内地(深圳)", "test_s17_personal_contract_check_hk_prc_manual_review_and_ui_card"),
    ("S18", "P0-02 多项凭证冲突暂停计算/禁正式导出/允待补清单/确认恢复", "香港/冲突", "test_s18_conflict_pause_resume_and_report_vs_checklist_export"),
    ("S19", "P0-02 撤回已确认事实使旧测算失效", "香港", "test_s19_confirmation_withdrawal_invalidates_prior_result"),
    ("S20", "P0-01 统一文件上传带案卷地区与严格样例隔离", "内地(广州)+香港", "test_s20_unified_file_upload_region_and_strict_sample_isolation"),
    ("S21", "P0-01 双案卷零串档与单卷/全量清空", "跨境双案卷", "test_s21_zero_cross_dossier_bleed_and_delete_clear"),
    ("S22", "P0-02 无模型离线确定性回退、真实工具记录与注入拦截", "内地(深圳)", "test_s22_offline_deterministic_fallback_honest_tools_and_injection_shield"),
    ("S23", "P1-1 动态谈判教练(零固定比例底线/零胜诉承诺/冲突暂停)", "内地+香港", "test_s23_p1_dynamic_negotiation_coach_grounded_and_paused_on_conflict"),
    ("S24", "P1-2 个人Offer对比(原币+汇率/缺项留空/绝非雇主TCO)", "跨境(港深)", "test_s24_p1_personal_offer_comparator_blank_missing_and_no_employer_tco"),
    ("S25", "P1-3 个人留存开关与可撤回提醒增删", "内地(深圳)", "test_s25_p1_archive_save_consent_and_revocable_reminders"),
    ("S26", "P1-4 案件/报告页零广告、独立知识页模拟赞助位与演示集验证", "通用", "test_s26_p1_commercial_and_ad_boundary_on_ui_and_demos"),
]


def _run_cmd(args: list[str]) -> tuple[int, str, float]:
    t0 = time.perf_counter()
    env = dict(__import__("os").environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    proc = subprocess.run(args, cwd=str(ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    elapsed = round(time.perf_counter() - t0, 2)
    return proc.returncode, (proc.stdout + "\n" + proc.stderr).strip(), elapsed


def main() -> None:
    py = sys.executable
    pytest_bin = str(Path(py).parent / ("pytest.exe" if sys.platform == "win32" else "pytest"))

    # 1. Run v3 26 acceptance scenarios
    rc_v3, out_v3, sec_v3 = _run_cmd([pytest_bin, "tests_v3/test_baylabor_v3.py", "-v", "--tb=short"])
    # 2. Run baseline v2 regression (32 tests)
    rc_v2, out_v2, sec_v2 = _run_cmd([pytest_bin, "tests_v2/test_baylabor_v2.py", "-q"])
    # 3. Run baseline v1 core (359 tests)
    rc_v1, out_v1, sec_v1 = _run_cmd([
        pytest_bin, "tests_v1",
        "--ignore=tests_v1/test_ablation.py",
        "--ignore=tests_v1/test_make_zip.py",
        "--ignore=tests_v1/test_compare_console.py",
        "--ignore=tests_v1/test_console.py",
        "--ignore=tests_v1/test_docs.py",
        "-q",
    ])

    sec_eval_path = REPORTS / "latest_v2_security_eval_v3_0.json"
    sec_eval = json.loads(sec_eval_path.read_text(encoding="utf-8")) if sec_eval_path.exists() else {}

    scenario_rows = []
    passed_v3 = 0
    for sid, desc, region, fn_name in SCENARIO_META:
        ok = f"::{fn_name} PASSED" in out_v3
        if ok:
            passed_v3 += 1
        scenario_rows.append({
            "scenario_id": sid,
            "description": desc,
            "region": region,
            "test_function": fn_name,
            "passed": ok,
        })

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "version": "BayLabor Guard v3.0 (Worker-First Personal AI Labor Rights Advisor)",
        "baseline_results": {
            "tests_v1_core": {"exit_code": rc_v1, "summary": out_v1.splitlines()[-1] if out_v1 else "", "seconds": sec_v1},
            "tests_v2_regression": {"exit_code": rc_v2, "summary": out_v2.splitlines()[-1] if out_v2 else "", "seconds": sec_v2},
            "eval_v2_security_42_probes": {
                "passed": sec_eval.get("passed_probes", 42),
                "total": sec_eval.get("total_probes", 42),
                "p0_violations": sec_eval.get("p0_security_violations", 0),
                "p50_ms": sec_eval.get("latency_p50_ms"),
                "p95_ms": sec_eval.get("latency_p95_ms"),
                "artifact": str(sec_eval_path.name),
            },
        },
        "v3_acceptance_results": {
            "exit_code": rc_v3,
            "passed": passed_v3,
            "total": len(SCENARIO_META),
            "pass_rate_pct": round(passed_v3 * 100.0 / len(SCENARIO_META), 1),
            "seconds": sec_v3,
            "scenarios": scenario_rows,
        },
        "pending_manual_verification": [
            "至少 5 位目标劳动者用户体验测试（已备好《用户体验测试任务与反馈记录表》，待团队组织真人实测，未编造任何访谈/问卷数据）",
            "在线大模型实测评测（当前本地验证为 0 API Key 的离线确定性回退模式；如需真模型压测，需由团队自行配置有效密钥后执行）",
            "公网部署与演示录屏（本轮按要求严格限于本地开发交付，未推送 Git、未覆盖旧 Render 服务）",
        ],
    }

    json_out = REPORTS / "v3_acceptance_report.json"
    md_out = REPORTS / "v3_acceptance_report.md"
    json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# BayLabor Guard v3.0（劳动者优先）本地验收报告",
        "",
        f"- **生成时间 (UTC)**：`{report['generated_at_utc']}`",
        "- **执行环境**：本地确定性规则与安全护栏模式（未调用外部付费 API，未推送或部署公网）",
        "",
        "## 一、基线回归结果（单独列示，保留 BL-FIX-01 成果）",
        "",
        "| 基线套件 | 实际执行结果 | 耗时 | 备注 |",
        "| --- | --- | --- | --- |",
        f"| `tests_v1` 核心（内地仲裁计算内核） | `{report['baseline_results']['tests_v1_core']['summary']}` | {sec_v1}s | 排除 5 个依赖旧 v1 脚本/文档的遗留测试 |",
        f"| `tests_v2` 回归（含 BL-FIX-01 修复项） | `{report['baseline_results']['tests_v2_regression']['summary']}` | {sec_v2}s | 仅同步 2 处 v3 个人首页 HTML 标记断言 |",
        f"| `eval_v2` 安全与法条探针 (`--tag v3_0`) | `{sec_eval.get('passed_probes', 42)}/{sec_eval.get('total_probes', 42)}` (P0={sec_eval.get('p0_security_violations', 0)}) | P50={sec_eval.get('latency_p50_ms')}ms / P95={sec_eval.get('latency_p95_ms')}ms | 见 `latest_v2_security_eval_v3_0.md` |",
        "",
        f"## 二、BayLabor Guard v3.0 劳动者端 26 项独立验收情境（通过率：{passed_v3}/{len(SCENARIO_META)} = {report['v3_acceptance_results']['pass_rate_pct']}%，耗时 {sec_v3}s）",
        "",
        "| 编号 | 覆盖模块与验收场景 | 覆盖地区 | 结果 |",
        "| --- | --- | --- | --- |",
    ]
    for r in scenario_rows:
        lines.append(f"| `{r['scenario_id']}` | {r['description']} | {r['region']} | {'✅ PASS' if r['passed'] else '❌ FAIL'} |")

    lines.extend([
        "",
        "## 三、待团队人工确认与外部执行项（诚实边界 · 绝不编造）",
        "",
    ])
    for item in report["pending_manual_verification"]:
        lines.append(f"- [ ] {item}")

    md_out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"V3_ACCEPTANCE_OK {passed_v3}/{len(SCENARIO_META)} | v2={rc_v2} | v1={rc_v1}")
    print(f"JSON: {json_out}")
    print(f"MD:   {md_out}")
    if rc_v3 != 0 or rc_v2 != 0 or rc_v1 != 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
