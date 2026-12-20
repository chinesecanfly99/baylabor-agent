"""Public employment headlines, separate from all visitor and case state."""
import asyncio
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
from fastapi import APIRouter

router=APIRouter(prefix="/api/public")
SOURCES={
    "cn":"https://www.gov.cn/zhengce/zuixin/ZUIXINZHENGCE.json",
    "hk":"https://www.news.gov.hk/tc/categories/school_work/html/articlelist.rss.xml",
    "en":"https://www.news.gov.hk/en/categories/school_work/html/articlelist.rss.xml",
}
FILTER=re.compile(r"就业|就業|失業|返工|勞工|職安|職業|工人|工時|工資|招聘|僱員|僱主|打工|工作假期|人力資源|勞資|人才|劳动|薪酬|欠薪|工资|社保|社会保险|工伤|养老保险|人力资源|职业|农民工|退休|招聘|营商环境|labou?r\b|employment|job[s ]|work(?:er|place|ing holiday|force)|employee|wage|occupational|recruit|talent",re.I)
TZ=timezone(timedelta(hours=8))


def parse(source, raw):
    base=SOURCES[source]
    if source=="cn":
        entries=((x["TITLE"],x["URL"],x["DOCRELPUBTIME"][:10]) for x in json.loads(raw))
    else:
        if b"<!DOCTYPE" in raw.upper():
            raise ValueError("Unsupported XML")
        entries=((x.findtext("title"),x.findtext("link"),x.findtext("pubDate")) for x in ET.fromstring(raw).findall("./channel/item"))
    out={}
    for title,link,stamp in entries:
        title=" ".join(re.sub(r"<[^>]*>","",html.unescape(title or "")).split())
        if not 3<len(title)<125 or not FILTER.search(title) or not link or not stamp:
            continue
        url=urljoin(base,link.strip()).replace("http://www.gov.cn/","https://www.gov.cn/")
        parts=urlsplit(url)
        if parts.netloc!=urlsplit(base).netloc or parts.scheme!="https" or not parts.path.endswith((".htm",".html")):
            continue
        try:
            day=date.fromisoformat(stamp) if source=="cn" else parsedate_to_datetime(stamp).astimezone(TZ).date()
            if day>datetime.now(TZ).date():
                continue
        except (ValueError,TypeError):
            continue
        out[url]=dict(title=title,date=day.isoformat(),url=url)
    return sorted(out.values(),key=lambda x:x["date"],reverse=True)[:15]


async def read_feed(key):
    async with httpx.AsyncClient(timeout=4) as client:
        async with client.stream("GET",SOURCES[key]) as r:
            r.raise_for_status()
            raw=bytearray()
            async for chunk in r.aiter_bytes():
                raw.extend(chunk)
                if len(raw)>1_200_000:
                    raise ValueError()
    return parse(key,bytes(raw))


_cache={}
_active=set()


async def refresh(key):
    try:
        rows=await asyncio.wait_for(read_feed(key),5)
        if not rows:
            raise ValueError()
        _cache[key]=(time.monotonic()+900,dict(items=rows,state="fresh",checked=datetime.now(TZ).isoformat(timespec="minutes")))
    except (httpx.HTTPError,ValueError,OSError,ET.ParseError,KeyError,TypeError,TimeoutError):
        old=_cache.get(key,(0,dict(items=[],checked="")))[1]
        _cache[key]=(time.monotonic()+180,dict(old,state="stale"))
    finally:
        _active.discard(key)


_inflight = {}


async def ensure_current(key):
    if _cache.get(key, (0,))[0] > time.monotonic():
        return
    token = (asyncio.get_running_loop(),key)
    job = _inflight.get(token)
    if job is None:
        _active.add(key)
        job = asyncio.create_task(refresh(key))
        _inflight[token] = job
        job.add_done_callback(lambda task: _inflight.pop(token,None))
    await asyncio.shield(job)


@router.get("/news")
async def headlines():
    seed=json.loads(Path(__file__).with_name("news_seed.json").read_text(encoding="utf-8"))
    await asyncio.gather(*(ensure_current(key) for key in SOURCES))
    return {key:(v if v["items"] else dict(items=seed[key],state="snapshot",checked=""))
            for key in SOURCES for v in [_cache.get(key,(0,dict(items=[])))[1]]}
