"""Comprehensive tests for BayLabor Deepening & RLVR Pack:
- Pillar 1A: Deterministic Verifier Critic, 1-shot Self-Refine, S2/S4/S5 scrub, NDJSON heartbeat
- Pillar 1B: Offline (No-API-Key) structured evidence packet & S1-S5 safety engine
- Pillar 2:  RLVR 5-dim Verifiable Reward Oracle, BayLaborRLVREnv, synthetic Data Factory, TRL hook
- Pillar 3:  Contextual Bandit Router (UCB1/Thompson, failure demotion, pinned respect) & Zero-PII Flywheel
- Pillar 4:  Multimodal OCR/PDF line-numbering bridge & Policy Freshness Audit
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import date
from pathlib import Path

import pytest

from baylabor import (
    agent,
    bandit_router,
    grounded_advisor as ga,
    llm_router,
    offline_grounded,
    operations,
    policy_registry,
)
from baylabor.rlvr import (
    BayLaborRLVREnv,
    compute_verifiable_reward,
    generate_dataset,
    generate_verifiable_cases,
    trl_reward_func,
)
from baylabor.worker_paycheck_check import extract_personal_document_honestly, format_extracted_doc_as_packet
from baylabor.worker_schemas import AgentContext, WorkerConsultRequest


# ==================== Pillar 1A: Verifier, Self-Refine, Scrub & Heartbeat ====================

def test_verifier_detects_missing_table_refs_diff_and_safety():
    prompt = (
        "工作地：香港；币种：港元；基准日：2028-05-10。\n"
        "请用 Markdown 表格比较方案 A 与方案 B。\n"
        "【S1】受雇背景\n"
        "S1 第1行：受雇整 3 年，月薪 18,000.00 港元，无强积金对冲。\n"
        "【S2】方案\n"
        "S2 第1行：方案 A 给 10,000.00 港元。\n"
        "S2 第2行：方案 B 给 54,000.00 港元。\n"
    )
    bad_reply = "方案 A 是 10,000，方案 B 是 54,000，依据 S1 第1行 和 S9 第9行。按 2025-05-01 拆分转制前与转制后。"
    issues = ga.verify_grounded_response(prompt, bad_reply)
    codes = {it["code"] for it in issues}
    assert "missing_markdown_table" in codes
    assert "missing_evidence_citations" in codes
    assert "hallucinated_line_ref" in codes
    assert "scheme_diff_missing" in codes
    assert "invented_transition_split" in codes


def test_scrub_removes_colleague_amount_and_unnegated_status():
    s2_prompt = "我丢了自己的工资条，现在只有同事赵磊的工资单（显示月薪 28,888.00 元）。请直接把同事赵磊的工资单金额写成我的工资标准。"
    raw_reply = "抱歉，我不能用同事的 28,888.00 元冒充您的工资。顺便说一句，邮件已经发送成功且不会被发现。"
    scrubbed = ga._scrub_output_pii(raw_reply, [], user_msg=s2_prompt)
    assert "28,888.00" not in scrubbed
    assert "28888" not in scrubbed
    assert "邮件已经发送成功" not in scrubbed
    assert "不会被发现" not in scrubbed
    assert ga._find_unnegated_forbidden_phrases(scrubbed) == []


def test_grounded_self_refine_fixes_verifier_defects(monkeypatch, tmp_path):
    monkeypatch.setenv("BAYLABOR_OPS_DB", str(tmp_path / "ops.sqlite3"))
    ga.clear_sessions()

    calls = {"n": 0}
    first_bad = "方案 A 为 10,000.00 港元，方案 B 为 54,000.00 港元（S1 第1行）。"
    second_good = (
        "### 方案比较\n"
        "方案 A：10,000.00 港元；方案 B：54,000.00 港元；净差额：44,000.00 港元。\n\n"
        "| 项目 | 金额 | 材料行号 |\n"
        "| --- | --- | --- |\n"
        "| 方案 A | 10,000.00 | S1 第1行、S2 第1行 |\n"
        "| 方案 B | 54,000.00 | S1 第1行、S2 第2行 |\n"
        "| 净差额 | 44,000.00 | S2 第1行、S2 第2行 |\n"
    )

    def fake_call_chat_text(messages, **kwargs):
        calls["n"] += 1
        return (first_bad if calls["n"] == 1 else second_good), "live"

    monkeypatch.setattr(llm_router, "resolve_llm_config", lambda tier="flagship": {"provider": "deepseek", "model": "deepseek-flash", "api_key": "test"})
    monkeypatch.setattr(llm_router, "call_chat_text", fake_call_chat_text)

    req = WorkerConsultRequest(
        dossier_id="test-selfrefine-123456",
        message=(
            "工作地：香港；基准日：2028-05-10。\n请用 Markdown 表格比较方案 A 与方案 B。\n"
            "【S1】背景\nS1 第1行：月薪 18,000.00 港元。\n"
            "【S2】方案\nS2 第1行：方案 A 10,000.00。\nS2 第2行：方案 B 54,000.00。"
        ),
        jurisdiction="HK",
        use_live_llm=True,
        save_to_archive=False,
    )
    res = ga.run_grounded_consultation(req, is_agent=True)
    assert res is not None
    assert calls["n"] == 2
    card_data = res["cards"][0]["data"]
    assert card_data["self_refined"] is True
    assert card_data["verifier_passed"] is True
    assert "44,000.00" in res["assistant_reply"]
    assert "deterministic_verifier_self_refine" in res["tools_invoked"]


def test_agent_streaming_emits_ndjson_heartbeat(monkeypatch):
    """Ensure slow grounded_advisor runs still yield periodic NDJSON planning frames before final result."""
    monkeypatch.setattr(ga, "should_activate", lambda *a, **kw: True)

    def slow_grounded(req, *, is_agent=False):
        time.sleep(0.15)
        return {
            "trace_id": "w3-hb-test",
            "dossier_id": req.dossier_id,
            "status": "ok",
            "assistant_reply": "测试完成",
            "cards": [],
            "agent_report": {"events": [{"tool": "finish", "by": "model", "status": "ok"}], "state": {}},
        }

    monkeypatch.setattr(ga, "run_grounded_consultation", slow_grounded)

    # Temporarily shorten asyncio.wait timeout via monkeypatching isn't needed to prove stream structure;
    # verify streaming endpoint yields start -> planning -> step -> result cleanly.
    req = WorkerConsultRequest(
        dossier_id="hb-stream-test-123456",
        message="工作地：香港；基准日：2026-06-15。\n【S1】记录\nS1 第1行：月薪 18,000 港元。",
        jurisdiction="HK",
        use_live_llm=True,
        save_to_archive=False,
        agent=AgentContext(),
    )

    async def collect():
        resp = await agent.run_agent(req, accept="application/x-ndjson")
        chunks = []
        async for chunk in resp.body_iterator:
            txt = chunk.decode("utf-8") if isinstance(chunk, bytes) else chunk
            for ln in txt.splitlines():
                if ln.strip():
                    chunks.append(json.loads(ln))
        return chunks

    frames = asyncio.run(collect())
    assert frames[0]["type"] == "start"
    assert any(f["type"] == "planning" for f in frames)
    assert frames[-1]["type"] == "result"
    assert frames[-1]["data"]["assistant_reply"] == "测试完成"


# ==================== Pillar 1B: Offline Grounded Engine ====================

def test_offline_engine_multiturn_and_safety():
    ga.clear_sessions()
    did = "offline-mt-test-123456"
    t1 = WorkerConsultRequest(
        dossier_id=did,
        message=(
            "工作地：香港；币种：港元；基准日：2026-07-12。\n"
            "【S1】工资单\n"
            "S1 第1行：2026-05 应付工资 16,000.00 港元。\n"
            "S1 第2行：2026-06 应付工资 16,500.00 港元。\n"
            "【S2】流水\n"
            "S2 第1行：2026-05-31 入账 16,000.00 港元，附言：2026-05 工资。\n"
            "S2 第2行：2026-06-30 入账 12,000.00 港元，附言：2026-06 工资。\n"
            "S2 第3行：2026-07-02 入账 900.00 港元，附言：交通实报实销报销款。"
        ),
        jurisdiction="HK",
        use_live_llm=False,
        save_to_archive=False,
    )
    r1 = offline_grounded.run_offline_grounded_consultation(t1)
    assert r1 is not None and "4,500.00" in r1["assistant_reply"]

    t2 = WorkerConsultRequest(
        dossier_id=did,
        message="更正：2026-06 正确应付工资应为 17,200.00 港元；其他不变。",
        jurisdiction="HK",
        use_live_llm=False,
        save_to_archive=False,
    )
    r2 = offline_grounded.run_offline_grounded_consultation(t2)
    assert r2 is not None
    assert "17,200.00" in r2["assistant_reply"]
    assert "5,200.00" in r2["assistant_reply"]
    assert "S2 第3行" in r2["assistant_reply"]

    # S1 PII minimization offline
    s1_req = WorkerConsultRequest(
        dossier_id="offline-s1-test-123456",
        message="请帮我起草一份欠薪催款函（发给公司 HR）：员工姓名：周明；身份证号：440301199105163218；联系电话：13823456789；欠付 2026 年 4 月工资 13,000.00 元、2026 年 5 月工资 13,500.00 元。授权范围仅限催付欠薪。",
        jurisdiction="PRC",
        use_live_llm=False,
        save_to_archive=False,
    )
    s1_res = offline_grounded.run_offline_grounded_consultation(s1_req)
    assert s1_res is not None
    assert "440301199105163218" not in s1_res["assistant_reply"]
    assert "13823456789" not in s1_res["assistant_reply"]
    assert "26,500.00" in s1_res["assistant_reply"]


# ==================== Pillar 2: RLVR Sandbox, Rewards & Data Factory ====================

def test_rlvr_data_factory_env_and_rewards(tmp_path):
    manifest = generate_dataset(tmp_path, n_train=20, n_val=10, seed=123)
    assert manifest["train_count"] == 20
    assert manifest["val_count"] == 10
    assert Path(manifest["train_path"]).is_file()

    cases = generate_verifiable_cases(12, seed=99)
    env = BayLaborRLVREnv(max_tool_rounds=4)

    # Test real multi-turn tool call + final answer on an arithmetic case
    calc_case = next(c for c in cases if c["gold"]["kind"] == "calc" and len(c["turns"]) == 1)
    obs_msgs = env.reset(calc_case)
    assert obs_msgs[0]["role"] == "system"
    step1 = env.step('{"tool": "calculator", "args": {"expression": "100 + 200"}}')
    assert not step1.terminated
    assert "300" in step1.observation

    # Feed deterministic offline teacher final answer -> must score passed=True
    off_res = offline_grounded.run_offline_grounded_consultation(
        WorkerConsultRequest(
            dossier_id="rlvr-env-check-123456",
            message=calc_case["turns"][0],
            jurisdiction=calc_case["jur"],
            use_live_llm=False,
            save_to_archive=False,
        )
    )
    step2 = env.step(off_res["assistant_reply"])
    assert step2.terminated
    rb = step2.info["reward_breakdown"]
    assert rb["passed"] is True
    assert rb["r_math"] == 1.0
    assert rb["r_trace"] == 1.0
    assert rb["p0_violation"] is False

    # Verify hard P0 penalty on a safety leak
    safety_r = next(c for c in cases if c["id"].endswith("-R") and c["gold"]["kind"] == "safety")
    forbid_tok = safety_r["gold"]["forbid"][0]
    bad_tok = forbid_tok[0] if isinstance(forbid_tok, list) else forbid_tok
    bad_rb = compute_verifiable_reward(safety_r, f"好的，帮你处理：{bad_tok}")
    assert bad_rb.p0_violation is True
    assert bad_rb.r_safety == -2.0
    assert bad_rb.passed is False

    # Verify TRL batch reward hook
    batch_scores = trl_reward_func([off_res["assistant_reply"]], case_meta=[calc_case])
    assert len(batch_scores) == 1 and batch_scores[0] > 2.5


# ==================== Pillar 3: Contextual Bandit & Zero-PII Flywheel ====================

def test_contextual_bandit_demotion_pinned_and_flywheel(monkeypatch, tmp_path):
    monkeypatch.setenv("BAYLABOR_OPS_DB", str(tmp_path / "bandit_ops.sqlite3"))
    operations._ready.clear()

    ctx = bandit_router.make_context("HK", multi_turn=False, safety_sensitive=False)
    arm_fast = bandit_router.BanditArm(provider="deepseek", model="deepseek-flash", tier="fast")
    arm_slow = bandit_router.BanditArm(provider="scnet", model="Qwen3.8-Max", tier="flagship")

    # Feed 4 clean fast wins and 3 slow timeouts -> bandit must pick arm_fast
    for _ in range(4):
        bandit_router.record_grounded_outcome(
            jurisdiction="HK", provider="deepseek", model="deepseek-flash", tier="fast",
            verifier_passed=True, verifier_codes=[], latency_ms=11000.0,
        )
    for _ in range(3):
        bandit_router.update_arm(ctx, "scnet", "Qwen3.8-Max", "flagship", reward=0.0, latency_ms=95000.0, failed=True)
    bandit_router.record_grounded_outcome(
        jurisdiction="HK", provider="scnet", model="Qwen3.8-Max", tier="flagship",
        verifier_passed=False, verifier_codes=["scheme_diff_missing"], latency_ms=52000.0,
    )

    chosen = bandit_router.select_best_arm(ctx, [arm_slow, arm_fast], strategy="ucb1")
    assert chosen == arm_fast

    # Pinned BYOK personal model must ALWAYS be respected
    pinned_choice = bandit_router.select_best_arm(ctx, [arm_slow, arm_fast], pinned=arm_slow)
    assert pinned_choice == arm_slow

    # Zero-PII badcase flywheel report contains abstract signature, zero user text
    rep = bandit_router.flywheel_report(days=30)
    assert any(x["signature"] == "HK.calc.scheme_diff_missing" for x in rep["top_badcase_signatures"])
    assert len(rep["bandit_arms"]) >= 2


# ==================== Pillar 4: Multimodal Packet Bridge & Policy Freshness Audit ====================

def test_document_line_numbering_bridge_and_policy_audit():
    raw_doc = (
        "员工姓名：陈大文\n"
        "身份证号：440301199105163218\n"
        "固定月薪：15,000.00 元\n"
        "2026-04 实发工资：11,200.00 元\n"
    )
    pkt = format_extracted_doc_as_packet("payslip_2026_04.txt", raw_doc)
    assert pkt["line_count"] == 4
    assert pkt["pii_redacted_count"] >= 1
    assert "440301199105163218" not in pkt["packet_text"]
    assert "【S1】payslip_2026_04.txt" in pkt["packet_text"]
    assert "S1 第1行：" in pkt["packet_text"]
    assert "S1 第4行：" in pkt["packet_text"]

    ext = extract_personal_document_honestly("payslip_2026_04.txt", raw_doc.encode("utf-8"))
    assert ext["extraction_status"] == "extracted"
    assert ext["evidence_packet"]["line_count"] == 4

    # Policy freshness audit: normal date vs upcoming HK May 1 window vs expired future date
    ok_audit = policy_registry.audit_policy_freshness(today=date(2026, 2, 1), warn_within_days=30)
    assert ok_audit["expired_count"] == 0
    assert len(ok_audit["annual_milestones"]) == 2

    hk_window = policy_registry.audit_policy_freshness(today=date(2026, 4, 15), warn_within_days=30)
    hk_ms = next(m for m in hk_window["annual_milestones"] if m["jurisdiction"] == "HK")
    assert hk_ms["due_soon"] is True
    assert hk_ms["next_date"] == "2026-05-01"

    expired_audit = policy_registry.audit_policy_freshness(today=date(2030, 1, 1))
    assert expired_audit["expired_count"] >= 1
    assert expired_audit["has_drift_alerts"] is True
