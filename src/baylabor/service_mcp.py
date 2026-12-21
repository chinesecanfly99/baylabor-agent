"""Bounded task plans. Private tools receive only the fields they need. No agent may send mail."""

import asyncio
import csv
import io
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from mcp import Client
from mcp.server.mcpserver import MCPServer

from . import action_desk, desk_jobs, desk_research, public_search, worker_mcp
from . import term_comparison
from .service_reports import (
    Request,
    block,
    chronology,
    employer_review,
    link,
    payroll,
    rank_jobs,
    report,
    targeted_cv,
)

server = MCPServer("BayLabor-Worker-Actions")
_recent = {}


@server.tool()
def compare_employment_terms(task: term_comparison.Comparison) -> dict[str, Any]:
    """Compare two supplied, redacted contract versions or a listing and an offer locally."""
    return term_comparison.compare(task)


async def compare_terms(task):
    # Local bounded operation. A failed transport cannot be treated as "no changes".
    try:
        async with asyncio.timeout(3), Client(server) as client:
            result = await client.call_tool("compare_employment_terms", {"task":task.model_dump()})
            if result.is_error:
                raise ValueError("comparison")
            return term_comparison.verify(task,result.structured_content)
    except (TimeoutError, OSError, ValueError, RuntimeError, TypeError, AttributeError, KeyError, ExceptionGroup):
        return {"kind":task.kind, "failed":True, "changes":[]}


async def new_companies():
    # Public weekly files, downloaded independently of the name. No company query goes to this host.
    today = datetime.now(timezone(timedelta(hours=8))).date()
    monday = today - timedelta(days=today.weekday())

    async def week(day):
        key = day.isoformat()
        if key in _recent and _recent[key][0] > time.monotonic():
            return _recent[key][1]
        url = (
            "https://www.cr.gov.hk/docs/wrpt/RNC063/RNC063L_"
            + day.strftime("%Y%m%d")
            + ".csv"
        )
        try:
            async with (
                asyncio.timeout(4.3),
                httpx.AsyncClient(
                    follow_redirects=False, trust_env=False, timeout=3
                ) as c,
                c.stream("GET", url) as r,
            ):
                raw = await public_search.bounded(r, 2200000)
            rows = csv.reader(io.StringIO(raw.lstrip("\ufeff"), newline=""))
            if next(rows)[3] != "BR Number":
                return None
            entries = [r[1:6] for r in rows if len(r) >= 6 and r[3].isdigit()][:15000]
            if not entries:
                return None
            if len(_recent) > 8:
                _recent.clear()
            result = (key, url, entries)
            _recent[key] = (time.monotonic() + 3600, result)
            return result
        except (
            httpx.HTTPError,
            ValueError,
            OSError,
            StopIteration,
            csv.Error,
            IndexError,
        ):
            return None

    return [
        x
        for x in await asyncio.gather(
            *(week(monday - timedelta(days=7 * n)) for n in (1, 2))
        )
        if x
    ]


@server.tool()
async def check_employer(task: Request) -> dict[str, Any]:
    """Compare legal names and warning signs. HK weekly records are checked by exact name."""
    out = employer_review(task)
    if task.region == "HK":
        matches = []
        try:
            async with asyncio.timeout(5):
                weeks = await new_companies()
        except (OSError, httpx.HTTPError, ValueError):
            weeks = []
        if not weeks:
            out["state"] = "fallback"
        elif len(weeks) < 2:
            block(out, "覆盖范围", "近期周报仅获取一期，其他时间段待查。")
        for day, url, items in weeks:
            link(out, "香港公司注册处周报 · " + day, url)
            for en, zh, num, created, renamed in items:
                if task.employer.casefold() in {
                    en.strip().casefold(),
                    zh.strip().casefold(),
                }:
                    matches.append(
                        f"{zh} {en} · 登记号 {num} · 成立或迁册 {created or '—'} · 更名 {renamed or '—'}"
                    )
        block(
            out,
            "近期登记记录",
            *(
                matches[:5]
                or [
                    "仅在可读取的周报中未匹配，仍需完整查册。"
                    if weeks
                    else "周报暂不可用，请直接查册。"
                ]
            ),
        )
    return out


@server.tool()
async def compare_vacancies(task: Request) -> dict[str, Any]:
    """Match public HK listings and supplied job descriptions locally."""
    data = (
        await desk_jobs.vacancies("en" if task.lang == "en" else "tc")
        if task.region == "HK"
        else None
    )
    out = rank_jobs(task, data["jobs"] if data else [])
    if data:
        if data.get("state") != "ok":
            out["state"] = "fallback"
        block(
            out,
            "香港政府职位",
            "来源更新时间 " + data["as_of"]
            if data.get("state") == "ok"
            else "职位源暂不可用，请核对官方入口。",
        )
    return out


@server.tool()
async def regional_policy(task: Request) -> dict[str, Any]:
    """Check local policy and case records against official sites, with explicit failure labels."""
    query = desk_research.Query(region=task.region, city=task.city, query=task.query)
    results = await desk_research.research(query)
    if results["state"] != "results":
        return {"state": "clarify"}
    out = report("法规与案例核对报告", results["terms"][0] + " · " + results["checked"])
    block(
        out,
        "核验范围",
        "不同站点的法规或指引与案例材料均命中主题。"
        if results["paired"]
        else "未能完成两类来源的交叉核对。",
        "正文匹配仅说明主题相关，不确认效力、裁判结论或适用性。",
    )
    bank = desk_research.kb.active(task.region)
    for card in bank["cards"]:
        if (
            card["city"] in ("", task.city)
            and card["topic"] == results["topic"]
            and desk_research.kb.valid_card(card, task.region)
            and card["checked"] <= results["checked"] < card["review_by"]
            and any(r["url"] == card["url"] for r in results["rows"])
        ):
            checks = card.get("checks", [])
            if isinstance(checks, dict):
                localized = checks.get(task.lang, [])
                if isinstance(localized, list) and localized:
                    block(out, "结合本案核对", *localized[:4])
                    break
            elif isinstance(checks, list) and checks and isinstance(checks[0], str):
                # Knowledge cards hold one translation per supported language.
                idx = desk_research.kb.LANG.get(task.lang, 0)
                block(out, "结合本案核对", checks[idx] if idx < len(checks) else checks[0])
                break
    for row in results["rows"]:
        state = {"match": "正文命中", "title": "仅标题"}.get(row["state"], "未核实")
        if row["state"] == "match" and row.get("excerpt"):
            block(
                out,
                row["title"],
                "原文片段 · " + row["excerpt"] + "…",
                "核对时间 " + row["at"],
            )
        link(out, state + " · " + row["title"], row["url"])
    if not any(x.get("state") == "match" for x in results["rows"]):
        out["state"] = "fallback"
    if results["feed"] != "fresh":
        block(out, "动态来源", "部分来源不可用或已过期，查询可能不完整。")
    out["topic"] = results["topic"]
    return out


@server.tool()
async def search_public_sources(task: Request) -> dict[str, Any]:
    """Only pre-authorized public searches. Never translate narrative or files into queries."""
    if (
        task.kind not in {"employer", "jobs", "policy"}
        or not task.consent
        or not task.engines
    ):
        return {"state": "denied"}
    value = (
        task.employer
        if task.kind == "employer"
        else task.track
        if task.kind == "jobs"
        else task.query
    )
    return dict(
        zip(
            task.engines,
            await asyncio.gather(
                *(
                    public_search.search(
                        engine, task.region, task.city, task.kind, value
                    )
                    for engine in task.engines
                )
            ),
            strict=True,
        )
    )


@server.tool()
def build_timeline(task: Request) -> dict[str, Any]:
    """Order documents, cite disagreements and highlight missing material."""
    return chronology(task)


@server.tool()
def reconcile_pay(task: Request) -> dict[str, Any]:
    """Compute same-basis monthly gaps and separately itemized overtime."""
    return payroll(task)


@server.tool()
def tailor_resume(task: Request) -> dict[str, Any]:
    """Select only supplied CV lines, separately ranked for each role."""
    return targeted_cv(task)


@server.tool()
def prepare_consultation(task: Request) -> dict[str, Any]:
    """Prepare a private case summary and an evidence collection plan."""
    out = report("律师咨询准备单", task.summary or "待本人补充争议经过")
    block(
        out,
        "请先核对",
        "实际工作地点、用工主体、劳动关系起止时间。",
        "按日期保留合同、沟通原文、工资单和收款记录，区分本人陈述与原件。",
    )
    block(
        out,
        "咨询时要问",
        "受理机构、适用地区及提出请求的期限如何核实？",
        "各项请求依据、金额重叠和举证缺口分别是什么？",
        "签署或回复现有方案可能影响哪些权利？",
    )
    return out


@server.tool()
def payment_letter(task: Request) -> dict[str, Any]:
    """Draft a reconciliation request. Do not assert unverified liability or a deadline."""
    out = report("工资核对与催付函", "致 " + (task.employer or "【填写单位全称】"))
    out["payment_letter"] = True
    block(
        out,
        "核对事项",
        "您好，烦请协助核实以下期间的工资支付情况。以下依据本人现有记录整理，如有差异，请提供相应明细。",
        task.summary,
    )
    for row in sorted(task.wages, key=lambda x: x.period):
        block(
            out,
            row.period,
            f"同口径应付 {row.due:,.2f}，已付 {row.paid:,.2f}，待核差额 {row.due - row.paid:,.2f} "
            + ("HKD" if task.region == "HK" else "CNY"),
        )
    block(
        out,
        "希望贵方协助",
        "请提供工资组成、考勤、扣款依据及付款凭证。如核实存在欠付，请安排补发并书面说明金额和日期。谢谢。",
        "【署名】                         【日期】",
    )
    return out


async def call(client, name, task, log):
    started = time.monotonic()
    entry = {"name": name, "state": "failed"}
    log.append(entry)
    try:
        async with asyncio.timeout(8):
            r = await client.call_tool(
                name, {"task": task.model_dump(mode="json", exclude_defaults=True)}
            )
        if r.is_error or not isinstance(r.structured_content, dict):
            raise ValueError("task")
        data = r.structured_content
        entry["state"] = data.get("state", "ok")
        return data
    except (TimeoutError, ValueError, RuntimeError, TypeError, KeyError, OSError):
        return {}
    finally:
        entry["ms"] = round(1000 * (time.monotonic() - started))


def narrow(q, kind, fields):
    return Request(
        kind=kind, **q.model_dump(include={"region", "city", "lang", *fields})
    )


def plan(q):
    # No model-controlled server names, paths, recipient addresses or command lines.
    tools = {
        "timeline": ("build_timeline", ["evidence"]),
        "pay": ("reconcile_pay", ["wages", "standard"]),
        "resume": ("tailor_resume", ["cv", "targets"]),
        "jobs": ("compare_vacancies", ["listings", "cv", "track"]),
        "employer": ("check_employer", ["employer", "signer", "flags"]),
        "bundle": ("prepare_consultation", ["summary"]),
        "letter": ("payment_letter", ["summary", "wages", "standard", "employer"]),
        "policy": ("regional_policy", ["query"]),
    }
    names = [q.kind]
    if q.kind == "bundle":
        if q.evidence:
            names.append("timeline")
        if q.wages:
            names += ["pay", "letter"]
        if q.query:
            names.append("policy")
    # Only an explicit single-letter request supplies free text for the recipient.
    if q.kind == "bundle":
        tools["letter"] = ("payment_letter", ["wages", "standard", "employer"])
    return [(tools[k][0], narrow(q, k, tools[k][1])) for k in names]


async def run(q, case):
    log = []
    actions = plan(q)
    local_only = q.kind == "bundle" and not q.query and not q.engines
    try:
        async with Client(server) as client:
            jobs = [call(client, k, arg, log) for k, arg in actions]
            if q.engines:
                fields = (
                    {"engines", "consent", "track"}
                    if q.kind == "jobs"
                    else {"engines", "consent", "employer"}
                    if q.kind == "employer"
                    else {"engines", "consent"}
                )
                safe = narrow(q, q.kind, fields)
                if q.kind == "policy":
                    safe.query = desk_research.prepare(
                        desk_research.Query(region=q.region, city=q.city, query=q.query)
                    )["topic"]
                jobs.append(call(client, "search_public_sources", safe, log))
            outputs = list(await asyncio.gather(*jobs))
            extra = outputs.pop() if q.engines else {}
    except (OSError, RuntimeError, TimeoutError, ExceptionGroup):
        if not local_only:
            raise
        outputs = [{} for _ in actions]
        extra = {}
    if local_only:
        # Only pure, narrowly scoped tools may be retried. Never repeat a network action.
        pure = {
            "prepare_consultation": prepare_consultation,
            "build_timeline": build_timeline,
            "reconcile_pay": reconcile_pay,
            "payment_letter": payment_letter,
        }
        for i, (key, arg) in enumerate(actions):
            if outputs[i].get("title") or key not in pure:
                continue
            start = time.monotonic()
            try:
                outputs[i] = pure[key](arg)
            except (ValueError, TypeError, KeyError, RuntimeError, ArithmeticError):
                continue
            log[:] = [x for x in log if x["name"] != key]
            log.append(
                {
                    "name": key,
                    "state": "fallback",
                    "ms": round((time.monotonic() - start) * 1000),
                }
            )
    reports = [x for x in outputs if x.get("title")]
    if not reports or not outputs[0].get("title"):
        raise ValueError("no result")
    first = reports[0]
    if len(reports) < len(actions):
        block(first, "未完成", "部分步骤失败，请核对执行记录后单独重试。")
    if q.engines:
        for engine in q.engines:
            data = extra.get(engine, {})
            items = data.get("items", [])
            reasons = {
                "rate_limit": "外部检索暂时达到用量限制，请稍后再试。",
                "auth": "外部检索服务需要有效授权。",
                "denied": "外部检索服务拒绝了本次访问。",
                "timeout": "外部检索等待超时。",
                "network": "未能连接外部检索服务。",
                "upstream": "外部检索服务暂时没有正常响应。",
                "response": "外部检索没有返回可用的结果格式。",
            }
            reason = data.get("reason")
            log.append(
                {
                    "name": {
                        "exa": "Exa MCP",
                        "deepseek": "DeepSeek Search",
                        "brave": "Brave Search",
                        "tavily": "Tavily MCP",
                    }[engine],
                    "state": data.get("state", "failed"),
                    **({"reason": reason} if reason in reasons else {}),
                    "count": len(items),
                    "cached": bool(data.get("cached")),
                }
            )
            block(
                first,
                engine.upper() + " · 外部检索",
                f"通过来源筛选 {len(items)} 条，仅标题。请打开原文核实。"
                if data.get("state") == "ok"
                else reasons.get(reason, "外部服务不可用。") + "已保留站内与官方结果。",
            )
            for row in items:
                link(first, engine.upper() + " · " + row["title"], row["url"])
    if q.kind in ("bundle", "policy"):
        try:
            async with asyncio.timeout(0.8), Client(worker_mcp.server) as local:
                r = await local.call_tool(
                    "office_directory", {"area": {"region": q.region, "city": q.city}}
                )
                for name, url in r.structured_content["offices"]:
                    link(first, name, url)
            log.append({"name": "office_directory", "state": "ok"})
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
            log.append({"name": "office_directory", "state": "fallback"})
            for name, url in action_desk.OFFICES.get(q.city or q.region, []):
                link(first, name, url)
    dep = (case or {}).get("last_departure_check") or {}
    if dep and q.kind in ("bundle", "pay"):
        rows = [["项目", "币种", "金额", "核对状态", "计算说明", "依据"]]
        for x in dep.get("line_items", []):
            rows.append(
                [
                    x.get("name"),
                    dep["currency"],
                    x.get("amount"),
                    x.get("verification_status"),
                    x.get("formula"),
                    x.get("statute_basis"),
                ]
            )
        if len(rows) > 1:
            first["sheets"]["离职核对"] = rows
            block(
                first,
                "案卷测算 · 以本轮核对为准",
                *(f"{r[0]} · {r[1]} {r[2]} · {r[3]}" for r in rows[1:]),
                "不同情景不可直接相加，未核实金额不自动写入申请请求。",
            )
        if action_desk.eligible(dep):
            p = action_desk.plan(dep, q.lang)
            block(
                first,
                "本轮案卷",
                p["notes"],
                *(
                    x["label"] + " · " + x["proof"]
                    for x in p["rows"]
                    if not x["recorded"]
                ),
            )
    if case and q.kind in ("bundle", "pay"):
        monthly = [
            [
                "月份",
                "币种",
                "合同底薪",
                "工资单底薪",
                "基本工资差额",
                "应发",
                "实发",
                "扣款",
            ]
        ]
        for month, record in sorted((case.get("monthly_paychecks") or {}).items())[
            -36:
        ]:
            if record.get("jurisdiction") != q.region:
                continue
            parts = record.get("components") or {}
            values = [
                (parts.get(k) or {}).get("value")
                for k in (
                    "contract_basic_salary",
                    "payslip_basic_salary",
                    "gross_pay",
                    "net_pay",
                    "deductions",
                )
            ]
            a, b = values[:2]
            gap = (
                round(a - b, 2)
                if isinstance(a, (float, int)) and isinstance(b, (float, int))
                else None
            )
            monthly.append(
                [month, "HKD" if q.region == "HK" else "CNY", a, b, gap, *values[2:]]
            )
        if len(monthly) > 1:
            first["sheets"]["工资单对照"] = monthly
            block(
                first,
                "工资单对照",
                "合同底薪与工资单底薪单独比较，实际到账还需核对流水。",
            )
    return reports, log
