"""Browser sessions for the worker site and the separate operations console."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, SecretStr

from . import operations as ops, accounts, personal_ai
from .platform_settings import get_public_llm_config

router = APIRouter()
def _space_key():
    value = os.getenv("BAYLABOR_SPACE_SECRET", "").strip()
    return value.encode() if len(value) >= 32 else secrets.token_bytes(32)


_SIGN = _space_key()
_sessions = {}
_attempts = defaultdict(deque)
LIFE = 3600


def digest(value):
    return hmac.new(_SIGN, value.encode(), hashlib.sha256).hexdigest()


def secure(req):
    return req.url.scheme == "https" or bool(os.getenv("RENDER"))


def error(status, message):
    return JSONResponse({"detail": message}, status_code=status, headers={"Cache-Control": "no-store"})


def auth(req):
    now = time.monotonic()
    for key, (_, expiry) in list(_sessions.items()):
        if expiry <= now:
            del _sessions[key]
    return _sessions.get(digest(req.cookies.get("bl_staff", "")), ("", 0))[0]


def _feature(path):
    if path.endswith("/llm/test"):
        return "test"
    if path == "/api/v3/worker/personal/connect":
        return "personal_test"
    if path.startswith("/api/v3/worker/"):
        return {"consult": "consult", "consult-with-file": "document", "paycheck-check": "paycheck",
                "paycheck-check/upload": "paycheck", "coach": "coach", "coach/turn": "coach",
                "coach/review": "coach_review", "coach/audio": "coach_audio",
                "coach/transcribe": "coach_transcribe",
                "career": "career", "signing/check": "signing", "signing/compare": "signing",
                "signing/cases": "case_search"}.get(path[15:], "worker")
    return "legacy"


async def boundary(req, call_next):
    path = req.url.path.rstrip("/") or "/"
    cookie = req.cookies.get("bl_space", "")
    uid, _, sig = cookie.partition(".")
    fresh = not (len(uid) == 32 and sig.isascii() and hmac.compare_digest(sig, digest("space:" + uid)))
    if fresh:
        uid = secrets.token_hex(16)
    user = accounts.account(req)
    tokens = [(ops.owner, ops.owner.set(user or digest(uid))),
              (ops.network, ops.network.set(digest(req.client.host if req.client else "unknown"))),
              (ops.feature, ops.feature.set(_feature(path)))]
    personal = personal_ai.bind(req)
    tokens.append((personal_ai.current, personal_ai.current.set(personal)))
    legacy = path.startswith(("/api/v2/admin", "/api/v2/settings"))
    staff = legacy or path.startswith("/api/ops")
    try:
        if path.startswith("/api/v3/worker/") and req.headers.get("x-baylabor-space") not in (None, (user or "guest")[:16]):
            return error(409, "登录状态已改变，请刷新页面")
        if staff:
            role = auth(req)
            req.state.role = role
            write = req.method not in ("GET", "HEAD")
            # A custom header forces cross-site scripts through a preflight. No CORS allowed.
            if write and (req.headers.get("x-baylabor-admin") != "1" or
                          req.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none")):
                return error(403, "仅允许从管理页面操作")
            if path != "/api/ops/login":
                if not role:
                    return error(401, "请先登录")
                if role != "admin" and (legacy or path not in ("/api/ops/summary", "/api/ops/logout")):
                    await asyncio.to_thread(ops.audit, role, "permission_denied", "403")
                    return error(403, "仅管理员可以执行此操作")
            if legacy and write:
                await asyncio.to_thread(ops.audit, role, path if path in LEGACY_ACTIONS else "legacy", "started")
        res = await call_next(req)
        if personal:
            res.headers["X-BayLabor-AI"] = personal.status
        if staff and legacy and write:
            await asyncio.to_thread(ops.audit, role, path if path in LEGACY_ACTIONS else "legacy", res.status_code)
        if fresh and (path in ("/", "/guides", "/community") or (path.startswith("/api/") and not path.startswith("/api/public/"))):
            res.set_cookie("bl_space", uid + "." + digest("space:" + uid), httponly=True,
                           secure=secure(req), samesite="lax", max_age=86400)
        if staff or path.startswith("/account/") or path in ("/admin", "/", "/guides"):
            res.headers["Cache-Control"] = "no-store"
            res.headers["Referrer-Policy"] = "no-referrer"
        return res
    finally:
        for var, token in tokens:
            var.reset(token)


LEGACY_ACTIONS = {
    "/api/v2/admin/policy-updates/stage", "/api/v2/admin/policy-updates/approve",
    "/api/v2/admin/cases/ingest", "/api/v2/admin/feedback/triage",
    "/api/v2/settings/tenant", "/api/v2/settings/llm/test", "/api/v2/settings/webhook/test",
}


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["admin", "viewer"]
    password: SecretStr


@router.get("/admin", include_in_schema=False)
async def page():
    page = Path(__file__).with_name("admin.html").read_text(encoding="utf-8")
    return HTMLResponse(page.replace("__INBOX__", Path(__file__).with_name("inbox.js").read_text(encoding="utf-8")),
                        headers={"Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                 "style-src 'self' 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"})


@router.post("/api/ops/login")
async def login(req: Request, data: Login):
    now = time.monotonic()
    for tag in list(_attempts):
        if not _attempts[tag] or _attempts[tag][-1] < now - 300:
            del _attempts[tag]
    attempts = _attempts[ops.network.get()]
    while attempts and attempts[0] < now - 300:
        attempts.popleft()
    if len(attempts) >= 6:
        return error(429, "尝试次数过多，请五分钟后再试")
    attempts.append(now)
    secret = os.getenv("BAYLABOR_" + data.role.upper() + "_PASSWORD", "")
    if len(secret.strip()) < 16:
        await asyncio.to_thread(ops.audit, data.role, "login", "unconfigured")
        return error(503, "此角色尚未启用，请先在服务器配置至少 16 位的独立密码。")
    if not hmac.compare_digest(secret.encode(), data.password.get_secret_value().encode()):
        await asyncio.to_thread(ops.audit, data.role, "login", "denied")
        return error(401, "登录失败，请检查角色和密码")
    attempts.clear()
    await asyncio.to_thread(ops.audit, data.role, "login", "ok")
    token = secrets.token_urlsafe(32)
    _sessions.pop(digest(req.cookies.get("bl_staff", "")), None)
    _sessions[digest(token)] = (data.role, now + LIFE)
    res = JSONResponse({"role": data.role})
    res.set_cookie("bl_staff", token, max_age=LIFE, secure=secure(req), httponly=True,
                   samesite="strict", path="/api")
    return res


@router.post("/api/ops/logout")
async def logout(req: Request):
    _sessions.pop(digest(req.cookies.get("bl_staff", "")), None)
    await asyncio.to_thread(ops.audit, req.state.role, "logout", "ok")
    res = JSONResponse({"ok": True})
    res.delete_cookie("bl_staff", path="/api")
    return res


@router.get("/api/ops/training-feedback")
def training_feedback():
    from .learning_signals import summary as signals
    return {region: signals(region) for region in ("PRC", "HK", "UNSET")}


@router.get("/api/ops/summary")
def summary(req: Request):
    info = get_public_llm_config()
    return {"role": req.state.role,
            "gateway": {k: info[k] for k in ("provider", "api_key_configured", "fast_model", "flagship_model")},
            "storage_custom": bool(os.getenv("BAYLABOR_OPS_DB")),
            **ops.overview(info["provider"])}


@router.get("/api/public/guide")
def guide():
    with ops.ledger() as db:
        return {"sponsor": ops.limits(db, "").sponsor}


@router.post("/api/public/interest/{kind}")
def interest(kind: Literal["ad_view", "ad_click", "share"]):
    # Aggregate by day only. This is a demand signal, never an order or billable attribution.
    with ops.ledger(True) as db:
        if kind.startswith("ad_") and not ops.limits(db, "").sponsor:
            return {"recorded": False}
        db.execute("""INSERT INTO interest VALUES(?,?,1)
                      ON CONFLICT(day,kind) DO UPDATE SET visits=visits+1""", (ops.midnight(), kind))
    return {"recorded": True}


@router.put("/api/ops/policy")
def save(req: Request, data: ops.Limits):
    if any(x.lower().startswith(("sk-", "https:", "http:")) for x in (data.fast, data.flagship)):
        return error(422, "此处只能填写模型 ID")
    ops.configure(data, get_public_llm_config()["provider"], req.state.role)
    return {"ok": True}
