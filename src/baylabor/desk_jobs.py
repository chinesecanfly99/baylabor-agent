"""Anonymous public feed. No search strings, CVs or job applications go upstream."""

import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from typing import Literal

import httpx
from fastapi import APIRouter

router = APIRouter(prefix="/api/v3/worker/desk")
URL = "https://www.csb.gov.hk/datagovhk/gov-vacancies/gov-job-vacancies-{}.json"
DETAIL = "https://csboa2.csb.gov.hk/csboa/jve/JVE_003.action?jobid={}&languageType={}&mylang=1"
TZ = timezone(timedelta(hours=8))
_cache = {}
_inflight = set()


def parse(data, lang, now):
    parts = data["common"]
    stamp = next((p.get("timestamp") for p in parts if "timestamp" in p), "")
    age = now - datetime.fromisoformat(stamp)
    if not timedelta(hours=-1) <= age <= timedelta(days=3):
        raise ValueError("stale feed")
    jobs = {}
    for r in parts[0]["vacancies"]:
        key = str(r["jobid"])
        if not (key.isascii() and key.isdigit() and len(key) <= 9):
            continue
        try:
            published = datetime.fromisoformat(r["pubdate"])
            end = datetime.fromisoformat(r["enddate"]) if r.get("enddate") else None
            if published > now or (end and end < now):
                continue
        except (ValueError, TypeError):
            continue
        jobs[key] = {
            "id": key,
            "title": r["jobname"][:160],
            "org": r["deptnamejve"][:100],
            "published": r["pubdate"],
            "end": r.get("enddate") or "",
            "pay": (r.get("entrypay") or "")[:200],
            "url": DETAIL.format(key, "1" if lang == "en" else "2"),
        }
    return {
        "state": "ok",
        "as_of": stamp,
        "jobs": sorted(jobs.values(), key=lambda x: x["published"], reverse=True),
    }


@router.get("/hk-jobs")
async def vacancies(lang: Literal["en", "tc"] = "tc"):
    now = datetime.now(TZ).replace(tzinfo=None)
    if lang in _cache and _cache[lang][0] > time.monotonic():
        data = _cache[lang][1]
        return dict(
            data,
            jobs=[
                j
                for j in data["jobs"]
                if not j["end"] or datetime.fromisoformat(j["end"]) >= now
            ],
        )
    if lang in _inflight:
        return {"state": "busy", "jobs": []}
    _inflight.add(lang)
    try:
        async with (
            asyncio.timeout(5),
            httpx.AsyncClient(
                timeout=4, follow_redirects=False, trust_env=False
            ) as client,
        ):
            async with client.stream("GET", URL.format(lang)) as r:
                r.raise_for_status()
                raw = bytearray()
                async for part in r.aiter_bytes():
                    raw.extend(part)
                    if len(raw) > 3000000:
                        raise ValueError()
            data = parse(json.loads(raw), lang, now)
            _cache[lang] = time.monotonic() + 600, data
            return data
    except (
        TimeoutError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        httpx.HTTPError,
        OSError,
    ):
        return {"state": "unavailable", "jobs": []}
    finally:
        _inflight.discard(lang)
