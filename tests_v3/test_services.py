"""No live APIs, tokens, accounts, or mail. Exercise the actual local MCP and converters."""

import asyncio
import base64
import io
import json
from zipfile import ZipFile

import httpx
import pytest
from docx import Document
from fastapi.testclient import TestClient

from baylabor import (
    agent,
    live_lookup,
    professional,
    service_api,
)
from baylabor import public_search as search
from baylabor.api import app

RUN = "/api/v3/worker/desk/run"
C = "/api/v3/worker/consult"
W = {
    "period": "2026-10",
    "due": 10000,
    "paid": 7000,
    "hourly": 60,
    "weekday": 3,
    "rest": 2,
    "holiday": 1,
}
E = {
    "name": "=1+2",
    "date": "2026-10-19",
    "source": "人事部",
    "purpose": "核对薪酬",
    "excerpt": "月薪10,000.00元",
}
JOB = {"region": "PRC", "city": "深圳"}
TEST = {
    "jurisdiction": "PRC",
    "city": "深圳",
    "agent": {},
    "save_to_archive": False,
    "ui_lang": "zh-CN",
}


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_pack(client):
    data = client.post(
        RUN,
        json=dict(
            JOB,
            kind="bundle",
            summary="十月工资待核",
            evidence=[
                E,
                dict(E, name="合同", date="2026-10-01", excerpt="月薪12000元"),
            ],
            wages=[W],
            standard=True,
        ),
    ).json()
    assert all(x["state"] == "ok" for x in data["steps"])
    assert "1 组差异" in data["reports"][1]["summary"]
    assert "#2" in str(data["reports"][1]) and "#1" in str(data["reports"][1])
    assert data["reports"][1]["sheets"]["证据时间线"][1][0] == 2
    with ZipFile(io.BytesIO(base64.b64decode(data["zip"]))) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == 10
        assert z.read("03-工资与加班核对表.pdf").startswith(b"%PDF")
        body = " ".join(
            p.text
            for p in Document(io.BytesIO(z.read("03-工资与加班核对表.docx"))).paragraphs
        )
        assert "3,000.00" in body and "690.00" in body and "3,690" not in body
        assert "10,000.00 - 已付 7,000.00 = 3,000.00" in body
        with ZipFile(io.BytesIO(z.read("核对明细.xlsx"))) as sheets:
            xml = b"".join(sheets.read(n) for n in sheets.namelist())
            assert b"=1+2" in xml and b"<f>" not in xml and b"<v>690</v>" in xml
            assert b"<v>3000</v>" in xml and b"External" not in xml


@pytest.mark.parametrize(
    "bad",
    [
        {"kind": "pay", "wages": [W]},
        {"kind": "pay", "wages": [W, W], "standard": True},
        {"kind": "policy", "query": "工资", "engines": ["exa"]},
        {"kind": "employer", "employer": "example.org?abc=1"},
        {"kind": "pay", "region": "HK", "city": "", "wages": [W]},
        {"kind": "jobs", "region": "HK", "city": "深圳"},
        {"kind": "jobs", "engines": ["other"], "consent": True},
        {"kind": "letter", "summary": "香港工作工资"},
        {"kind": "policy", "query": "查"},
        {"kind": "timeline", "evidence": [E] * 51},
        {"kind": "bundle", "requests": "申请", "narrative": "情况"},
        {
            "kind": "bundle",
            "summary": "核对",
            "dossier_id": "nopending",
            "version": 123,
        },
    ],
)
def test_guards(client, bad):
    assert client.post(RUN, json=JOB | bad).status_code in (403, 409, 422)


def test_currency_and_equality(client):
    row = dict(W, rest=0, holiday=0)
    data = client.post(RUN, json={"region": "HK", "kind": "pay", "wages": [row]}).json()
    assert "HKD 3,000.00" in str(data["reports"]) and "180.00" in str(data["reports"])
    data = client.post(
        RUN,
        json=dict(JOB, kind="timeline", evidence=[E, dict(E, excerpt="月薪10000元")]),
    ).json()
    assert "0 组差异" in data["reports"][0]["summary"]


def test_jobs_and_cv(client):
    jobs = client.post(
        RUN,
        json=dict(
            JOB,
            kind="jobs",
            listings="Python 工程师|甲|10000|\n软件|乙|月薪12,000元|\n软件|丙|HKD 50000|\n软件|丁|月薪面议|",
            cv="Python",
        ),
    ).json()
    assert "11,000.00" in str(jobs["reports"])
    a = client.post(
        RUN,
        json=dict(
            JOB,
            kind="resume",
            targets="Python开发\n客服",
            cv="提供客服支持\n编写Python脚本",
        ),
    ).json()
    with ZipFile(io.BytesIO(base64.b64decode(a["zip"]))) as z:
        cv = Document(io.BytesIO(z.read("CV-1.docx")))
        text = "".join(p.text for p in cv.paragraphs)
        assert (
            "编写Python脚本" in text
            and "客服" not in text
            and "CV-2.pdf" in z.namelist()
        )


@pytest.mark.parametrize("engine", ["exa", "tavily", "brave", "deepseek"])
def test_search_guard(monkeypatch, engine):
    for k in ("TAVILY_API_KEY", "BRAVE_API_KEY", "DEEPSEEK_SEARCH_KEY"):
        monkeypatch.setenv("BAYLABOR_" + k, "test-only")
    monkeypatch.setenv("BAYLABOR_EXA_MCP", "1")
    monkeypatch.setattr(search, "_CACHE", {})
    original = httpx.AsyncClient
    ok = {"title": "香港欠薪工资核对", "url": "https://www.labour.gov.hk/tc/wages.pdf"}
    rows = [
        ok,
        ok,
        dict(ok, url="https://www.labour.gov.hk.bad.example/t.htm"),
        dict(ok, title="深圳工资核对"),
        dict(ok, title="<script>工资</script>"),
        dict(ok, url=ok["url"] + "?abc"),
    ]
    calls = []

    def mock(r):
        assert "test-only" not in str(r.url)
        if engine == "brave":
            return httpx.Response(200, json={"web": {"results": rows}})
        data = json.loads(r.content)
        if engine == "deepseek":
            assert (
                set(data) == {"query", "count", "need_content"}
                and not data["need_content"]
            )
            assert r.url.path == "/v1/tools/search"
            return httpx.Response(200, json={"results": rows})
        calls.append(data)
        name = "web_search_exa" if engine == "exa" else "tavily_search"
        method = data["method"]
        if method == "notifications/initialized":
            return httpx.Response(202)
        if method == "initialize":
            out = {"protocolVersion": "2025-06-18"}
        if method == "tools/list":
            out = {
                "tools": [
                    {"name": "delete_everything"},
                    {"name": name, "inputSchema": {"properties": {"query": {}}}},
                ]
            }
        if method == "tools/call":
            assert data["params"]["name"] == name
            out = {"content": [{"type": "text", "text": json.dumps({"results": rows})}]}
        return httpx.Response(
            200,
            text="data: "
            + json.dumps({"jsonrpc": "2.0", "id": data["id"], "result": out})
            + "\n\n",
            headers={"content-type": "text/event-stream"},
        )

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(mock), **kw),
    )
    result = asyncio.run(search.search(engine, "HK", "", "policy", "wages"))
    assert result["items"] == [ok]
    if calls:
        assert len(calls) == 4


def test_docling(monkeypatch):
    raw = b"%PDF-DUMMY"
    monkeypatch.delenv("BAYLABOR_LOCAL_DOCLING", raising=False)
    with pytest.raises(ValueError):
        asyncio.run(service_api.docling(raw))
    monkeypatch.setenv("BAYLABOR_LOCAL_DOCLING", "1")
    original = httpx.AsyncClient

    def mock(r):
        assert str(r.url) == "http://127.0.0.1:5001/v1/convert/file"
        assert raw in r.content
        return httpx.Response(200, json={"document": {"text_content": "测试内容"}})

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: original(transport=httpx.MockTransport(mock), **kw),
    )
    assert asyncio.run(service_api.docling(raw))["text"] == "测试内容"


def test_open_chat_and_limits(client, monkeypatch):
    seen = []

    def model(system, payload, *args):
        seen.append((system, payload))
        return {
            "tool": "ask",
            "reply": "先保留工牌失效的记录。公司有没有给你发过书面通知？",
        }, "live"

    monkeypatch.setattr(agent.llm_router, "call_chat_json", model)

    def send(message, **opts):
        return client.post(
            C, json=dict(TEST, message=message, use_live_llm=True) | opts
        ).json()["agent_report"]

    a = send("老板让我明天别来了，工牌也刷不开")
    assert a["conversation"]["by"] == "model" and a["mode"] == "live"
    assert "Execution role" not in seen[0][0] and "Conversation role" in seen[0][0]
    b = send("我还是有点慌", agent=a["state"])
    assert "工牌" in seen[-1][1] and len(b["state"]["dialogue"]) == 4
    assert "departure" not in [x["tool"] for x in b["events"]]
    monkeypatch.setattr(
        agent.llm_router,
        "call_chat_json",
        lambda *args: (
            {"tool": "ask", "reply": "公司一定违法，你有10000元，发到http://bad.test"},
            "live",
        ),
    )
    assert send("老板让我明天别来了")["conversation"]["by"] == "rules"
    assert "verified evidence" in professional.style("execution", False)


def test_domain_boundary_preserves_work_requests(client, monkeypatch):
    def unexpected(*args):
        pytest.fail("unrelated request reached the model")

    monkeypatch.setattr(agent.llm_router, "call_chat_json", unexpected)
    a = client.post(
        C,
        json=dict(
            TEST,
            message="帮我做一份云南旅游攻略",
            use_live_llm=True,
            source_mode="public",
        ),
    ).json()["agent_report"]
    assert "劳动权益" in a["conversation"]["text"]
    assert (
        not a["state"]["dialogue"]
        and "online_sources" not in a
        and "suggestion" not in a
    )
    a = client.post(C, json=dict(TEST, message="去云南旅游，怎么请年假？")).json()
    assert a["agent_report"]["kind"] == "worker" and "假期" in a["assistant_reply"]
    assert not professional.accepted(
        "公司给你推荐股票，跟我一起买吧", "zh-CN", agent.EphemeralPrivacyVault()
    )


def test_signing_is_not_resignation(client):
    def talk(message, **options):
        return client.post(C, json=dict(TEST, message=message) | options).json()[
            "agent_report"
        ]

    a = talk("公司让我签一份空白的离职单，我不敢签")
    assert "填完整" in a["conversation"]["text"] and not a["missing"]
    b = talk("上面写的是个人自愿离职", agent=a["state"])
    assert "核对提出方" in b["conversation"]["text"]
    for report in (a, b):
        assert "exit_sheet" not in report and report["workflow"]["operations"] == 0
    assert "副本" in talk("昨天我签了公司给的空白离职单")["conversation"]["text"]
    assert "文件" in talk("老板让我签空白合同，能签吗")["conversation"]["text"]
    assert "副本" not in talk("HR让我签空白合同，我没签过")["conversation"]["text"]
    assert (
        "人事部" in talk("公司催我簽離職協議", ui_lang="zh-HK")["conversation"]["text"]
    )
    assert (
        "copy"
        in talk("My boss wants me to sign a blank resignation form", ui_lang="en")[
            "conversation"
        ]["text"]
    )


@pytest.mark.parametrize(
    "message,expected",
    [
        ("公司想辞退我，我该怎么办", "原话"),
        ("我被裁员了，给我算一下补偿", "平均应发工资"),
    ],
)
def test_single_question_in_early_exit(client, message, expected):
    a = client.post(C, json=dict(TEST, message=message)).json()["agent_report"]
    assert a["opening"]["text"].count("？") == 1 and expected in a["opening"]["text"]


def test_search_backoff_does_not_expose_remote_messages(monkeypatch):
    monkeypatch.setattr(search, "_CACHE", {})
    monkeypatch.setattr(search, "_RETRY_AFTER", {})
    monkeypatch.setenv("BAYLABOR_EXA_MCP", "1")
    calls = []

    async def limited(*args):
        calls.append(1)
        httpx.Response(
            429,
            headers={"retry-after": "120"},
            request=httpx.Request("POST", search.EXA),
            text="untrusted",
        ).raise_for_status()

    monkeypatch.setattr(search, "mcp", limited)
    for topic in ("wages", "leave"):
        result = asyncio.run(search.search("exa", "HK", "", "policy", topic))
        assert result == {"state": "unavailable", "items": [], "reason": "rate_limit"}
    assert calls == [1]


def test_live_scope_and_partial(client, monkeypatch):
    seen = []

    async def collect(q, budget):
        seen.append(q.model_dump())
        return {
            "region": q.region,
            "city": q.city,
            "topic": "dismissal",
            "paired": False,
            "feed": "stale",
            "rows": [
                {
                    "url": "https://www.court.gov.cn/x.html",
                    "title": "劳动合同解除案例",
                    "state": "match",
                    "kind": "case",
                }
            ],
        }

    monkeypatch.setattr(live_lookup.desk, "collect", collect)
    monkeypatch.setattr(live_lookup, "_cache", {})
    q = dict(TEST, message="我在深圳工作一年，月薪10000，公司提出解除劳动合同")
    client.post(C, json=q)
    assert not seen
    r = client.post(C, json=dict(q, dossier_id="check", source_mode="official")).json()[
        "agent_report"
    ]
    assert r["online_sources"]["state"] == "matched"
    assert len(seen) == 1 and "10000" not in str(seen)
    client.post(
        C,
        json=dict(
            q,
            dossier_id="check2",
            message="不要联网，深圳公司解除劳动合同",
            source_mode="official",
        ),
    )
    assert len(seen) == 1


def test_intake_question_can_be_rephrased_with_context(client, monkeypatch):
    def reply(system, payload, *args):
        assert "clarification_goal" in payload and "Conversation role" in system
        return {
            "tool": "ask",
            "reply": "先保存公司发的工资单，再对照银行流水。现在还差哪几个月的工资？",
        }, "live"

    monkeypatch.setattr(agent.llm_router, "call_chat_json", reply)
    q = dict(TEST, message="公司拖欠工资怎么办", use_live_llm=True)
    a = client.post(C, json=q).json()
    assert "银行流水" in a["assistant_reply"]
    assert a["agent_report"]["mode"] == "live"
    assert a["agent_report"]["state"]["issue"] == "wages"
    assert not a["prioritized_questions"]


def test_no_forced_activity(client):
    a = client.post(C, json=dict(TEST, message="先别算，我有点慌，想聊聊工作")).json()
    assert "小湾" not in a["agent_report"]["conversation"]["text"]
    assert not a.get("dossier_version")
    assert not a.get("tools_invoked") and a["agent_report"]["mode"] == "rules"


def test_registry_timeout_preserves_local_comparison(client, monkeypatch):
    from baylabor import service_mcp

    async def slow():
        raise TimeoutError

    monkeypatch.setattr(service_mcp, "new_companies", slow)
    a = client.post(
        RUN,
        json={
            "kind": "employer",
            "region": "HK",
            "employer": "虚构样例有限公司",
            "signer": "另一家公司",
            "flags": ["advance"],
        },
    )
    assert a.status_code == 200
    data = a.json()
    assert data["steps"][0]["state"] == "fallback"
    assert "周报暂不可用" in str(data["reports"]) and "预付" in str(data["reports"])
    assert data["zip"] and not any("完整查册已完成" in str(r) for r in data["reports"])
