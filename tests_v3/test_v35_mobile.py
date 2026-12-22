"""Check the public mobile bundle separately from the authenticated Render page."""
import json
import runpy
import struct
from pathlib import Path
from zipfile import ZipFile

from fastapi.testclient import TestClient

from baylabor.api import app


def test_mobile_assets_and_render_home():
    with TestClient(app, base_url="https://testserver") as c:
        doc = c.get("/").text
        assert 'data-space="guest"' in doc and "<body data-edge" not in doc
        assert "__PUBLIC_ORIGIN__" not in doc and 'rel="apple-touch-icon"' in doc
        assert 'id="bayMark"' in doc and '<use href="#bayMark"' in doc
        assert 'id="jadePearl"' in doc and 'id="bayJade"' in doc
        for page in (doc, c.get("/community").text, c.get("/admin").text, c.get("/app/offline.html").text):
            assert '/app/brand.svg' in page
        assert 'jadePearl' in c.get("/app/xiaowan.svg").text
        assert 'bayJade' in c.get("/app/brand.svg").text
        assert c.get("/app/bay-wordmark.woff2").content.startswith(b"wOF2")
        assert 'src="/app/share.png"' not in doc  # The share sheet renders without another request.
        manifest = c.get("/app/manifest.webmanifest").json()
        assert manifest["display"] == "standalone" and manifest["start_url"] == "/"
        assert manifest["short_name"] == "工合通"
        assert manifest["name"] == "工合通 · BayLabor Agent"
        assert 'name="apple-mobile-web-app-title" content="工合通"' in doc
        assert 'property="og:title" content="工合通 · 你的职场权益助手"' in doc
        for title in ("工合通 · 小湾", "工合通 · 小灣", "BayLabor Agent · Bay"):
            assert f'docTitle:"{title}"' in doc
        for page in (doc, c.get("/admin").text, c.get("/app/offline.html").text):
            assert "工合通" in page
        sizes = {i["src"]: int(i["sizes"].split("x")[0]) for i in manifest["icons"]}
        assert set(sizes.values()) == {192, 512}
        assert any(i["purpose"] == "maskable" for i in manifest["icons"])
        for path, size in {**sizes, "/app/icon-180.png": 180}.items():
            r = c.get(path)
            assert r.headers["content-type"] == "image/png"
            assert struct.unpack(">II", r.content[16:24]) == (size, size)
        assert struct.unpack(">II", c.get("/app/share.png").content[16:24]) == (1200, 630)
        sw = c.get("/sw.js")
        assert sw.headers["service-worker-allowed"] == "/"
        assert sw.headers["cache-control"] == "no-cache"
        assert "/api/" not in sw.text and "cache.put(" not in sw.text
        assert c.get("/app/api.py").status_code == 404


def test_guest_warmup_is_private_and_minimal():
    with TestClient(app, base_url="https://testserver") as c:
        r = c.get("/api/v3/worker/session")
        assert "no-store" in r.headers["cache-control"]
        assert set(r.json()) == {"model", "ready", "auth"}
        assert r.json()["ready"] and all(type(x) is bool for x in r.json().values())
        assert "httponly" in r.headers["set-cookie"].lower()
        assert "set-cookie" not in c.get("/api/v3/worker/session").headers
        with TestClient(app, base_url="https://testserver") as other:
            other.get("/api/v3/worker/session")
            assert c.cookies["bl_space"] != other.cookies["bl_space"]


def test_only_public_files_and_routes_in_netlify_build(tmp_path):
    builder = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools" / "build_netlify.py"))
    archive = tmp_path / "site.zip"
    builder["build"](tmp_path / "site", archive)
    with ZipFile(archive) as z:
        assert set(z.namelist()) == {"index.html", "sw.js", "_headers", "_redirects",
                                     *("app/" + name for name in builder["ASSETS"])}
        doc = z.read("index.html").decode()
        assert '<body data-edge data-space="guest" data-auth="0" data-model="0">' in doc
        assert "__PUBLIC_ORIGIN__" not in doc and "https://baylabor-agent.netlify.app/app/share.png" in doc
        routes = [s.split() for s in z.read("_redirects").decode().splitlines()]
        assert [s[0] for s in routes] == ["/guides", "/community", "/account/*", "/api/v3/worker/*", "/api/public/*"]
        assert all(r[2] == "200" for r in routes)
        assert all(r[1].startswith("https://baylabor-agent.onrender.com/") for r in routes[1:])
        assert 'id="openOriginal" href="https://baylabor-agent.onrender.com/"' in doc
        assert "https://baylabor-agent.netlify.app" in doc
        assert "baylabor.netlify.app" not in doc and "baylabor-guard-oc" not in doc
        assert "no-store" in z.read("_headers").decode()
        for icon in json.loads(z.read("app/manifest.webmanifest"))["icons"]:
            assert icon["src"].lstrip("/") in z.namelist()
        for asset in ("brand.svg", "xiaowan.svg", "bay-wordmark.woff2", "OFL.txt"):
            assert z.read("app/" + asset) == (builder["PUBLIC"] / asset).read_bytes()
