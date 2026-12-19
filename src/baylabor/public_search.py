"""One public-query permission boundary. Never accept a remote URL, arbitrary query or remote action."""

import asyncio
import json
import os
import re
import time
from urllib.parse import urlsplit

import httpx

from . import regional_knowledge as kb
from .desk_topics import TERMS

EXA = "https://mcp.exa.ai/mcp"
TAVILY = "https://mcp.tavily.com/mcp/"
BRAVE = "https://api.search.brave.com/res/v1/web/search"
TRACKS = {
    "tech": (
        "软件开发",
        "資訊科技",
        "software",
        "資訊",
        "程序",
        "信息技术",
        "系統",
        "IT officer",
        "developer",
    ),
    "operations": (
        "运营",
        "營運",
        "operations",
        "管理",
        "行政",
        "文員",
        "文书",
        "clerk",
        "行政助理",
    ),
    "sales": ("销售", "銷售", "商务", "客户", "客戶", "市場", "市场", "sales"),
    "finance": ("财务", "財務", "会计", "會計", "審計", "account", "finance"),
    "design": ("设计", "設計", "design", "創意", "美術"),
    "education": ("教师", "教師", "教育", "教學", "教育", "teacher", "education"),
    "medical": ("医疗", "醫療", "護士", "护士", "护理", "醫生", "health", "nurse"),
    "engineering": ("工程师", "工程師", "技术员", "技術員", "機械", "engineer", "工程"),
}
EMPLOYER_HOSTS = {
    "HK": (
        "www.cr.gov.hk",
        "www.labour.gov.hk",
        "www.info.gov.hk",
        "www.judiciary.hk",
        "www.hkexnews.hk",
    ),
    "PRC": (
        "www.gsxt.gov.cn",
        "www.creditchina.gov.cn",
        "www.court.gov.cn",
        "www.samr.gov.cn",
        "www.gov.cn",
    ),
}
CAREER_HOSTS = {
    "HK": (
        "www.csb.gov.hk",
        "www.jobs.gov.hk",
        "www.censtatd.gov.hk",
        "csboa2.csb.gov.hk",
        "www.info.gov.hk",
    ),
    "PRC": (
        "www.jobonline.cn",
        "www.mohrss.gov.cn",
        "www.stats.gov.cn",
        "www.jobchina.gov.cn",
    ),
}
_CACHE = {}
_PENDING = set()
_RETRY_AFTER = {}


def anonymous_exa():
    return "exa" in providers() and not os.getenv("BAYLABOR_EXA_API_KEY", "").strip()


def providers():
    available = []
    if os.getenv("BAYLABOR_EXA_MCP", "1") == "1":
        available.append("exa")
    if os.getenv("BAYLABOR_TAVILY_API_KEY", "").strip():
        available.append("tavily")
    if os.getenv("BAYLABOR_BRAVE_API_KEY", "").strip():
        available.append("brave")
    if os.getenv("BAYLABOR_DEEPSEEK_SEARCH_KEY", "").strip():
        available.append("deepseek")
    return available


def valid_company(company, region):
    return bool(
        re.fullmatch(
            r"[\u3400-\u9fffA-Za-z0-9（）() .&-]{2,65}(?:公司|集團|集团|Limited|Ltd\.?)",
            company,
            re.IGNORECASE,
        )
        and not re.search(
            r"\d{6}|sk-|secret|token|api.key|工资|薪酬|@|工资单", company, re.IGNORECASE
        )
        and not (region == "HK" and any(c in company for c in kb.CITIES))
    )


def scope(region, city, kind, value):
    if region not in ("PRC", "HK") or (
        city and (city not in kb.CITIES or region == "HK")
    ):
        raise ValueError("region")
    area = "香港" if region == "HK" else city or "内地"
    regional = [k for k, v in kb.HOSTS[region].items() if city and v == city]
    if kind == "policy" and value in TERMS:
        hosts = [k for k, v in kb.HOSTS[region].items() if not v or v == city]
        query = area + " " + TERMS[value][0] + " 劳动 案例 政策"
        preferred = "labour.gov.hk" if region == "HK" else "court.gov.cn"
    elif kind == "employer" and valid_company(value, region):
        hosts = [*EMPLOYER_HOSTS[region], *regional]
        query = f'"{value}" 登记 公告 劳动'
        preferred = "gov.hk" if region == "HK" else "gov.cn"
    elif kind == "jobs" and value in TRACKS:
        hosts = [*CAREER_HOSTS[region], *regional]
        query = area + " " + TRACKS[value][region == "HK"] + " 招聘 职位 薪酬"
        preferred = (
            "gov.hk" if region == "HK" else (regional[0] if regional else "gov.cn")
        )
    else:
        raise ValueError("scope")
    return query, hosts, preferred


async def bounded(r, limit=340000):
    r.raise_for_status()
    buf = bytearray()
    async for block in r.aiter_bytes(chunk_size=16384):
        buf.extend(block)
        if len(buf) > limit:
            raise ValueError("limit")
    return buf.decode("utf-8")


async def mcp(c, engine, q, hosts):
    url = EXA if engine == "exa" else TAVILY
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    if engine == "tavily":
        headers["Authorization"] = "Bearer " + os.environ["BAYLABOR_TAVILY_API_KEY"]
    elif os.getenv("BAYLABOR_EXA_API_KEY"):
        headers["x-api-key"] = os.environ["BAYLABOR_EXA_API_KEY"]

    async def rpc(i, name, args):
        msg = {"jsonrpc": "2.0", "method": name, "params": args}
        if i:
            msg["id"] = i
        async with c.stream("POST", url, json=msg, headers=headers) as r:
            r.raise_for_status()
            if not i:
                return None
            session = r.headers.get("mcp-session-id")
            if i == 1 and session:
                if not re.fullmatch(r"[\x21-\x7e]{1,200}", session):
                    raise ValueError("invalid session")
                headers["Mcp-Session-Id"] = session
            typ = r.headers.get("content-type", "").split(";")[0].strip()
            if typ not in ("application/json", "text/event-stream"):
                raise ValueError("type")
            raw = await bounded(r)
            frames = (
                [raw]
                if typ == "application/json"
                else [l[5:] for l in raw.splitlines() if l.startswith("data:")]
            )
            for frame in frames:
                x = json.loads(frame)
                if (
                    x.get("jsonrpc") == "2.0"
                    and x.get("id") == i
                    and "method" not in x
                    and not x.get("error")
                ):
                    return x["result"]
            raise ValueError("protocol")

    response = await rpc(
        1,
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "BayLaborPublicSearch", "version": "1"},
        },
    )
    if response["protocolVersion"] not in {"2025-03-26", "2025-06-18", "2025-11-25"}:
        raise ValueError("version")
    headers["MCP-Protocol-Version"] = response["protocolVersion"]
    await rpc(None, "notifications/initialized", {})
    directory = await rpc(2, "tools/list", {})
    permitted = (
        ("web_search_exa",) if engine == "exa" else ("tavily_search", "tavily-search")
    )
    name = next(
        x["name"]
        for x in directory["tools"]
        if x["name"] in permitted and "query" in x["inputSchema"]["properties"]
    )
    params = (
        {"query": q, "numResults": 6}
        if engine == "exa"
        else {
            "query": q,
            "max_results": 5,
            "search_depth": "basic",
            "include_domains": hosts,
        }
    )
    result = await rpc(3, "tools/call", {"name": name, "arguments": params})
    if result.get("isError"):
        # Translate an upstream tool error to a fixed category, never echo its text.
        if re.search(
            r"rate.limit|too many requests|quota exceeded",
            str(result.get("content", ""))[:1200],
            re.IGNORECASE,
        ):
            raise RateLimit()
        raise ValueError("tool")
    rows = []
    for item in result.get("content", [])[:10]:
        if item.get("type") != "text":
            continue
        s = item["text"]
        if s.lstrip().startswith(("{", "[")):
            value = json.loads(s)
            rows.extend(value.get("results", []) if isinstance(value, dict) else value)
        else:
            rows.extend(
                {"title": m[0].strip(), "url": m[1].strip()}
                for m in re.findall(
                    r"(?mi)^Title:[ \t]*([^\n]+)\r?\nURL:[ \t]*(https://[^\s]+)", s
                )
            )
    return rows


def vetted(row, hosts, region, city, kind, value):
    if not isinstance(row, dict):
        return None
    url, title = row.get("url"), row.get("title")
    if (
        not isinstance(title, str)
        or not isinstance(url, str)
        or len(url) > 460
        or not 3 <= len(title) <= 160
    ):
        return None
    if re.search(r"[<>\\\x00-\x1f\u202a-\u202e\u2066-\u2069]", title + url):
        return None
    try:
        u = urlsplit(url)
    except ValueError:
        return None
    if (
        u.scheme != "https"
        or u.netloc not in hosts
        or u.query
        or u.fragment
        or u.path.startswith("//")
        or not u.path.lower().endswith((".pdf", ".htm", ".html", ".shtml"))
    ):
        return None
    if kb.places(title, region, city) != (region, city):
        return None
    if kind == "employer" and value.casefold() not in title.casefold():
        return None
    if kind == "jobs" and not any(w.lower() in title.lower() for w in TRACKS[value]):
        return None
    if kind == "policy":
        from .desk_research import overlaps

        if not overlaps(title, value):
            return None
    return {"url": url, "title": title}


class RateLimit(ValueError):
    pass


async def search(engine, region, city, kind, value):
    if engine not in providers():
        return {"state": "disabled", "items": []}
    query, hosts, domain = scope(region, city, kind, value)
    key = engine, region, city, kind, value
    private = kind == "employer"
    if not private and key in _CACHE and _CACHE[key][0] > time.monotonic():
        return {**_CACHE[key][1], "cached": True}
    if _RETRY_AFTER.get(engine, 0) > time.monotonic():
        return {"state": "unavailable", "reason": "rate_limit", "items": []}
    if key in _PENDING or len(_PENDING) >= 6:
        return {"state": "busy", "items": []}
    _PENDING.add(key)
    out = {"state": "unavailable", "items": []}
    try:
        async with (
            asyncio.timeout(6.5),
            httpx.AsyncClient(timeout=4, trust_env=False, follow_redirects=False) as c,
        ):
            if engine == "deepseek":
                async with c.stream(
                    "POST",
                    "https://api.deepseek.com/v1/tools/search",
                    json={
                        "query": f"{query} site:{domain}",
                        "count": 6,
                        "need_content": False,
                    },
                    headers={
                        "Authorization": "Bearer "
                        + os.environ["BAYLABOR_DEEPSEEK_SEARCH_KEY"]
                    },
                ) as r:
                    rows = json.loads(await bounded(r))["results"]
            elif engine == "brave":
                async with c.stream(
                    "GET",
                    BRAVE,
                    params={"q": f"{query} site:{domain}", "count": 6},
                    headers={
                        "X-Subscription-Token": os.environ["BAYLABOR_BRAVE_API_KEY"],
                        "Accept": "application/json",
                    },
                ) as r:
                    rows = json.loads(await bounded(r))["web"]["results"]
            else:
                rows = await mcp(c, engine, f"{query} site:{domain}", hosts)
            seen = set()
            hits = []
            for row in rows[:12]:
                hit = vetted(row, hosts, region, city, kind, value)
                if hit and hit["url"] not in seen:
                    seen.add(hit["url"])
                    hits.append(hit)
            out = {"state": "ok", "items": hits}
    except RateLimit:
        out["reason"] = "rate_limit"
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        out["reason"] = {401: "auth", 403: "denied", 429: "rate_limit"}.get(
            status, "upstream"
        )
        if status == 429:
            delay = exc.response.headers.get("retry-after", "")
            _RETRY_AFTER[engine] = time.monotonic() + (
                max(1, min(3600, int(delay)))
                if re.fullmatch(r"[0-9]{1,6}", delay)
                else 60
            )
    except (httpx.TimeoutException, TimeoutError):
        out["reason"] = "timeout"
    except (httpx.HTTPError, OSError):
        out["reason"] = "network"
    except (
        ValueError,
        RuntimeError,
        AttributeError,
        KeyError,
        TypeError,
        IndexError,
        RecursionError,
    ):
        out["reason"] = "response"
    finally:
        _PENDING.discard(key)
    if (
        out.get("reason") == "rate_limit"
        and _RETRY_AFTER.get(engine, 0) <= time.monotonic()
    ):
        _RETRY_AFTER[engine] = time.monotonic() + 60
    if not private:
        if len(_CACHE) > 192:
            _CACHE.clear()
        _CACHE[key] = time.monotonic() + (120 if out["state"] == "ok" else 15), out
    return out
