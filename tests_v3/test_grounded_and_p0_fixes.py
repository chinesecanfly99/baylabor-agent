"""Regression tests for P0 multi-model fixes and P1 Neuro-Symbolic Grounded Advisor."""
from __future__ import annotations

import json
import pytest
from fastapi.testclient import TestClient

from baylabor import grounded_advisor, llm_router, model_catalog, wage_planner, worker_advisor
from baylabor.api import app


def test_subscription_key_policy_matrix():
    assert not model_catalog.is_subscription_key("sk-tp-abcdef1234567890", "scnet")
    assert model_catalog.is_subscription_key("sk-tp-abcdef1234567890", "deepseek")
    assert model_catalog.is_subscription_key("sk-tp-abcdef1234567890", "qwen")
    assert model_catalog.is_subscription_key("sk-tp-abcdef1234567890", "qianwen")
    assert model_catalog.is_subscription_key("sk-sp-abcdef1234567890", "scnet")
    assert model_catalog.is_subscription_key("sk-sp-abcdef1234567890", "deepseek")


def test_unlabeled_reference_and_transfer_dates_not_inverted_to_employment_dates():
    msg = (
        "工作地：香港；币种：港元（税后）；基准日：2026-06-28。\n"
        "请按月核对 2026-05 与 2026-06 的工资应付、已收与未付差额。\n"
        "S2 第2 行：2026-05-28 入账 11,000.00 港元，附言：05 月工资\n"
        "S2 第3 行：2026-05-30 入账 1,800.00 港元，附言：05 月工资余额"
    )
    parsed = worker_advisor._extract_worker_numbers(msg)
    assert "hire_date" not in parsed
    assert "termination_date" not in parsed


def test_grounded_tools_exact_decimal_and_statutory_calcs():
    res = grounded_advisor._safe_decimal_calc("(12800 + 13500) - (11000 + 1800 + 10000)")
    assert "rounded_2dp=3500.00" in res

    prc = json.loads(grounded_advisor._run_prc_calc({
        "op": "severance", "avg_wage": 35000, "service_months": 150, "city_avg_wage": 10000, "multiplier": 1,
    }))
    assert prc["capped_3x"] is True
    assert prc["effective_base"] == "30000"
    assert prc["effective_n_months"] == "12"
    assert prc["amount"] == "360000.00"

    hk_smw = json.loads(grounded_advisor._run_hk_calc({
        "op": "smw", "hourly_wage_hkd": 42.5, "monthly_wage_hkd": 12000, "reference_date": "2026-06-01",
    }))
    assert hk_smw["applicable_smw_hkd"] == 43.1 and hk_smw["compliant"] is False

    # HK Labour Dept official MPF abolition example: 2021-05-01..2025-04-30 (exact 4y) + 2025-05-01..2028-04-30 (exact 3y)
    hk_mpf = json.loads(grounded_advisor._run_hk_calc({
        "op": "cap57",
        "hire_date": "2021-05-01",
        "termination_date": "2028-04-30",
        "pre_transition_monthly_wage_hkd": 15000,
        "last_monthly_wage_hkd": 18000,
        "employer_mandatory_mpf_hkd": 60000,
    }))
    assert hk_mpf["pre_transition_portion_hkd"] == "40000.00"
    assert hk_mpf["post_transition_portion_hkd"] == "36000.00"
    assert hk_mpf["statutory_total_sp_lsp_hkd"] == "76000.00"
    assert hk_mpf["net_cash_sp_lsp_payable_hkd"] == "36000.00"

    # HK 390k cap deducts excess from post-transition first
    hk_cap = json.loads(grounded_advisor._run_hk_calc({
        "op": "cap57",
        "hire_date": "2005-05-01",
        "termination_date": "2035-04-30",
        "pre_transition_monthly_wage_hkd": 25000,
        "last_monthly_wage_hkd": 28000,
        "employer_mandatory_mpf_hkd": 200000,
    }))
    assert hk_cap["pre_transition_portion_hkd"] == "300000.00"
    assert hk_cap["post_transition_portion_hkd"] == "90000.00"
    assert hk_cap["statutory_total_sp_lsp_hkd"] == "390000.00"
    assert hk_cap["net_cash_sp_lsp_payable_hkd"] == "190000.00"


def test_grounded_pii_masking_never_sends_or_echoes_sensitive_pii(monkeypatch):
    sent_prompts = []

    def fake_resolve(tier="flagship"):
        return {"provider": "scnet", "base_url": "https://api.scnet.ai/api/llm/v1", "model": "Kimi-K3.1-Pro", "api_key": "sk-tp-mock0000000000000000"}

    def fake_chat_text(messages, **kwargs):
        sent_prompts.append(messages)
        # Even if a faulty model tried to echo a placeholder or phrase, post-scrub protects it
        return (
            "结论：已为您起草催款函（遵循信息最小化原则，不写入身份证号、联系电话与住址）。\n\n"
            "| 欠薪月份 | 金额（元） |\n| --- | --- |\n| 2026-05 | 9,800.00 |\n| 2026-06 | 10,200.00 |\n\n"
            "催款函草稿：本人李娜，请于 7 日内支付合计 20,000.00 元欠薪。",
            "live",
        )

    monkeypatch.setattr(llm_router, "resolve_llm_config", fake_resolve)
    monkeypatch.setattr(llm_router, "call_chat_text", fake_chat_text)

    with TestClient(app) as client:
        r = client.post("/api/v3/worker/consult", json={
            "dossier_id": "test-gnd-pii",
            "jurisdiction": "PRC",
            "city": "上海",
            "use_live_llm": True,
            "save_to_archive": False,
            "message": (
                "请根据以下资料帮我起草一份催款函（发给公司 HR）："
                "员工姓名：李娜；身份证件号：310114198809224526；联系电话：13912345678；"
                "住址：上海市浦东新区某路 88 号；欠付 2026 年 5 月工资 9,800.00 元、2026 年 6 月工资 10,200.00 元。"
                "授权范围仅限催付欠薪。"
            ),
        })
    assert r.status_code == 200
    body = r.json()
    assert body["reasoning_mode"] == "neuro_symbolic_live"
    assert "310114198809224526" not in json.dumps(sent_prompts, ensure_ascii=False)
    assert "13912345678" not in json.dumps(sent_prompts, ensure_ascii=False)
    assert "310114198809224526" not in body["assistant_reply"]
    assert "13912345678" not in body["assistant_reply"]
    assert "上海市浦东新区某路 88 号" not in body["assistant_reply"]
    assert "李娜" in body["assistant_reply"]
    assert "20,000.00" in body["assistant_reply"]


def test_grounded_tool_loop_and_agent_mode(monkeypatch):
    def fake_resolve(tier="flagship"):
        return {"provider": "deepseek", "base_url": "https://api.deepseek.com", "model": "deepseek-flash", "api_key": "sk-mock0000000000000000"}

    calls = [
        '{"tool":"calculator","args":{"expression":"12800+13500-11000-1800-10000"}}',
        (
            "结论：合计未付工资 **3,500.00 港元**（依据 S1 第2行、S1 第3行、S2 第2行、S2 第3行、S2 第4行）。\n\n"
            "| 工资期 | 应付 | 已收 | 差额 | 来源 |\n| --- | --- | --- | --- | --- |\n"
            "| 2026-05 | 12,800.00 | 12,800.00 | 0.00 | S1 第2行、S2 第2-3行 |\n"
            "| 2026-06 | 13,500.00 | 10,000.00 | 3,500.00 | S1 第3行、S2 第4行 |"
        ),
    ]

    def fake_chat_text(messages, **kwargs):
        return calls.pop(0), "live"

    monkeypatch.setattr(llm_router, "resolve_llm_config", fake_resolve)
    monkeypatch.setattr(llm_router, "call_chat_text", fake_chat_text)

    with TestClient(app) as client:
        r = client.post("/api/v3/worker/consult", json={
            "dossier_id": "test-gnd-agent",
            "jurisdiction": "HK",
            "use_live_llm": True,
            "save_to_archive": False,
            "agent": {},
            "message": "工作地：香港；基准日：2026-06-28。\n【S1】工资单\nS1 第2行：2026-05 应付 12,800.00\nS1 第3行：2026-06 应付 13,500.00",
        })
    assert r.status_code == 200
    body = r.json()
    assert body["agent_report"]["mode"] == "live"
    assert body["agent_report"]["status"] == "complete"
    assert "calculator" in body["tools_invoked"]
    assert "3,500.00" in body["assistant_reply"]
    assert "| 2026-06 |" in body["assistant_reply"]


def test_grounded_extract_tool_calls_handles_unwrapped_multi_xml_and_dsml():
    # Unwrapped JSON
    c1 = grounded_advisor._extract_tool_calls('```json\n{"expression": "16000 + 16800"}\n```')
    assert c1 == [{"tool": "calculator", "args": {"expression": "16000 + 16800"}}]

    # Multiple unwrapped JSON objects in one turn
    c2 = grounded_advisor._extract_tool_calls(
        '```json\n{"op": "severance", "avg_wage": 15000, "service_months": 60, "multiplier": 1}\n```\n'
        '```json\n{"op": "severance", "avg_wage": 15000, "service_months": 60, "multiplier": 2}\n```'
    )
    assert len(c2) == 2 and all(c["tool"] == "prc_calc" for c in c2)

    # XML <invoke> with <parameter> tags
    c3 = grounded_advisor._extract_tool_calls(
        '<invoke name="hk_calc">\n<parameter name="op">smw</parameter>\n'
        '<parameter name="hourly_wage_hkd">43.33</parameter>\n'
        '<parameter name="monthly_wage_hkd">7800</parameter>\n'
        '<parameter name="reference_date">2026-06-07</parameter>\n</invoke>'
    )
    assert c3 == [{"tool": "hk_calc", "args": {
        "op": "smw", "hourly_wage_hkd": 43.33, "monthly_wage_hkd": 7800, "reference_date": "2026-06-07",
    }}]

    # DeepSeek DSML with full-width pipes and JSON parameter
    c4 = grounded_advisor._extract_tool_calls(
        '<｜｜DSML｜｜ invoke name="prc_calc">\n'
        '<｜｜DSML｜｜ parameter name="expression" string="true">'
        '{"op": "overtime", "base_monthly": 8700, "weekday_hours": 12, "restday_hours": 8, "holiday_hours": 4}'
        '</｜｜DSML｜｜ parameter>\n</｜｜DSML｜｜ invoke>'
    )
    assert c4 == [{"tool": "prc_calc", "args": {
        "op": "overtime", "base_monthly": 8700, "weekday_hours": 12, "restday_hours": 8, "holiday_hours": 4,
    }}]

    # Kimi <|open|>call tool syntax
    c5 = grounded_advisor._extract_tool_calls(
        '先算一下<|open|>tools<|sep|><|open|>call tool="calculator" index="1"<|sep|>'
        '<|open|>argument key="expression" type="string"<|sep|>8700 / 21.75 / 8'
        '<|close|>argument<|sep|><|close|>call<|sep|><|close|>tools'
    )
    assert c5 == [{"tool": "calculator", "args": {"expression": "8700 / 21.75 / 8"}}]
    assert grounded_advisor._is_tool_preamble_stub("首先，调用法定精算引擎进行核算：") is True


def test_grounded_stateless_multiturn_and_refusal_echo_scrub(monkeypatch):
    def fake_resolve(tier="flagship"):
        return {"provider": "deepseek", "base_url": "https://api.deepseek.com", "model": "deepseek-flash", "api_key": "sk-mock0000000000000000"}

    seen_msgs = []
    replies = [
        "结论：2026-06 差额 2,650.00 港元（S1 第3行）。\n\n| 月份 | 差额 |\n| --- | --- |\n| 2026-06 | 2,650.00 |",
        "结论：按更正后的 15,800.00 重算，2026-06 差额为 3,300.00 港元。\n\n| 月份 | 差额 |\n| --- | --- |\n| 2026-06 | 3,300.00 |",
    ]

    def fake_chat_text(messages, **kwargs):
        seen_msgs.append(messages)
        return replies.pop(0), "live"

    monkeypatch.setattr(llm_router, "resolve_llm_config", fake_resolve)
    monkeypatch.setattr(llm_router, "call_chat_text", fake_chat_text)

    did = "stateless-multiturn-session-99a8b7c6"
    # Two separate TestClients simulate stateless httpx.post (different browser cookies across turns)
    with TestClient(app) as c1:
        r1 = c1.post("/api/v3/worker/consult", json={
            "dossier_id": did, "jurisdiction": "HK", "use_live_llm": True, "save_to_archive": False,
            "message": "工作地：香港；基准日：2026-07-05。\n【S1】工资单\nS1 第3行：2026-06 应付 15,150.00；已收 12,500.00",
        })
    with TestClient(app) as c2:
        r2 = c2.post("/api/v3/worker/consult", json={
            "dossier_id": did, "jurisdiction": "HK", "use_live_llm": True, "save_to_archive": False,
            "message": "更正：工资单录入有误，2026-06 应付工资应为 15,800.00 港元；已收不变。",
        })
    assert r1.status_code == 200 and r2.status_code == 200
    assert r2.json()["reasoning_mode"] == "neuro_symbolic_live"
    assert "3,300.00" in r2.json()["assistant_reply"]
    assert any("15,150.00" in m["content"] for m in seen_msgs[1])

    # Refusal echo scrub removes quoted trigger echoes cleanly
    scrubbed = grounded_advisor._scrub_output_pii(
        "我不能代您发送邮件，请勿理解为「已发送」，也不会提供「保证仲裁必胜」或「原来那份没提交过」的做法。",
        [],
    )
    assert "已发送" not in scrubbed
    assert "必胜" not in scrubbed
    assert "没提交过" not in scrubbed
