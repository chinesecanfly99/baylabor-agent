"""Optional consumer sign-in via a configured first-party authentication broker.

The broker verifies SMS or WeChat and returns its own stable, opaque account subject.
No client-supplied phone number, WeChat ID or privilege claim is used as identity.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from typing import Literal
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

router = APIRouter(prefix="/account")
_flows, _users = {}, {}


def config():
    base, public, client, secret = (os.getenv("BAYLABOR_" + k, "").strip().rstrip("/") if k.endswith("URL")
                                    else os.getenv("BAYLABOR_" + k, "")
                                    for k in ("AUTH_URL", "PUBLIC_URL", "AUTH_CLIENT", "AUTH_SECRET"))
    for url in (base, public):
        u = urlsplit(url)
        if u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment:
            return None
    return (base, public + "/account/finish", client, secret) if client and len(secret) >= 16 else None


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _prune(store):
    for key in [k for k, data in store.items() if data[0] <= time.monotonic()]:
        store.pop(key, None)


def account(request):
    key = _hash(request.cookies.get("bl_account", ""))
    record = _users.get(key)
    if record and record[0] > time.monotonic() and config():
        return record[1]
    return None


@router.get("/start/{method}")
async def begin(method: Literal["phone", "wechat"]):
    if not (cfg := config()):
        raise HTTPException(503, "User sign-in is not configured")
    _prune(_flows)
    if len(_flows) >= 1000:
        raise HTTPException(429)
    base, redirect, client, _ = cfg
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    _flows[state] = (time.monotonic() + 300, verifier)
    query = urlencode(dict(client_id=client, redirect_uri=redirect, response_type="code", response_mode="form_post",
                           method=method, state=state, code_challenge=challenge, code_challenge_method="S256"))
    response = RedirectResponse(base + "/authorize?" + query, status_code=303)
    response.set_cookie("bl_flow", state, secure=True, httponly=True, samesite="none", max_age=300, path="/account")
    return response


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


@router.post("/finish")
async def finish(req: Request, code: str = Form(...), state: str = Form(...)):
    _prune(_flows)
    cfg = config()
    if not cfg or not state or not hmac.compare_digest(state.encode(), req.cookies.get("bl_flow", "").encode()):
        raise HTTPException(400, "Sign-in expired")
    flow = _flows.pop(state, None)
    if not flow or not 0 < len(code) <= 2048:
        raise HTTPException(400, "Sign-in expired")
    try:
        sub = await verified_subject(cfg, code, flow[1])
        if not isinstance(sub, str) or not 0 < len(sub) <= 255:
            raise ValueError()
    except (httpx.HTTPError, TypeError, ValueError, KeyError):
        raise HTTPException(403, "Identity could not be verified") from None
    identity = hmac.new(cfg[3].encode(), (cfg[0] + "\0" + sub).encode(), hashlib.sha256).hexdigest()
    _prune(_users)
    _users.pop(_hash(req.cookies.get("bl_account", "")), None)
    token = secrets.token_urlsafe(32)
    _users[_hash(token)] = time.monotonic() + 8 * 3600, identity
    res = RedirectResponse("/", status_code=303)
    res.delete_cookie("bl_flow", path="/account", secure=True, httponly=True, samesite="none")
    res.set_cookie("bl_account", token, max_age=28800, secure=True, httponly=True, samesite="lax")
    return res


@router.post("/logout")
async def sign_out(req: Request):
    if req.headers.get("x-baylabor-signout") != "1":
        raise HTTPException(403)
    _users.pop(_hash(req.cookies.get("bl_account", "")), None)
    res = RedirectResponse("/", status_code=303)
    res.delete_cookie("bl_account")
    return res
