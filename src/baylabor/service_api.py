"""Task-level API. External calls require per-run opt-in and cannot be chosen by file content."""

import asyncio
import base64
import logging
import os
import sqlite3
import time
from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import Field

from . import (
    assurance,
    case_record,
    delivery_review,
    desk_research,
    export_check,
    institution,
    public_search,
    service_files,
    service_mcp,
    source_audit,
    studio,
    tool_locale,
    worker_mcp,
)
from .service_reports import Request
from .worker_archive import get_dossier_if_exists
from .worker_coach import verification_required

router = APIRouter(prefix="/api/v3/worker/desk")


def snapshot(q):
    if q.kind not in ("bundle", "pay", "letter") or not q.dossier_id:
        return None
    case = get_dossier_if_exists(q.dossier_id)
    if (
        not case
        or case.get("version") != q.version
        or case["jurisdiction"] != q.region
        or (case.get("city") or "") != q.city
    ):
        raise HTTPException(409, "changed")
    if (
        verification_required(case)
        or case.get("pending_wage")
        or case.get("region_review_hold")
        or case.get("is_sample_demo")
    ):
        raise HTTPException(409, "pending")
    dep = case.get("last_departure_check")
    if dep and (
        dep.get("jurisdiction") != q.region or (dep.get("city") or "") != q.city
    ):
        raise HTTPException(409, "changed")
    return case


def validate(q, case):
    if q.engines and not set(q.engines).issubset(public_search.providers()):
        raise HTTPException(403, "provider")
    if (
        q.kind == "bundle"
        and q.requests
        and any(
            desk_research.kb.places(s, q.region, q.city) != (q.region, q.city)
            for s in (q.narrative, q.requests)
        )
    ):
        raise HTTPException(409, "region")
    if q.kind == "employer" and not public_search.valid_company(q.employer, q.region):
        raise HTTPException(422, "company")
    if q.kind == "resume" and (
        len(q.cv.strip()) < 8
        or not q.targets.strip()
        or len(q.targets.strip().splitlines()) > 3
    ):
        raise HTTPException(422, "resume")
    if q.kind == "timeline" and not q.evidence:
        raise HTTPException(422, "evidence")
    if (
        q.kind in ("bundle", "pay", "letter")
        and q.summary
        and desk_research.kb.places(q.summary, q.region, q.city) != (q.region, q.city)
    ):
        raise HTTPException(409, "region")
    if q.kind == "policy" or (q.kind == "bundle" and q.query):
        if len(q.query.strip()) < 2:
            raise HTTPException(422, "topic")
        payload = desk_research.Query(region=q.region, city=q.city, query=q.query)
        if desk_research.prepare(payload)["state"] != "results":
            raise HTTPException(422, "topic")
    if q.kind == "letter" and not q.summary.strip() and not q.wages:
        raise HTTPException(422, "letter")
    if (
        q.kind == "pay"
        and not q.wages
        and not (case or {}).get("last_departure_check", {})
        and not (case or {}).get("monthly_paychecks")
    ):
        raise HTTPException(422, "pay")
    if q.kind == "bundle" and not (
        q.summary.strip()
        or q.narrative.strip()
        or q.evidence
        or q.wages
        or (case or {}).get("last_departure_check")
    ):
        raise HTTPException(422, "facts")


@router.post("/run")
async def run(q: Request):
    if q.kind == "monitor":
        raise HTTPException(422, "topic")
    case = snapshot(q)
    validate(q, case)
    try:
        async with asyncio.timeout(17):
            reports, log = await service_mcp.run(q, case)
            delivery_review.check_pay(q, reports, studio.math_review)
            delivery_review.check_evidence(q, reports)
            tool_locale.present(q, reports)
            files = await asyncio.to_thread(service_files.make_files, q, reports, case)
            delivery = delivery_review.inventory(q, reports, files, case=case)
            bundle = await asyncio.to_thread(export_check.checked_zip, q, reports, files)
    except (TimeoutError, ValueError, RuntimeError, KeyError, TypeError):
        raise HTTPException(503, "retry") from None
    if case:
        snapshot(q)
    return {
        "reports": reports,
        "steps": log,
        "files": files,
        "zip": bundle,
        "delivery": delivery,
    }


@router.post("/project")
async def project(p: studio.Project):
    if not institution.enabled():
        return await _project(p)
    start = time.monotonic()
    status = "failed"
    try:
        result = await _project(p)
        status = result["delivery"]["state"]
        if status == "ready" and any(
            result["metrics"][k]
            for k in ("failed_steps", "fallbacks", "incomplete_sources")
        ):
            status = "degraded"
        return result
    finally:
        try:
            await asyncio.to_thread(institution.capture, status, studio.elapsed(start))
        except (sqlite3.Error, OSError, ValueError):
            logging.getLogger(__name__).warning("pilot metrics unavailable")


async def _project(p: studio.Project):
    started = time.monotonic()
    task = p.task()
    if p.replies and any(
        desk_research.kb.places(text, p.region, p.city) != (p.region, p.city)
        for text in (p.replies.latest, p.replies.previous)
        if text
    ):
        raise HTTPException(409, "region")
    case = snapshot(task)
    validate(task, case)
    try:
        async with asyncio.timeout(19):
            result = await studio.execute(p, task, case)
            delivery_review.check_evidence(task, result["reports"])
            tool_locale.present(task, result["reports"], result)
            result["record"] = case_record.attach(p, result)
            result["assurance"] = await assurance.inspect(p, result)
            prepared = time.monotonic()
            missing = []
            files = await asyncio.to_thread(
                service_files.make_files, task, result["reports"], case, missing=missing
            )
            result["missing"] = missing
            if missing:
                case_record.mark_partial(p, result)
            result["delivery"] = delivery_review.inventory(
                task, result["reports"], files, missing, case=case
            )
            bundle = await asyncio.to_thread(
                export_check.checked_zip, task, result["reports"], files
            )
            assurance.finish(p, result)
            result["metrics"] = {
                "prepare_ms": round((prepared - started) * 1000),
                "export_ms": studio.elapsed(prepared),
                "planner": result["followup"]["planner"],
                "fallbacks": sum(x["state"] == "fallback" for x in result["steps"]),
                "open_questions": result["record"]["pending"],
                "failed_steps": sum(x["state"] == "failed" for x in result["steps"]),
                "incomplete_sources": sum(
                    bool(x["failed"]) for x in result["branches"]
                ),
                "files": result["delivery"]["state"],
            }
    except (
        TimeoutError,
        ValueError,
        RuntimeError,
        KeyError,
        TypeError,
        ArithmeticError,
    ):
        raise HTTPException(503, "retry") from None
    if case:
        snapshot(task)
    return dict(**result, files=files, zip=bundle, elapsed_ms=studio.elapsed(started))


@router.post("/edition")
async def edition(p: studio.Edition):
    report = {
        "title": p.title,
        "summary": p.content,
        "sections": [],
        "links": [],
        "sheets": {},
    }

    # User content must never become a path, a template or a hyperlink.
    def render():
        import base64

        lines = list(
            service_files.contents(
                report,
                "BayLabor   /   "
                + tool_locale.text(p.lang, p.city or p.region)
                + tool_locale.text(p.lang, "   /   编辑副本 · 请复核"),
            )
        )
        return {
            "docx": base64.b64encode(service_files.word(lines)).decode("ascii"),
            "pdf": base64.b64encode(service_files.pdf(lines, p.region == "HK")).decode(
                "ascii"
            ),
        }

    return await asyncio.to_thread(render)


async def docling(raw):
    """Operator-enabled loopback only. No URLs or user-controlled filenames accepted."""
    if (
        os.getenv("BAYLABOR_LOCAL_DOCLING") != "1"
        or not raw.startswith(b"%PDF-")
        or len(raw) > 5242880
    ):
        raise ValueError("disabled")
    headers = {}
    if os.getenv("BAYLABOR_DOCLING_API_KEY"):
        headers["X-Api-Key"] = os.environ["BAYLABOR_DOCLING_API_KEY"]
    async with (
        asyncio.timeout(18),
        httpx.AsyncClient(timeout=16, follow_redirects=False, trust_env=False) as c,
        c.stream(
            "POST",
            "http://127.0.0.1:5001/v1/convert/file",
            headers=headers,
            files={"files": ("document.pdf", raw, "application/pdf")},
            data={
                "to_formats": "text",
                "do_ocr": "true",
                "image_export_mode": "placeholder",
                "enable_remote_services": "false",
            },
        ) as r,
    ):
        import json

        data = json.loads(await public_search.bounded(r, 450000))
        text = data["document"]["text_content"].strip()
        if not text:
            raise ValueError("empty")
        return {"text": text[:12000], "kind": "docling", "partial": len(text) > 12000}


class SourceRecheck(worker_mcp.Lookup):
    lang: Literal["zh-CN", "zh-HK", "en"] = "zh-CN"
    ids: list[str] = Field(min_length=1, max_length=5)


_recent_reads = {}


@router.post("/recheck")
async def recheck(scope: SourceRecheck):
    # No dossier, free text, remote URLs, credentials or client-provided excerpts.
    if (
        scope.topic not in studio.TOPICS[scope.region]
        or (scope.region == "HK" and scope.city)
        or len(set(scope.ids)) != len(scope.ids)
        or any(len(code) != 20 for code in scope.ids)
    ):
        raise HTTPException(422, "scope")
    label = studio.TERMS[scope.topic][0]
    plan = desk_research.prepare(
        desk_research.Query(region=scope.region, city=scope.city, query=label)
    )
    if plan.get("topic") != scope.topic:
        raise HTTPException(409, "changed")
    sources = dict(plan["rows"])
    alternate = desk_research.backup_plan(scope.region, scope.topic, sources)
    if alternate:
        sources[alternate[1]] = alternate[2]
    choices = {
        source_audit.page_id(url): (url, meta)
        for url, meta in sources.items()
        if meta["kind"] in ("law", "guide")
        and studio.approved(dict(meta, url=url), scope)
    }
    if not set(scope.ids).issubset(choices):
        raise HTTPException(409, "changed")

    now = time.monotonic()
    keys = [(scope.region, scope.topic, code) for code in scope.ids]
    if any(_recent_reads.get(k, 0) > now for k in keys):
        raise HTTPException(429, "retry")
    _recent_reads.update({k: now + 12 for k in keys})

    async def read(code):
        url, meta = choices[code]
        try:
            async with asyncio.timeout(3.6):
                result = await desk_research.check_page(url, scope.topic, refresh=True)
        except (TimeoutError, OSError, RuntimeError, ValueError):
            result = {}
        state = result.get("state", "unavailable")
        return {
            "id": code,
            "title": meta["title"],
            "url": url,
            "state": state,
            "at": source_audit.checked_at(studio.live_lookup.clock()),
            "excerpt": result.get("excerpt", "")[:200] if state == "match" else "",
        }

    rows = await asyncio.gather(*(read(code) for code in scope.ids))
    for row in rows:
        row["title"] = tool_locale.text(scope.lang, row["title"])
    lines = [
        (
            0,
            "BayLabor   /   "
            + tool_locale.text(scope.lang, scope.city or scope.region),
        ),
        (1, tool_locale.text(scope.lang, label + " · 法规与指引补查单")),
        (
            2,
            tool_locale.text(
                scope.lang,
                "仅列本次重读结果。原始文件包保留首次核查记录。关键词命中仍须核对适用范围与生效日期。",
            ),
        ),
    ]
    for row in rows:
        lines.extend(
            [
                (3, row["title"]),
                (
                    2,
                    tool_locale.text(scope.lang, source_audit.STATES[row["state"]])
                    + " · "
                    + row["at"],
                ),
                (2, row["excerpt"]),
                (2, row["url"]),
            ]
        )
    try:
        pdf = base64.b64encode(
            await asyncio.to_thread(service_files.pdf, lines, scope.region == "HK")
        ).decode("ascii")
    except (OSError, RuntimeError, ValueError, TypeError):
        pdf = ""
    return {"rows": rows, "pdf": pdf}
