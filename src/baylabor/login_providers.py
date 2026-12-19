"""Provider adapters. No credentials, numbers or upstream responses in browser URLs or errors."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import http.client
import json
import os
import re
from urllib.parse import urlencode

import httpx
import jwt


def env(key: str) -> str:
    return os.getenv("BAYLABOR_" + key, "").strip()


def otp_regions(method: str) -> list[str]:
    # Only enabled destinations, with explicit mainland SMS approval.
    regions = ["+852"]
    if method == "phone" and env("VERIFY_CN_SMS") == "1":
        regions.append("+86")
    return regions


def methods() -> list[str]:
    enabled = {x.strip() for x in env("LOGIN_METHODS").split(",")}
    verify = (re.fullmatch("AC[0-9a-fA-F]{32}", env("TWILIO_ACCOUNT_SID"))
              and re.fullmatch("VA[0-9a-fA-F]{32}", env("TWILIO_VERIFY_SID"))
              and env("TWILIO_AUTH_TOKEN"))
    ready = {
        "google": env("GOOGLE_CLIENT_ID") and env("GOOGLE_CLIENT_SECRET"),
        "wechat": env("WECHAT_APP_ID") and env("WECHAT_APP_SECRET"),
        "phone": verify,
        "whatsapp": verify,
    }
    return [k for k, ok in ready.items() if ok and k in enabled]


def challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


def authorize(method: str, redirect: str, state: str, verifier: str, nonce: str) -> str:
    args = dict(redirect_uri=redirect, response_type="code", state=state)
    if method == "google":
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            **args, "client_id": env("GOOGLE_CLIENT_ID"), "scope": "openid", "nonce": nonce,
            "code_challenge": challenge(verifier), "code_challenge_method": "S256",
        })
    return "https://open.weixin.qq.com/connect/qrconnect?" + urlencode({
        **args, "appid": env("WECHAT_APP_ID"), "scope": "snsapi_login",
    }) + "#wechat_redirect"


async def google(redirect: str, code: str, verifier: str, nonce: str) -> str:
    client = env("GOOGLE_CLIENT_ID")
    async with httpx.AsyncClient(timeout=8, follow_redirects=False) as http:
        r = await http.post("https://oauth2.googleapis.com/token", data={
            "code": code, "redirect_uri": redirect, "grant_type": "authorization_code",
            "client_id": client, "client_secret": env("GOOGLE_CLIENT_SECRET"), "code_verifier": verifier,
        })
        token = r.raise_for_status().json()["id_token"]
        header = jwt.get_unverified_header(token)
        keys = await http.get("https://www.googleapis.com/oauth2/v3/certs")
        key_set = jwt.PyJWKSet.from_dict(keys.raise_for_status().json())
        key = key_set[header["kid"]]
        claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=client,
                            issuer=["https://accounts.google.com", "accounts.google.com"],
                            options={"require": ["iss", "sub", "aud", "exp", "iat", "nonce"]})
        if not hmac.compare_digest(claims["nonce"], nonce) or claims.get("azp", client) != client:
            raise ValueError()
        return claims["sub"]


def _wechat_exchange(code: str) -> str:
    # WeChat requires the secret as a query parameter. Keep this request out of httpx INFO logs.
    conn = http.client.HTTPSConnection("api.weixin.qq.com", timeout=8)
    try:
        query = urlencode({"appid": env("WECHAT_APP_ID"), "secret": env("WECHAT_APP_SECRET"),
                           "code": code, "grant_type": "authorization_code"})
        conn.request("GET", "/sns/oauth2/access_token?" + query)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError()
        data = json.loads(response.read(32768))
        if data.get("errcode") or not data.get("access_token"):
            raise ValueError()
        return data["openid"]
    finally:
        conn.close()


async def wechat(code: str) -> str:
    return await asyncio.to_thread(_wechat_exchange, code)


async def verify_request(endpoint: str, fields: dict) -> dict:
    sid = env("TWILIO_VERIFY_SID")
    url = f"https://verify.twilio.com/v2/Services/{sid}/{endpoint}"
    async with httpx.AsyncClient(timeout=8, follow_redirects=False) as http:
        r = await http.post(url, auth=(env("TWILIO_ACCOUNT_SID"), env("TWILIO_AUTH_TOKEN")), data=fields)
        result = r.raise_for_status().json()
        if result["service_sid"] != sid:
            raise ValueError()
        return result


async def send_otp(method: str, number: str) -> str:
    channel = "sms" if method == "phone" else "whatsapp"
    data = await verify_request("Verifications", {"To": number, "Channel": channel})
    if (data["status"] != "pending" or data["to"] != number or data["channel"] != channel
            or not re.fullmatch("VE[0-9a-fA-F]{32}", data["sid"])):
        raise ValueError()
    return data["sid"]


async def check_otp(sid: str, code: str) -> str | None:
    data = await verify_request("VerificationCheck", {"VerificationSid": sid, "Code": code})
    if data["sid"] != sid or data["status"] != "approved":
        return None
    return data["to"]
