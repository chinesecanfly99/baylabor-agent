"""A bounded, side-effect-free case run. External tools receive a Lookup only."""

import asyncio
import re
import time
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from . import (
    case_followup,
    delivery_review,
    desk_research,
    live_lookup,
    reply_review,
    service_mcp,
    source_audit,
    worker_mcp,
)
from .desk_topics import TERMS, TOPICS
from .service_reports import Entry, Request, Sheet, block, report


class Project(worker_mcp.Area):
    lang: Literal["zh-CN", "zh-HK", "en"] = "zh-CN"
    answers: list[case_followup.Answer] = Field(default_factory=list, max_length=64)
    replies: reply_review.Replies | None = None
    proposal: case_followup.Proposal | None = None
    use_live_llm: bool = Field(default=False, strict=True)
    critic: bool = Field(default=False, strict=True)
    goal: str = Field(min_length=1, max_length=300)
    topics: list[str] = Field(default_factory=list, max_length=3)
    event_date: str = Field(default="", pattern=r"^(?:20\d\d-\d\d-\d\d)?$")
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
            or len(self.answers) != len({x.id for x in self.answers})
            or (self.proposal is not None and self.region != "PRC")
            or len(self.topics) != len(set(self.topics))
            or not set(self.topics) <= TOPICS[self.region]
            or (self.online and not self.topics)
            or bool(self.dossier_id) != bool(self.version)
            or (self.region == "HK" and self.city)
        ):
            raise ValueError("scope")
        if self.event_date:
            date.fromisoformat(self.event_date)
        self.task()
        return self

    def task(self):
        return Request(
            kind="bundle",
            summary=self.goal.strip() + "\n" + self.facts.strip(),
            **self.model_dump(
                exclude={
                    "goal",
                    "facts",
                    "online",
                    "event_date",
                    "topics",
                    "replies",
                    "proposal",
                    "answers",
                    "use_live_llm",
                    "critic",
                }
            ),
        )


class Edition(worker_mcp.Area):
    lang: Literal["zh-CN", "zh-HK", "en"] = "zh-CN"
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
        if target.netloc == "www.1823.gov.hk" and scope.topic not in {
            "notice",
            "severance",
        }:
            return False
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
            and len(row["url"]) <= 512
            and not re.search(
                r"[\s\\<>\x00-\x1f\u202a-\u202e\u2066-\u2069]", row["url"]
            )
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
    # Use one row per URL. A failed fetch must not be masked by a cached
    # library link. Titles can never be promoted to page excerpts.
    order = {"library": 0, "title": 1, "unavailable": 2, "unchecked": 2, "match": 3}

    def merge(x, state):
        if state not in order or not approved(x, scope):
            return
        url = x["url"]
        if url in rows and order[rows[url]["state"]] >= order[state]:
            return
        via = x.get("via", "")
        kind = x.get("kind", "")
        excerpt = x.get("excerpt")
        rows[url] = {
            "id": source_audit.page_id(url),
            "title": x["title"][:160],
            "url": url,
            "kind": kind if kind in source_audit.KINDS else "other",
            "state": state,
            "via": via
            if via in source_audit.REASONS and state not in ("library", "title")
            else "",
            "at": source_audit.checked_at(
                x.get("at")
                or (x.get("checked") if state == "library" else data.get("at"))
                or ""
            ),
            "excerpt": excerpt[:200]
            if state == "match" and isinstance(excerpt, str)
            else "",
        }

    for x in data.get("checks", []):
        if isinstance(x, dict) and x.get("state") in (
            "unavailable",
            "unchecked",
            "match",
        ):
            merge(x, x["state"])
    for x in data.get("items", []):
        if isinstance(x, dict) and x.get("state") in ("match", "title"):
            merge(x, x["state"])
    for x in local or []:
        merge(x, "library")
    entries = sorted(rows.values(), key=lambda x: -order[x["state"]])[:16]
    audit = source_audit.classify(entries, online)
    sites = {urlsplit(x["url"]).netloc for x in entries if x["state"] == "match"}
    state = (
        "multi"
        if len(sites) > 1
        else "match"
        if sites
        else "title"
        if any(x["state"] == "title" for x in entries)
        else "library"
        if any(x["state"] == "library" for x in entries)
        else "empty"
    )
    return {
        "topic": scope.topic,
        "state": state,
        "rows": entries,
        "audit": audit,
        "ms": elapsed(start),
        "cached": bool(data.get("cached")),
        "online": online,
        "failed": local is None
        or online
        and (
            data.get("state") in (None, "unavailable", "busy")
            or bool(data.get("failed"))
            or any(x["state"] == "unavailable" for x in entries)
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
    total = ot = excess = 0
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
        total += max(0, delta)
        excess += max(0, -delta)
        ot += cents
    gap = f"{Decimal(total) / 100:,.2f}"
    overtime = f"{Decimal(ot) / 100:,.2f}"
    return (
        sheet.get("amounts") == [currency, gap, overtime]
        and sheet.get("excess") == f"{Decimal(excess) / 100:,.2f}"
        and sheet["summary"] == f"同口径差额 {currency} {gap} · 加班参考 {overtime}（独立列示，避免重复相加）"
    )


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


async def review(p, task, reports, log, branches):
    start = time.monotonic()
    delivery_review.check_pay(task, reports, math_review)
    followup, gaps = case_followup.examine(p, task, reports)
    quote = None
    if p.proposal:
        quote = p.proposal.compare()
        # A separate cents-based calculation catches bad tool results before export.
        factor, base, extra = (
            int(x * 100) for x in (p.proposal.n, p.proposal.base, p.proposal.extra)
        )
        twice = (2 * factor * base + 50) // 100
        plus = (factor * base + 50) // 100 + 2 * extra
        amounts = [
            Decimal(str(row[2])) * 100 for row in quote["sheets"]["方案试算"][1:]
        ]
        if amounts != [twice, plus, twice - plus]:
            raise ValueError("proposal mismatch")
        reports.append(quote)
    if p.replies:
        check = time.monotonic()
        followup["correspondence"] = reply_review.compare(p, followup, quote)
        log.append({"name": "compare_replies", "state": "ok", "ms": elapsed(check)})
    await case_followup.prioritize(p, followup)
    items_reply = followup.get("correspondence", [])
    if items_reply:
        reports.append(reply_review.document(p.replies, items_reply))
        gaps[:0] = [x["title"] + " · " + x["note"] for x in items_reply]
    if any(row.paid > row.due for row in task.wages):
        gaps.append("存在已付高于应付的月份，先查补发或跨期款项，不直接冲减其他月份。")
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
        level = branch["audit"]["level"]
        if level in {"none", "local", "example"} or branch["failed"]:
            gaps.append(
                f"{source_audit.LOCAL_CHECKS[branch['topic']]} · {label}原文待核"
                if level == "local"
                else f"{label} · {status}。{source_audit.ACTIONS[level]}"
            )
        source_audit.include(refs, label, branch, status)
        log.append(
            {
                "name": "sources/" + branch["topic"],
                "state": "partial" if branch["failed"] else branch["state"],
                "cached": branch["cached"],
                "ms": branch["ms"],
            }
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
    if p.proposal:
        block(out, "报价试算复核", "两项试算已按分复核。自填报价与工资核算分别列示。")
    pending = case_followup.ledger(out, followup)
    gaps = pending + gaps
    for doc in reports:
        if doc["title"] == "律师咨询准备单" and followup["issues"]:
            doc["sections"][0] = {
                "heading": "重点核实 · 仅为本人陈述",
                "lines": [
                    i["detail"] + " · " + (i["label"] or i["question"])
                    for i in followup["issues"]
                ],
            }
    block(
        out,
        "优先核对",
        *(
            gaps
            or [
                "已记录说明，仍请向对方取得书面依据。"
                if followup["issues"]
                else "未发现已检查字段冲突。仍须确认材料真实性、时限与适用范围。"
            ]
        ),
    )
    if p.topics or followup["issues"] or items_reply:
        draft = report("书面确认草稿", "您好，为便于双方核对，想请您协助确认以下事项。")
        items = sorted(
            followup["issues"], key=lambda x: bool(x["choice"]) and x["choice"] != "ask"
        )
        covered = {x["code"] for x in items}
        covered.update(x["code"] for x in items_reply)
        targeted = [x["ask"] for x in items_reply]
        targeted.extend(
            x["request"]
            for x in items
            if not (x["code"] == "n2" and "offer" in covered)
        )
        if items_reply:
            draft["summary"] = (
                "您好，谢谢您的回复。以下几项还想请您书面核实，方便双方对照记录。"
            )

        for key in p.topics:
            if key == "bonus" and "variable" in covered:
                continue
            if key == "severance" and "hk_end" in covered:
                continue
            if key == "wages" and {"pay", "pay_reply"} & covered:
                continue
            if key == "dismissal" and {"n2", "offer"} & covered:
                targeted.append(
                    "另请书面说明解除理由和拟生效日期，并确认由哪一方提出。"
                )
            else:
                targeted.append(FOLLOWUP[key])
        if followup.get("strategy") == "records":
            draft["summary"] = (
                "您好，想先请您提供以下事项对应的原始记录，再一起核对明细。"
            )
        block(
            draft,
            "待确认事项",
            *(f"{i}. {text}" for i, text in enumerate(dict.fromkeys(targeted), 1)),
        )
        block(draft, "回复方式", "烦请以书面形式回复，并附对应依据或明细。谢谢。")
        reports.append(draft)
        if items_reply:
            followup["outgoing"] = "\n\n".join(
                [
                    draft["summary"],
                    "\n".join(draft["sections"][0]["lines"]),
                    draft["sections"][1]["lines"][0],
                ]
            )
        if p.topics:
            reports.append(refs)
    out["sheets"]["复核清单"] = (
        [["序号", "待核事项", "办理记录"]]
        + [[i, item, ""] for i, item in enumerate(gaps, 1)]
        if gaps
        else [
            ["范围", "说明"],
            [
                "已查字段",
                "已记录补充，待取得书面依据"
                if followup["issues"]
                else "未发现冲突，仍需核对原件",
            ],
        ]
    )
    reports.insert(0, out)
    log.append(
        {
            "name": "independent_review",
            "state": "review" if gaps or followup["issues"] else "ok",
            "ms": elapsed(start),
        }
    )
    return gaps, followup


async def execute(p, task, case):
    local, *branches = await asyncio.gather(
        service_mcp.run(task, case),
        *(
            source(worker_mcp.Lookup(region=p.region, city=p.city, topic=k), p.online)
            for k in p.topics
        ),
    )
    reports, log = local
    gaps, followup = await review(p, task, reports, log, branches)
    return {
        "reports": reports,
        "steps": log,
        "gaps": gaps,
        "followup": followup,
        "branches": branches,
        "mode": "rules",
    }
