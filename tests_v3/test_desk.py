"""Offline acceptance checks. Real local MCP clients, synthetic evidence and simulated upstreams."""

import asyncio
import base64
import io
import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from docx import Document
from fastapi.testclient import TestClient
from mcp import Client, StdioServerParameters

from baylabor import action_desk as desk
from baylabor import desk_jobs
from baylabor import desk_mail as mail
from baylabor import desk_research as research
from baylabor.api import app

W = "/api/v3/worker/"
P = W + "desk/"
T = "https://testserver"
A = {"origin": T, "X-BayLabor-Mail": "1"}
S = {"case": "fiction", "tab": "4" * 32}


def test_real_mcp_stdio_and_permission_boundary():
    async def main():
        config = StdioServerParameters(
            command=sys.executable,
            args=["-m", "baylabor.worker_mcp"],
            env={
                "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
                "PYTHONUTF8": "1",
                "PYTHON_DOTENV_DISABLED": "1",
            },
        )
        async with Client(config) as client:
            tools = (await client.list_tools()).tools
            assert {t.name for t in tools} == {"office_directory", "local_sources"}
            assert all(
                t.annotations.read_only_hint and not t.annotations.open_world_hint
                for t in tools
            )
            for region, city in (("PRC", "深圳"), ("HK", "")):
                req = {"region": region, "city": city}
                office = await client.call_tool("office_directory", {"area": req})
                assert office.structured_content["state"] == "ok"
                hit = await client.call_tool(
                    "local_sources", {"request": dict(req, topic="wages")}
                )
                assert hit.structured_content["state"] == "ok"
                assert all(
                    urlsplit(i["url"]).netloc in research.allowed_hosts(region, city)
                    for i in hit.structured_content["rows"]
                )
            assert (
                await client.call_tool(
                    "office_directory", {"area": {"region": "HK", "city": "深圳"}}
                )
            ).structured_content["state"] == "region_conflict"
            assert (
                await client.call_tool(
                    "local_sources",
                    {
                        "request": {
                            "region": "HK",
                            "topic": "wages",
                            "text": "not allowed",
                        }
                    },
                )
            ).is_error
            assert (await client.call_tool("send_mail", {})).is_error

    asyncio.run(main())


def test_generated_documents_and_case_guards():
    row = {
        "name": "十月工资单",
        "source": "HR",
        "date": "2026-11-03",
        "purpose": "十月应付",
    }
    with TestClient(app, base_url=T) as c:
        r = c.post(P + "index", json={"evidence": [row] * 50})
        assert r.headers.get("X-BayLabor-Builder") == "local-mcp"
        table = Document(io.BytesIO(r.content)).tables[-1]
        assert len(table.rows) == 51 and "tblHeader" in table.rows[0]._tr.xml
        assert c.post(P + "index", json={"evidence": [row] * 51}).status_code == 422
        r = c.post(P + "calendar", json={"day": "2027-02-12", "title": "personal"})
        assert r.status_code == 422 and "personal" not in r.text
        assert (
            "CLASS:PRIVATE" in c.post(P + "calendar", json={"day": "2027-02-12"}).text
        )
        state = {}
        for text in (
            "我被ai代替了 我在深圳工作1年怎么办 公司给我n2",
            "我月薪工资10000rmb 公司提出",
            "单方违法解除",
            "是2N",
        ):
            j = c.post(
                W + "consult",
                json={
                    "dossier_id": "desk-flow",
                    "message": text,
                    "agent": state,
                    "jurisdiction": "PRC",
                    "city": "深圳",
                    "defer_guidance": True,
                },
            ).json()
            a = j["agent_report"]
            state = a["state"]
            sheet = a["exit_sheet"]["views"]["zh-CN"]
            assert ("offer_wording" in sheet["missing"]) == (text != "是2N")
        assert "10,000" in sheet["notes"] and "公司先提出" in sheet["notes"]
        data = {
            "kind": "plan",
            "region": "PRC",
            "city": "深圳",
            "dossier_id": "desk-flow",
            "version": j["dossier_version"],
        }
        assert c.post(P + "document", json=data).status_code == 200
        assert c.post(P + "document", json=dict(data, version=1)).status_code == 409
        assert (
            c.post(P + "document", json=dict(data, region="HK", city="")).status_code
            == 409
        )
        with TestClient(app, base_url=T) as different:
            assert different.post(P + "document", json=data).status_code == 404
        draft = desk.DocumentRequest(
            **dict(data, kind="application", region="HK", city="")
        )
        doc = Document(
            io.BytesIO(
                desk.render({"version": 2, "jurisdiction": "HK"}, "zh-HK", draft)
            )
        )
        whole = "".join(p.text for p in doc.paragraphs)
        assert "調停" in whole and "仲裁" not in whole


def test_suggestions_require_user_goal():
    a = {
        "region": "PRC",
        "exit_sheet": {"version": 1},
        "kind": "departure",
        "draft": "询问",
    }
    check = lambda msg: desk.recommend(msg, a, {"dossier_version": 3}, "form")["key"]
    assert check("我不想仲裁，只想问 HR") == "mail"
    assert check("我有多个聊天记录") == "files"
    assert check("我要申请仲裁") == "form"
    assert check("给我N2") == "plan"
    assert desk.recommend("想要仲裁", a, {"injection_blocked": True}) is None


def mock_api(monkeypatch, fn):
    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(fn), **kwargs),
    )


def test_public_search_scope_and_fallback(monkeypatch):
    sent = []

    def transport(req):
        assert req.url.host == "api.tavily.com"
        sent.append(json.loads(req.content))
        return httpx.Response(
            200,
            json={
                "results": [
                    {"url": "https://www.court.gov.cn/x.html", "title": "工资拖欠案例"},
                    {
                        "url": "https://www.labour.gov.hk/x.html",
                        "title": "香港欠薪處理",
                    },
                    {
                        "url": "https://www.labour.gov.hk/go.html?redirect=abc",
                        "title": "香港欠薪處理",
                    },
                    {
                        "url": "https://www.labour.gov.hk/xx.html",
                        "title": "深圳欠薪處理",
                    },
                    {"url": "https://other.invalid/x.html", "title": "香港欠薪處理"},
                ]
            },
        )

    mock_api(monkeypatch, transport)
    monkeypatch.setattr(research, "_extensions", {})
    monkeypatch.setattr(research, "_briefs", {})
    monkeypatch.setenv("BAYLABOR_WEB_SEARCH", "tavily")
    monkeypatch.setenv("BAYLABOR_TAVILY_API_KEY", "placeholder")

    async def failed(*args):
        raise OSError()

    monkeypatch.setattr(research, "check_page", failed)
    monkeypatch.setattr(research, "news", failed)
    monkeypatch.setattr(research.signing, "search_court", failed)
    with TestClient(app) as c:
        inp = {"region": "HK", "query": "香港欠薪 工资 12345 private"}
        assert c.post(P + "local", json=dict(inp, query="深圳 工资")).status_code == 409
        assert c.post(P + "research", json=inp).json()["extension"] == "off"
        assert not sent
        failed_again = c.post(P + "research", json=inp).json()
        assert failed_again["cached"] and not failed_again["paired"]
        assert all(row["state"] == "unavailable" for row in failed_again["rows"])
        assert "private" not in str(failed_again)
        for _ in range(2):
            result = c.post(P + "research", json=dict(inp, extend=True)).json()
            assert not result["paired"] and result["feed"] == "unavailable"
            web = [r["url"] for r in result["rows"] if r["kind"] == "web"]
            assert web == ["https://www.labour.gov.hk/x.html"]
        assert (
            len(sent) == 1 and "12345" not in str(sent) and "private" not in str(sent)
        )
        assert all(
            h.endswith("gov.hk") or h == "www.judiciary.hk"
            for h in sent[0]["include_domains"]
        )


def test_vacancy_freshness():
    vacancy = {
        "jobid": 3,
        "jobname": "文員",
        "deptnamejve": "示例",
        "pubdate": "2026-12-16",
    }
    data = {
        "common": [
            {
                "vacancies": [
                    vacancy,
                    dict(vacancy, jobid=4, enddate="2026-12-18 15:00:00"),
                    dict(vacancy, jobid=5, pubdate="2026-12-22"),
                ]
            },
            {"timestamp": "2026-12-19 08:00:00"},
        ]
    }
    assert [
        x["id"] for x in desk_jobs.parse(data, "tc", datetime(2026, 12, 19, 9))["jobs"]
    ] == ["3"]
    with pytest.raises(ValueError):
        desk_jobs.parse(data, "tc", datetime(2027, 1, 2))


@pytest.mark.parametrize("provider", ["gmail", "outlook"])
def test_mail_permissions_confirmation_and_tracking(monkeypatch, provider):
    for name, value in (
        ("PUBLIC_URL", T),
        ("MAIL_PROVIDERS", provider),
        (provider.upper() + "_CLIENT_ID", "unit"),
        (provider.upper() + "_CLIENT_SECRET", "dummy"),
    ):
        monkeypatch.setenv("BAYLABOR_" + name, value)
    monkeypatch.setattr(mail, "_sessions", {})
    monkeypatch.setattr(mail, "_flows", {})
    sent = []

    def upstream(req):
        path = req.url.path
        if path.endswith("/token"):
            assert b"code_verifier=" in req.content
            return httpx.Response(
                200, json={"access_token": "temporary", "expires_in": 3600}
            )
        assert req.headers["authorization"] == "Bearer temporary"
        if path.endswith(("/userinfo", "/me")):
            return httpx.Response(
                200, json={"email": "me@example.org", "mail": "me@example.org"}
            )
        if path.endswith(("/send", "/sendMail")):
            sent.append(req.content)
            return httpx.Response(200, json={"threadId": "abc"})
        if "/threads/" in path:

            def part(address):
                return {
                    "id": address,
                    "payload": {
                        "mimeType": "text/plain",
                        "headers": [{"name": "From", "value": address}],
                        "body": {
                            "data": base64.urlsafe_b64encode(
                                "明天面试".encode()
                            ).decode()
                        },
                    },
                }

            return httpx.Response(
                200,
                json={"messages": [part("hr@example.org"), part("other@example.org")]},
            )
        assert path.endswith("/inbox/messages")

        def reply(address):
            return {
                "id": address,
                "from": {"emailAddress": {"address": address}},
                "subject": subject,
                "receivedDateTime": "2026-12-18",
                "body": {"content": "明天面试"},
            }

        return httpx.Response(
            200, json={"value": [reply("other@example.org"), reply("hr@example.org")]}
        )

    mock_api(monkeypatch, upstream)
    path = P + "mail/"
    with TestClient(app, base_url=T) as c, TestClient(app, base_url=T) as other:

        def post(s, data):
            return c.post(path + s, json=data, headers=A)

        def begin(track):
            result = post("start", dict(S, provider=provider, track=track))
            assert result.status_code == 200
            params = parse_qs(urlsplit(result.json()["url"]).query)
            assert params["code_challenge_method"] == ["S256"]
            assert (
                "read" in params["scope"][0].lower().replace("user.read", "")
            ) == track
            return (
                path
                + "callback/"
                + provider
                + "?state="
                + params["state"][0]
                + "&code=test"
            )

        assert (
            c.post(path + "start", json=dict(S, provider=provider)).status_code == 403
        )
        url = begin(False)
        assert (
            post("disconnect", S).status_code == 200 and c.get(url).status_code == 403
        )
        url = begin(True)
        assert other.get(url).status_code == 403
        assert c.get(url).status_code == 200 and c.get(url).status_code == 403
        assert "temporary" not in post("status", S).text
        data = dict(
            S,
            to="hr@example.org",
            subject="约时间",
            body="模拟正文",
            name="cv.pdf",
            attachment=base64.b64encode(b"%PDF-test").decode(),
        )
        assert other.post(path + "send", headers=A, json=data).status_code == 403
        assert post("send", dict(data, case="other")).status_code == 403
        assert post("send", dict(data, tab="5" * 32)).status_code == 403
        assert post("send", dict(data, attachment="invalid")).status_code == 422
        assert post("send", dict(data, subject="test\r\nprivate")).json() == {
            "detail": "invalid_input"
        }
        for k, new in [
            ("body", "改写"),
            ("to", "different@example.org"),
            ("attachment", "eAA="),
        ]:
            ticket = post("send", data).json()["confirmation"]
            assert (
                post("send", dict(data, confirmation=ticket, **{k: new})).status_code
                == 409
            )
        preview = post("send", data).json()
        assert not sent
        subject = preview["subject"]
        final = dict(data, confirmation=preview["confirmation"])
        assert post("send", final).json()["accepted"]
        assert post("send", final).status_code == 409 and len(sent) == 1
        assert post("replies", S).json() == {"id": "hr@example.org", "text": "明天面试"}
        assert post("replies", S).status_code == 429
        assert post("disconnect", S).status_code == 200
        assert (
            post("replies", S).status_code == 403
            and post("send", data).status_code == 403
        )


def test_local_source_recall_and_conflict(monkeypatch):
    monkeypatch.setattr(research, "_briefs", {})
    with TestClient(app) as c:
        for region, city, msg in (
            ("HK", "", "香港僱主欠薪"),
            ("PRC", "深圳", "深圳，公司拖欠工资"),
        ):
            params = {"region": region, "city": city, "query": msg}
            local = c.post(P + "local", json=params).json()
            assert local["topic"] == "wages" and local["rows"]
            assert all(
                urlsplit(x["url"]).netloc in research.allowed_hosts(region, city)
                for x in local["rows"]
            )
            assert c.post(P + "local", json=dict(params, query="查政策")).json() == {
                "state": "clarify"
            }
        result = c.post(
            W + "consult",
            json={
                "agent": {},
                "message": "深圳，公司拖欠工资",
                "jurisdiction": "PRC",
                "city": "深圳",
                "use_live_llm": False,
                "dossier_id": "local-sources",
            },
        ).json()
        assert "local_sources" in result["tools_invoked"]
        assert result["agent_report"]["legal_sources"][0]["kind"] == "law"
        assert not result["agent_report"]["model_calls"]
        historical = c.post(
            W + "consult",
            json={
                "agent": {},
                "message": "深圳，公司拖欠工资",
                "jurisdiction": "PRC",
                "business_date": "2018-01-01",
                "city": "深圳",
                "dossier_id": "past-sources",
            },
        ).json()
        assert "local_sources" not in historical.get("tools_invoked", [])


def test_mcp_directory_policy(monkeypatch):
    from baylabor.directory_policy import with_directories

    monkeypatch.setenv(
        "BAYLABOR_MCP_PUBLIC_DIRECTORIES",
        "http://localhost/mcp,https://127.0.0.1/mcp,https://example.org/mcp?secret=abc,https://example.org/mcp",
    )
    assert (
        with_directories("connect-src 'self';")
        == "connect-src 'self' https://example.org/mcp;"
    )
    monkeypatch.delenv("BAYLABOR_MCP_PUBLIC_DIRECTORIES")
    assert with_directories("connect-src 'self';") == "connect-src 'self';"


def test_private_deliverables_during_mcp_outage(monkeypatch):
    from baylabor import deliverable_mcp

    async def timeout(_):
        raise TimeoutError()

    monkeypatch.setattr(deliverable_mcp, "build", timeout)
    with TestClient(app) as c:
        row = {
            "name": "contract",
            "source": "HR",
            "purpose": "terms",
            "date": "2026-01-02",
        }
        index = c.post(P + "index", json={"evidence": [row]})
        calendar = c.post(P + "calendar", json={"day": "2027-01-23"})
        for response in (index, calendar):
            assert response.status_code == 200
            assert response.headers["X-BayLabor-Builder"] == "local-fallback"
            assert "no-store" in response.headers["cache-control"]
        assert len(Document(io.BytesIO(index.content)).tables[-1].rows) == 2
        assert (
            "DTSTART;VALUE=DATE:20270123" in calendar.text
            and "contract" not in calendar.text
        )
        invalid = c.post(
            P + "calendar", json={"day": "2027-02-30", "private": "do-not-echo"}
        )
        assert invalid.status_code == 422 and "do-not-echo" not in invalid.text
