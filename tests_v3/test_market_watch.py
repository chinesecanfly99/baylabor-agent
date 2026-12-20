"""Market watch never uses product page text to trigger changes."""

import asyncio
import json

import httpx

from tools import watch_agents as monitor


def test_diff_and_manual_gaps():
    base, first = monitor.compare(
        {}, {"Manus": ["Plan every task"], "TRAE": ["Earlier milestone"]}
    )
    assert first["Manus"]["status"] == "baseline"
    updated, result = monitor.compare(
        base, {"Manus": ["Plan every task", "Connector permissions"]}
    )
    assert result["Manus"]["added_count"] == 1
    assert result["Manus"]["review"] == ["权限与撤销"]
    assert result["TRAE"]["status"] == "manual" and updated["TRAE"] == base["TRAE"]
    assert "Connector permissions" not in str(updated) + str(result)
    _, same = monitor.compare(
        updated, {"Manus": ["connector permissions", "Plan every task"]}
    )
    assert same["Manus"]["status"] == "no_new_heading"


def test_public_headings_only():
    assert monitor.headings(b"""<h1>Changelog</h1><h4>Resources</h4><footer><h3>Other news</h3></footer><h2>2026.12.19</h2>
    <h3>Review your work</h3><h3>Review your work</h3>
    <script>alert(12345678)</script><h2>https://example.com</h2>""") == [
        "Review your work"
    ]


def test_get_only_no_redirect_no_model(monkeypatch, tmp_path, capsys):
    seen = []

    def handle(request):
        seen.append(str(request.url))
        assert request.method == "GET" and not request.content
        assert not {"cookie", "authorization"} & request.headers.keys()
        if str(request.url) == monitor.PAGES["TRAE"]:
            return httpx.Response(
                302, headers={"location": "https://example.com/private"}
            )
        return httpx.Response(
            200,
            text="<h3>Agent research feature</h3>",
            headers={"content-type": "text/html"},
        )

    client = httpx.AsyncClient
    monkeypatch.setattr(
        monitor.httpx,
        "AsyncClient",
        lambda **kw: client(transport=httpx.MockTransport(handle), **kw),
    )
    monkeypatch.setattr(monitor, "BASE", tmp_path / "data.json")
    asyncio.run(monitor.main())
    assert not monitor.BASE.exists()
    assert set(seen) == set(monitor.PAGES.values())
    assert json.loads(capsys.readouterr().out)["sources"]["TRAE"]["status"] == "manual"
    asyncio.run(monitor.main(record=True))
    assert "research feature" not in monitor.BASE.read_text(encoding="utf8")
