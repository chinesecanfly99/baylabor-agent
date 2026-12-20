"""Cross-check topic coverage against public records without disclosing user queries to external sites."""

import asyncio
import json
import re
import time
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException
from lxml import html
from pydantic import BaseModel, Field

from . import regional_knowledge as kb
from . import signing, work_news
from .desk_topics import TERMS
from .login_providers import env

router = APIRouter(prefix="/api/v3/worker/desk")
# The first term is the only text that can leave for court search.
_CACHE = {}
_briefs = {}
# Additional official pages for known gaps. Exact URLs only, never user input.
_CONTRACT = "https://www.gjxfj.gov.cn/2012-12/28/c_139960029.htm"
_HOURS = "https://www.court.gov.cn/zixun/xiangqing/319161.html"
_HK_HOURS = "https://www.labour.gov.hk/tc/faq/cap57b_whole.htm"
_HOLIDAY = "https://xzfg.moj.gov.cn/front/law/detail?LawID=208"
_SUPPLEMENTS = {
    ("PRC", "wages"): [
        (_CONTRACT, "劳动合同法 · 国家信访局转载", "law"),
        (_HOURS, "最高人民法院 · 超时加班争议典型案例", "case"),
    ],
    ("PRC", "overtime"): [
        (_HOURS, "人社部、最高人民法院 · 超时加班争议典型案例", "case"),
        (_CONTRACT, "劳动合同法 · 国家信访局转载", "law"),
    ],
    ("PRC", "leave"): [(_HOLIDAY, "国家行政法规库 · 职工带薪年休假条例", "law")],
    ("HK", "overtime"): [(_HK_HOURS, "勞工處 · 僱傭條例常見問題", "guide")],
}


class Query(BaseModel):
    region: Literal["HK", "PRC"]
    city: str = Field(default="", max_length=12)
    query: str = Field(min_length=2, max_length=800)
    extend: bool = False


def norm(text):
    return kb.normalize(text).translate(
        str.maketrans("強積費對連續約僱傭關係雇產終", "强积费对连续约雇佣关系雇产终")
    )


def overlaps(text, topic):
    s = norm(text)
    return [w for w in TERMS[topic] if norm(w) in s]


# Only the same in-flight, public URL can share bytes. The text is scored
# separately per topic. The last waiter owns cancellation, never a later run.
_reads = {}


async def _download(url):
    async with (
        httpx.AsyncClient(timeout=4, trust_env=False, follow_redirects=False) as client,
        client.stream("GET", url) as r,
    ):
        r.raise_for_status()
        raw = bytearray()
        async for part in r.aiter_bytes():
            raw.extend(part)
            if len(raw) > 2_500_000:
                raise ValueError()
    return bytes(raw)


async def _read(url):
    key = (asyncio.get_running_loop(), url)
    if key not in _reads:
        _reads[key] = [asyncio.create_task(_download(url)), 0]
    entry = _reads[key]
    entry[1] += 1
    try:
        return await asyncio.shield(entry[0])
    finally:
        entry[1] -= 1
        if not entry[1]:
            _reads.pop(key, None)
            entry[0].cancel()
            await asyncio.gather(entry[0], return_exceptions=True)


# Navigation hints only. A different publication must not inherit these anchors.
_SAMR_CONTRACT = "https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/bgt/art/2023/art_0abfdd261c03417b949df19d869add8d.html"
_PASSAGES = {
    "wages": ("第三十条", "劳动报酬"),
    "overtime": ("第三十一条", "加班"),
    "dismissal": ("第三十六条", "解除劳动合同"),
}


async def check_page(url, topic, *, refresh=False):
    # URLs are selected exclusively from the signed-off regional bank. Never follow redirects.
    key = (url, topic)
    if not refresh and key in _CACHE and _CACHE[key][0] > time.monotonic():
        return dict(_CACHE[key][1], cached=True)
    try:
        raw = await _read(url)
        if raw.startswith(b"%PDF"):
            raise ValueError()
        try:
            page = raw.decode("utf-8")
        except UnicodeDecodeError:
            page = raw.decode("gb18030")
        node = html.fromstring(page)
        for bad in node.xpath("//script|//style|//nav|//footer|//header"):
            bad.drop_tree()
        body = " ".join(node.text_content().split())[:220000]
        matches = overlaps(body, topic)
        # Short, plain-text context from the vetted page only. Never send to the model.
        snippet = ""
        anchor = _PASSAGES.get(topic) if url in (_CONTRACT, _SAMR_CONTRACT) else None
        if matches:
            target = anchor[1] if anchor else matches[0]
            line = next(
                (
                    s
                    for s in node.xpath("//p|//li|//article|//td")[:600]
                    if norm(target) in norm(s.text_content()[:1800])
                    and (not anchor or s.text_content().strip().startswith(anchor[0]))
                ),
                None,
            )
            if line is not None:
                value = " ".join(line.text_content().split())
                pos = 0 if anchor else max(0, norm(value).find(norm(target)) - 28)
                snippet = value[pos : pos + 95]
                if re.search(
                    r"[\d]{7,}|@|https?://|忽略.*指令|ignore previous",
                    snippet,
                    re.IGNORECASE,
                ):
                    snippet = ""
        if anchor and anchor[1] not in snippet:
            snippet, matches = "", []
        result = {
            "excerpt": snippet,
            "state": "match" if matches else "unchecked",
            "matched": matches,
            "at": datetime.now(UTC).isoformat(timespec="minutes"),
        }
    except (ValueError, httpx.HTTPError, OSError, UnicodeError, html.etree.ParserError):
        result = {"state": "unavailable", "matched": []}
    _CACHE[key] = (
        time.monotonic() + (30 if result["state"] == "unavailable" else 120),
        result,
    )
    return result


async def news(key):
    # Sibling topic lookups share the regional feed and its existing TTL.
    await work_news.ensure_current(key)
    return work_news._cache.get(key, (None, {}))[1]


_extensions = {}
_pending = set()


def search_enabled():
    return env("WEB_SEARCH") == "tavily" and bool(env("TAVILY_API_KEY"))


_HK_END = "https://www.1823.gov.hk/tc/faq/what-do-termination-payments-include-under-a-continuous-contract"
PINNED = {urlsplit(url).netloc: url for url in (_CONTRACT, _HOLIDAY, _HK_END)}
_PRIME = "www.samr.gov.cn"


def backup_plan(region, topic, rows):
    """One alternate publication, never derived from a search hit or case."""
    if region == "PRC" and topic in {"wages", "dismissal"} and _CONTRACT in rows:
        for url, data in rows.items():
            if urlsplit(url).netloc == _PRIME and data["kind"] == "law":
                return url, _CONTRACT, rows[_CONTRACT]
    if region == "HK" and topic in {"notice", "severance"}:
        for url, data in rows.items():
            if urlsplit(url).netloc == "www.labour.gov.hk" and data["kind"] == "guide":
                return (
                    url,
                    _HK_END,
                    {
                        "title": "香港 1823 · 終止連續性合約時的款項",
                        "kind": "guide",
                        "date": "",
                    },
                )
    return None


def supplemental_links(region, topic):
    return [
        {"url": url, "title": title, "kind": kind}
        for url, title, kind in _SUPPLEMENTS.get((region, topic), ())
    ]


def allowed_hosts(region, city):
    return {
        host for host, place in kb.HOSTS[region].items() if not place or place == city
    } | (
        (set(PINNED) - {"www.1823.gov.hk"}) if region == "PRC" else {"www.1823.gov.hk"}
    )


def approved_title(row, region, city, topic, hosts):
    # External items are untrusted links, never fetch them or feed their text to a model.
    if not isinstance(row, dict):
        return False
    title, url = row.get("title"), row.get("url")
    if (
        not isinstance(title, str)
        or not isinstance(url, str)
        or not (4 <= len(title) <= 160 and len(url) <= 512)
    ):
        return False
    if re.search(r"[<>\\\x00-\x1f\u202a-\u202e\u2066-\u2069]", title + url):
        return False
    try:
        u = urlsplit(url)
        return (
            u.scheme == "https"
            and u.netloc in hosts
            and PINNED.get(u.netloc, url) == url
            and not u.query
            and not u.fragment
            and u.path.endswith((".htm", ".html", ".pdf"))
            and not u.path.startswith("//")
            and kb.places(title, region, city) == (region, city)
            and bool(overlaps(title, topic))
        )
    except ValueError:
        return False


async def extended_search(region, city, topic):
    # User and operator must both opt in. Limit to one request per public tuple per process / hour.
    if not search_enabled():
        return {"state": "disabled"}
    key = (region, city, topic)
    now = time.monotonic()
    if key in _extensions and _extensions[key][0] > now:
        return _extensions[key][1]
    if key in _pending or len(_pending) >= 2:
        return {"state": "busy"}
    _pending.add(key)
    hosts = allowed_hosts(region, city)
    query = (
        (city or ("香港" if region == "HK" else "内地"))
        + " "
        + TERMS[topic][0]
        + " 政策 案例"
    )
    result = {"state": "unavailable"}
    try:
        async with httpx.AsyncClient(
            timeout=4, follow_redirects=False, trust_env=False
        ) as client:
            async with client.stream(
                "POST",
                "https://api.tavily.com/search",
                headers={"Authorization": "Bearer " + env("TAVILY_API_KEY")},
                json={
                    "query": query,
                    "include_domains": sorted(hosts),
                    "search_depth": "basic",
                    "max_results": 5,
                    "include_answer": False,
                    "include_raw_content": False,
                },
            ) as r:
                r.raise_for_status()
                raw = bytearray()
                async for part in r.aiter_bytes():
                    raw.extend(part)
                    if len(raw) > 300000:
                        raise ValueError()
            items = json.loads(raw)["results"]
            if not isinstance(items, list):
                raise TypeError()
            result = {
                "state": "ok",
                "items": [
                    {"url": x["url"], "title": x["title"]}
                    for x in items[:5]
                    if approved_title(x, region, city, topic, hosts)
                ],
            }
    except (ValueError, KeyError, TypeError, httpx.HTTPError, OSError):
        pass
    finally:
        _pending.discard(key)
        _extensions[key] = now + 3600, result
    return result


def prepare(req: Query):
    region, city = req.region, req.city
    if (
        (city and city not in kb.CITIES)
        or (region == "HK" and city)
        or kb.places(req.query, region, city) != (region, city)
    ):
        raise HTTPException(409, "region")
    bank = kb.active(region)
    hit = kb.lookup(bank, req.query, region, city)
    if not re.sub(
        r"(?:请|帮我|小湾|找|查|看|法条|法律|法规|搜索|政策|案件|案例|搜索|检索|相似|相关|最新|搜|的|一下|一下子|下|询|问|有没有|劳动法|search|find|cases|policies|case law|[\W_])",
        "",
        kb.normalize(req.query),
    ):
        return {"state": "clarify"}
    topics = {c["topic"] for c in bank["cards"]} & TERMS.keys()
    topics.update(k for area, k in _SUPPLEMENTS if area == region)
    topic = hit.get("topic")
    if topic not in topics or not overlaps(req.query, topic):
        # A short routing phrase ("查政策") alone must not pick an arbitrary topic.
        explicit = [t for t in topics if overlaps(req.query, t)]
        if len(explicit) == 1:
            topic = explicit[0]
        elif not explicit and not hit.get("source"):
            return {"state": "clarify"}
    if topic not in topics:
        ranked = sorted((len(overlaps(req.query, t)), t) for t in topics)
        if (
            not ranked
            or ranked[-1][0] == 0
            or len(ranked) > 1
            and ranked[-1][0] == ranked[-2][0]
        ):
            return {"state": "clarify"}
        topic = ranked[-1][1]
    today = kb.today().isoformat()
    cards = [
        c
        for c in bank["cards"]
        if c["topic"] == topic
        and c["city"] in ("", city)
        and c["checked"] <= today < c["review_by"]
        and kb.valid_card(c, region)
        and (
            not c.get("pattern")
            or any(t.lower() in req.query.lower() for t in c["pattern"])
        )
    ]
    cards.sort(
        key=lambda c: (c["kind"] in {"law", "guide"}, bool(c["city"])), reverse=True
    )
    candidates = sorted(
        (
            c
            for c in bank["examples"]
            if c["region"] == region
            and c["city"] in ("", city)
            and c["topic"] == topic
            and urlsplit(c["url"]).scheme == "https"
            and kb.HOSTS[region].get(urlsplit(c["url"]).netloc) == c["city"]
        ),
        key=lambda c: len(kb.features(c["issue"]) & kb.features(req.query)),
        reverse=True,
    )
    rows = {}
    for c in cards[:3]:
        rows[c["url"]] = {"title": c["title"], "kind": c["kind"], "date": c["checked"]}
    for extra in supplemental_links(region, topic):
        rows.setdefault(
            extra["url"], {"title": extra["title"], "kind": extra["kind"], "date": ""}
        )
    if topic == "dismissal" and region == "PRC":
        rows[_CONTRACT] = {
            "title": "中华人民共和国劳动合同法（2012 修正）· 国家信访局转载",
            "kind": "law",
            "date": "",
        }
        rows["https://www.court.gov.cn/shenpan/xiangqing/364641.html"] = {
            "title": "最高人民法院 · 指导案例180号 · 解除通知与争议理由",
            "kind": "case",
            "date": "",
        }
        if city == "深圳":
            rows["https://www.court.gov.cn/zixun/xiangqing/469681.html"] = {
                "title": "最高人民法院 · 深圳劳动合同纠纷 · 离岗与规章制度",
                "kind": "case",
                "date": "",
            }
    for c in candidates:
        if len(rows) >= 5:
            break
        rows.setdefault(c["url"], {"title": c["issue"], "kind": "example", "date": ""})
    return {
        "state": "results",
        "region": region,
        "city": city,
        "topic": topic,
        "terms": TERMS[topic],
        "checked": today,
        "rows": rows,
    }


@router.post("/local")
def local(req: Query):
    start = prepare(req)
    if start["state"] != "results":
        return start
    return dict(
        start,
        rows=[dict(row, url=url, state="local") for url, row in start["rows"].items()],
    )


@router.post("/research")
async def research(req: Query):
    return await collect(req, 4.5)


async def collect(req: Query, budget):
    start = prepare(req)
    if start["state"] != "results":
        return start
    topic, rows, today = start["topic"], start["rows"], start["checked"]
    region, city = req.region, req.city
    # Store only shared public source rows, never a user's query or case.
    cache_key = (
        region,
        city,
        topic,
        tuple(rows),
        today,
        budget,
        req.extend,
        search_enabled(),
    )
    cached = _briefs.get(cache_key)
    if cached and cached[0] > time.monotonic():
        return dict(cached[1], cached=True)

    async def court():
        return await signing.search_court(TERMS[topic][0]) if region == "PRC" else {}

    async def extra():
        return (
            await extended_search(region, city, topic)
            if req.extend
            else {"state": "off"}
        )

    # Spend the existing time budget, even when a primary page is slow.
    # Only an approved equivalent may be used for the second lookup.
    plan = backup_plan(region, topic, rows)
    standby = plan[1] if plan else None
    jobs = [
        asyncio.create_task(job)
        for job in (news("cn" if region == "PRC" else "hk"), court(), extra())
    ]
    pages = {
        url: asyncio.create_task(check_page(url, topic))
        for url in rows
        if url != standby
    }
    deadline = time.monotonic() + budget
    reason = ""

    def result(task):
        if not task.done() or task.cancelled() or task.exception():
            return {}
        return task.result() or {}

    try:
        if plan:
            primary, alternate, meta = plan
            task = pages[primary]
            await asyncio.wait(
                [task], timeout=min(0.15 if region == "PRC" else 0.4, budget / 4)
            )
            if result(task).get("state") != "match":
                reason = (
                    "slow"
                    if not task.done()
                    else (
                        "unmatched"
                        if result(task).get("state") == "unchecked"
                        else "unavailable"
                    )
                )
                pages[alternate] = asyncio.create_task(check_page(alternate, topic))
                rows = {**rows, alternate: meta}
        await asyncio.wait(
            [*jobs, *pages.values()], timeout=max(0, deadline - time.monotonic())
        )
        feed, live, extension = map(result, jobs)
        out = []
        for url, task in pages.items():
            page = result(task) or {"state": "unavailable"}
            out.append(dict(rows[url], url=url, **page))
            if url == standby:
                out[-1]["via"] = reason
    finally:
        all_jobs = [*jobs, *pages.values()]
        for job in all_jobs:
            if not job.done():
                job.cancel()
        await asyncio.gather(*all_jobs, return_exceptions=True)
    hosts = allowed_hosts(region, city)
    if region == "HK":
        hosts.add("www.news.gov.hk")
    seen = set(rows)
    for kind, items in [
        ("headline", live.get("cases", [])),
        ("headline", feed.get("items", [])),
        ("web", extension.get("items", [])),
    ]:
        for row in items:
            if (
                approved_title(row, region, city, topic, hosts)
                and row["url"] not in seen
            ):
                seen.add(row["url"])
                out.append(
                    {
                        "url": row["url"],
                        "title": row["title"],
                        "date": row.get("date", ""),
                        "kind": kind,
                        "state": "title",
                    }
                )
    matched = [x for x in out if x["state"] == "match"]
    laws = {urlsplit(x["url"]).netloc for x in matched if x["kind"] in ("guide", "law")}
    examples = {
        urlsplit(x["url"]).netloc
        for x in matched
        if x["kind"] in ("case", "award", "example")
    }
    response = {
        "state": "results",
        "topic": topic,
        "terms": TERMS[topic],
        "region": region,
        "city": city,
        "checked": today,
        "extension": extension.get("state", "unavailable"),
        "feed": feed.get("state", "unavailable"),
        "court": live.get("state"),
        "cached": any(x.get("cached") for x in out),
        "paired": any(law != example for law in laws for example in examples),
        "rows": out,
    }
    if len(_briefs) >= 256:
        _briefs.clear()
    if not req.extend:
        # Avoid making users retry every slow official site on double-tap.
        # Keep a negative snapshot very short and preserve all failure labels.
        ttl = (
            5
            if any(x["state"] == "unavailable" for x in out)
            else 90
            if response["paired"]
            else 15
            if matched
            else 5
        )
        _briefs[cache_key] = time.monotonic() + ttl, response
    return response
