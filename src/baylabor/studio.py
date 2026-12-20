"""A bounded, side-effect-free case run. External tools receive a Lookup only."""

import asyncio
import re
import time
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from . import desk_research, live_lookup, service_mcp, worker_mcp
from .desk_topics import TERMS, TOPICS
from .service_reports import Entry, Request, Sheet, block, link, report


class Project(worker_mcp.Area):
    lang: Literal["zh-CN", "zh-HK", "en"] = "zh-CN"
    goal: str = Field(min_length=1, max_length=300)
    topics: list[str] = Field(default_factory=list, max_length=3)
    online: bool = False
    facts: str = Field(default="", max_length=2500)
    dossier_id: str = Field(default="", max_length=80)
    version: int = Field(default=0, ge=0)
    evidence: list[Entry] = Field(default_factory=list, max_length=50)
    wages: list[Sheet] = Field(default_factory=list, max_length=36)
    standard: bool = False
    requests: str = Field(default="", max_length=1400)
    narrative: str = Field(default="", max_length=3000)

    @model_validator(mode="after")
    def check(self):
        if (
            not self.goal.strip()
            or len(self.topics) != len(set(self.topics))
            or not set(self.topics) <= TOPICS[self.region]
            or (self.online and not self.topics)
            or bool(self.dossier_id) != bool(self.version)
            or (self.region == "HK" and self.city)
        ):
            raise ValueError("scope")
        self.task()
        return self

    def task(self):
        return Request(
            kind="bundle",
            summary=self.goal.strip() + "\n" + self.facts.strip(),
            **self.model_dump(exclude={"goal", "facts", "online", "topics"}),
        )


class Edition(worker_mcp.Area):
    title: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=15000)

    @model_validator(mode="after")
    def check(self):
        if (
            not self.title.strip()
            or not self.content.strip()
            or self.region == "HK"
            and self.city
            or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", self.title + self.content)
            or self.content.count("\n") > 400
        ):
            raise ValueError("text")
        return self


def elapsed(start):
    return round(1000 * (time.monotonic() - start))


def approved(row, scope):
    try:
        target = urlsplit(row.get("url", ""))
        return (
            target.scheme == "https"
            and (
                target.netloc in desk_research.allowed_hosts(scope.region, scope.city)
                or (
                    scope.region == "HK"
                    and target.netloc == "www.news.gov.hk"
                    and row.get("state") == "title"
                )
            )
            and not re.search(r"[\s\\]", row["url"])
            and desk_research.PINNED.get(target.netloc, row["url"]) == row["url"]
            and isinstance(row.get("title"), str)
            and bool(row.get("title"))
        )
    except (ValueError, TypeError, AttributeError):
        return False


def library(scope):
    # Directly call the same private, date-checked resource. Sharing the chat
    # transport's 350 ms timeout caused missing citations on concurrent cold starts.
    snapshot = worker_mcp.local_sources(scope)
    if snapshot.get("region") != scope.region or snapshot.get("state") not in (
        "ok",
        "no_source",
    ):
        return []
    vetted = [x for x in snapshot["rows"] if x["kind"] in ("law", "guide")][:3]
    return vetted + desk_research.supplemental_links(scope.region, scope.topic)


async def source(scope, online):
    start = time.monotonic()

    async def attempt(job, limit, default):
        try:
            async with asyncio.timeout(limit):
                return await job
        except (
            ValueError,
            TimeoutError,
            AttributeError,
            RuntimeError,
            TypeError,
            KeyError,
            OSError,
            ExceptionGroup,
        ):
            # Isolate failures, never publish a transport exception or raw server body.
            return default

    jobs = [attempt(asyncio.to_thread(library, scope), 4.0, None)]
    if online:
        jobs.append(attempt(live_lookup.fetch(scope, exa=False), 6.7, {}))
    local, *live = await asyncio.gather(*jobs)
    data = live[0] if live else {}
    if not isinstance(data, dict) or any(
        data.get(k) != v for k, v in scope.model_dump().items()
    ):
        data = {}
    rows = {}
    for x in data.get("items", []):
        if approved(x, scope) and x.get("state") in ("match", "title"):
            url = x["url"]
            if url in rows and rows[url]["state"] == "match":
                continue
            rows[url] = {
                "title": x["title"][:160],
                "url": url,
                "state": x["state"],
                "at": x.get("at") or data.get("at", ""),
                "excerpt": (x.get("excerpt") or "")[:200]
                if x["state"] == "match"
                else "",
            }
    for x in local or []:
        if approved(x, scope):
            rows.setdefault(
                x["url"],
                {
                    "title": x["title"],
                    "url": x["url"],
                    "state": "library",
                    "at": x.get("checked", ""),
                    "excerpt": "",
                },
            )
    entries = list(rows.values())[:10]
    sites = {urlsplit(x["url"]).netloc for x in entries if x["state"] == "match"}
    state = (
        "multi"
        if len(sites) > 1
        else "match"
        if sites
        else "title"
        if any(x["state"] == "title" for x in entries)
        else "library"
        if entries
        else "empty"
    )
    return {
        "topic": scope.topic,
        "state": state,
        "rows": entries,
        "ms": elapsed(start),
        "cached": bool(data.get("cached")),
        "online": online,
        "failed": local is None
        or online
        and (
            data.get("state") in (None, "unavailable", "busy")
            or bool(data.get("failed"))
        ),
    }


def math_review(wages, reports, region):
    """Rebuild cents and weighted hours from source inputs, independently of the workbook."""
    sheet = next((r for r in reports if "月度工资" in r["sheets"]), None)
    if not sheet:
        return False
    rows = sheet["sheets"]["月度工资"][1:]
    currency = "HKD" if region == "HK" else "CNY"
    if len(rows) != len(wages):
        return False
    total = ot = 0
    for row, x in zip(rows, sorted(wages, key=lambda r: r.period)):
        delta = int(x.due * 100) - int(x.paid * 100)
        units = (
            2 * x.weekday
            if region == "HK"
            else 3 * x.weekday + 4 * x.rest + 6 * x.holiday
        )
        cents = int(
            ((x.hourly or Decimal(0)) * units * 50).quantize(
                Decimal(1), rounding=ROUND_HALF_UP
            )
        )
        expected = [
            x.due,
            x.paid,
            Decimal(delta) / 100,
            x.hourly or 0,
            x.weekday,
            x.rest,
            x.holiday,
            Decimal(cents) / 100,
        ]
        if (
            row[:2] != [x.period, currency]
            or [Decimal(str(v)) for v in row[2:]] != expected
        ):
            return False
        total += delta
        ot += cents
    return (
        f"{currency} {Decimal(total) / 100:,.2f} · 加班参考 {Decimal(ot) / 100:,.2f}"
        in sheet["summary"]
    )


def check_evidence(q, reports):
    if not q.evidence:
        return []
    line = next((r for r in reports if r["title"] == "证据时间线"), None)
    if not line:
        return ["时间线未生成，请先单独整理证据。"]
    gaps = []
    for group in line["sections"]:
        if group["heading"] == "可能存在差异":
            gaps.extend(x for x in group["lines"] if "出现不同记录" in x)
    unread = sum(not x.excerpt for x in q.evidence)
    if unread:
        gaps.append(f"{unread} 份仅有目录，不能据此判断原文内容。")
    for num, item in enumerate(q.evidence, 1):
        if not item.date or not item.purpose.strip():
            gaps.append(f"#{num} {item.name} 请补齐日期与待证明事项。")
        for row in q.wages:
            if item.date[:7] != row.period:
                continue
            for m in re.finditer(
                r"(应发|應發|实发|實發)\s*[:：]?\s*(\d[\d,]{0,16}(?:\.\d{1,2})?)(?![\d,.万萬千])",
                item.excerpt,
            ):
                amount = row.paid if m[1] in ("实发", "實發") else row.due
                if Decimal(m[2].replace(",", "")) != amount:
                    gaps.append(
                        f"#{num}「{m[0]}」与 {row.period} 表内 {amount} 不同，先核对所属月份、税费与补发。"
                    )
                    break
    return gaps[:16]


LABELS = {
    "multi": "多站正文命中",
    "match": "单站正文命中",
    "title": "仅标题线索",
    "library": "仅有本地索引",
    "empty": "暂无可用资料",
}
FOLLOWUP = {
    "dismissal": "请书面说明解除的提出方、理由、生效日期及各项金额的计算口径。",
    "notice": "请列明通知期的起止日、最后工作日与代通知金口径。",
    "severance": "请说明终止原因、连续服务期间及拟付项目的计算明细。",
    "offset": "请分列不同时段的服务记录、供款和拟抵销明细。",
    "wages": "请提供相关月份的工资组成、扣款说明与转账日期。",
    "overtime": "请逐日列出排班、实际出勤、已补休时数及加班款明细。",
    "contract": "请将口头约定与合同条款不同的部分逐项书面确认，并提供修订稿。",
    "bonus": "请确认奖金的适用期间、发放条件、金额依据与付款时间。",
    "leave": "请提供假期余额、已休日期和结算明细。",
    "noncompete": "请提供限制范围、期限、约定补偿及付款记录。",
    "relationship": "请书面确认签约、实际管理与发薪单位各自的身份。",
    "social": "请按月列明参保主体、缴费地、基数和缴费记录。",
    "protected": "请确认目前的岗位安排及相关书面通知。",
    "continuous": "请提供对应期间逐周排班与实际工作时数记录。",
    "maternity": "请书面确认休假安排、计算期间与支付明细。",
}


def review(p, task, reports, log, branches):
    start = time.monotonic()
    if task.wages and not math_review(task.wages, reports, task.region):
        raise ValueError("calculation mismatch")
    gaps = check_evidence(task, reports)
    if any(row.paid > row.due for row in task.wages):
        gaps.append("存在已付高于应付的月份，先查补发或跨期款项，不直接冲减其他月份。")
    if re.search(
        r"\bn\s*2\b|(?<=[\u4e00-\u9fff])n\s*2(?!\d)", task.summary, re.IGNORECASE
    ):
        gaps.append("N2 的含义待核，请索取具体金额与计算方式。")
    for x in log:
        if x["state"] == "failed":
            gaps.append(x["name"] + " 未完成，请单独重试。")
    # Private notes belong to the consultation, never to the employer-facing draft.
    for r in reports:
        if r["title"] == "工资核对与催付函":
            for section in r["sections"]:
                section["lines"] = [x for x in section["lines"] if x != task.summary]
    refs = report(
        "地区依据核查",
        "正文命中只说明页面出现相关内容。逐项核对签发机关、适用期间和情形，不将标题或多站转载当作结论。",
    )
    for branch in branches:
        label = TERMS[branch["topic"]][0]
        status = LABELS[branch["state"]]
        if branch["failed"]:
            status += " · 部分查询未完成"
        if branch["cached"]:
            status += " · 缓存"
        if branch["state"] not in ("multi", "match") or branch["failed"]:
            gaps.append(f"{label} · {status}，按事发日期向主管机构核对适用版本。")
        block(
            refs,
            label + " · " + status,
            *[
                " · ".join(
                    filter(
                        None,
                        [
                            {"title": "标题", "match": "正文", "library": "本地索引"}[
                                x["state"]
                            ],
                            x["at"],
                            x["title"],
                            x["excerpt"],
                        ],
                    )
                )
                for x in branch["rows"]
            ],
        )
        for x in branch["rows"]:
            link(refs, x["title"], x["url"])
        log.append(
            dict(
                name="sources/" + branch["topic"],
                **{k: branch[k] for k in ("state", "cached", "ms")},
            )
        )
    out = report("办事复核单", p.goal)
    block(out, "本人提供 · 尚待对照原件", p.facts or "尚未单列事实。")
    block(
        out,
        "执行范围",
        f"{p.city or p.region} · {len(task.evidence)} 份材料 · {len(task.wages)} 个月份 · {len(branches)} 个检索主题",
        "按原始输入逐行复算至分，金额与工资表相符。未验证输入对应的实际款项。"
        if task.wages
        else "本次没有独立的月度对账。",
    )
    block(
        out,
        "优先核对",
        *(gaps or ["未发现已检查字段冲突。仍须确认材料真实性、时限与适用范围。"]),
    )
    if p.topics:
        draft = report("书面确认草稿", "您好，为便于双方核对，想请您协助确认以下事项。")
        block(draft, "待确认事项", *(FOLLOWUP[key] for key in p.topics))
        block(draft, "回复方式", "烦请以书面形式回复，并附对应依据或明细。谢谢。")
        reports.append(draft)
        reports.append(refs)
    out["sheets"]["复核清单"] = (
        [["序号", "待核事项", "办理记录"]]
        + [[i, item, ""] for i, item in enumerate(gaps, 1)]
        if gaps
        else [["范围", "说明"], ["已查字段", "未发现冲突，仍需核对原件"]]
    )
    reports.insert(0, out)
    log.append(
        {
            "name": "independent_review",
            "state": "review" if gaps else "ok",
            "ms": elapsed(start),
        }
    )
    return gaps


async def execute(p, task, case):
    local, *branches = await asyncio.gather(
        service_mcp.run(task, case),
        *(
            source(worker_mcp.Lookup(region=p.region, city=p.city, topic=k), p.online)
            for k in p.topics
        ),
    )
    reports, log = local
    gaps = review(p, task, reports, log, branches)
    return {
        "reports": reports,
        "steps": log,
        "gaps": gaps,
        "branches": branches,
        "mode": "rules",
    }
