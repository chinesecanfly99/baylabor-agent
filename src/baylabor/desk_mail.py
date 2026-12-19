"""Opt-in delegated mail. No credentials in JS, no stored mailbox or refresh tokens."""

import base64
import hashlib
import re
import secrets
import time
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import parseaddr
from typing import Literal
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from . import accounts, operations
from .login_providers import challenge, env

router = APIRouter(prefix="/api/v3/worker/desk/mail")
MS = "https://login.microsoftonline.com/common/oauth2/v2.0"
GRAPH = "https://graph.microsoft.com/v1.0/me"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
AUTH = {
    "gmail": (
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "https://www.googleapis.com/oauth2/v2/userinfo",
        "email https://www.googleapis.com/auth/gmail.send",
        "https://www.googleapis.com/auth/gmail.readonly",
    ),
    "outlook": (
        MS + "/authorize",
        MS + "/token",
        GRAPH + "?$select=mail,userPrincipalName",
        "User.Read Mail.Send",
        "Mail.Read",
    ),
}
_flows, _sessions = {}, {}
EMAIL = r"[A-Za-z0-9_+.-]{1,64}@[A-Za-z0-9.-]{1,180}\.[a-zA-Z]{2,32}"


def available():
    allowed = env("MAIL_PROVIDERS").split(",")
    return [
        p
        for p in AUTH
        if accounts.public_origin()
        and p in allowed
        and env(p.upper() + "_CLIENT_ID")
        and env(p.upper() + "_CLIENT_SECRET")
    ]


class Session(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case: str = Field(min_length=1, max_length=80)
    tab: str = Field(pattern="^[a-f0-9]{32}$")


class Connect(Session):
    provider: Literal["gmail", "outlook"]
    track: bool = False


class Message(Session):
    to: str = Field(pattern="^" + EMAIL + "$")
    subject: str = Field(min_length=1, max_length=140, pattern=r"^[^\r\n\x00-\x1f]+$")
    body: str = Field(min_length=1, max_length=12000)
    name: str = Field(default="", max_length=140, pattern=r"^[^\r\n\x00-\x1f/\\]*$")
    attachment: str = Field(default="", max_length=4200000)
    confirmation: str = Field(default="", max_length=100)


def key(req, data):
    if (
        req.headers.get("origin") != accounts.public_origin()
        or not accounts.public_origin()
        or req.headers.get("x-baylabor-mail") != "1"
    ):
        raise HTTPException(403)
    for mapping in (_flows, _sessions):
        for k, v in list(mapping.items()):
            if v["end"] <= time.monotonic():
                mapping.pop(k, None)
    return operations.owner.get(), data.case, data.tab


def callback(p):
    return accounts.public_origin() + "/api/v3/worker/desk/mail/callback/" + p


@router.post("/start")
async def start(data: Connect, request: Request):
    k = key(request, data)
    p = data.provider
    if p not in available() or len(_flows) >= 500:
        raise HTTPException(403)
    _sessions.pop(k, None)
    for token in [t for t, f in _flows.items() if f["key"] == k]:
        _flows.pop(token)
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    _flows[state] = {
        "key": k,
        "provider": p,
        "end": time.monotonic() + 300,
        "verifier": verifier,
        "track": data.track,
    }
    auth, _, _, scope, read = AUTH[p]
    return {
        "url": auth
        + "?"
        + urlencode(
            {
                "client_id": env(p.upper() + "_CLIENT_ID"),
                "redirect_uri": callback(p),
                "response_type": "code",
                "scope": scope + (" " + read if data.track else ""),
                "state": state,
                "code_challenge": challenge(verifier),
                "code_challenge_method": "S256",
                "prompt": "select_account",
            }
        )
    }


@router.get("/callback/{p}", include_in_schema=False)
async def finish(p: str, state: str = "", code: str = ""):
    flow = _flows.get(state)
    if not (
        flow
        and flow["end"] > time.monotonic()
        and flow["key"][0] == operations.owner.get()
        and not flow.get("consuming")
        and flow["provider"] == p
        and p in available()
        and code
    ):
        raise HTTPException(403, "authorization")
    flow["consuming"] = True
    _, endpoint, profile, _, _ = AUTH[p]
    try:
        async with httpx.AsyncClient(
            follow_redirects=False, trust_env=False, timeout=10
        ) as client:
            r = await client.post(
                endpoint,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": callback(p),
                    "code_verifier": flow["verifier"],
                    "client_id": env(p.upper() + "_CLIENT_ID"),
                    "client_secret": env(p.upper() + "_CLIENT_SECRET"),
                },
            )
            grant = r.raise_for_status().json()
            token = grant["access_token"]
            ttl = min(int(grant["expires_in"]) - 30, 1800)
            res = await client.get(
                profile, headers={"Authorization": "Bearer " + token}
            )
            user = res.raise_for_status().json()
            address = (
                user.get("email")
                if p == "gmail"
                else user.get("mail") or user.get("userPrincipalName")
            )
            if not re.fullmatch(EMAIL, address or "") or ttl <= 0:
                raise ValueError()
    except (KeyError, ValueError, TypeError, httpx.HTTPError):
        _flows.pop(state, None)
        raise HTTPException(502, "authorization") from None
    if (
        _flows.pop(state, None) is not flow
        or flow["end"] <= time.monotonic()
        or p not in available()
    ):
        raise HTTPException(403, "cancelled")
    k = flow["key"]
    serial = secrets.token_hex(12)
    _sessions[k] = {
        "serial": serial,
        "provider": p,
        "token": token,
        "address": address,
        "track": flow["track"],
        "end": time.monotonic() + ttl,
    }

    def expire():
        if _sessions.get(k, {}).get("serial") == serial:
            _sessions.pop(k, None)

    import asyncio

    asyncio.get_running_loop().call_later(ttl, expire)
    return HTMLResponse(
        '<meta charset="utf-8">邮箱已连接，可关闭此页。Mailbox connected.<script>window.close()</script>'
    )


def current(request, data):
    s = _sessions.get(key(request, data))
    if not s or s["provider"] not in available():
        raise HTTPException(403, "disconnected")
    return s


@router.post("/status")
async def status(data: Session, request: Request):
    s = _sessions.get(key(request, data))
    return (
        {k: s[k] for k in ("address", "track", "provider")}
        if s and s["provider"] in available()
        else {}
    )


@router.post("/disconnect")
async def disconnect(data: Session, request: Request):
    k = key(request, data)
    _sessions.pop(k, None)
    for token in [t for t, f in _flows.items() if f["key"] == k]:
        _flows.pop(token)
    return {}


def message(data, s, tag):
    if (
        not data.body.strip()
        or not data.subject.strip()
        or re.search(r"[\u202a-\u202e\u2066-\u2069]", data.name + data.subject)
    ):
        raise HTTPException(422, "message")
    m = EmailMessage(policy=SMTP)
    m["From"], m["To"] = s["address"], data.to
    m["Subject"] = data.subject + tag
    m.set_content(data.body)
    if data.name or data.attachment:
        try:
            raw = base64.b64decode(data.attachment, validate=True)
            if not (
                raw.startswith(b"%PDF-")
                and data.name.lower().endswith(".pdf")
                and len(raw) <= 3145728
            ):
                raise ValueError()
        except ValueError:
            raise HTTPException(422, "pdf") from None
        m.add_attachment(raw, maintype="application", subtype="pdf", filename=data.name)
    return m.as_bytes()


@router.post("/send")
async def send(data: Message, request: Request):
    s = current(request, data)
    digest = hashlib.sha256(
        data.model_dump_json(exclude={"confirmation"}).encode()
    ).digest()
    if not data.confirmation:
        tag = " [BL-" + secrets.token_hex(6) + "]" if s["track"] else ""
        message(data, s, tag)
        ticket = secrets.token_urlsafe(32)
        s["preview"] = ticket, digest, tag, time.monotonic() + 120
        return {
            "confirmation": ticket,
            "subject": data.subject + tag,
            "sender": s["address"],
        }
    preview = s.pop("preview", None)
    if (
        not preview
        or not secrets.compare_digest(data.confirmation.encode(), preview[0].encode())
        or digest != preview[1]
        or time.monotonic() >= preview[3]
    ):
        raise HTTPException(409, "preview")
    raw = message(data, s, preview[2])
    headers = {"Authorization": "Bearer " + s["token"]}
    try:
        async with httpx.AsyncClient(
            follow_redirects=False, trust_env=False, timeout=18, headers=headers
        ) as client:
            if s["provider"] == "gmail":
                r = await client.post(
                    GMAIL + "/messages/send",
                    json={"raw": base64.urlsafe_b64encode(raw).decode()},
                )
                thread = r.raise_for_status().json()["threadId"]
                if not re.fullmatch(r"[A-Za-z0-9_-]+", thread):
                    raise ValueError()
            else:
                r = await client.post(
                    GRAPH + "/sendMail",
                    content=base64.b64encode(raw),
                    headers={"Content-Type": "text/plain"},
                )
                r.raise_for_status()
                thread = preview[2].strip()
    except (httpx.HTTPError, TypeError, KeyError, ValueError):
        raise HTTPException(502, "check_sent_folder") from None
    if s["track"]:
        s.update(thread=thread, recipient=data.to.lower(), last=0)
    return {"accepted": True}


def plain_part(part):
    if part.get("filename"):
        return ""
    if part.get("mimeType") == "text/plain":
        raw = part.get("body", {}).get("data", "")
        return base64.urlsafe_b64decode(raw + "==").decode("utf-8", "replace")[:5000]
    return next((body for x in part.get("parts", []) if (body := plain_part(x))), "")


@router.post("/replies")
async def replies(data: Session, request: Request):
    s = current(request, data)
    if not s.get("thread") or not s["track"]:
        raise HTTPException(403)
    if s["last"] and time.monotonic() - s["last"] < 45:
        raise HTTPException(429)
    s["last"] = time.monotonic()
    thread, recipient = s["thread"], s["recipient"]

    def found(row, text):
        if (
            current(request, data) is not s
            or thread != s["thread"]
            or recipient != s["recipient"]
        ):
            raise HTTPException(409, "changed")
        return {"id": row["id"], "text": text}

    try:
        async with httpx.AsyncClient(
            follow_redirects=False,
            trust_env=False,
            timeout=12,
            headers={"Authorization": "Bearer " + s["token"]},
        ) as client:
            if s["provider"] == "gmail":
                r = await client.get(
                    GMAIL + "/threads/" + s["thread"], params={"format": "full"}
                )
                for row in reversed(r.raise_for_status().json()["messages"]):
                    part = row["payload"]
                    sender = next(
                        (
                            h["value"]
                            for h in part["headers"]
                            if h["name"].lower() == "from"
                        ),
                        "",
                    )
                    if parseaddr(sender)[
                        1
                    ].lower() == recipient and "SENT" not in row.get("labelIds", []):
                        return found(row, plain_part(part))
            else:
                r = await client.get(
                    GRAPH + "/mailFolders/inbox/messages",
                    params={
                        "$filter": "contains(subject,'" + s["thread"] + "')",
                        "$select": "id,receivedDateTime,from,body,subject",
                        "$top": 30,
                    },
                    headers={"Prefer": 'outlook.body-content-type="text"'},
                )
                for row in sorted(
                    r.raise_for_status().json()["value"],
                    key=lambda m: m["receivedDateTime"],
                    reverse=True,
                ):
                    if (
                        thread in row["subject"]
                        and row["from"]["emailAddress"]["address"].lower() == recipient
                    ):
                        return found(row, row["body"]["content"][:5000])
    except (httpx.HTTPError, ValueError, TypeError, KeyError, RecursionError):
        raise HTTPException(502, "check_mailbox") from None
    return {}
