"""Task-level API. External calls require per-run opt-in and cannot be chosen by file content."""

import asyncio
import os
import time

import httpx
from fastapi import APIRouter, HTTPException

from . import desk_research, public_search, service_files, service_mcp, studio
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
            files = await asyncio.to_thread(service_files.make_files, q, reports, case)
            bundle = await asyncio.to_thread(service_files.archive, files)
    except (TimeoutError, ValueError, RuntimeError, KeyError, TypeError):
        raise HTTPException(503, "retry") from None
    if case:
        snapshot(q)
    return {"reports": reports, "steps": log, "files": files, "zip": bundle}


@router.post("/project")
async def project(p: studio.Project):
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
            missing = []
            files = await asyncio.to_thread(
                service_files.make_files, task, result["reports"], case, missing=missing
            )
            result["missing"] = missing
            bundle = await asyncio.to_thread(service_files.archive, files)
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
                "BayLabor   /   " + (p.city or p.region) + "   /   编辑副本 · 请复核",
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
