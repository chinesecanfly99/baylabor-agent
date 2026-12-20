"""Acceptance tests for task routing. Only the failure cases replace a dependency."""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from baylabor import service_mcp, term_comparison
from baylabor.api import app

URL = "/api/v3/worker/consult"
WAGE = "我在深圳，10月工资同口径应付10000元，已经给了7000元，请算出差额，帮我写催付函并列出还缺的证据。"
DATED = "2026年10月工资同口径应付10000元，已付7000元，帮我写催付函。"
OLD = "劳动合同\n工作地点深圳\n月薪10000元\n试用期三个月"
NEW = "劳动合同\n工作地点深圳\n月薪12000元\n试用期一个月"


@pytest.fixture()
def client():
    with TestClient(app) as api:
        yield api


def turn(c, msg, ctx=None, **kwargs):
    body = {
        "dossier_id": "trial",
        "agent": ctx or {},
        "jurisdiction": "PRC",
        "city": "深圳",
        "message": msg,
        "save_to_archive": False,
        "use_live_llm": False,
        "source_mode": "off",
    }
    r = c.post(URL, json=body | kwargs)
    assert r.status_code == 200
    return r.json()["agent_report"]


def test_collect_resume_recalculate(client):
    a = turn(client, WAGE)
    assert (
        a["kind"] == "paycheck"
        and a["status"] == "waiting"
        and a["missing"] == ["year"]
    )
    assert a["wage_order"]["estimate"] == "3,000.00" and "period" not in a["wage_order"]
    b = turn(client, "是2026年。", a["state"])
    assert b["status"] == "waiting" and b["wage_order"]["period"] == "2026-10"
    assert (
        b["wage_order"]["steps"][0]["name"] == "reconcile_pay" and b["model_calls"] == 0
    )
    d = turn(client, "更正，已付8100.35元。", b["state"])
    assert d["wage_order"]["estimate"] == "1,899.65"
    e = turn(client, "补充，11月应付9800元。", d["state"])
    assert "paid" in e["missing"] and not e["state"]["wage_note"]["paid"]


def test_plan_after_reconciliation(client, monkeypatch):
    from baylabor import llm_router

    calls = []

    def model(prompt, data, *args):
        calls.append(data)
        return {"tool": "letter", "evidence": "payroll", "gap": None}, "live"

    monkeypatch.setattr(llm_router, "call_chat_json", model)
    a = turn(
        client,
        "深圳，10月工资同口径应付10000元，已经给了7000元，想催薪。公司还说没批过我的加班，我该补哪些证据？",
        use_live_llm=True,
    )
    assert not calls and a["missing"] == ["year"]
    reply = turn(client, "2026年。", a["state"], use_live_llm=True)
    order = reply["wage_order"]
    assert len(calls) == 1 and reply["mode"] == "live"
    assert "10000" not in calls[0] and "7000" not in calls[0]
    assert order["plan"]["evidence"] == "hours"
    assert [s["name"] for s in order["steps"]] == ["reconcile_pay", "payment_letter"]
    assert "3,000.00" in order["preview"] and "2026-10" in order["preview"]


@pytest.mark.parametrize(
    "invalid",
    [
        {"tool": "send", "evidence": "bank"},
        {"tool": "letter", "evidence": "payroll", "amount": 1000},
        {"tool": "ask", "gap": "year", "evidence": "payroll"},
        {"tool": "bundle", "evidence": "bank", "gap": "paid"},
    ],
)
def test_invalid_plan_keeps_verified_payment(client, monkeypatch, invalid):
    from baylabor import llm_router

    monkeypatch.setattr(llm_router, "call_chat_json", lambda *a: (invalid, "live"))
    a = turn(client, DATED, use_live_llm=True)
    assert a["mode"] == "fallback" and a["status"] == "waiting"
    assert (
        a["wage_order"]["estimate"] == "3,000.00" and "preview" not in a["wage_order"]
    )


def test_model_consultation_plan_and_missing_facts(client, monkeypatch):
    from baylabor import llm_router

    monkeypatch.setattr(
        llm_router,
        "call_chat_json",
        lambda *a: ({"tool": "ask", "evidence": "bank", "gap": "paid"}, "live"),
    )
    a = turn(client, "10月工资应付9000元，帮我写催付函", use_live_llm=True)
    assert a["missing"][0] == "paid" and "steps" not in a["wage_order"]
    monkeypatch.setattr(
        llm_router,
        "call_chat_json",
        lambda *a: ({"tool": "bundle", "evidence": "deduction"}, "live"),
    )
    b = turn(client, DATED, use_live_llm=True)
    assert [step["name"] for step in b["wage_order"]["steps"]] == [
        "reconcile_pay",
        "prepare_consultation",
        "office_directory",
    ]
    assert b["wage_order"]["preview"]
    monkeypatch.setattr(
        llm_router,
        "call_chat_json",
        lambda *a: ({"tool": "review", "evidence": "bank"}, "live"),
    )
    simple = turn(client, DATED, use_live_llm=True)
    assert simple["wage_order"]["plan"]["tool"] == "review"
    assert "preview" not in simple["wage_order"]
    c = turn(client, DATED)
    assert c["model_calls"] == 0 and c["mode"] == "rules"


@pytest.mark.parametrize(
    "msg",
    [
        DATED.replace("同口径", "不同口径"),
        DATED.replace("同口径", "税前和税后"),
        DATED.replace("10000元", "1.2万元"),
        DATED.replace("10000", "10000.999"),
        DATED + "另外9月还有。",
        DATED.replace("元", "港币"),
        DATED.replace("7000", "12000"),
        DATED.replace("同口径", ""),
        DATED.replace("已付7000元", "已付7000元，已付1000元"),
        DATED.replace("已付", "没确认已付"),
    ],
)
def test_no_unsafe_row(client, msg):
    result = turn(client, msg)
    assert result.get("wage_order", {}).get("phase") != "review"


@pytest.mark.parametrize(
    "change",
    [{"dossier_id": "other"}, {"city": "上海"}, {"jurisdiction": "HK", "city": None}],
)
def test_no_old_amount_across_boundaries(client, change):
    a = turn(client, WAGE)
    b = turn(client, "是2026年。", a["state"], **change)
    assert "wage_order" not in b and not b["state"].get("wage_note")


def test_hk_has_own_currency(client):
    a = turn(client, DATED, jurisdiction="HK", city=None)
    assert (
        a["wage_order"]["currency"] == "HKD"
        and a["wage_order"]["estimate"] == "3,000.00"
    )


def test_zero_is_valid(client):
    a = turn(client, DATED.replace("7000元", "0元"))
    assert a["wage_order"]["estimate"] == "10,000.00"


def test_failure_stays_in_review(client, monkeypatch):
    async def invalid(*args):
        return [
            {"sheets": {"月度工资": [[], ["2026-10", "CNY", 10000, 7000, 1234]]}}
        ], []

    monkeypatch.setattr(service_mcp, "run", invalid)
    a = turn(client, DATED)
    assert a["wage_order"]["phase"] == "retry" and a["status"] == "waiting"
    assert "estimate" not in a["wage_order"] and "retry" in a["missing"]


def test_contract_changes_real_mcp_no_previous_state(client):
    a = turn(
        client,
        "新旧合同有何差异？",
        {"docs": {"contract": NEW}, "prior_contract": OLD},
        task_focus="contract",
    )
    diff = a["term_diff"]
    row = diff["changes"][0]
    assert diff["kind"] == "contract" and not diff["partial"]
    assert row["before"]["start"] == row["after"]["start"] == 3
    assert "10000" in row["before"]["text"] and "12000" in row["after"]["text"]
    assert "prior_contract" not in a["state"] and "10000" not in str(a["state"])
    assert "term_diff" in [s["tool"] for s in a["events"]]


def test_offer_fields(client):
    a = turn(
        client,
        "招聘信息和Offer有何差异？",
        {
            "docs": {
                "listing": "甲科技有限公司，产品经理，工资一万，双休，交通补贴",
                "offer": "乙商贸有限公司，岗位客服，工资八千，单休。",
            }
        },
    )
    fields = a["term_diff"]["changes"]
    assert {"party", "role", "benefit", "hours", "pay"} <= {
        x["fields"][0] for x in fields
    }
    assert next(x for x in fields if x["fields"] == ["benefit"])["after"] is None


def test_contract_missing_and_identical(client):
    a = turn(client, "新旧合同有何差异？", {"docs": {"contract": NEW}})
    assert a["term_diff"]["absent"] and "compare_versions" in a["missing"]
    b = turn(client, "比较两版合同", {"docs": {"contract": NEW}, "prior_contract": NEW})
    assert not b["term_diff"]["changes"] and not b["term_diff"].get("failed")


def test_changes_tool_refuses_invalid_excerpt_and_marks_truncation():
    pair = term_comparison.Comparison(
        kind="contract", before=OLD, after=NEW + "其他条款" * 160
    )
    result = asyncio.run(service_mcp.compare_terms(pair))
    assert result["partial"]
    result["changes"][0]["after"]["text"] = "没有输入过的文字"
    with pytest.raises(ValueError):
        term_comparison.verify(pair, result)


def test_direct_file_comparison_and_minimal_events(client):
    r = client.post(
        URL + "-with-file",
        data={
            "message": "对比新旧两个版本的合同",
            "jurisdiction": "PRC",
            "city": "深圳",
            "agent_context": json.dumps({"docs": {"contract": OLD}}),
        },
        files={"file": ("修订版合同.txt", NEW.encode(), "text/plain")},
        headers={"accept": "application/x-ndjson"},
    )
    frames = [json.loads(s) for s in r.text.splitlines()]
    assert all("10000" not in str(s) and "12000" not in str(s) for s in frames[:-1])
    assert (
        "10000"
        in frames[-1]["data"]["agent_report"]["term_diff"]["changes"][0]["before"][
            "text"
        ]
    )


def test_multi_issue_no_single_track(client):
    a = turn(
        client,
        "深圳，公司说要辞退我，欠了两个月工资，没给我交社保，还在孕期，最先要做什么？",
    )
    assert a["joint_review"] == ["protected", "wages", "social"]
    assert a["suggestion"]["key"] == "project" and "protected" in a["research_topics"]
    assert "不用整理工资单" not in a["opening"]["text"]


def test_input_error_private(client):
    r = client.post(
        URL,
        json={
            "message": "private-value",
            "agent": {"prior_contract": "private-value" * 1200},
        },
    )
    assert r.status_code == 422 and "private-value" not in r.text


def test_resume_by_bare_year_and_reject_unparsed_correction(client):
    a = turn(client, WAGE)
    b = turn(client, "2026", a["state"])
    assert b["wage_order"]["period"] == "2026-10"
    c = turn(client, "更正，已付7,900元", b["state"])
    assert c["wage_order"]["phase"] == "manual" and not c["state"].get("wage_note")


def test_never_reuse_old_row_after_cancel_or_change(client):
    a = turn(client, WAGE)
    b = turn(client, "换个问题，帮我看看劳动合同", a["state"])
    assert not b["state"].get("wage_note")
    c = turn(client, "2026年", b["state"])
    assert "wage_order" not in c


def test_rejected_contract_content_not_compared(client):
    a = turn(
        client,
        "比较新旧合同",
        {"docs": {"contract": NEW}, "prior_contract": "[BLOCKED_INJECTION:demo]"},
    )
    assert "term_diff" not in a and "blocked" in a["missing"]


def test_read_failure_never_implies_no_changes(client, monkeypatch):
    async def down(*args, **kwargs):
        raise TimeoutError()

    monkeypatch.setattr(service_mcp.Client, "call_tool", down)
    a = turn(
        client, "请对比两版合同", {"docs": {"contract": NEW}, "prior_contract": OLD}
    )
    assert (
        a["term_diff"]["failed"]
        and a["status"] == "waiting"
        and "retry" in a["missing"]
    )
