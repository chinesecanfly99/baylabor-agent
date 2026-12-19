"""Synthetic identity flows. No external accounts, messages or model requests."""
import json
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from baylabor import accounts, login_providers as providers
from baylabor.api import app

BASE = "https://test.invalid"
HEADERS = {"origin": BASE, "x-baylabor-login": "1"}
NUMBER = "+85251230000"
SID = "VE" + "3"*32
SERVICE = "VA" + "2"*32


@pytest.fixture
def page(monkeypatch):
    for store in (accounts._users, accounts._flows, accounts._limits, accounts._otp):
        store.clear()
    monkeypatch.setenv("BAYLABOR_PUBLIC_URL", BASE)
    monkeypatch.setenv("BAYLABOR_AUTH_SECRET", "test-only." * 4)
    monkeypatch.setenv("BAYLABOR_LOGIN_METHODS", "google,wechat,phone,whatsapp")
    for key, value in dict(GOOGLE_CLIENT_ID="client.invalid", GOOGLE_CLIENT_SECRET="mock-google",
                           WECHAT_APP_ID="mock-id", WECHAT_APP_SECRET="mock-wechat",
                           TWILIO_ACCOUNT_SID="AC" + "1"*32, TWILIO_VERIFY_SID=SERVICE,
                           TWILIO_AUTH_TOKEN="mock-otp").items():
        monkeypatch.setenv("BAYLABOR_" + key, value)
    with TestClient(app, base_url=BASE, follow_redirects=False) as client:
        yield client


def send(page, method="phone", number=NUMBER, headers=HEADERS):
    return page.post("/account/otp/send", json={"number": number, "method": method}, headers=headers)


def check(page, code="012345"):
    return page.post("/account/otp/check", json={"code": code}, headers=HEADERS)


def status(page):
    return page.get("/account/status").json()


def logout(page):
    assert page.post("/account/logout").status_code == 403
    assert page.post("/account/logout", headers={"x-baylabor-signout": "1"}).status_code == 204
    assert "bl_account" not in page.cookies and "bl_signed" not in page.cookies
    assert status(page)["space"] == "guest"


def http_mock(monkeypatch, handler):
    client = httpx.AsyncClient
    monkeypatch.setattr(providers.httpx, "AsyncClient",
                        lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs))


def test_closed_unless_configured(page, monkeypatch):
    assert [x["id"] for x in status(page)["methods"]] == ["google", "wechat", "phone", "whatsapp"]
    assert page.get("/api/v3/worker/session").json()["auth"] is True
    assert "no-store" in page.get("/account/status").headers["cache-control"]
    monkeypatch.delenv("BAYLABOR_TWILIO_AUTH_TOKEN")
    monkeypatch.delenv("BAYLABOR_GOOGLE_CLIENT_SECRET")
    assert [x["id"] for x in status(page)["methods"]] == ["wechat"]
    assert page.get("/account/start/google").status_code == 503
    expired = page.get("/account/callback/google", headers={"accept": "text/html"})
    assert expired.headers["location"] == "/#signin-error"
    assert send(page).status_code == 503
    monkeypatch.setenv("BAYLABOR_PUBLIC_URL", "http://test.invalid")
    assert not status(page)["methods"]
    monkeypatch.setenv("BAYLABOR_PUBLIC_URL", BASE)
    monkeypatch.setenv("BAYLABOR_AUTH_SECRET", "too-short")
    assert not status(page)["methods"]
    assert page.get("/account/start/wechat").status_code == 503


def test_google_code_and_verified_subject(page, monkeypatch):
    result = page.get("/account/start/google?lang=en")
    url = urlsplit(result.headers["location"])
    args = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert url.hostname == "accounts.google.com" and args["scope"] == "openid"
    assert args["redirect_uri"] == BASE + "/account/callback/google"
    assert not any(x in result.headers["location"] for x in ("mock-google", "mock-otp"))
    assert "HttpOnly" in result.headers["set-cookie"]
    state = args["state"]
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    def handle(request):
        if request.url.host == "www.googleapis.com":
            return httpx.Response(200, json={"keys": [{**public, "kid": "test", "alg": "RS256"}]})
        assert request.url.host == "oauth2.googleapis.com"
        form = parse_qs(request.content.decode())
        assert form["code"] == ["synthetic"]
        assert providers.challenge(form["code_verifier"][0]) == args["code_challenge"]
        now = int(time.time())
        claims = dict(aud=args["client_id"], sub="synthetic-account", iss="https://accounts.google.com",
                      iat=now, exp=now+60, nonce=args["nonce"])
        token = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test"})
        return httpx.Response(200, json={"id_token": token})
    http_mock(monkeypatch, handle)
    callback = "/account/callback/google?code=synthetic&state=" + state
    with TestClient(app, base_url=BASE) as other:
        assert other.get(callback).status_code == 400
    res = page.get(callback)
    assert res.headers["location"] == "/?lang=en#signed-in"
    assert page.get(callback).status_code == 400
    assert "bl_signed" in page.cookies
    space = status(page)["space"]
    assert space != "guest" and space in page.get("/").text
    assert "synthetic-account" not in page.get("/account/status").text
    assert page.get("/api/ops/summary").status_code == 401
    assert page.get("/api/v3/worker/dossiers", headers={"X-BayLabor-Space": "guest"}).status_code == 409
    logout(page)
    assert page.get("/api/v3/worker/dossiers", headers={"X-BayLabor-Space": space}).status_code == 409


@pytest.mark.parametrize("scenario", ["cancel", "expired", "mix", "invalid"])
def test_provider_rejection(page, monkeypatch, scenario):
    res = page.get("/account/start/google")
    state = parse_qs(urlsplit(res.headers["location"]).query)["state"][0]
    if scenario == "expired":
        accounts._flows[state] = (0, *accounts._flows[state][1:])
    http_mock(monkeypatch, lambda _req: httpx.Response(200, json={"id_token": "invalid"}))
    path = "wechat" if scenario == "mix" else "google"
    tail = "error=access_denied" if scenario == "cancel" else "code=synthetic"
    r = page.get("/account/callback/" + path + "?state=" + state + "&" + tail)
    if scenario in ("expired", "mix"):
        assert r.status_code == 400
    else:
        assert r.headers["location"].endswith("#signin-error")
    assert status(page)["space"] == "guest"


def test_wechat_verified_openid(page, monkeypatch):
    class MockWechat:
        status = 200
        def __init__(self, host, **kwargs):
            assert host == "api.weixin.qq.com"
        def request(self, method, path):
            assert method == "GET" and path.startswith("/sns/oauth2/access_token?")
            assert parse_qs(urlsplit(path).query)["code"] == ["test"]
        def getresponse(self):
            return self
        def read(self, size):
            return b'{"openid":"synthetic-user","access_token":"mock"}'
        def close(self):
            pass
    monkeypatch.setattr(providers.http.client, "HTTPSConnection", MockWechat)
    r = page.get("/account/start/wechat")
    url = urlsplit(r.headers["location"])
    args = parse_qs(url.query)
    assert url.hostname == "open.weixin.qq.com" and args["scope"] == ["snsapi_login"]
    assert args["redirect_uri"] == [BASE + "/account/callback/wechat"]
    assert "mock-wechat" not in url.query
    r = page.get("/account/callback/wechat", params={"state": args["state"][0], "code": "test"})
    assert r.headers["location"].endswith("#signed-in")
    assert status(page)["space"] != "guest"
    logout(page)


def test_phone_and_whatsapp_use_one_verified_account(page, monkeypatch):
    channels = []
    def handle(request):
        form = parse_qs(request.content.decode())
        assert request.url.host == "verify.twilio.com"
        assert NUMBER not in str(request.url)
        response = {"sid": SID, "service_sid": SERVICE, "to": NUMBER}
        if request.url.path.endswith("/Verifications"):
            assert form["To"] == [NUMBER]
            channels.append(form["Channel"][0])
            response.update(channel=channels[-1], status="pending")
        else:
            assert form == {"VerificationSid": [SID], "Code": ["012345"]}
            assert request.url.path.endswith("/VerificationCheck")
            response.update(status="approved")
        return httpx.Response(200, json=response)
    http_mock(monkeypatch, handle)
    spaces = []
    for method in ("phone", "whatsapp"):
        accounts._limits.clear()
        res = send(page, method)
        assert res.status_code == 200 and NUMBER not in res.text and NUMBER not in repr(accounts._otp)
        assert send(page, method).status_code == 429
        assert check(page).status_code == 200
        assert check(page).status_code == 400
        spaces.append(status(page)["space"])
        logout(page)
    assert spaces[0] == spaces[1] != "guest"
    assert channels == ["sms", "whatsapp"]


def test_limits_and_regions(page, monkeypatch):
    assert send(page, headers={}).status_code == 403
    assert send(page, headers={**HEADERS, "origin": "https://other.invalid"}).status_code == 403
    assert send(page, number="wrong").status_code == 400
    mainland = "+8613800000000"
    assert send(page, number=mainland).status_code == 400
    monkeypatch.setenv("BAYLABOR_VERIFY_CN_SMS", "1")
    assert send(page, method="whatsapp", number=mainland).status_code == 400
    async def sms(method, number):
        assert number == mainland and method == "phone"
        return SID
    async def wrong_recipient(sid, code):
        return NUMBER
    monkeypatch.setattr(providers, "send_otp", sms)
    monkeypatch.setattr(providers, "check_otp", wrong_recipient)
    assert send(page, number=mainland).status_code == 200
    assert check(page, "abc").status_code == 400
    for _ in range(5):
        assert check(page).status_code == 403
    assert check(page).status_code == 400 and status(page)["space"] == "guest"


def test_otp_timeout_is_not_success(page, monkeypatch):
    async def sms(*_args):
        return SID
    monkeypatch.setattr(providers, "send_otp", sms)
    assert send(page).status_code == 200
    key = next(iter(accounts._otp))
    accounts._otp[key] = (0, *accounts._otp[key][1:])
    assert check(page).status_code == 400
    assert status(page)["space"] == "guest"


def test_privacy_opt_in_and_withdrawal(page):
    path = "/api/v3/worker/dossiers/test-privacy"
    assert page.get(path).json()["dossier"]["save_consent"] is False
    page.post(path + "/consent?save_consent=true")
    result = page.post("/api/v3/worker/consult", json={
        "dossier_id": "test-privacy", "jurisdiction": "PRC", "city": "深圳", "save_to_archive": True,
        "message": "深圳工作一年，月薪一万元，公司提出解除。"})
    assert result.status_code == 200
    assert page.get(path).json()["dossier"]["facts"]
    revoked = page.post(path + "/consent?save_consent=false").json()["dossier"]
    assert not revoked["save_consent"] and not revoked["facts"] and not revoked["narrative_history"]
    assert not revoked["monthly_paychecks"] and not revoked["documents"]
    assert page.delete("/api/v3/worker/dossiers").json()["ok"]
    assert not page.get("/api/v3/worker/dossiers").json()["dossiers"]
