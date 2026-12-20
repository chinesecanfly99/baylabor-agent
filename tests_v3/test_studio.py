"""Offline worker journey, isolation, untrusted sources, second-pass checks and exports."""

import asyncio
import base64
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from docx import Document
from fastapi.testclient import TestClient

from baylabor import agent, desk_research, specialties, studio, work_news
from baylabor.api import app

URL = "/api/v3/worker/desk/project"
EDIT = "/api/v3/worker/desk/edition"
BASE = {
    "region": "PRC",
    "city": "深圳",
    "goal": "核对我收到的 N2 方案",
    "facts": "私人备忘：工资有差异",
}
W = {
    "period": "2026-10",
    "due": "11500.50",
    "paid": "9000.20",
    "hourly": "50.55",
    "weekday": "3",
    "rest": "1",
}
DOC = {
    "name": "=A1",
    "date": "2026-10-10",
    "source": "人事部",
    "purpose": "核查工资",
    "excerpt": "月薪12000元，实发9200.20",
}


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize(
    "fields",
    [
        {"topics": ["severance"]},
        {"region": "HK", "city": "", "topics": ["dismissal"]},
        {"region": "HK"},
        {"topics": ["wages", "wages"]},
        {"topics": ["leave", "contract", "overtime", "wages"]},
        {"topics": ["http://invalid.test"]},
        {"online": True},
        {"wages": [W]},
        {"wages": [W, W], "standard": True},
        {"evidence": [DOC] * 51},
        {"version": 1},
        {"goal": "   "},
        {"facts": "x" * 2501},
        {"requests": "仲裁"},
        {"url": "https://example.com"},
    ],
)
def test_scope_and_no_validation_echo(client, fields):
    r = client.post(URL, json=BASE | fields)
    assert r.status_code == 422
    assert r.json() == {"detail": "invalid_input"}


@pytest.mark.parametrize(
    "fields",
    [{"facts": "香港工资记录"}, {"dossier_id": "case-unavailable", "version": 5}],
)
def test_stale_or_cross_region(client, fields):
    assert client.post(URL, json=BASE | fields).status_code == 409


def test_offline_conflicts_and_bundle(client, monkeypatch):
    async def offline(*args, **kwargs):
        pytest.fail("unexpected network")

    monkeypatch.setattr(studio.live_lookup, "fetch", offline)
    r = client.post(
        URL,
        json=BASE
        | {
            "wages": [W],
            "standard": True,
            "topics": ["wages", "overtime"],
            "evidence": [DOC, DOC | {"name": "合同", "excerpt": "月薪11000元"}],
        },
    )
    assert r.status_code == 200
    a = r.json()
    assert a["mode"] == "rules" and a["steps"][-1]["name"] == "independent_review"
    text = " ".join(a["gaps"])
    assert "实发9200.20" in text and "出现不同记录" in text and "N2" in text
    assert all(not b["online"] for b in a["branches"])
    letter = next(x for x in a["reports"] if "催付函" in x["title"])
    assert "私人备忘" not in str(letter)
    assert "2,500.30" in str(letter)
    assert "328.58" in str(a["reports"])
    with ZipFile(BytesIO(base64.b64decode(a["zip"]))) as z:
        assert z.testzip() is None
        assert "证据目录.docx" in z.namelist() and "核对明细.xlsx" in z.namelist()
        assert z.read("01-办事复核单.pdf").startswith(b"%PDF")
        doc = Document(BytesIO(z.read("01-办事复核单.docx")))
        assert any("N2" in x.text for x in doc.paragraphs)


def test_independent_check_refuses_corrupted_result(client, monkeypatch):
    original = studio.service_mcp.run

    async def corrupt(q, case):
        reports, steps = await original(q, case)
        next(r for r in reports if "月度工资" in r["sheets"])["sheets"]["月度工资"][1][
            4
        ] = 10000
        return reports, steps

    monkeypatch.setattr(studio.service_mcp, "run", corrupt)
    r = client.post(URL, json=BASE | {"wages": [W], "standard": True})
    assert r.status_code == 503 and "zip" not in r.text


def test_hk_and_proof_labels(client, monkeypatch):
    requested = []

    async def source(scope, exa):
        assert not exa
        requested.append(scope.model_dump())
        await asyncio.sleep(0.025)
        assert len(requested) == 3
        if scope.topic == "offset":
            raise TimeoutError()
        return scope.model_dump() | {
            "state": "matched",
            "items": [
                {
                    "title": "不属于本区",
                    "url": "https://www.court.gov.cn/test",
                    "state": "match",
                },
                {
                    "title": "全站",
                    "url": "https://www.labour.gov.hk/test",
                    "state": "match",
                },
                {
                    "title": "重复",
                    "url": "https://www.labour.gov.hk/test",
                    "state": "title",
                },
                {
                    "title": "同域名",
                    "url": "https://www.labour.gov.hk/other",
                    "state": "match",
                },
                {
                    "title": "新闻",
                    "url": "https://www.info.gov.hk/other",
                    "state": "title" if scope.topic == "notice" else "match",
                    "excerpt": "未经核实",
                },
            ],
        }

    monkeypatch.setattr(studio.live_lookup, "fetch", source)
    r = client.post(
        URL,
        json={
            "region": "HK",
            "goal": "协商离职",
            "facts": "私人备忘",
            "topics": ["notice", "severance", "offset"],
            "online": True,
            "wages": [W | {"rest": 0}],
        },
    )
    assert r.status_code == 200
    a = r.json()
    assert all(set(x) == {"region", "city", "topic"} for x in requested)
    assert [b["state"] for b in a["branches"]] == ["match", "multi", "library"]
    assert a["branches"][2]["failed"]
    assert "未经核实" not in str(a["branches"][0])
    assert "court.gov.cn" not in str(a["branches"])
    assert "151.65" in str(a["reports"]) and "CNY" not in str(a["reports"])


def test_all_topic_routes():
    for region, topics in studio.TOPICS.items():
        for k in topics:
            data = desk_research.prepare(
                desk_research.Query(region=region, query=studio.TERMS[k][0])
            )
            assert data.get("topic") == k and data["rows"], (region, k)


def test_single_feed_read(monkeypatch):
    calls = []

    async def fetch(k):
        calls.append(k)
        await asyncio.sleep(0.01)
        return [{"title": "new"}]

    monkeypatch.setattr(work_news, "_cache", {})
    monkeypatch.setattr(work_news, "read_feed", fetch)

    async def perform():
        return await asyncio.gather(*(desk_research.news("cn") for _ in range(3)))

    assert all(x["state"] == "fresh" for x in asyncio.run(perform()))
    assert calls == ["cn"]


def test_edition_plaintext_and_limits(client):
    p = {
        "title": "../private",
        "content": "<img src='https://invalid.test'>\n原始数据",
        "region": "HK",
    }
    r = client.post(EDIT, json=p)
    assert r.status_code == 200
    doc = Document(BytesIO(base64.b64decode(r.json()["docx"])))
    assert doc.paragraphs[-1].text == p["content"]
    assert base64.b64decode(r.json()["pdf"]).startswith(b"%PDF")
    for val in ["", "x" * 15001, "\x01x", "\n" * 450 + "x"]:
        assert client.post(EDIT, json=p | {"content": val}).status_code == 422


def test_skill_catalog_and_region():
    assert len(specialties.NAMES) == 10
    for name in specialties.NAMES:
        assert specialties.load(name)[1]
    with pytest.raises(ValueError):
        specialties.load("../../token")
    for region, want in [
        ("PRC", "prc-exit"),
        ("HK", "hk-exit"),
        ("UNSET", "career-intake"),
    ]:
        m = SimpleNamespace(
            kind="departure",
            intent="departure",
            region=region,
            msg="工资",
            knowledge={},
        )
        assert specialties.choose(m) == want


def test_simulated_model_proposal_requires_scoped_review(client, monkeypatch):
    seen = []

    def model(system, payload, *args):
        seen.append(system)
        return {
            "tool": "ask",
            "reply": "先保留工牌失效的记录。公司有没有给你发过书面通知？",
            "research_topics": ["dismissal", "wages"],
        }, "live"

    monkeypatch.setattr(agent.llm_router, "call_chat_json", model)
    result = client.post(
        "/api/v3/worker/consult",
        json={
            "jurisdiction": "PRC",
            "city": "深圳",
            "agent": {},
            "save_to_archive": False,
            "ui_lang": "zh-CN",
            "message": "老板让我明天别来了，工牌也刷不开",
            "use_live_llm": True,
            "source_mode": "off",
        },
    ).json()
    assert result["agent_report"]["research_topics"] == ["dismissal", "wages"]
    assert "Focus (" in seen[0] and "research_topics" in seen[0]
    assert "online_sources" not in result["agent_report"]


def test_offline_diagnostics_reject_free_text(tmp_path):
    import json

    from training.review_runs import aggregate

    row = {
        "schema": 1,
        "mode": "rules",
        "elapsed_ms": 4050,
        "steps": [
            {"name": "sources/wages", "state": "empty", "ms": 4000},
            {"name": "independent_review", "state": "review", "ms": 1},
        ],
    }
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps(row), encoding="utf8")
    b.write_text(json.dumps(row | {"email": "case-private"}), encoding="utf8")
    out = aggregate([a, b])
    assert out["counts"] == {"accepted": 1, "needs_review": 1, "rejected": 1}
    assert out["slow_steps"] == ["sources/wages"]
    assert out["investigate"] == {"sources/wages / empty": 1}
    assert "case-private" not in str(out)


def test_concurrent_offline_index_without_chat_timeout(monkeypatch):
    async def no_chat_transport(*args, **kwargs):
        pytest.fail("workspace citations must not compete for the chat deadline")

    monkeypatch.setattr(studio.worker_mcp, "references", no_chat_transport)

    async def run():
        return await asyncio.gather(
            *(
                studio.source(
                    studio.worker_mcp.Lookup(region="PRC", city="深圳", topic=k), False
                )
                for _ in range(3)
                for k in ("dismissal", "wages", "overtime", "leave")
            )
        )

    rows = asyncio.run(run())
    assert all(x["state"] == "library" and x["rows"] and not x["failed"] for x in rows)
    assert rows[0]["rows"] == rows[4]["rows"] == rows[8]["rows"]
    assert all(not item["excerpt"] for x in rows for item in x["rows"])
