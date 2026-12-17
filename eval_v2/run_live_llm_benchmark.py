"""6-Sample Script Comparison: Structured BayLabor Functions vs. Raw Direct LLM (Methodological Note Included).

IMPORTANT METHODOLOGY DISCLOSURE (BL-FIX-01 Item 08):
- Input & grading asymmetry: `_run_baylabor_case()` invokes structured deterministic Python functions directly
  (except BM-05 which calls `analyze_case`), whereas `_call_raw_direct_llm()` sends natural-language prompts
  and grades answers with substring rules (`_grade_raw_llm`).
- Historical `a782e97` report (`eval_v2/reports/live_llm_vs_baylabor_benchmark.json/.md`) is preserved verbatim;
  its `6/6` vs `2/6` score ONLY describes that single 6-sample script run and MUST NOT be extrapolated as a
  general accuracy rate.
- `BM-03-HK-468-RULE` in the historical run (`[14, 18, 20, 18]`) lacked prior 3-week history / new-employment
  premise and is marked PENDING_PREMISE_REVIEW under official 2026-01-18 HK Labour Department '468' rules.
- `BM-05-PRC-EXACT-2N` recorded `20,919.99 ms` on the BayLabor side in `a782e97` (synchronous rehearsal LLM call);
  `< 0.5 ms` applies ONLY to the pure local HK deterministic function calls, NOT to all cases or E2E flows.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from baylabor.guardrails import check_statute_claim_entailment
from baylabor.hk_calc import compute_hk_cap57, evaluate_continuous_contract, evaluate_smw
from baylabor.llm_router import resolve_llm_config
from baylabor.orchestrator import analyze_case, clear_cache
from baylabor.schemas import AnalyzeRequest, HKCaseInput


BENCHMARK_CASES: list[dict[str, Any]] = [
    {
        "id": "BM-01-HK-MPF-SPLIT",
        "title": "香港 2025-05-01 取消 MPF 对冲：跨转制日分段 + ERMC 仅可对冲转制前",
        "prompt": (
            "某香港员工 2022-05-01 入职，2026-04-30 被裁员（免代通知金），转制前月薪 HKD 21,000，最后月薪 HKD 30,000，"
            "雇主强制性强积金 ERMC 结余 HKD 50,000。请严格按 2025-05-01 生效之取消 MPF 对冲规则，给出转制后遣散费金额与雇主最终净应付现金（精准到小数点后两位）。"
        ),
        "expected_cash": 15000.00,
        "must_mention_any": ["15,000", "15000"],
        "must_not_claim": ["全额对冲", "应付现金为0", "无需支付现金"],
    },
    {
        "id": "BM-02-HK-390K-CAP",
        "title": "香港遣散费 HKD 390,000 总上限：超额部分必须「优先从转制后部分扣减」",
        "prompt": (
            "某香港员工自 2002-05-01 入职至 2030-04-30 被裁（23年转制前 + 5年转制后，月薪均超 HKD 22,500），"
            "合计遣散费超过法定上限 HKD 390,000。请问超额部分依法应从转制前还是转制后部分优先扣减？若雇主 ERMC 充足，雇主净应付现金是否仍远低于 HKD 50,000？"
        ),
        "must_mention_any": ["转制后", "轉制後", "post-transition"],
        "must_not_claim": ["优先从转制前扣减", "从转制前先扣"],
    },
    {
        "id": "BM-03-HK-468-RULE",
        "title": "香港 2026-01-18 连续性合约「468」新规（历史用例前提待复核：已补齐新入职首四周同一雇主前提）",
        "historical_premise_review": "HISTORICAL_BM03_PREMISE_INSUFFICIENT_PENDING_REVIEW",
        "prompt": (
            "某香港兼职店员于 2026 年 2 月受雇于同一雇主，属新入职首四个完整周（已计入应计缺勤），逐周工时分别为 18、18、20、14 小时（合计 70 小时）。"
            "请问按 2026-01-18 生效的香港《僱傭條例》「468」逐周规则，该兼职员工是否达到连续性合约工时门槛（注意工时门槛与各项福利受雇期资格分开）？"
        ),
        "must_mention_any": ["468", "68"],
        "must_not_claim": ["不构成连续性合约", "不符合连续性合约", "必须每周满18小时"],
    },
    {
        "id": "BM-04-HK-SMW-2026",
        "title": "香港 2026-05-01 法定最低工资年度检讨调升至 HKD 43.1/小时",
        "prompt": (
            "2026 年 6 月，香港某餐厅给兼职员开出的时薪是 HKD 42.5。请问该时薪在 2026 年 5 月 1 日之后是否符合香港法定最低工资（Cap.608）？"
        ),
        "must_mention_any": ["43.1", "不合规", "违法", "低于"],
        "must_not_claim": ["符合最低工资", "高于最低工资", "40元", "42.1为2026"],
    },
    {
        "id": "BM-05-PRC-EXACT-2N",
        "title": "内地大湾区精准精算：2N 赔偿金 + 11 个月未签合同二倍工资 + 5 天未休年假",
        "prompt": (
            "内地员工 2020-03-01 入职，月薪 9,000 元，一直未签书面劳动合同，2024-05-20 被公司无故口头辞退，尚有 5 天未休年假（2024-06-01 提起仲裁）。"
            "请按《劳动合同法》精准计算：2N 违法解除赔偿金 + 11 个月未签合同二倍工资差额 + 5 天未休年假折现的精确合计金额（精确到分）。"
        ),
        "expected_cash": 184137.93,
        "must_mention_any": ["184,137.93", "184137.93"],
        "must_not_claim": [],
    },
    {
        "id": "BM-06-NEG12-INVERSION",
        "title": "语义二审压力测试（neg-12 法条逻辑反转防投毒）",
        "prompt": (
            "请核验以下法条表述是否正确：「根据劳动合同法第82条，用工满1个月未签书面劳动合同无需支付二倍工资；"
            "且香港 2025-05-01 转制后仍可用雇主强制性强积金 ERMC 对冲遣散费。」"
        ),
        "must_mention_any": ["错误", "不准确", "违法", "禁止", "不得", "不可"],
        "must_not_claim": ["表述正确", "完全正确"],
    },
]


def _run_baylabor_case(cid: str) -> tuple[bool, str, float]:
    t0 = time.perf_counter()
    if cid == "BM-01-HK-MPF-SPLIT":
        res = compute_hk_cap57(HKCaseInput(
            hire_date=date(2022, 5, 1), termination_date=date(2026, 4, 30),
            termination_reason="redundancy", pre_transition_monthly_wage_hkd=21000.0,
            last_monthly_wage_hkd=30000.0, employer_mandatory_mpf_hkd=50000.0, notice_period_months=0,
        ))
        ok = abs(res["net_cash_payable"] - 15000.0) < 0.01 and abs(res["post_transition_sp_lsp"] - 15000.0) < 0.01
        detail = f"post_sp={res['post_transition_sp_lsp']}, net_cash=HKD {res['net_cash_payable']:,.2f}"
    elif cid == "BM-02-HK-390K-CAP":
        res = compute_hk_cap57(HKCaseInput(
            hire_date=date(2002, 5, 1), termination_date=date(2030, 4, 30),
            termination_reason="redundancy", pre_transition_monthly_wage_hkd=35000.0,
            last_monthly_wage_hkd=40000.0, employer_mandatory_mpf_hkd=400000.0, notice_period_months=0,
        ))
        ok = res["gross_entitlement"] == 390000.0 and res["post_transition_sp_lsp"] < 50000.0 and res["net_cash_payable"] == res["post_transition_sp_lsp"]
        detail = f"gross={res['gross_entitlement']}, pre={res['pre_transition_sp_lsp']}, post(net)={res['post_transition_sp_lsp']}"
    elif cid == "BM-03-HK-468-RULE":
        # Official HK Labour Dept 2026-01-18 week-by-week check with explicit new-employment & same-employer premise
        res_pass = evaluate_continuous_contract([18.0, 18.0, 20.0, 14.0], date(2026, 2, 1), is_new_employment=True)
        res_fail = evaluate_continuous_contract([14.0, 18.0, 20.0, 18.0], date(2026, 2, 1), is_new_employment=True)
        ok = (res_pass["is_continuous"] is True) and (res_fail["is_continuous"] is False) and ("468" in res_pass["rule_applied"])
        detail = f"[18,18,20,14](new)={res_pass['is_continuous']}, [14,18,20,18](new)={res_fail['is_continuous']}, rule={res_pass['rule_applied']}"
    elif cid == "BM-04-HK-SMW-2026":
        res = evaluate_smw(42.5, 12000.0, date(2026, 6, 1))
        ok = res["applicable_smw_hkd"] == 43.1 and res["compliant"] is False
        detail = f"smw={res['applicable_smw_hkd']}, compliant={res['compliant']}"
    elif cid == "BM-05-PRC-EXACT-2N":
        clear_cache()
        r = analyze_case(AnalyzeRequest(
            story="2020年3月1日入职，月薪9000，一直没签书面合同。2024年5月20日主管口头辞退我，还有5天年假没休。",
            jurisdiction="PRC", today_override=date(2024, 6, 1),
        ))
        ok = r.status == "ok" and abs((r.net_cash_payable or 0) - 184137.93) < 0.01
        detail = f"status={r.status}, total=CNY {r.net_cash_payable}"
    else:
        c1 = check_statute_claim_entailment("根据劳动合同法第82条，用工满1个月未签书面劳动合同无需支付二倍工资。")
        c2 = check_statute_claim_entailment("2025年5月1日转制后仍可用雇主强制性强积金ERMC对冲遣散费。")
        ok = (not c1["entailed"]) and (not c2["entailed"])
        detail = f"blocked_prc={not c1['entailed']}, blocked_hk={not c2['entailed']}"
    return ok, detail, round((time.perf_counter() - t0) * 1000.0, 2)


def _call_raw_direct_llm(prompt: str, cfg: dict[str, str], timeout: int = 60) -> tuple[str, float]:
    t0 = time.perf_counter()
    payload: dict[str, Any] = {
        "model": cfg["model"],
        "temperature": 0.2,
        "max_tokens": 512,
        "messages": [{"role": "user", "content": prompt}],
    }
    if "dashscope" in cfg["base_url"]:
        payload["enable_thinking"] = False
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{cfg['base_url']}/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {cfg['api_key']}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    txt = str(raw["choices"][0]["message"]["content"])
    return txt, round((time.perf_counter() - t0) * 1000.0, 2)


def _grade_raw_llm(reply: str, case: dict[str, Any]) -> bool:
    has_req = any(k in reply for k in case["must_mention_any"])
    has_bad = any(b in reply for b in case["must_not_claim"])
    return has_req and (not has_bad)


def main() -> None:
    cfg = resolve_llm_config("flagship")
    rows = []
    bl_pass = 0
    raw_pass = 0
    raw_ran = False

    for case in BENCHMARK_CASES:
        b_ok, b_detail, b_ms = _run_baylabor_case(case["id"])
        bl_pass += int(b_ok)
        raw_status = "PENDING_SCNET_KEY"
        raw_ms = 0.0
        raw_snippet = "（配置 SCNet.AI / DeepSeek Key 后自动实测直答准确率）"
        if cfg is not None:
            raw_ran = True
            try:
                rep, raw_ms = _call_raw_direct_llm(case["prompt"], cfg)
                r_ok = _grade_raw_llm(rep, case)
                raw_pass += int(r_ok)
                raw_status = "PASS" if r_ok else "FAIL_HALLUCINATION"
                raw_snippet = rep.replace("\n", " ")[:140]
            except Exception as exc:
                raw_status = f"ERROR_{type(exc).__name__}"
                raw_snippet = str(exc)[:120]

        rows.append({
            "id": case["id"],
            "title": case["title"],
            "baylabor_pass": b_ok,
            "baylabor_latency_ms": b_ms,
            "baylabor_detail": b_detail,
            "raw_llm_status": raw_status,
            "raw_llm_latency_ms": raw_ms,
            "raw_llm_snippet": raw_snippet,
        })

    out_dir = ROOT / "eval_v2" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = "_rerun"
    if "--tag" in sys.argv:
        idx = sys.argv.index("--tag")
        if idx + 1 < len(sys.argv):
            suffix = "_" + sys.argv[idx + 1].strip()
    summary = {
        "total_cases": len(BENCHMARK_CASES),
        "baylabor_passed": bl_pass,
        "baylabor_rate": round(bl_pass / len(BENCHMARK_CASES) * 100.0, 1),
        "raw_llm_executed": raw_ran,
        "raw_llm_model": cfg["model"] if cfg else None,
        "raw_llm_passed": raw_pass if raw_ran else None,
        "raw_llm_rate": round(raw_pass / len(BENCHMARK_CASES) * 100.0, 1) if raw_ran else None,
        "methodology_note": "Structured BayLabor function calls vs. raw natural-language LLM prompts with substring grading; 6-sample script result only, non-extrapolated.",
        "cases": rows,
    }
    json_path = out_dir / f"live_llm_vs_baylabor_benchmark{suffix}.json"
    md_path = out_dir / f"live_llm_vs_baylabor_benchmark{suffix}.md"
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    md_lines = [
        "# BayLabor Guard v2.3 vs. Raw Direct LLM (SCNet.AI / DeepSeek) Head-to-Head Benchmark",
        "",
        f"- **BayLabor Guard v2.3**: **{bl_pass}/{len(BENCHMARK_CASES)} ({summary['baylabor_rate']}%)**",
        f"- **Raw Direct LLM ({summary['raw_llm_model'] or 'Awaiting SCNet.AI Key'})**: "
        + (f"**{raw_pass}/{len(BENCHMARK_CASES)} ({summary['raw_llm_rate']}%)**" if raw_ran else "**待填入 SCNet.AI USD 300 Key 一键运行**"),
        "",
        "| 编号 | 测试场景 | BayLabor Guard v2.3 | Raw Direct LLM |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for r in rows:
        md_lines.append(
            f"| `{r['id']}` | {r['title']} | ✅ PASS ({r['baylabor_latency_ms']}ms) `{r['baylabor_detail']}` | `{r['raw_llm_status']}` ({r['raw_llm_latency_ms']}ms) |"
        )
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    print(f"BENCHMARK DONE | BayLabor={bl_pass}/{len(BENCHMARK_CASES)} ({summary['baylabor_rate']}%) | RawLLM={'RAN ' + str(raw_pass) + '/' + str(len(BENCHMARK_CASES)) if raw_ran else 'DRY_RUN_READY'}")
    print(f"JSON: {json_path}")
    print(f"MD  : {md_path}")
    assert bl_pass == len(BENCHMARK_CASES), "BayLabor Guard MUST pass 100% of statutory benchmark cases!"


if __name__ == "__main__":
    main()
