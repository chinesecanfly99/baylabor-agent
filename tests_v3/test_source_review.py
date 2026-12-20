import asyncio
import base64
import io
import json
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from baylabor import desk_research as desk
from baylabor import live_lookup, source_audit, studio
from baylabor.api import app
from training import review_runs


@pytest.fixture
def isolated(monkeypatch):
    async def no_news(*args):
        return {}

    monkeypatch.setattr(desk, "news", no_news)
    monkeypatch.setattr(desk.signing, "search_court", no_news)
    monkeypatch.setattr(desk, "_briefs", {})
    monkeypatch.setattr(desk, "_CACHE", {})
    monkeypatch.setattr(live_lookup, "_cache", {})


@pytest.mark.parametrize(
    "status", ["match", "unavailable", "unchecked", "slow", "error"]
)
@pytest.mark.parametrize(
    "region,city,topic", [("HK", "", "severance"), ("PRC", "深圳", "wages")]
)
def test_only_fixed_replacement_within_budget(
    isolated, monkeypatch, status, region, city, topic
):
    q = desk.Query(region=region, city=city, query=desk.TERMS[topic][0])
    rows = desk.prepare(q)["rows"]
    prime, extra, _ = desk.backup_plan(region, topic, rows)
    seen = []
    cancelled = []

    async def page(url, k):
        assert k == topic
        seen.append(url)
        if url == prime:
            if status == "error":
                raise OSError("private")
            if status == "slow":
                try:
                    await asyncio.sleep(10)
                finally:
                    cancelled.append(url)
            return {"state": status}
        return {"state": "match", "excerpt": "valid"}

    monkeypatch.setattr(desk, "check_page", page)
    data = asyncio.run(desk.collect(q, 0.16))
    assert set(seen) <= set(rows) | {extra}
    assert seen.count(extra) == int(status != "match")
    assert any(x.get("via") for x in data["rows"]) == (status != "match")
    assert "private" not in str(data)
    if status == "slow":
        assert cancelled == [prime]
    if region == "HK":
        assert all(".gov.hk/" in x for x in seen)
    else:
        assert all(".gov.cn/" in x for x in seen)


def test_coalesce_by_url_not_topic_cancel_one(isolated, monkeypatch):
    url = desk._CONTRACT
    calls = []

    async def download(page):
        calls.append(page)
        await asyncio.sleep(0.03)
        return "<p>第三十六条 示例解除劳动合同</p>".encode()

    monkeypatch.setattr(desk, "_download", download)

    async def scenario():
        a, b, c = [
            asyncio.create_task(desk.check_page(url, k))
            for k in ("contract", "dismissal", "wages")
        ]
        await asyncio.sleep(0)
        a.cancel()
        return await asyncio.gather(a, b, c, return_exceptions=True)

    a, b, c = asyncio.run(scenario())
    assert isinstance(a, asyncio.CancelledError)
    assert b["state"] == "match" and c["state"] == "unchecked"
    assert calls == [url] and not desk._reads


def test_cancel_request_releases_workers(isolated, monkeypatch):
    async def download(url):
        await asyncio.sleep(20)

    monkeypatch.setattr(desk, "_download", download)

    async def scenario():
        job = asyncio.create_task(
            desk.collect(desk.Query(region="HK", query="遣散费"), 2)
        )
        await asyncio.sleep(0.02)
        assert desk._reads
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await job
        assert not desk._reads

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "other,state,level",
    [
        ("www.labour.gov.hk", "match", "rule"),
        ("www.info.gov.hk", "match", "paired"),
        ("www.info.gov.hk", "title", "rule"),
        ("www.info.gov.hk", "unavailable", "rule"),
        ("www.info.gov.hk", "library", "rule"),
    ],
)
def test_distinguish_kinds(other, state, level):
    rows = [
        {"url": "https://www.labour.gov.hk/a", "kind": "guide", "state": "match"},
        {"url": "https://" + other + "/b", "kind": "example", "state": state},
    ]
    assert source_audit.classify(rows, True)["level"] == level
    assert source_audit.classify(rows, False)["level"] == "local"


def test_scope_pin_and_untrusted_output(isolated, monkeypatch):
    async def lookup(scope, exa):
        return scope.model_dump() | {
            "state": "matched",
            "checks": [
                {
                    "url": desk._HK_END + "?redirect=bad",
                    "state": "match",
                    "title": "bad-pin",
                    "kind": "law",
                },
                {
                    "url": "https://www.samr.gov.cn/foo",
                    "title": "bad-region",
                    "state": "match",
                    "kind": "law",
                },
                {
                    "url": "https://www.labour.gov.hk/test",
                    "state": "unavailable",
                    "kind": "guide",
                    "title": "backup",
                    "excerpt": "secret",
                },
                {
                    "url": desk._HK_END,
                    "state": "match",
                    "kind": "guide",
                    "title": "1823",
                    "via": "unmatched",
                    "excerpt": "term",
                },
            ],
        }

    monkeypatch.setattr(live_lookup, "fetch", lookup)

    def source(topic):
        return asyncio.run(
            studio.source(studio.worker_mcp.Lookup(region="HK", topic=topic), True)
        )

    r = source("notice")
    assert r["audit"]["level"] == "rule" and r["failed"]
    assert r["audit"]["recovered"] == 1
    assert not any(s in str(r) for s in ("bad-pin", "bad-region", "secret"))
    assert desk._HK_END not in str(source("wages"))


def test_reference_workbook_and_diagnostics(isolated, monkeypatch, tmp_path):
    calls = []

    async def page(url, topic):
        calls.append(url)
        if "samr" in url:
            return {"state": "unavailable"}
        return {"state": "match", "excerpt": "=formula(1)"}

    monkeypatch.setattr(desk, "check_page", page)
    with TestClient(app) as c:
        r = c.post(
            "/api/v3/worker/desk/project",
            json={
                "goal": "对照 HR 回信",
                "facts": "privateMemo",
                "topics": ["wages"],
                "online": True,
                "replies": {"latest": "请提供工资明细。"},
                "region": "PRC",
                "city": "深圳",
            },
        )
        assert r.status_code == 200
    data = r.json()
    branch = data["branches"][0]
    assert branch["audit"]["level"] == "paired" and branch["failed"]
    assert branch["audit"]["recovered"] == 1 and not data["missing"]
    assert "privateMemo" not in str(calls)
    report = next(x for x in data["reports"] if x["title"] == "地区依据核查")
    assert "页面未读到" in str(report) and "补查" in str(report)
    with (
        ZipFile(io.BytesIO(base64.b64decode(data["zip"]))) as z,
        ZipFile(io.BytesIO(z.read("核对明细.xlsx"))) as book,
    ):
        assert "来源核查" in book.read("xl/workbook.xml").decode()
        assert b"<f>" not in b"".join(
            book.read(n) for n in book.namelist() if "worksheets/" in n
        )
    trace = {
        "schema": 1,
        "mode": data["mode"],
        "elapsed_ms": data["elapsed_ms"],
        "steps": [
            {"name": x["name"], "state": x["state"], "ms": x.get("ms", 0)}
            for x in data["steps"]
        ],
    }
    path = tmp_path / "trace.json"
    path.write_text(json.dumps(trace), encoding="utf8")
    assert review_runs.aggregate([path])["investigate"]["sources/wages / partial"] == 1


def test_concurrent_public_branches_do_not_turn_busy(isolated, monkeypatch):
    seen = []

    async def load(q, budget):
        seen.append((q.region, q.city, q.query))
        await asyncio.sleep(0.06)
        return {
            "region": q.region,
            "city": q.city,
            "topic": "wages",
            "rows": [
                {
                    "state": "match",
                    "url": desk._CONTRACT,
                    "title": "工资",
                    "kind": "law",
                }
            ],
        }

    monkeypatch.setattr(desk, "collect", load)

    async def test():
        scope = studio.worker_mcp.Lookup(region="PRC", city="深圳", topic="wages")
        return await asyncio.gather(
            *(live_lookup.fetch(scope, False) for _ in range(3))
        )

    rows = asyncio.run(test())
    assert len(seen) == 1
    assert all(x["state"] == "matched" for x in rows)
    assert sum(bool(x.get("cached")) for x in rows) == 2
    assert not live_lookup._pending


@pytest.mark.parametrize(
    "topic,number",
    [("wages", "第三十条"), ("overtime", "第三十一条"), ("dismissal", "第三十六条")],
)
def test_anchored_contract_excerpt(isolated, monkeypatch, topic, number):
    async def download(url):
        return "<p>第二十条 试用期工资示例</p><p>第三十条 示例劳动报酬</p><p>第三十一条 示例加班</p><p>第三十六条 示例解除劳动合同</p>".encode()

    monkeypatch.setattr(desk, "_download", download)
    row = asyncio.run(desk.check_page(desk._CONTRACT, topic))
    assert row["state"] == "match" and row["excerpt"].startswith(number)
    assert "试用期" not in row["excerpt"]


def test_wrong_passage_and_clock(isolated, monkeypatch):
    async def download(url):
        return "<p>第二十条 试用期工资</p><p>第三十条 不同的条文</p>".encode()

    monkeypatch.setattr(desk, "_download", download)
    row = asyncio.run(desk.check_page(desk._CONTRACT, "wages"))
    assert row["state"] == "unchecked" and not row["excerpt"]
    assert source_audit.checked_at("2026-12-20T05:53+00:00") == "2026-12-20 13:53 UTC+8"
    assert source_audit.checked_at("2026-12-20") == "2026-12-20"
    assert not source_audit.checked_at("invalid")
