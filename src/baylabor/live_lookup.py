"""Current public sources for a live turn. Only closed-vocabulary values may cross this boundary."""

import asyncio
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from mcp import Client
from mcp.server.mcpserver import MCPServer

from . import desk_research as desk
from . import public_search
from . import regional_knowledge as kb
from .desk_topics import TERMS
from .worker_mcp import Lookup

server = MCPServer("BayLabor-Current-Sources")
_pending = {}
_cache = {}


def select(m):
    if (
        not m.can_lookup
        or m.req.source_mode == "off"
        or m.region not in ("PRC", "HK")
        or m.intent not in ("worker", "sign", "departure", "paycheck")
    ):
        return
    if m.knowledge.get("reason") == "region" or re.search(
        r"不要联网|不联网|不要搜|不要查|别搜|別搜|不查|不用查|离线|離線|offline|do not search|don.t search|^(反馈|反饋|feedback)\s*[:：]",
        m.msg,
        re.IGNORECASE,
    ):
        return
    if m.local_response and not m.knowledge.get("topic"):
        return
    city = m.knowledge.get("city") or m.req.city or ""
    if (
        m.region == "HK"
        and city
        or kb.places(m.msg, m.region, city) != (m.region, city)
    ):
        return
    topic = m.knowledge.get("topic")
    if m.intent == "departure" and topic not in (
        "dismissal",
        "notice",
        "severance",
        "offset",
        "leave",
        "protected",
    ):
        if not re.search(
            "解除|辞退|替代|解雇|解僱|裁员|裁員|通知期|遣散|解約|辞职|离职|dismiss|terminat|redundan",
            m.msg,
            re.IGNORECASE,
        ):
            return
        topic = "notice" if m.region == "HK" else "dismissal"
    if topic not in TERMS:
        hit = [k for k in TERMS if desk.overlaps(m.msg, k)]
        if len(hit) != 1:
            return
        topic = hit[0]
    return Lookup(region=m.region, city=city, topic=topic)


def clock():
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


@server.tool()
async def live_public_sources(scope: Lookup, exa: bool = False) -> dict[str, Any]:
    """Check official pages and feeds. Optionally add keyless Exa using public preset terms only."""
    region, city, topic = scope.region, scope.city, scope.topic
    if region == "HK" and city:
        raise ValueError("region")
    out = {
        "region": region,
        "city": city,
        "topic": topic,
        "label": TERMS[topic][0],
        "at": clock(),
        "state": "unavailable",
        "items": [],
        "engine": "off",
        "feed": "unavailable",
        "paired": False,
    }
    key = (region, city, topic, exa)
    if key in _cache and _cache[key][0] > time.monotonic():
        return {**_cache[key][1], "cached": True}
    # Same public lookup, same event loop. Waiters hold neither case data
    # nor the leader's task, so cancelling one cannot interrupt the owner.
    marker = (asyncio.get_running_loop(), key)
    waiting = _pending.get(marker)
    if waiting is not None:
        try:
            async with asyncio.timeout(5.5 if exa else 3.2):
                await waiting.wait()
        except TimeoutError:
            return dict(out, state="busy")
        if key in _cache and _cache[key][0] > time.monotonic():
            return {**_cache[key][1], "cached": True}
        return dict(out, state="busy")
    if len(_pending) >= 6:
        return dict(out, state="busy")
    _pending[marker] = asyncio.Event()
    try:

        async def pages():
            query = desk.Query(region=region, city=city, query=TERMS[topic][0])
            if desk.prepare(query).get("topic") != topic:
                return {}
            return await desk.collect(query, 2.35)

        jobs = [asyncio.create_task(pages())]
        if exa and public_search.anonymous_exa():
            jobs.append(
                asyncio.create_task(
                    public_search.search("exa", region, city, "policy", topic)
                )
            )
        elif exa:
            out["engine"] = "disabled"
        try:
            done, _ = await asyncio.wait(jobs, timeout=5.4 if exa else 3.1)
        finally:
            for job in jobs:
                if not job.done():
                    job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
        results = [
            j.result() if j in done and not j.cancelled() and not j.exception() else {}
            for j in jobs
        ]
        data = results[0]
        rows = []
        if (
            data.get("region") == region
            and data.get("city") == city
            and data.get("topic") == topic
        ):
            out.update(
                # Keep unavailable pages separate from claims and model input.
                checks=[
                    {
                        k: row[k]
                        for k in (
                            "title",
                            "url",
                            "kind",
                            "state",
                            "at",
                            "via",
                            "excerpt",
                        )
                        if k in row
                    }
                    for row in data.get("rows", [])[:9]
                    if row.get("state") in ("unavailable", "unchecked", "match")
                ],
                failed=sum(
                    x.get("state") == "unavailable" for x in data.get("rows", [])
                ),
                feed=data.get("feed", "unavailable"),
                paired=data.get("paired", False),
                cached=bool(data.get("cached")),
            )
            rows = [
                r for r in data.get("rows", []) if r.get("state") in ("match", "title")
            ]
        if len(results) > 1:
            ext = results[1]
            out["engine"] = ext.get("state", "unavailable")
            if ext.get("cached"):
                out["cached"] = True
            rows += [dict(x, state="title", kind="exa") for x in ext.get("items", [])]
        unique = {}
        for x in rows:
            if x["url"] in unique:
                continue
            # Keep only plain text from already approved pages. Never use it in model messages.
            item = {
                k: x[k]
                for k in ("title", "url", "kind", "state", "at", "excerpt")
                if k in x
            }
            if x.get("state") == "title":
                item["publication"] = x.get("date", "")
            unique[x["url"]] = item
        matches = [r for r in unique.values() if r["state"] == "match"]
        titles = [r for r in unique.values() if r["state"] == "title"]
        out["items"] = matches[:4] + titles[:4]
        out["state"] = (
            "matched"
            if matches
            else "titles"
            if titles
            else "empty"
            if out["feed"] == "fresh" or out["engine"] == "ok"
            else "unavailable"
        )
        if len(_cache) > 200:
            _cache.clear()
        _cache[key] = (
            time.monotonic() + (60 if out["items"] and not out.get("failed") else 10),
            out,
        )
        return out
    finally:
        _pending.pop(marker).set()


async def fetch(scope, exa):
    try:
        async with asyncio.timeout(6.6), Client(server) as client:
            r = await client.call_tool(
                "live_public_sources", {"scope": scope.model_dump(), "exa": exa}
            )
            if r.is_error or not isinstance(r.structured_content, dict):
                raise ValueError("invalid")
            return r.structured_content
    except (
        TimeoutError,
        RuntimeError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        ExceptionGroup,
    ):
        return {
            "region": scope.region,
            "city": scope.city,
            "topic": scope.topic,
            "label": TERMS[scope.topic][0],
            "at": clock(),
            "state": "unavailable",
            "items": [],
            "engine": "unavailable" if exa else "off",
            "paired": False,
        }


def metadata(data):
    return {
        k: data.get(k) for k in ("state", "region", "city", "topic", "paired", "cached")
    }
