"""Synthetic cases through the real API and local MCP. Only model/fault tests inject a response."""

import json
import re

import pytest
from fastapi.testclient import TestClient
from test_work_orders import DATED, turn

from baylabor import llm_router, service_mcp
from baylabor.api import app


@pytest.fixture()
def api():
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize(
    "message",
    [
        "今天又到账1000.25元",
        "公司又补发了1000.25元",
        "Paid 1000.25 more today.",
        "今日再到帳1000.25元",
        "实收1000.25元",
    ],
)
def test_explicit_total_only(api, message):
    prior = turn(api, DATED)
    pending = turn(api, message, prior["state"])
    assert pending["missing"] == ["receipt"]
    order = pending["wage_order"]
    assert order["proposed_total"] == "8000.25"
    assert not any(k in order for k in ("steps", "estimate", "preview"))
    assert pending["state"]["wage_note"]["paid"] == "7000"
    repeat = turn(api, message, pending["state"])
    assert repeat["wage_order"] == order
    blocked = turn(api, "先帮我写催付函", repeat["state"])
    assert blocked["wage_order"] == order
    confirmed = turn(api, "累计已付8000.25", blocked["state"])
    for again in ("累計已付8000.25", "Total paid 8000.25", "现在帮我写催付函"):
        a = turn(api, again, confirmed["state"])
        assert a["wage_order"]["estimate"] == "1,999.75"
        assert "8,000.25" in a["wage_order"]["preview"]
        assert a["state"]["wage_note"]["pending"] == ""


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        ("HR说周五会到账3000元", "promise"),
        ("公司说已付9000元，其实还没收到。", "promise"),
        ("补充，到账1000是报销", "other"),
        ("Employer promised to pay tomorrow, not received yet.", "promise"),
        ("公司說已付9000，還沒收到。", "promise"),
    ],
)
def test_do_not_count_unconfirmed_money(api, message, reason, monkeypatch):
    def forbidden(*args):
        raise AssertionError("no planner until the worker confirms")

    monkeypatch.setattr(llm_router, "call_chat_json", forbidden)
    saved = turn(api, DATED)
    hold = turn(api, message, saved["state"], use_live_llm=True)
    assert hold["wage_order"] == {
        "phase": "receipt",
        "need": ["receipt"],
        "currency": "CNY",
        "reason": reason,
    }
    assert not hold["state"].get("docs")
    assert hold["state"]["wage_note"]["paid"] == "7000"
    same = turn(api, "累计已付7000", hold["state"])
    assert same["wage_order"]["estimate"] == "3,000.00"


@pytest.mark.parametrize(
    ("message", "kwargs"),
    [
        ("另一家公司已付9000", {}),
        ("补充，2027年。", {}),
        ("补充，11月已付8000元", {}),
        ("累计已付8000", {"jurisdiction": "HK", "city": None}),
        ("累计已付8000", {"city": "广州"}),
        ("累计已付8000", {"dossier_id": "different"}),
        ("累计已付HKD 8000", {}),
        ("累计已付8000.123", {}),
    ],
)
def test_receipt_boundaries(api, message, kwargs):
    ctx = turn(api, DATED)["state"]
    ctx = turn(api, "又到账1000", ctx)["state"]
    a = turn(api, message, ctx, **kwargs)
    assert not a.get("wage_order", {}).get("estimate")
    assert not (a["state"].get("wage_note") or {}).get("candidate")


@pytest.mark.parametrize(
    ("reply", "estimate"),
    [
        ("是新增的", "2,000.00"),
        ("是累計的", "9,000.00"),
        ("实收不变", "3,000.00"),
        ("extra", "2,000.00"),
        ("total", "9,000.00"),
        ("keep previous total", "3,000.00"),
    ],
)
def test_answer_must_disambiguate(api, reply, estimate):
    prior = turn(api, DATED)["state"]
    pending = turn(api, "刚收到1000元", prior)
    for vague in ("是", "确认", "ok", "不确定"):
        pending = turn(api, vague, pending["state"])
        assert pending["wage_order"]["phase"] == "receipt"
        assert pending["state"]["wage_note"]["paid"] == "7000"
    done = turn(api, reply, pending["state"])
    assert done["wage_order"]["estimate"] == estimate
    assert not done["state"]["wage_note"]["candidate"]


@pytest.mark.parametrize(
    "msg",
    [
        "上月实收8000",
        "公司已付7000→8000",
        "今天到账1000多",
        "补充，增加1000",
        "补充，今天到账约300元",
    ],
)
def test_no_amount_on_unclear_change(api, msg):
    prior = turn(api, DATED)["state"]
    assert turn(api, msg, prior)["wage_order"]["phase"] == "manual"


def test_langs_and_local_drafts(api):
    msg = "Unpaid wages for 2026-10, same basis, due HKD 10000, paid HKD 7000. Draft a demand letter."
    a = turn(api, msg, ui_lang="en", jurisdiction="HK", city=None)
    assert a["mode"] == "rules" and not a["model_calls"]
    o = a["wage_order"]
    assert o["delivered"] == "letter" and o["preview"] == o["previews"]["en"]
    assert not re.search("[一-龥]", o["preview"])
    for text in o["previews"].values():
        assert "HKD" in text and "CNY" not in text
        assert all(s in text for s in ("2026-10", "10,000.00", "7,000.00", "3,000.00"))
    assert "應付" in o["previews"]["zh-HK"]
    assert "应付" in o["previews"]["zh-CN"]
    b = turn(
        api,
        "幫我準備證據清單",
        a["state"],
        ui_lang="zh-HK",
        jurisdiction="HK",
        city=None,
    )
    doc = b["wage_order"]
    assert doc["delivered"] == "bundle" and "優先準備" in doc["preview"]
    assert "3,000.00" in doc["preview"] and not re.search(
        "[一-龥]", doc["previews"]["en"]
    )


@pytest.mark.parametrize(
    "bad", ["amount", "text", "steps", "timeout", "retry", "twice", "review"]
)
def test_limited_replan(api, monkeypatch, bad):
    calls = []
    tools = []

    def model(prompt, payload, *args):
        calls.append(payload)
        if len(calls) == 1:
            return {"tool": "letter", "evidence": "bank"}, "live"
        assert '"failed": "letter"' in payload and "question" not in payload
        assert '"allowed": ["bundle", "review"]' in payload
        return {
            "tool": {"retry": "letter", "review": "review"}.get(bad, "bundle"),
            "evidence": "bank",
        }, "live"

    original = service_mcp.run

    async def tool(req, case):
        tools.append(req.kind)
        if req.kind == "letter" and bad == "timeout":
            raise TimeoutError()
        docs, steps = await original(req, case)
        if req.kind == "letter":
            if bad == "amount":
                docs[0]["sections"][1]["lines"][0] = docs[0]["sections"][1]["lines"][
                    0
                ].replace("7,000.00", "9,000.00")
            elif bad == "steps":
                steps.append({"name": "secret-command", "state": "ok"})
            else:
                docs[0]["sections"][0]["lines"].append("secret-command")
        if req.kind == "bundle":
            if bad == "twice":
                raise OSError()
            steps[0]["raw"] = "secret-command"
        return docs, steps

    monkeypatch.setattr(llm_router, "call_chat_json", model)
    monkeypatch.setattr(service_mcp, "run", tool)
    a = turn(api, DATED, use_live_llm=True)
    o = a["wage_order"]
    assert a["mode"] == "mixed" and a["model_calls"] == len(calls) == 2
    assert "secret-command" not in json.dumps([a, calls])
    assert not any("10000" in p or "7000" in p for p in calls)
    assert tools[:2] == ["pay", "letter"] and tools.count("letter") == 1
    assert o["estimate"] == "3,000.00" and o["recovery"]["failed"] == "letter"
    if bad in ("review", "retry", "twice"):
        assert "preview" not in o and o["preview_failed"]
    else:
        assert tools == ["pay", "letter", "bundle"]
        assert (
            o["delivered"] == "bundle"
            and "3,000.00" in o["preview"]
            and "银行" in o["preview"]
        )


def test_wrong_totals_even_if_first_row_matches(api, monkeypatch):
    original = service_mcp.run

    async def altered(req, case):
        assert req.kind == "pay"
        docs, steps = await original(req, case)
        docs[0]["sections"][0]["lines"][0] = "wrong"
        return docs, steps

    monkeypatch.setattr(service_mcp, "run", altered)
    a = turn(api, DATED, use_live_llm=True)
    o = a["wage_order"]
    assert o["phase"] == "retry" and "estimate" not in o and not a["model_calls"]
