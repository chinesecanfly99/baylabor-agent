"""Personal AI connections. No persistence, no arbitrary endpoints, no key readback."""
from __future__ import annotations

import asyncio
import base64
from contextvars import ContextVar
from dataclasses import dataclass
import hashlib
import json
import os
import re
import secrets
import time

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import operations as ops

router = APIRouter(prefix="/api/v3/worker/personal", include_in_schema=False)
# Fixed destinations independent of admin configuration, environment variables or client URLs.
CATALOG = {
    "qianwen": ("https://maas.qianwenaiapi.com/compatible-mode/v1",
                ("qwen3.8-flash", "qwen3.8-max", "qwen4-max")),
    "qwen": ("https://dashscope.aliyuncs.com/compatible-mode/v1", ("qwen-flash", "qwen-plus")),
    "deepseek": ("https://api.deepseek.com", ("deepseek-flash", "deepseek-v4-pro")),
}
ALLOWED = frozenset("/api/v3/worker/" + route for route in (
    "consult", "consult-with-file", "paycheck-check", "paycheck-check/upload", "follow-up",
    "coach", "coach/turn", "coach/review", "career", "signing/check", "signing/cases",
    "personal/disconnect",
))
LIFE = 1800
_box = Fernet(Fernet.generate_key())
_private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
_public = base64.b64encode(_private.public_key().public_bytes(
    serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
_pad = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


@dataclass(frozen=True, repr=False)
class Connection:
    owner: str
    expires: float
    provider: str
    model: str
    sealed: bytes


@dataclass(repr=False)
class Route:
    identity: str
    link: Connection | None
    status: str = "ready"


# Modified only on the ASGI loop. Workers can read their immutable connection via ContextVar.
_links: dict[str, Connection] = {}
_challenges: dict[str, tuple[str, float]] = {}
current: ContextVar[Route | None] = ContextVar("personal_ai", default=None)


def _allowed(req: Request):
    return (req.headers.get("x-baylabor-space") and
            req.headers.get("sec-fetch-site", "same-origin") in ("same-origin", "none") and
            (req.url.scheme == "https" or req.url.hostname in ("localhost", "127.0.0.1", "::1", "testserver")
             or bool(os.getenv("RENDER"))))


def _remember(registry, key, value, lifetime):
    registry[key] = value
    asyncio.get_running_loop().call_later(lifetime, registry.pop, key, None)


def bind(req: Request):
    handle = req.headers.get("x-baylabor-model")
    if handle is None:
        return None
    route = Route("", None, "expired")
    if (req.method == "POST" and req.url.path in ALLOWED and _allowed(req)
            and re.fullmatch(r"[a-zA-Z0-9_-]{43}", handle)):
        identity = hashlib.sha256(handle.encode()).hexdigest()
        link = _links.get(identity)
        if link and link.owner == ops.owner.get() and link.expires > time.monotonic():
            route = Route(identity, link)
    return route


def config():
    route = current.get()
    link = route.link if route else None
    if not link or link.expires <= time.monotonic() or _links.get(route.identity) is not link:
        if route:
            route.status = "expired"
        return None
    return {"provider": link.provider, "base_url": CATALOG[link.provider][0], "model": link.model,
            "api_key": _box.decrypt(link.sealed).decode(), "personal": True}


def failure(detail, code=400):
    return JSONResponse({"detail": detail}, status_code=code, headers={"Cache-Control": "no-store"})


@router.get("/start")
async def start(req: Request):
    if not _allowed(req):
        return failure("scope", 403)
    if len(_challenges) >= 4096:
        return failure("busy", 429)
    challenge = secrets.token_urlsafe(24)
    _remember(_challenges, challenge, (ops.owner.get(), time.monotonic()+120), 120)
    return {"challenge": challenge, "public": _public}


def _decode(raw):
    try:
        encrypted = base64.b64decode(raw, validate=True)
        if len(encrypted) != 384:
            return None
        challenge, provider, model, secret = json.loads(_private.decrypt(encrypted, _pad))
        if not all(isinstance(v, str) for v in (challenge, provider, model, secret)):
            return None
        if provider not in CATALOG or model not in CATALOG[provider][1]:
            return None
        if not re.fullmatch(r"sk-[A-Za-z0-9._~-]{15,220}", secret):
            return None
        return challenge, dict(provider=provider, model=model, api_key=secret,
                               base_url=CATALOG[provider][0], personal=True)
    except (TypeError, ValueError, RecursionError):
        return None


@router.post("/connect")
async def connect(req: Request):
    if not _allowed(req) or req.headers.get("content-type","").split(";")[0] != "text/plain":
        return failure("scope",403)
    data = bytearray()
    async for chunk in req.stream():
        if len(chunk)+len(data)>512:
            return failure("invalid")
        data.extend(chunk)
    decoded = await asyncio.to_thread(_decode, bytes(data))
    if not decoded:
        return failure("invalid")
    challenge, cfg = decoded
    target = _challenges.pop(challenge, None)
    if not target or target[0] != ops.owner.get() or target[1] < time.monotonic():
        return failure("scope",403)
    if len(_links)>=2048 or sum(v.owner==ops.owner.get() for v in _links.values())>=5:
        return failure("busy",429)
    from .llm_router import verify_personal
    try:
        status = await asyncio.wait_for(asyncio.to_thread(verify_personal, cfg), 8)
    except TimeoutError:
        return failure("timeout", 504)
    if status != "ok":
        return failure(status, 422)
    handle = secrets.token_urlsafe(32)
    link = Connection(ops.owner.get(), time.monotonic()+LIFE, cfg["provider"], cfg["model"],
                      _box.encrypt(cfg["api_key"].encode()))
    _remember(_links, hashlib.sha256(handle.encode()).hexdigest(), link, LIFE)
    return {"handle":handle, "seconds":LIFE, "model":link.model}


@router.post("/disconnect")
async def disconnect():
    route = current.get()
    if route and route.link:
        _links.pop(route.identity, None)
    return {"ok": True}
