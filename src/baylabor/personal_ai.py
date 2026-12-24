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
from .model_catalog import CATALOG, is_subscription_key

router = APIRouter(prefix="/api/v3/worker/personal", include_in_schema=False)
ALLOWED = frozenset("/api/v3/worker/" + route for route in (
    "consult", "consult-with-file", "paycheck-check", "paycheck-check/upload", "follow-up",
    "coach", "coach/turn", "coach/review", "career", "signing/check", "signing/cases",
    "signing/compare", "desk/project", "personal/disconnect",
))
LIFE = 1800
_box = Fernet(Fernet.generate_key())
# 4096-bit OAEP-SHA256 accommodates both a 96-byte model ID and a 223-byte key.
_private = rsa.generate_private_key(public_exponent=65537, key_size=4096)
_CIPHER_BYTES = _private.key_size // 8
_PACKET_LIMIT = 4 * ((_CIPHER_BYTES + 2) // 3)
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
    think: bool = False
    custom: bool = False
    execution_model: str = ""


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
    link = getattr(route, "link", None) if route else None
    if not link or link.expires <= time.monotonic() or _links.get(route.identity) is not link:
        if route:
            route.status = "expired"
        return None
    return {"provider": link.provider, "base_url": CATALOG[link.provider][0], "model": link.model,
            "api_key": _box.decrypt(link.sealed).decode(), "personal": True, "think": link.think,
            "custom": link.custom}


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


def valid_selection(provider, model, custom=False):
    """User-selected model names are JSON values only, never part of a URL."""
    if provider not in CATALOG or not isinstance(custom, bool):
        return False
    if not custom:
        return model in CATALOG[provider][1]
    return (isinstance(model, str) and 1 <= len(model) <= 96 and ".." not in model
            and not any(s.lower().startswith("sk-") for s in model.split("/"))
            and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*(?:/[A-Za-z0-9][A-Za-z0-9._:-]*)?", model)))


def _decode(raw):
    try:
        encrypted = base64.b64decode(raw, validate=True)
        if len(encrypted) != _CIPHER_BYTES:
            return None
        fields = json.loads(_private.decrypt(encrypted, _pad))
        if not isinstance(fields, list) or len(fields) not in (4, 5, 6):
            return None
        challenge, provider, model, secret = fields[:4]
        think = fields[4] if len(fields) >= 5 else False
        custom = fields[5] if len(fields) == 6 else False
        if not isinstance(think, bool) or (think and (provider != "deepseek" or custom)):
            return None
        if not all(isinstance(v, str) for v in (challenge, provider, model, secret)):
            return None
        if not valid_selection(provider, model, custom) or secret in model:
            return None
        if is_subscription_key(secret, provider) or not re.fullmatch(r"sk-[A-Za-z0-9._~-]{15,220}", secret):
            return None
        return challenge, dict(provider=provider, model=model, api_key=secret,
                               base_url=CATALOG[provider][0], personal=True, think=think,
                               custom=custom and model not in CATALOG[provider][1])
    except (TypeError, ValueError, RecursionError):
        return None


@router.post("/connect")
async def connect(req: Request):
    if not _allowed(req) or req.headers.get("content-type","").split(";")[0] != "text/plain":
        return failure("scope",403)
    data = bytearray()
    async for chunk in req.stream():
        if len(chunk)+len(data)>_PACKET_LIMIT:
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
    execution = req.headers.get("x-baylabor-executor","")
    if execution and not valid_selection(cfg["provider"], execution):
        return failure("invalid")
    from .llm_router import verify_personal
    checks = [cfg]
    if execution and execution != cfg["model"]:
        checks.append(dict(cfg,model=execution,think=False,custom=False))
    try:
        statuses = await asyncio.wait_for(asyncio.gather(
            *(asyncio.to_thread(verify_personal, item) for item in checks)), 15)
        status = next((s for s in statuses if s!="ok"),"ok")
    except TimeoutError:
        return failure("timeout", 504)
    if status != "ok":
        return failure(status, 422)
    handle = secrets.token_urlsafe(32)
    link = Connection(ops.owner.get(), time.monotonic()+LIFE, cfg["provider"], cfg["model"],
                      _box.encrypt(cfg["api_key"].encode()), cfg["think"], cfg["custom"], execution)
    _remember(_links, hashlib.sha256(handle.encode()).hexdigest(), link, LIFE)
    return {"handle":handle, "seconds":LIFE, "model":link.model, "think":link.think,
            "executor":execution or link.model}


@router.post("/disconnect")
async def disconnect():
    route = current.get()
    if route and route.link:
        _links.pop(route.identity, None)
    return {"ok": True}
