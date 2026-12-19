"""Optional consumer login. Only verified, provider-scoped subjects identify an account."""
from __future__ import annotations

import hashlib
import hmac
import http.client
import re
import secrets
import time
from typing import Literal
from urllib.parse import urlencode, urlsplit

import httpx
import jwt
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from . import login_providers as providers
from .login_providers import env

router = APIRouter(prefix="/account")
_flows, _users, _otp, _limits = {}, {}, {}, {}
SESSION_SECONDS = 8 * 3600
PROVIDER_ERRORS = (httpx.HTTPError, http.client.HTTPException, OSError, TypeError, ValueError,
                   KeyError, AttributeError, IndexError, jwt.PyJWTError)


def _url(key: str, *, origin=False) -> str:
    value = env(key).rstrip("/")
    try:
        u = urlsplit(value)
        if (u.scheme == "https" and u.hostname and not u.username and not u.password
                and not u.query and not u.fragment and not (origin and u.path) and "\\" not in value):
            return value
    except ValueError:
        pass
    return ""


def public_origin() -> str:
    return _url("PUBLIC_URL", origin=True)


def config():
    """Keep the previously supported first-party authorization broker."""
    base, public = _url("AUTH_URL"), public_origin()
    client, secret = env("AUTH_CLIENT"), env("AUTH_SECRET")
    if base and public and client and len(secret) >= 16:
        return base, public + "/account/finish", client, secret
    return None


def methods() -> dict[str, str]:
    if env("LOGIN_METHODS"):
        if not public_origin() or len(env("AUTH_SECRET")) < 32:
            return {}
        return {k: "otp" if k in ("phone", "whatsapp") else "oauth" for k in providers.methods()}
    return {"phone": "broker", "wechat": "broker"} if config() else {}


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _subject(issuer, sub):
    if not isinstance(sub, str) or not 0 < len(sub.strip()) <= 255:
        raise ValueError()
    return hmac.new(env("AUTH_SECRET").encode(), (issuer + "\0" + sub).encode(), hashlib.sha256).hexdigest()


def _prune(store):
    for key in [k for k, data in store.items() if data[0] <= time.monotonic()]:
        store.pop(key, None)


def account(request):
    record = _users.get(_hash(request.cookies.get("bl_account", "")))
    if record and record[0] > time.monotonic() and methods().get(record[2]) == record[3]:
        return record[1]
    return None


def _login(req, method, kind, identity, res):
    if methods().get(method) != kind:
        raise HTTPException(403, "Sign-in is disabled")
    _prune(_users)
    _users.pop(_hash(req.cookies.get("bl_account", "")), None)
    token = secrets.token_urlsafe(32)
    _users[_hash(token)] = time.monotonic() + SESSION_SECONDS, identity, method, kind
    res.set_cookie("bl_account", token, max_age=SESSION_SECONDS, secure=True, httponly=True, samesite="lax")
    # A presence hint only. The static site must ask /account/status before loading any account data.
    res.set_cookie("bl_signed", "1", max_age=SESSION_SECONDS, secure=True, samesite="lax")
    return res


@router.get("/status")
async def status(req: Request):
    active = methods()
    user = account(req)
    data = {"space": user[:16] if user else "guest",
            "methods": [{"id": k, "kind": v, "regions": providers.otp_regions(k) if v == "otp" else []}
                        for k, v in active.items()]}
    res = JSONResponse(data)
    if not user and req.cookies.get("bl_signed"):
        res.delete_cookie("bl_signed", secure=True)
        res.delete_cookie("bl_account", secure=True, httponly=True)
    return res


@router.get("/start/{method}")
async def begin(method: Literal["phone", "wechat", "google"], lang: str = "zh-CN"):
    kind = methods().get(method)
    if kind not in ("broker", "oauth"):
        raise HTTPException(503, "User sign-in is not configured")
    _prune(_flows)
    if len(_flows) >= 1000:
        raise HTTPException(429)
    if lang not in ("zh-CN", "zh-HK", "en"):
        lang = "zh-CN"
    state, verifier, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    _flows[state] = time.monotonic() + 300, method, kind, verifier, nonce, lang
    if kind == "broker":
        base, redirect, client, _ = config()
        query = urlencode(dict(client_id=client, redirect_uri=redirect, response_type="code", response_mode="form_post",
                               method=method, state=state, code_challenge=providers.challenge(verifier),
                               code_challenge_method="S256"))
        target = base + "/authorize?" + query
    else:
        redirect = public_origin() + "/account/callback/" + method
        target = providers.authorize(method, redirect, state, verifier, nonce)
    res = RedirectResponse(target, status_code=303)
    res.set_cookie("bl_flow", state, secure=True, httponly=True, samesite="none" if kind == "broker" else "lax",
                   max_age=300, path="/account")
    return res


async def verified_subject(cfg, code, verifier):
    base, redirect, client, secret = cfg
    async with httpx.AsyncClient(timeout=6, follow_redirects=False) as http:
        result = await http.post(base + "/token", auth=(client, secret), data={
            "grant_type": "authorization_code", "code": code, "redirect_uri": redirect, "code_verifier": verifier})
        token = result.raise_for_status().json()["access_token"]
        if not isinstance(token, str) or not token:
            raise ValueError()
        profile = await http.get(base + "/userinfo", headers={"Authorization": "Bearer " + token})
        return profile.raise_for_status().json()["sub"]


def _take_flow(req, state, kind, method=None):
    _prune(_flows)
    if not state or not hmac.compare_digest(state.encode(), req.cookies.get("bl_flow", "").encode()):
        raise HTTPException(400, "Sign-in expired")
    flow = _flows.pop(state, None)
    if not flow or flow[2] != kind or (method and method != flow[1]) or methods().get(flow[1]) != kind:
        raise HTTPException(400, "Sign-in expired")
    return flow


@router.post("/finish")
async def finish(req: Request, code: str = Form(...), state: str = Form(...)):
    _, method, kind, verifier, _, lang = _take_flow(req, state, "broker")
    cfg = config()
    if not cfg or not 0 < len(code) <= 2048:
        raise HTTPException(400, "Sign-in expired")
    try:
        identity = _subject(cfg[0], await verified_subject(cfg, code, verifier))
    except PROVIDER_ERRORS:
        raise HTTPException(403, "Identity could not be verified") from None
    res = RedirectResponse("/?lang=" + lang + "#signed-in", status_code=303)
    res.delete_cookie("bl_flow", path="/account", secure=True, httponly=True, samesite="none")
    return _login(req, method, kind, identity, res)


@router.get("/callback/{method}")
async def callback(req: Request, method: Literal["wechat", "google"], state: str = "", code: str = "", error: str = ""):
    try:
        _, _, kind, verifier, nonce, lang = _take_flow(req, state, "oauth", method)
    except HTTPException:
        if "text/html" in req.headers.get("accept", ""):
            return RedirectResponse("/#signin-error", status_code=303)
        raise
    target = "/?lang=" + lang
    try:
        if error or not 0 < len(code) <= 2048:
            raise ValueError()
        if method == "google":
            redirect = public_origin() + "/account/callback/google"
            identity = _subject("google", await providers.google(redirect, code, verifier, nonce))
        else:
            identity = _subject("wechat:" + env("WECHAT_APP_ID"), await providers.wechat(code))
    except PROVIDER_ERRORS:
        res = RedirectResponse(target + "#signin-error", status_code=303)
    else:
        res = _login(req, method, kind, identity, RedirectResponse(target + "#signed-in", status_code=303))
    res.delete_cookie("bl_flow", path="/account", secure=True, httponly=True)
    return res


async def _payload(req):
    if (req.headers.get("x-baylabor-login") != "1"
            or req.headers.get("origin") != public_origin()
            or req.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            or req.headers.get("content-type", "").split(";")[0] != "application/json"):
        raise HTTPException(403, "Use the sign-in form")
    try:
        raw = await req.body()
        if len(raw) <= 512 and isinstance(data := await req.json(), dict):
            return data
    except ValueError:
        pass
    raise HTTPException(400, "Invalid input")


def _limit(key, maximum, seconds):
    now = time.monotonic()
    until, count = _limits.get(key, (now + seconds, 0))
    if count >= maximum:
        raise HTTPException(429, "Try again later")
    _limits[key] = until, count + 1


@router.post("/otp/send")
async def send(req: Request):
    data = await _payload(req)
    method, number = data.get("method"), data.get("number")
    if method not in ("phone", "whatsapp") or methods().get(method) != "otp":
        raise HTTPException(503, "Sign-in disabled")
    if not isinstance(number, str) or not (
        re.fullmatch(r"\+852[456789][0-9]{7}", number)
        or ("+86" in providers.otp_regions(method) and re.fullmatch(r"\+861[3-9][0-9]{9}", number))
    ):
        raise HTTPException(400, "Unsupported destination")
    _prune(_limits)
    _prune(_otp)
    identity = _subject("verified-phone", number)
    # Bound the number of destination keys before allocating per-recipient state.
    if len(_limits) > 5000:
        raise HTTPException(429, "Try again later")
    _limit("cooldown:" + identity, 1, 60)
    _limit("recipient:" + identity, 3, 3600)
    _limit("client:" + _hash(req.client.host if req.client else "unknown"), 10, 3600)
    _limit("service", 40, 3600)
    try:
        sid = await providers.send_otp(method, number)
    except PROVIDER_ERRORS:
        raise HTTPException(502, "Verification unavailable") from None
    # One live challenge per number. A reused provider SID cannot be used by a previous browser flow.
    for key in [k for k, v in _otp.items() if v[2] == identity]:
        _otp.pop(key, None)
    key = secrets.token_urlsafe(32)
    _otp[_hash(key)] = (time.monotonic() + 300, method, identity, sid, 0)
    res = JSONResponse({"ok": True, "retry_after": 60})
    res.set_cookie("bl_otp", key, secure=True, httponly=True, samesite="strict", max_age=300, path="/account")
    return res


@router.post("/otp/check")
async def check(req: Request):
    code = (await _payload(req)).get("code")
    if not isinstance(code, str) or not re.fullmatch("[0-9]{4,10}", code):
        raise HTTPException(400, "Invalid code")
    _prune(_otp)
    key = _hash(req.cookies.get("bl_otp", ""))
    flow = _otp.get(key)
    if not flow or methods().get(flow[1]) != "otp" or flow[4] >= 5:
        raise HTTPException(400, "Verification expired")
    until, method, identity, sid, attempts = flow
    _otp[key] = until, method, identity, sid, attempts + 1
    try:
        number = await providers.check_otp(sid, code)
        if not number or not hmac.compare_digest(_subject("verified-phone", number), identity):
            raise HTTPException(403, "Invalid code")
    except PROVIDER_ERRORS:
        raise HTTPException(403, "Verification failed") from None
    if not _otp.pop(key, None) or time.monotonic() >= until:
        raise HTTPException(400, "Verification expired")
    res = JSONResponse({"ok": True})
    res.delete_cookie("bl_otp", path="/account", secure=True, httponly=True)
    return _login(req, method, "otp", identity, res)


@router.post("/logout")
async def sign_out(req: Request):
    if req.headers.get("x-baylabor-signout") != "1" or req.headers.get("sec-fetch-site", "same-origin") != "same-origin":
        raise HTTPException(403)
    _users.pop(_hash(req.cookies.get("bl_account", "")), None)
    _otp.pop(_hash(req.cookies.get("bl_otp", "")), None)
    _flows.pop(req.cookies.get("bl_flow", ""), None)
    res = Response(status_code=204)
    res.delete_cookie("bl_account", secure=True, httponly=True)
    res.delete_cookie("bl_signed", secure=True)
    for name in ("bl_flow", "bl_otp"):
        res.delete_cookie(name, path="/account", secure=True, httponly=True)
    return res
