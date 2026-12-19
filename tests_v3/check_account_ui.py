"""Exercise the real static bundle and FastAPI via local HTTPS. No network provider or SMS."""
import asyncio
import datetime as dt
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from playwright.sync_api import sync_playwright
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))


def serve(tmp, sock):
    from build_netlify import build
    from baylabor.api import app
    from starlette.responses import FileResponse
    build(tmp / "site")

    async def site(scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/":
            return await FileResponse(tmp / "site" / "index.html")(scope, receive, send)
        return await app(scope, receive, send)

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).serial_number(x509.random_serial_number())
            .not_valid_before(now-dt.timedelta(minutes=1)).not_valid_after(now+dt.timedelta(hours=1))
            .public_key(key.public_key()).sign(key, hashes.SHA256()))
    (tmp/"key").write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                             serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (tmp/"cert").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    server = uvicorn.Server(uvicorn.Config(site, log_level="error", lifespan="off",
                            ssl_keyfile=str(tmp/"key"), ssl_certfile=str(tmp/"cert")))
    def run():
        loop = asyncio.SelectorEventLoop()
        try:
            loop.run_until_complete(server.serve(sockets=[sock]))
        finally:
            loop.close()
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            return server, thread
        time.sleep(.025)
    raise RuntimeError("Test server did not start")


def exercise(base, tmp):
    from baylabor import accounts, login_providers as providers
    sent, errors = [], []

    async def send(method, number):
        sent.append((method, number))
        return "synthetic"

    async def check(sid, code):
        return sent[-1][1] if code == "001234" else None

    async def no_http(*args, **kwargs):
        raise AssertionError("Unexpected external service")

    edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    with (sync_playwright() as pw, patch.object(providers, "send_otp", send),
          patch.object(providers, "check_otp", check), patch("httpx.AsyncClient.send", no_http)):
        browser = pw.chromium.launch(executable_path=os.environ.get("BROWSER_EXE") or
                                     (str(edge) if edge.exists() else None), headless=True)
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                                  ignore_https_errors=True, service_workers="block")
        ctx.set_default_timeout(5000)
        ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base+"/") else r.abort())
        p = ctx.new_page()
        p.on("pageerror", lambda e: errors.append(str(e)))

        def snap(name):
            if folder := os.environ.get("BAY_ACCOUNT_SNAP"):
                Path(folder).mkdir(parents=True,exist_ok=True)
                p.screenshot(path=str(Path(folder)/(name+".png")),animations="disabled")

        def open_sheet(button):
            if p.get_attribute("#caseHistoryJump","aria-expanded") != "true":
                p.click("#caseHistoryJump")
            p.click(button)

        p.goto(base + "/")
        p.wait_for_load_state("networkidle")
        open_sheet("#myProfile")
        assert p.locator("[data-login]").count() == 0 and "暂未开放" in p.inner_text("#loginInfo")
        p.click("#sheetClose")
        p.click("#mySettings")
        for lang in ("en", "zh-HK", "zh-CN"):
            p.select_option("#settingLang", lang)
            assert p.locator("#tab-privacy").is_visible() and p.locator("#modelSettings").is_visible()
            assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
        snap("settings")
        p.click("#tab-privacy")
        assert p.is_visible("#privacyControls") and not p.is_visible("#remTitle") and not p.is_visible("#pkSecret")
        snap("privacy")
        for control, original in (("privacyText","caseKeep"),("privacyMemory","bayMemory")):
            p.once("dialog",lambda d:d.accept())
            p.click("#"+control)
            assert p.is_checked("#"+original) and p.is_checked("#"+control)
            p.click("#"+control)
            assert not p.is_checked("#"+original) and not p.is_checked("#"+control)
        p.route("**/consent?*", lambda r:r.fulfill(status=503,body="{}"))
        p.click("#chkSaveConsent")
        p.wait_for_selector("#chkSaveConsent:enabled",state="attached")
        assert not p.is_checked("#chkSaveConsent")
        p.unroute("**/consent?*")
        p.click("#settingsBack")
        p.click("#modelSettings")
        assert p.is_visible("#pkSecret") and not p.input_value("#pkSecret") and not p.is_visible("#privacyControls")
        p.click("#settingsBack")
        p.click("#sheetClose")
        p.click("#myAlerts")
        assert not p.is_visible("#remTitle")
        p.click("#addAlert")
        assert not p.is_visible("#remNotes")
        p.fill("#remTitle","确认合同续签")
        p.fill("#remDate","2028-01-01")
        snap("reminder")
        p.click("#remMore")
        p.fill("#remNotes","Private note")
        p.click("#btnAddRem")
        p.wait_for_selector("#reminderListMount .roundAction")
        assert "Private note" in p.inner_text("#reminderListMount")
        p.click("#reminderListMount .roundAction")
        p.wait_for_selector("#alertCount[hidden]",state="attached")
        p.click("#sheetClose")
        p.click("#mySettings")
        p.click("#tab-privacy")
        p.evaluate("""() => {
          for(const key of ['bay.agent.1.guest.old','bay.skills.1.guest','bay.sign-focus.v1.guest',
                            'baylabor.text.v1.old','bay.skills.1.other','bay.agent.1.other.old'])
            localStorage.setItem(key,'{}')
        }""")
        p.once("dialog",lambda d:d.dismiss())
        p.click("#btnClearAll")
        assert p.evaluate("localStorage.length===6")
        p.once("dialog",lambda d:d.accept())
        p.click("#btnClearAll")
        p.wait_for_selector("#btnClearAll:enabled",state="attached")
        assert p.evaluate("Object.keys(localStorage).sort()")==["bay.agent.1.other.old","bay.skills.1.other"]
        print("PASS mobile settings, privacy controls, reminder add/delete, erase and other-space isolation")
        os.environ.update(BAYLABOR_AUTH_SECRET="offline."*5, BAYLABOR_PUBLIC_URL=base,
                          BAYLABOR_GOOGLE_CLIENT_ID="synthetic", BAYLABOR_GOOGLE_CLIENT_SECRET="mock",
                          BAYLABOR_WECHAT_APP_ID="mock", BAYLABOR_WECHAT_APP_SECRET="mock",
                          BAYLABOR_TWILIO_ACCOUNT_SID="AC"+"a"*32, BAYLABOR_TWILIO_AUTH_TOKEN="mock",
                          BAYLABOR_TWILIO_VERIFY_SID="VA"+"b"*32, BAYLABOR_VERIFY_CN_SMS="1",
                          BAYLABOR_LOGIN_METHODS="google,wechat,phone,whatsapp")
        p.evaluate("""localStorage.setItem('baylabor.text.v1.old',JSON.stringify({title:'Guest only',messages:[]}))""")
        p.goto(base+"/?lang=en")
        p.wait_for_load_state("networkidle")
        spaces=[]
        for method in ("phone","whatsapp"):
            accounts._limits.clear()
            open_sheet("#myProfile")
            p.wait_for_selector("[data-login=phone]")
            assert p.locator("[data-login]").count()==4
            snap("account")
            p.click(f"[data-login={method}]")
            assert p.locator("#otpRegion option").count()==(2 if method=="phone" else 1)
            p.fill("#otpNumber","51230000")
            p.click("#otpSubmit")
            p.wait_for_selector("#otpCode")
            assert sent[-1]==(method,"+85251230000")
            p.fill("#otpCode","000000")
            p.click("#otpSubmit")
            p.wait_for_selector("#loginStatus:has-text('invalid')",state="attached")
            p.fill("#otpCode","001234")
            with p.expect_navigation(wait_until="domcontentloaded"):
                p.click("#otpSubmit")
            p.wait_for_selector("body[data-space]:not([data-space='guest'])",state="attached")
            p.reload()
            p.wait_for_selector("body[data-space]:not([data-space='guest'])",state="attached")
            spaces.append(p.get_attribute("body","data-space"))
            open_sheet("#myProfile")
            assert "Guest only" not in p.inner_text("#dossierList")
            assert "Sign out" in p.inner_text("#signInOptions")
            with p.expect_navigation(wait_until="domcontentloaded"):
                p.click("[data-login=logout]")
            p.wait_for_load_state("networkidle")
            assert p.get_attribute("body","data-space")=="guest"
            p.click("#caseHistoryJump")
            assert "Guest only" in p.inner_text("#dossierList")
            p.click("#drawerClose")
        assert spaces[0]==spaces[1]
        # The browser follows real callback URLs and cookies, with the two external consent screens stubbed.
        import urllib.parse
        def consent(method, redirect, state, verifier, nonce):
            assert redirect==base+"/account/callback/"+method
            return redirect+"?"+urllib.parse.urlencode({"code":"test","state":state})
        ctx.close()
        ctx = browser.new_context(viewport={"width":1280,"height":900}, ignore_https_errors=True, service_workers="block")
        ctx.set_default_timeout(6000)
        ctx.route("**/*", lambda r:r.continue_() if r.request.url.startswith(base+"/") else r.abort())
        p=ctx.new_page()
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto(base+"/")
        p.wait_for_load_state("networkidle")
        async def synthetic(*_args):
            return "same-value"
        p.set_viewport_size({"width":1280,"height":900})
        with (patch.object(providers,"google",synthetic),patch.object(providers,"wechat",synthetic),
              patch.object(providers,"authorize",consent)):
            for method in ("google","wechat"):
                open_sheet("#myProfile")
                p.wait_for_selector("[data-login=wechat]")
                snap("account-zh")
                with p.expect_navigation(wait_until="domcontentloaded"):
                    p.click(f"[data-login={method}]")
                p.wait_for_selector("body[data-space]:not([data-space='guest'])",state="attached")
                spaces.append(p.get_attribute("body","data-space"))
                open_sheet("#myProfile")
                with p.expect_navigation(wait_until="domcontentloaded"):
                    p.click("[data-login=logout]")
                p.wait_for_load_state("networkidle")
                assert p.get_attribute("body","data-space")=="guest"
        assert len(set(spaces))==3
        print("PASS desktop Google & WeChat simulated callbacks and provider isolation")
        assert not errors, errors
        print("PASS four options, SMS and WhatsApp mock OTP, retry, account reload, logout and guest separation")
        browser.close()


if __name__ == "__main__":
    for k in list(os.environ):
        if k.startswith(("BAYLABOR_", "OPENAI_", "SCNET_", "DEEPSEEK_", "QIANWEN_", "DASHSCOPE_", "ARB_LLM_")):
            os.environ.pop(k)
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        tmp=Path(folder)
        os.environ.update(PYTHON_DOTENV_DISABLED="1",BAYLABOR_OPS_DB=str(tmp/"test.sqlite3"))
        sock.bind(("127.0.0.1",0))
        server,thread=serve(tmp,sock)
        try:
            exercise(f"https://127.0.0.1:{sock.getsockname()[1]}", tmp)
        finally:
            server.should_exit=True
            thread.join(5)
