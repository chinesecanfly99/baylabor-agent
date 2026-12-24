"""Production-Hardened FastAPI Async Server for BayLabor Guard (工合通) v2.0.

Big-Tech Product Architecture ("Shared Neuro-Symbolic Middle Platform, Distinct Form-Factor Frontends,
Silent Zero-PII Backend Audit Logs, Headless MCP 2.x Integration"):

  1. B-End PC Web SaaS Workspace (5 Non-Overlapping Enterprise Modules):
     - Module 1: Dismissal Risk & Boss Savings Decision (`POST /api/v2/analyze`, `/hr/approval-sheet`, `/hr/termination-letter`)
     - Module 2: Contract X-Ray Redliner & 1-Click 2026 Rewrite (`POST /api/v2/hr/contract-redline[/upload]`)
     - Module 3: Monthly Part-Time '468' & SMW 43.1 Batch CSV Radar (`POST /api/v2/hr/roster-scan[/upload]`)
     - Module 4: Neuro-Symbolic 3-Agent Adversarial War-Room + ZOPA (`POST /api/v2/war-room[/stream]`)
     - Module 5: GBA Cross-Border TCO Comparator (HK vs. SZ) & HR Statutory Compliance Calendar
                 (`POST /api/v2/hr/crossborder-tco`, `GET /api/v2/hr/compliance-calendar`)
  2. C-End Mobile-First H5 / Mini-Program-Style Worker Triage (Zero registration, zero jargon):
     - Clean 3-Step consumer flow + real file evidence upload (`POST /api/v2/worker/evidence-upload`)
     - Lightweight C-End ZOPA negotiation anchor & 2-round HR Rebuttal (`POST /api/v2/rehearsal/stream`)
  3. Hidden Admin / Judge Portal:
     - Zero-PII Silent Backend Compliance Audit Log (`GET /api/v2/admin/audit-logs`)
     - Live Law Hot-Swap (Stage -> Approve) & Privacy-Safe Real-Life Case Ingestion
     - 6-Tool Headless MCP 2.x Server Playground (`GET /api/v2/mcp/tools`, `POST /api/v2/mcp/call`)
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .audit_store import list_audit_events, record_module_audit_event
from .contract_redliner import (
    SAMPLE_HK_LEGACY_CONTRACT,
    analyze_and_redline_contract,
    parse_uploaded_file_bytes,
)
from .crossborder_tco import build_hr_compliance_calendar, compare_hk_vs_sz_tco
from .docx_exporter import (
    build_approval_sheet_docx,
    build_missing_evidence_checklist_docx,
    build_personal_rights_report_docx,
    build_revised_contract_docx,
    build_termination_letter_docx,
)
from .hr_advisor import render_hr_approval_sheet, render_termination_notice_draft
from .knowledge_sync import (
    approve_and_publish_policy_update,
    ingest_real_life_case,
    list_all_precedents,
    list_policy_sync_state,
    stage_policy_update,
)
from .mcp_server import MCP_TOOL_REGISTRY
from .orchestrator import analyze_case, handle_rehearsal_turn
from .platform_settings import (
    PROVIDER_PRESETS,
    get_feedback_dashboard,
    get_public_llm_config,
    get_tenant_settings,
    submit_feedback,
    test_im_webhook,
    test_llm_connectivity,
    triage_feedback_ticket,
    update_tenant_settings,
)
from .policy_registry import list_all_policies
from .privacy_vault import EphemeralPrivacyVault
from .roster_radar import SAMPLE_ROSTER_CSV, decode_csv_bytes, scan_roster_csv
from .schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    HKCaseInput,
    RehearsalTurnRequest,
    RehearsalTurnResponse,
)
from .supervisor_agent import run_pre_payroll_gateway, run_supervisor_turn
from .thread_store import delete_thread_state
from .ui_html import CONSOLE_HTML
from .war_room import run_three_agent_war_room
from . import admin, accounts, personal_ai
from .agent import run_agent
from .action_desk import router as desk_router
from .desk_jobs import router as jobs_router
from . import deliverable_mcp, referral, review_api, service_api
from .desk_research import router as research_router
from .desk_mail import router as mail_router
from .case_kit import build_kit
from .worker_guidance import guided_consult, guided_paycheck, follow_up
from .worker_archive import (
    SUPPORTED_PRC_CITIES,
    add_dossier_reminder,
    clear_all_dossiers,
    delete_dossier,
    delete_dossier_reminder,
    delete_paycheck_month,
    get_dossier_if_exists,
    get_or_create_dossier,
    list_dossiers,
    save_dossier_state,
    set_dossier_save_consent,
    update_dossier_region,
    withdraw_dossier_confirmations,
)
from .worker_coach import run_worker_negotiation_coach
from .coach_dialogue import router as coach_router
from .signing import router as signing_router
from .promises import router as promises_router
from .work_news import router as news_router
from .community import router as community_router
from .careers import router as career_router
from .worker_contract_check import (
    SAMPLE_WORKER_CONTRACT_HK,
    SAMPLE_WORKER_CONTRACT_PRC,
    analyze_worker_contract,
)
from .worker_offer import compare_personal_offers
from .worker_paycheck_check import (
    extract_personal_document_honestly,
    run_personal_paycheck_check,
)
from .worker_schemas import (
    OfferCompareRequest,
    PaycheckEntryInput,
    PersonalReportExportRequest,
    ReminderCreateRequest,
    WorkerCoachRequest,
    WorkerConsultRequest,
    WorkerContractCheckRequest,
    WorkerRegionUpdateRequest,
)


app = FastAPI(
    title=f"BayLabor Agent (工合通) v{__version__.rsplit('.', 1)[0]} — Worker-First Personal AI Labor Rights Advisor",
    description="个人 AI 劳动权益顾问（香港 Cap.57/608 + 中国内地 5 城）｜公司有 HR，你也应该有。",
    version=__version__,
)

app.include_router(admin.router)
app.include_router(personal_ai.router)
app.include_router(accounts.router)
app.include_router(coach_router)
app.include_router(signing_router)
app.include_router(promises_router)
app.include_router(news_router)
app.include_router(community_router)
app.include_router(career_router)
app.include_router(desk_router)
app.include_router(service_api.router)
app.include_router(review_api.router)
app.include_router(referral.router)
app.include_router(jobs_router)


@app.post("/api/v3/worker/desk/index")
async def build_index(req: deliverable_mcp.IndexRequest):
    from fastapi.responses import Response
    try:
        data = await deliverable_mcp.build(req)
    except Exception:
        # Pure function. Safe to retry locally, without a remote document service.
        document = await asyncio.to_thread(deliverable_mcp.index_document, req)
        document.headers["X-BayLabor-Builder"] = "local-fallback"
        return document
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition":'attachment; filename="BayLabor-evidence.docx"',
                             "X-BayLabor-Builder":"local-mcp"})


@app.post("/api/v3/worker/desk/calendar")
async def build_calendar(req: deliverable_mcp.FollowUp):
    from fastapi.responses import Response
    try:
        raw = await deliverable_mcp.build(req)
        builder = "local-mcp"
    except Exception:
        raw = deliverable_mcp.render_calendar(req)["ics"].encode()
        builder = "local-fallback"
    return Response(raw, media_type="text/calendar", headers={
        "Content-Disposition": 'attachment; filename="BayLabor.ics"',
        "X-BayLabor-Builder": builder,
    })


app.include_router(research_router)
app.include_router(mail_router)
_PUBLIC = Path(__file__).resolve().with_name("web")
app.mount("/app", StaticFiles(directory=_PUBLIC), name="public_assets")


@app.get("/sw.js", include_in_schema=False)
async def service_worker():
    return FileResponse(_PUBLIC / "sw.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@app.get("/api/v3/worker/session")
async def session_status():
    # Only safe booleans for the static frontend, no identity, drafts, keys or case data.
    return {"ready": True, "model": get_public_llm_config()["api_key_configured"],
            "auth": bool(accounts.methods())}

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
RATE_LIMIT_MAX = 180
RATE_LIMIT_WINDOW = 60.0
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB upload ceiling


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "local"
    now = time.time()
    bucket = _RATE_BUCKETS[client_ip]
    while bucket and now - bucket[0] > RATE_LIMIT_WINDOW:
        bucket.popleft()
    if len(bucket) >= RATE_LIMIT_MAX:
        return JSONResponse(status_code=429, content={"error": "rate_limit_exceeded", "message": "Too many requests"})
    bucket.append(now)

    response = await admin.boundary(request, call_next)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler


@app.exception_handler(RequestValidationError)
async def private_validation_error(request: Request, exc: RequestValidationError):
    if request.url.path.startswith(("/api/v3/worker/desk/", "/api/v3/worker/review/",
                                    "/api/v2/mcp/", "/api/v3/worker/consult")):
        return JSONResponse(status_code=422, content={"detail":"invalid_input"})
    return await request_validation_exception_handler(request, exc)


@app.exception_handler(Exception)
async def sanitized_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "message": "系统内部处理异常，已触发安全隔离机制（Fail-Closed），请稍后重试。",
        },
    )


# ==================== Request Schemas ====================

class MCPCallRequest(BaseModel):
    tool_name: str = Field(..., min_length=1, max_length=64)
    arguments: dict[str, Any] = Field(default_factory=dict)


class StagePolicyRequest(BaseModel):
    jurisdiction: str = "HK"
    new_version: str = Field(..., min_length=3, max_length=64)
    effective_date: str
    source_url: str = "https://www.labour.gov.hk/"
    summary: str
    param_changes: dict[str, Any]


class ApprovePolicyRequest(BaseModel):
    update_id: str
    approver: str = "legal_counsel_hk"


class IngestCaseRequest(BaseModel):
    jurisdiction: str = "HK"
    title: str = Field(..., min_length=3, max_length=200)
    raw_facts: str = Field(..., min_length=5, max_length=5000)
    holding_summary: str = Field(..., min_length=5, max_length=2000)
    dispute_tags: list[str] = Field(default_factory=list)
    applicable_statutes: list[str] = Field(default_factory=list)
    authority_tier: str = "COMMUNITY_DESENSITIZED"
    source_url: str = "user_contributed_desensitized"


class ContractRedlineRequest(BaseModel):
    raw_text: str = Field(..., min_length=5, max_length=80000)
    filename: str = Field(default="contract.txt", max_length=200)
    jurisdiction: str = Field(default="AUTO", pattern="^(AUTO|HK|PRC)$")
    tenant_id: str = Field(default="demo_sme_hk", max_length=64)


class RosterScanRequest(BaseModel):
    csv_text: str = Field(..., max_length=200000)
    default_jurisdiction: str | None = Field(default=None, pattern="^(HK|PRC)$")
    ref_date: str | None = Field(default=None, max_length=20)
    tenant_id: str = Field(default="demo_sme_hk", max_length=64)


class WarRoomRequest(BaseModel):
    jurisdiction: str = Field(default="HK", pattern="^(HK|PRC)$")
    user_side: str = Field(default="hr_compliance", pattern="^(hr_compliance|worker_rights)$")
    story: str = Field(default="", max_length=6000)
    hk_input: HKCaseInput | None = None
    prc_total_cny: float | None = Field(default=None, ge=0.0)
    use_sample: bool = False
    tenant_id: str = Field(default="demo_sme_hk", max_length=64)


class CrossBorderTCORequest(BaseModel):
    monthly_gross_hkd: float = Field(default=30000.0, ge=5000.0, le=500000.0)
    headcount: int = Field(default=5, ge=1, le=5000)
    planned_tenure_years: float = Field(default=3.0, ge=0.5, le=30.0)
    hkd_to_cny: float = Field(default=0.92, ge=0.5, le=1.5)


class AgentTurnRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=12000)
    mode: str = Field(default="enterprise_copilot", pattern="^(enterprise_copilot|worker_chat)$")
    role: str = Field(default="hr_compliance", pattern="^(hr_compliance|worker_rights)$")
    jurisdiction: str = Field(default="AUTO", pattern="^(AUTO|HK|PRC)$")
    file_name: str | None = Field(default=None, max_length=200)
    file_text: str | None = Field(default=None, max_length=120000)
    confirmed_overrides: dict[str, Any] = Field(default_factory=dict)
    tenant_id: str = Field(default="demo_sme_hk", max_length=64)
    thread_id: str | None = Field(default=None, max_length=80)
    use_sample: bool = False
    resume_pending: bool = False
    city: str | None = Field(default=None, max_length=32)


class PrePayrollGatewayRequest(BaseModel):
    batch_name: str = Field(default="港深跨境发薪合规复核批次", max_length=160)
    csv_text: str | None = Field(default=None, max_length=200000)
    use_sample: bool = False


class TenantSettingsUpdateRequest(BaseModel):
    ui_lang: str | None = Field(default=None, pattern="^(zh-CN|zh-HK|en)$")
    default_jurisdiction: str | None = Field(default=None, pattern="^(HK|PRC)$")
    fx_hkd_to_cny: float | None = Field(default=None, ge=0.5, le=1.5)
    company_notice_months: float | None = Field(default=None, ge=0.25, le=6.0)
    company_min_annual_leave_days: int | None = Field(default=None, ge=5, le=30)
    strict_hitl_conflict_gate: bool | None = None
    worker_large_font: bool | None = None
    im_webhook_url: str | None = Field(default=None, max_length=400)


class WebhookTestRequest(BaseModel):
    webhook_url: str | None = Field(default=None, max_length=400)


class FeedbackSubmitRequest(BaseModel):
    trace_id: str = Field(default="manual", max_length=64)
    rating: str = Field(..., pattern="^(up|down)$")
    category: str = Field(default="general", max_length=64)
    comment: str = Field(default="", max_length=2000)
    source_mode: str = Field(default="enterprise_copilot", max_length=64)
    tenant_id: str = Field(default="demo_sme_hk", max_length=64)


class FeedbackTriageRequest(BaseModel):
    ticket_id: str = Field(..., min_length=4, max_length=32)
    action: str = Field(..., pattern="^(promote_ci|resolve)$")


# ==================== Core Health, Policy & Module 1 (Dismissal / Triage) ====================

@app.get("/health")
async def health() -> dict[str, Any]:
    llm_pub = get_public_llm_config()
    return {
        "status": "ok",
        "service": f"BayLabor Agent v{__version__.rsplit('.', 1)[0]} (Worker-First Personal AI Advisor)",
        "version": __version__,
        "jurisdictions": ["HK (Cap. 57 / Cap. 608)", "PRC (BJ/SH/GZ/SZ/HZ)"],
        "supported_prc_cities": list(SUPPORTED_PRC_CITIES),
        "mcp_tools_count": len(MCP_TOOL_REGISTRY),
        "llm_mode": llm_pub["active_mode"],
        "llm_provider": llm_pub["provider"],
        "agent_stream": True,
        "llm_configured": llm_pub["api_key_configured"],
        "llm_source": llm_pub["source"],
    }


@app.get("/api/v2/policies")
async def get_policies() -> dict[str, Any]:
    return {"policies": list_all_policies()}


@app.post("/api/v2/analyze", response_model=AnalyzeResponse)
async def api_analyze(req: AnalyzeRequest) -> AnalyzeResponse:
    return await asyncio.to_thread(analyze_case, req)


def _ensure_exportable_response(res: AnalyzeResponse) -> None:
    if res.status != "ok" or res.pending_conflicts or res.net_cash_payable is None:
        raise HTTPException(
            status_code=409,
            detail=f"当前案卷状态为 {res.status}（存在未确认冲突或缺少必要事实），暂停导出正式文档；请先核实确认并完成精算。",
        )


@app.post("/api/v2/hr/approval-sheet", response_class=PlainTextResponse)
async def api_hr_approval_sheet(req: AnalyzeRequest) -> PlainTextResponse:
    req.role = "hr_compliance"
    res = await asyncio.to_thread(analyze_case, req)
    _ensure_exportable_response(res)
    txt = render_hr_approval_sheet(res.model_dump())
    return PlainTextResponse(txt, headers={"Content-Disposition": 'attachment; filename="HR_Compliance_Approval_Sheet.txt"'})


@app.post("/api/v2/hr/termination-letter", response_class=PlainTextResponse)
async def api_hr_termination_letter(req: AnalyzeRequest) -> PlainTextResponse:
    req.role = "hr_compliance"
    res = await asyncio.to_thread(analyze_case, req)
    _ensure_exportable_response(res)
    txt = render_termination_notice_draft(res.model_dump())
    return PlainTextResponse(txt, headers={"Content-Disposition": 'attachment; filename="Compliant_Termination_Notice_Draft.txt"'})


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@app.post("/api/v2/hr/approval-sheet.docx")
async def api_hr_approval_sheet_docx(req: AnalyzeRequest) -> Response:
    req.role = "hr_compliance"
    res = await asyncio.to_thread(analyze_case, req)
    _ensure_exportable_response(res)
    raw = await asyncio.to_thread(build_approval_sheet_docx, res.model_dump())
    return Response(content=raw, media_type=DOCX_MIME, headers={"Content-Disposition": 'attachment; filename="BayLabor_Executive_Approval_Sheet.docx"'})


@app.post("/api/v2/hr/termination-letter.docx")
async def api_hr_termination_letter_docx(req: AnalyzeRequest) -> Response:
    req.role = "hr_compliance"
    res = await asyncio.to_thread(analyze_case, req)
    _ensure_exportable_response(res)
    raw = await asyncio.to_thread(build_termination_letter_docx, res.model_dump())
    return Response(content=raw, media_type=DOCX_MIME, headers={"Content-Disposition": 'attachment; filename="BayLabor_Compliant_Termination_Notice.docx"'})


@app.post("/api/v2/hr/contract-redline.docx")
async def api_hr_contract_redline_docx(req: ContractRedlineRequest) -> Response:
    red = await asyncio.to_thread(analyze_and_redline_contract, req.raw_text, req.filename, req.jurisdiction)
    raw = await asyncio.to_thread(build_revised_contract_docx, red)
    return Response(content=raw, media_type=DOCX_MIME, headers={"Content-Disposition": 'attachment; filename="BayLabor_2026_Compliant_Contract.docx"'})


# ==================== Module 2: Contract X-Ray Redliner & 2026 Rewrite ====================

@app.get("/api/v2/hr/contract-sample")
async def api_contract_sample() -> dict[str, str]:
    return {"filename": "2023_HK_Legacy_Employment_Contract.txt", "raw_text": SAMPLE_HK_LEGACY_CONTRACT}


@app.post("/api/v2/hr/contract-redline")
async def api_contract_redline(req: ContractRedlineRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    result = await asyncio.to_thread(analyze_and_redline_contract, req.raw_text, req.filename, req.jurisdiction)
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="B_END_CONTRACT_REDLINE",
        role="hr_compliance",
        jurisdiction=result.get("jurisdiction", "HK+PRC"),
        module_name="redline_employment_contract",
        pii_redacted_count=result["pii_redacted_count"],
        status="TOXIC_DETECTED" if result["p0_critical_count"] > 0 else "CLEAN",
        latency_ms=ms,
        masked_preview=f"file={req.filename}, juris={result.get('jurisdiction')}, score={result['compliance_score']}, P0={result['p0_critical_count']}",
        tenant_id=req.tenant_id,
    )
    result["latency_ms"] = round(ms, 2)
    return result


@app.post("/api/v2/hr/contract-redline/upload")
async def api_contract_redline_upload(
    file: UploadFile = File(...),
    jurisdiction: str = Form("AUTO"),
) -> dict[str, Any]:
    filename = file.filename or "uploaded_contract.txt"
    low = filename.lower()
    if not (low.endswith(".docx") or low.endswith(".pdf") or low.endswith(".txt")):
        raise HTTPException(status_code=400, detail="仅支持上传 .docx / .pdf / .txt 合同文件")
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 5MB 上限")
    t0 = time.perf_counter()
    extracted = await asyncio.to_thread(parse_uploaded_file_bytes, filename, raw_bytes)
    if not extracted.strip():
        raise HTTPException(status_code=400, detail="未能从文件中提取到有效文字内容，请检查是否为纯图片扫描件")
    eff_juris = jurisdiction if jurisdiction in ("AUTO", "HK", "PRC") else "AUTO"
    result = await asyncio.to_thread(analyze_and_redline_contract, extracted, filename, eff_juris)
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="B_END_CONTRACT_REDLINE",
        role="hr_compliance",
        jurisdiction=result.get("jurisdiction", "HK+PRC"),
        module_name="redline_employment_contract_upload",
        pii_redacted_count=result["pii_redacted_count"],
        status="TOXIC_DETECTED" if result["p0_critical_count"] > 0 else "CLEAN",
        latency_ms=ms,
        masked_preview=f"upload={filename}, juris={result.get('jurisdiction')}, score={result['compliance_score']}, P0={result['p0_critical_count']}",
    )
    result["latency_ms"] = round(ms, 2)
    return result


# ==================== Module 3: Monthly Roster '468' & SMW 43.1 Batch CSV Radar ====================

@app.get("/api/v2/hr/roster-sample")
async def api_roster_sample() -> dict[str, str]:
    return {"filename": "2026_12_GBA_Attendance_Roster.csv", "csv_text": SAMPLE_ROSTER_CSV}


@app.post("/api/v2/hr/roster-scan")
async def api_roster_scan(req: RosterScanRequest) -> dict[str, Any]:
    from datetime import date as _date
    t0 = time.perf_counter()
    ref_dt = _date.fromisoformat(req.ref_date) if req.ref_date else None
    result = await asyncio.to_thread(scan_roster_csv, req.csv_text, ref_dt, req.default_jurisdiction)
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="B_END_ROSTER_RADAR",
        role="hr_compliance",
        jurisdiction=req.default_jurisdiction or "HK+PRC",
        module_name="scan_roster_468_smw",
        pii_redacted_count=0,
        status=f"RED={result['red_alerts']}_AMBER={result['amber_warnings']}",
        latency_ms=ms,
        masked_preview=f"scanned={result['scanned_count']} staff (codes only, zero names)",
        tenant_id=req.tenant_id,
    )
    result["latency_ms"] = round(ms, 2)
    return result


@app.post("/api/v2/hr/roster-scan/upload")
async def api_roster_scan_upload(
    file: UploadFile = File(...),
    default_jurisdiction: str | None = Form(None),
) -> dict[str, Any]:
    filename = file.filename or "roster.csv"
    if not filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="请上传标准 .csv 格式的排班考勤花名册")
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="CSV 文件超过 5MB 上限")
    csv_text = decode_csv_bytes(raw_bytes)
    eff_def = default_jurisdiction if default_jurisdiction in ("HK", "PRC") else None
    t0 = time.perf_counter()
    result = await asyncio.to_thread(scan_roster_csv, csv_text, None, eff_def)
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="B_END_ROSTER_RADAR",
        role="hr_compliance",
        jurisdiction=eff_def or "HK+PRC",
        module_name="scan_roster_468_smw_upload",
        pii_redacted_count=0,
        status=f"RED={result['red_alerts']}_AMBER={result['amber_warnings']}",
        latency_ms=ms,
        masked_preview=f"csv={filename}, scanned={result['scanned_count']}",
    )
    result["filename"] = filename
    result["latency_ms"] = round(ms, 2)
    return result


# ==================== Module 4: Neuro-Symbolic 3-Agent War-Room + ZOPA ====================

@app.post("/api/v2/war-room")
async def api_war_room(req: WarRoomRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    result = await asyncio.to_thread(
        run_three_agent_war_room,
        req.jurisdiction,
        req.user_side,
        req.story,
        req.hk_input,
        req.prc_total_cny,
        req.use_sample,
    )
    ms = (time.perf_counter() - t0) * 1000.0
    anchor = result["zopa"]["statutory_anchor"] if result.get("zopa") else "N/A"
    record_module_audit_event(
        workspace="B_END_WAR_ROOM" if req.user_side == "hr_compliance" else "C_END_WAR_ROOM",
        role=req.user_side,
        jurisdiction=req.jurisdiction,
        module_name="three_agent_war_room_zopa",
        pii_redacted_count=result["pii_redacted_count"],
        status="ADJUDICATED" if result.get("status") == "ok" else "NEED_MORE",
        latency_ms=ms,
        masked_preview=f"side={req.user_side}, anchor={anchor} {result['currency']}",
        tenant_id=req.tenant_id,
    )
    result["latency_ms"] = round(ms, 2)
    return result


@app.post("/api/v2/war-room/stream")
async def api_war_room_stream(req: WarRoomRequest):
    t0 = time.perf_counter()
    result = await asyncio.to_thread(
        run_three_agent_war_room,
        req.jurisdiction,
        req.user_side,
        req.story,
        req.hk_input,
        req.prc_total_cny,
        req.use_sample,
    )
    ms = (time.perf_counter() - t0) * 1000.0
    anchor = result["zopa"]["statutory_anchor"] if result.get("zopa") else "N/A"
    record_module_audit_event(
        workspace="B_END_WAR_ROOM" if req.user_side == "hr_compliance" else "C_END_WAR_ROOM",
        role=req.user_side,
        jurisdiction=req.jurisdiction,
        module_name="three_agent_war_room_sse",
        pii_redacted_count=result["pii_redacted_count"],
        status="ADJUDICATED_SSE" if result.get("status") == "ok" else "NEED_MORE",
        latency_ms=ms,
        masked_preview=f"side={req.user_side}, anchor={anchor} {result['currency']}",
        tenant_id=req.tenant_id,
    )

    async def event_gen():
        yield f"data: {json.dumps({'type': 'start', 'jurisdiction': result['jurisdiction'], 'currency': result['currency'], 'pii_redacted_count': result['pii_redacted_count']}, ensure_ascii=False)}\n\n"
        for turn in result["transcript"]:
            await asyncio.sleep(0.18)
            yield f"data: {json.dumps({'type': 'round', **turn}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.12)
        done = {
            "type": "done",
            "currency": result["currency"],
            "zopa": result["zopa"],
            "negotiation_playbook": result["negotiation_playbook"],
            "latency_ms": round(ms, 2),
        }
        yield f"data: {json.dumps(done, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


# ==================== Module 5: Cross-Border TCO & HR Compliance Calendar ====================

@app.post("/api/v2/hr/crossborder-tco")
async def api_crossborder_tco(req: CrossBorderTCORequest) -> dict[str, Any]:
    return await asyncio.to_thread(
        compare_hk_vs_sz_tco,
        req.monthly_gross_hkd,
        req.headcount,
        req.planned_tenure_years,
        req.hkd_to_cny,
    )


@app.get("/api/v2/hr/compliance-calendar")
async def api_compliance_calendar() -> dict[str, Any]:
    items = build_hr_compliance_calendar()
    return {"count": len(items), "deadlines": items}


# ==================== C-End Real Evidence File Upload Helper ====================

@app.post("/api/v2/worker/evidence-upload")
async def api_worker_evidence_upload(file: UploadFile = File(...)) -> dict[str, Any]:
    filename = file.filename or "evidence.txt"
    low = filename.lower()
    if not (low.endswith(".docx") or low.endswith(".pdf") or low.endswith(".txt")):
        raise HTTPException(status_code=400, detail="请上传 .docx / .pdf / .txt 格式的合同、工资单或解雇通知文件")
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 5MB 上限")
    t0 = time.perf_counter()
    extracted = await asyncio.to_thread(parse_uploaded_file_bytes, filename, raw_bytes)
    vault = EphemeralPrivacyVault()
    masked = vault.sanitize_and_mask(extracted)
    pii_cnt = sum(vault.counters.values())
    doc_type = "payslip" if any(k in low or k in extracted for k in ("流水", "工资", "薪金", "payslip", "salary")) else "contract"
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="C_END_EVIDENCE_UPLOAD",
        role="worker_rights",
        jurisdiction="AUTO",
        module_name="worker_evidence_extract",
        pii_redacted_count=pii_cnt,
        status="EXTRACTED",
        latency_ms=ms,
        masked_preview=f"upload, chars={len(extracted)}, pii_masked={pii_cnt}",
        tenant_id="public_worker",
    )
    return {
        "filename": filename,
        "doc_type": doc_type,
        "extracted_text": extracted[:6000],
        "masked_preview": masked[:240],
        "char_count": len(extracted),
        "pii_detected_count": pii_cnt,
    }


# ==================== Admin: Silent Audit Logs, Law Hot-Swap, Case Sync & MCP 2.x ====================

@app.get("/api/v2/admin/audit-logs")
async def api_admin_audit_logs(limit: int = 30, tenant_id: str | None = None) -> dict[str, Any]:
    logs = list_audit_events(limit=limit, tenant_id=tenant_id)
    return {"count": len(logs), "logs": logs}


@app.get("/api/v2/admin/policy-sync")
async def api_policy_sync_state() -> dict[str, Any]:
    return list_policy_sync_state()


@app.post("/api/v2/admin/policy-updates/stage")
async def api_stage_policy_update(req: StagePolicyRequest) -> dict[str, Any]:
    return stage_policy_update(
        jurisdiction=req.jurisdiction,
        new_version=req.new_version,
        effective_date=req.effective_date,
        source_url=req.source_url,
        summary=req.summary,
        param_changes=req.param_changes,
    )


@app.post("/api/v2/admin/policy-updates/approve")
async def api_approve_policy_update(req: ApprovePolicyRequest) -> dict[str, Any]:
    try:
        return approve_and_publish_policy_update(req.update_id, approver=req.approver)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/v2/cases/precedents")
async def api_list_precedents() -> dict[str, Any]:
    items = list_all_precedents()
    return {"count": len(items), "cases": items}


@app.post("/api/v2/admin/cases/ingest")
async def api_ingest_case(req: IngestCaseRequest) -> dict[str, Any]:
    return ingest_real_life_case(
        jurisdiction=req.jurisdiction,
        title=req.title,
        raw_facts=req.raw_facts,
        holding_summary=req.holding_summary,
        dispute_tags=req.dispute_tags,
        applicable_statutes=req.applicable_statutes,
        authority_tier=req.authority_tier,
        source_url=req.source_url,
    )


@app.post("/api/v2/rehearsal", response_model=RehearsalTurnResponse)
async def api_rehearsal(req: RehearsalTurnRequest) -> RehearsalTurnResponse:
    return await asyncio.to_thread(handle_rehearsal_turn, req)


@app.post("/api/v2/rehearsal/stream")
async def api_rehearsal_stream(req: RehearsalTurnRequest):
    res = await asyncio.to_thread(handle_rehearsal_turn, req)

    async def event_gen():
        meta = {
            "type": "meta",
            "trace_id": res.trace_id,
            "persona": res.persona,
            "pii_redacted_count": res.pii_redacted_count,
            "llm_mode": res.llm_mode,
        }
        yield f"data: {json.dumps(meta, ensure_ascii=False)}\n\n"
        text = res.challenge_reply
        for idx in range(0, len(text), 18):
            yield f"data: {json.dumps({'type': 'delta', 'content': text[idx:idx+18]}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.015)
        done = {
            "type": "done",
            "vulnerability_flagged": res.vulnerability_flagged,
            "recommended_evidence": res.recommended_evidence,
            "guardrail": res.guardrail.model_dump(),
            "latency_ms": res.latency_ms,
        }
        yield f"data: {json.dumps(done, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.get("/api/v2/mcp/tools")
async def api_list_mcp_tools() -> dict[str, Any]:
    return {
        "server": "BayLabor-Guard-MCP",
        "protocol": "Model Context Protocol (MCP 2.x)",
        "tools": [{"name": n, "description": m["description"]} for n, m in MCP_TOOL_REGISTRY.items()],
    }


@app.post("/api/v2/mcp/call")
async def api_call_mcp_tool(payload: MCPCallRequest) -> dict[str, Any]:
    entry = MCP_TOOL_REGISTRY.get(payload.tool_name)
    if not entry:
        raise HTTPException(status_code=404, detail="Unknown MCP tool")
    try:
        result = await asyncio.to_thread(entry["fn"], **payload.arguments)
        return {"tool_name": payload.tool_name, "ok": True, "result": result}
    except (TypeError, ValueError, KeyError):
        raise HTTPException(status_code=400, detail="Invalid tool arguments") from None


# ==================== Agent-Native Supervisor & Pre-Payroll Compliance Firewall ====================

@app.post("/api/v2/agent/turn")
async def api_agent_turn(req: AgentTurnRequest) -> dict[str, Any]:
    return await asyncio.to_thread(
        run_supervisor_turn,
        message=req.message,
        mode=req.mode,
        role=req.role,
        jurisdiction=req.jurisdiction,
        file_name=req.file_name,
        file_text=req.file_text,
        confirmed_overrides=req.confirmed_overrides,
        tenant_id=req.tenant_id,
        thread_id=req.thread_id,
        use_sample=req.use_sample,
        resume_pending=req.resume_pending,
        city=req.city,
    )


@app.post("/api/v2/agent/turn-with-file")
async def api_agent_turn_with_file(
    message: str = Form("请帮我分析这份上传的文件并给出合规建议"),
    mode: str = Form("enterprise_copilot"),
    role: str = Form("hr_compliance"),
    jurisdiction: str = Form("AUTO"),
    thread_id: str | None = Form(None),
    use_sample: bool = Form(False),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    filename = file.filename or "upload.txt"
    low = filename.lower()
    if not (low.endswith(".docx") or low.endswith(".pdf") or low.endswith(".csv") or low.endswith(".txt")):
        raise HTTPException(status_code=400, detail="仅支持上传 .docx / .pdf / .csv / .txt 文件")
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 5MB 上限")
    if low.endswith(".csv"):
        extracted = decode_csv_bytes(raw_bytes)
    else:
        extracted = await asyncio.to_thread(parse_uploaded_file_bytes, filename, raw_bytes)
    if not extracted.strip():
        raise HTTPException(status_code=400, detail="未能从文件中提取到有效文字，请确认非纯图片扫描件")
    eff_juris = jurisdiction if jurisdiction in ("AUTO", "HK", "PRC") else "AUTO"
    return await asyncio.to_thread(
        run_supervisor_turn,
        message=message,
        mode=mode,
        role=role,
        jurisdiction=eff_juris,
        file_name=filename,
        file_text=extracted,
        thread_id=thread_id,
        use_sample=use_sample,
    )


@app.delete("/api/v2/agent/threads/{thread_id}")
async def api_delete_thread(thread_id: str, tenant_id: str = "demo_sme_hk") -> dict[str, Any]:
    removed = delete_thread_state(tenant_id, thread_id)
    return {"ok": True, "thread_id": thread_id, "removed_memory": removed}


@app.post("/api/v2/gateway/pre-payroll-check")
async def api_pre_payroll_gateway(req: PrePayrollGatewayRequest) -> dict[str, Any]:
    return await asyncio.to_thread(run_pre_payroll_gateway, req.csv_text, req.batch_name, req.use_sample)


# ==================== Platform Settings, BYOK LLM API Gateway & Feedback Flywheel ====================

@app.get("/api/v2/settings")
async def api_get_settings() -> dict[str, Any]:
    return {
        "tenant_settings": get_tenant_settings(),
        "llm_gateway": get_public_llm_config(),
        "provider_presets": PROVIDER_PRESETS,
    }


@app.post("/api/v2/settings/tenant")
async def api_update_tenant_settings(req: TenantSettingsUpdateRequest) -> dict[str, Any]:
    return {"tenant_settings": update_tenant_settings(req.model_dump(exclude_none=True))}


@app.post("/api/v2/settings/llm")
async def retired_llm_update():
    raise HTTPException(410, "密钥及地址仅由部署环境配置。请在管理页切换模型。")


@app.post("/api/v2/settings/llm/test")
async def api_test_llm_gateway() -> dict[str, Any]:
    return await asyncio.to_thread(test_llm_connectivity)


@app.post("/api/v2/settings/webhook/test")
async def api_test_im_webhook(req: WebhookTestRequest) -> dict[str, Any]:
    return await asyncio.to_thread(test_im_webhook, req.webhook_url)


@app.post("/api/v2/feedback")
async def api_submit_feedback(req: FeedbackSubmitRequest) -> dict[str, Any]:
    ticket = submit_feedback(
        trace_id=req.trace_id,
        rating=req.rating,
        category=req.category,
        comment=req.comment,
        source_mode=req.source_mode,
        tenant_id=req.tenant_id,
    )
    return {"ok": True, "ticket": ticket}


@app.get("/api/v2/admin/feedback")
async def api_admin_feedback(limit: int = 40) -> dict[str, Any]:
    return get_feedback_dashboard(limit=limit)


@app.post("/api/v2/admin/feedback/triage")
async def api_triage_feedback(req: FeedbackTriageRequest) -> dict[str, Any]:
    try:
        return {"ok": True, "ticket": triage_feedback_ticket(req.ticket_id, req.action)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


# ==================== v3.0 Worker-First Personal AI Labor Rights Advisor APIs ====================

@app.get("/api/v3/worker/demos")
async def api_v3_worker_demos() -> dict[str, Any]:
    from pathlib import Path
    demo_path = Path(__file__).resolve().parents[2] / "data" / "v3_demo_cases.json"
    demos = json.loads(demo_path.read_text(encoding="utf-8")) if demo_path.exists() else {"demos": []}
    return {
        "supported_prc_cities": list(SUPPORTED_PRC_CITIES),
        "sample_contract_hk": SAMPLE_WORKER_CONTRACT_HK,
        "sample_contract_prc": SAMPLE_WORKER_CONTRACT_PRC,
        **demos,
    }


@app.get("/api/v3/worker/dossiers")
async def api_v3_list_dossiers() -> dict[str, Any]:
    return {"dossiers": list_dossiers()}


@app.get("/api/v3/worker/dossiers/{dossier_id}")
async def api_v3_get_dossier(dossier_id: str) -> dict[str, Any]:
    return {"dossier": get_or_create_dossier(dossier_id)}


@app.post("/api/v3/worker/dossiers/region")
async def api_v3_update_dossier_region(req: WorkerRegionUpdateRequest) -> dict[str, Any]:
    updated = update_dossier_region(req.dossier_id, req.jurisdiction, req.city, req.business_date)
    return {"ok": True, "dossier": updated}


@app.post("/api/v3/worker/dossiers/{dossier_id}/consent")
async def api_v3_set_dossier_consent(dossier_id: str, save_consent: bool) -> dict[str, Any]:
    updated = set_dossier_save_consent(dossier_id, bool(save_consent))
    return {"ok": True, "dossier": updated}


@app.delete("/api/v3/worker/dossiers/{dossier_id}")
async def api_v3_delete_dossier(dossier_id: str) -> dict[str, Any]:
    return {"ok": True, "removed": delete_dossier(dossier_id), "dossier_id": dossier_id}


@app.delete("/api/v3/worker/dossiers")
async def api_v3_clear_all_dossiers() -> dict[str, Any]:
    return {"ok": True, "cleared_count": clear_all_dossiers()}


class FollowUpRequest(BaseModel):
    token: str = Field(max_length=64)


@app.post("/api/v3/worker/follow-up")
def api_follow_up(req: FollowUpRequest):
    return {"action_plan": follow_up(req.token)}


@app.post("/api/v3/worker/consult")
async def api_v3_worker_consult(req: WorkerConsultRequest, request: Request) -> dict[str, Any]:
    if req.agent is not None:
        return await run_agent(req, request.headers.get("accept", ""))
    return await asyncio.to_thread(guided_consult, req)


@app.post("/api/v3/worker/consult-with-file")
async def api_v3_worker_consult_with_file(
    request: Request,
    dossier_id: str = Form("wrk_default"),
    message: str = Form("请帮我核查这份上传的材料"),
    jurisdiction: str = Form("UNSET"),
    city: str | None = Form(None),
    business_date: str | None = Form(None),
    task_focus: str = Form("auto"),
    ui_lang: str | None = Form(None),
    save_to_archive: bool = Form(True),
    defer_guidance: bool = Form(False),
    use_live_llm: bool = Form(False),
    guidance_goal: str = Form("next"),
    source_mode: str = Form("off"),
    agent_context: str | None = Form(None, max_length=60000),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    filename = file.filename or "upload.txt"
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    lang = ui_lang if ui_lang in ("en", "zh-HK", "zh-CN") else None
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail={
            "en": "The file exceeds the 5 MB limit.", "zh-HK": "檔案大小超過 5 MB 上限。"
        }.get(lang, "文件超过 5MB 上限"))
    ext = await asyncio.to_thread(extract_personal_document_honestly, filename, raw_bytes)
    if ext["extraction_status"] != "extracted":
        warning, question = {
            "en": ("No readable text found. This file has not been reviewed.", "Paste the text from your contract or payslip, or enter the figures manually."),
            "zh-HK": ("未能擷取文字，尚未核對檔案內容。", "請貼上僱傭合約或糧單的文字，或手動輸入相關數字。"),
        }.get(lang, (ext["message"], "请复制合同/工资单文字直接粘贴，或在下方手动补录关键数字。"))
        return {
            "trace_id": f"w3-up-{int(time.time())}",
            "dossier_id": dossier_id,
            "status": "unreadable_file",
            "verification_status": "待补资料",
            "extraction": ext,
            "jurisdiction": jurisdiction,
            "city": city,
            "reasoning_mode": "deterministic_rule_mode",
            "pii_redacted_count": 0,
            "tools_invoked": ["honest_document_extractor"],
            "assistant_reply": f"⚠️ {warning}",
            "cards": [{"card_type": "extraction_warning", "title": warning if lang in ("en", "zh-HK") else "⚠️ 无法提取文字层（绝不假装已读图）", "data": ext}],
            "prioritized_questions": [question],
            "can_export_formal_report": False,
            "can_export_missing_checklist": True,
        }
    eff_j = jurisdiction if jurisdiction in ("UNSET", "HK", "PRC") else "UNSET"
    eff_focus = task_focus if task_focus in ("auto", "contract", "paycheck", "departure") else "auto"
    consult_req = WorkerConsultRequest(
        source_mode=source_mode if source_mode in ("official","public") else "off",
        dossier_id=dossier_id,
        message=message,
        jurisdiction=eff_j,
        city=city,
        business_date=business_date,
        task_focus=eff_focus,
        ui_lang=lang,
        file_name=filename,
        file_text=ext["extracted_text"],
        save_to_archive=save_to_archive,
        defer_guidance=defer_guidance,
        use_live_llm=use_live_llm,
        guidance_goal=guidance_goal if guidance_goal in ("evidence", "negotiation") else "next",
    )
    if agent_context is not None:
        from .worker_schemas import AgentContext
        try:
            consult_req.agent = AgentContext.model_validate_json(agent_context)
        except ValueError:
            raise HTTPException(422, "agent_context") from None
        return await run_agent(consult_req, request.headers.get("accept", ""))
    res = await asyncio.to_thread(guided_consult, consult_req)
    res["extraction"] = {
        "extraction_status": ext["extraction_status"],
        "filename": filename,
        "pii_redacted_count": ext["pii_redacted_count"],
        "message": ext["message"],
        "line_count": (ext.get("evidence_packet") or {}).get("line_count", 0),
    }
    return res


@app.post("/api/v3/worker/contract-check")
async def api_v3_worker_contract_check(req: WorkerContractCheckRequest) -> dict[str, Any]:
    cc = await asyncio.to_thread(
        analyze_worker_contract,
        req.raw_text,
        filename=req.filename,
        jurisdiction=req.jurisdiction,
        city=req.city,
        use_sample=req.use_sample,
    )
    d = get_or_create_dossier(req.dossier_id)
    save_dossier_state(req.dossier_id, {
        "jurisdiction": cc["jurisdiction"] if cc["jurisdiction"] in ("HK", "PRC") else d["jurisdiction"],
        "city": req.city if cc["jurisdiction"] == "PRC" else d["city"],
        "last_contract_check": cc,
        "last_response_status": "ok",
    })
    return cc


@app.post("/api/v3/worker/contract-check/upload")
async def api_v3_worker_contract_upload(
    dossier_id: str = Form("wrk_default"),
    jurisdiction: str = Form("UNSET"),
    city: str | None = Form(None),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    filename = file.filename or "contract.txt"
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 5MB 上限")
    ext = await asyncio.to_thread(extract_personal_document_honestly, filename, raw_bytes)
    if ext["extraction_status"] != "extracted":
        return {"status": "unreadable_file", "extraction": ext, "findings": []}
    eff_j = jurisdiction if jurisdiction in ("UNSET", "HK", "PRC") else "UNSET"
    cc = await asyncio.to_thread(
        analyze_worker_contract,
        ext["extracted_text"],
        filename=filename,
        jurisdiction=eff_j,
        city=city,
        use_sample=False,
    )
    cc["extraction"] = ext
    return cc


@app.post("/api/v3/worker/paycheck-check")
async def api_v3_worker_paycheck_check(req: PaycheckEntryInput) -> dict[str, Any]:
    return await asyncio.to_thread(guided_paycheck, req)


@app.post("/api/v3/worker/paycheck-check/upload")
async def api_v3_worker_paycheck_upload(
    dossier_id: str = Form("wrk_default"),
    wage_period: str | None = Form(None),
    defer_guidance: bool = Form(False),
    ui_lang: str | None = Form(None),
    use_live_llm: bool = Form(False),
    guidance_goal: str = Form("next"),
    jurisdiction: str = Form("UNSET"),
    city: str | None = Form(None),
    contract_basic_salary: float | None = Form(None),
    payslip_basic_salary: float | None = Form(None),
    gross_pay: float | None = Form(None),
    net_pay: float | None = Form(None),
    allowances: float | None = Form(None),
    reimbursements: float | None = Form(None),
    deductions: float | None = Form(None),
    hours_worked: float | None = Form(None),
    attendance_status: str | None = Form(None),
    absence_days: float | None = Form(None),
    written_adjustment_status: str | None = Form(None),
    absence_or_adjustment_note: str | None = Form(None),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    filename = file.filename or "payslip.txt"
    raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 5MB 上限")
    clean_wp = (wage_period or "").strip() or None
    if clean_wp and not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", clean_wp):
        raise HTTPException(status_code=422, detail=f"无效工资期格式：{clean_wp}，请使用 YYYY-MM（01–12 月）。")
    ext = await asyncio.to_thread(extract_personal_document_honestly, filename, raw_bytes)
    if ext["extraction_status"] != "extracted":
        return {"status": "unreadable_file", "extraction": ext, "overall_status": "待补资料"}
    eff_j = jurisdiction if jurisdiction in ("UNSET", "HK", "PRC") else "UNSET"
    eff_att = attendance_status if attendance_status in ("unknown", "full_attendance", "has_absence") else None
    eff_adj = written_adjustment_status if written_adjustment_status in ("unknown", "none", "has_proof") else None
    inp = PaycheckEntryInput(
        dossier_id=dossier_id,
        wage_period=clean_wp,
        defer_guidance=defer_guidance,
        ui_lang=ui_lang if ui_lang in ("en", "zh-HK", "zh-CN") else None,
        use_live_llm=use_live_llm,
        guidance_goal=guidance_goal if guidance_goal in ("evidence", "negotiation") else "next",
        jurisdiction=eff_j,
        city=city,
        contract_basic_salary=contract_basic_salary,
        payslip_basic_salary=payslip_basic_salary,
        gross_pay=gross_pay,
        net_pay=net_pay,
        allowances=allowances,
        reimbursements=reimbursements,
        deductions=deductions,
        hours_worked=hours_worked,
        attendance_status=eff_att,
        absence_days=absence_days,
        written_adjustment_status=eff_adj,
        absence_or_adjustment_note=absence_or_adjustment_note,
        raw_document_text=ext["extracted_text"],
        filename=filename,
    )
    res = await asyncio.to_thread(guided_paycheck, inp)
    res["extraction"] = {"extraction_status": ext["extraction_status"], "filename": filename, "message": ext["message"]}
    return res


@app.delete("/api/v3/worker/dossiers/{dossier_id}/paychecks/{wage_period}")
async def api_v3_delete_paycheck_month(dossier_id: str, wage_period: str) -> dict[str, Any]:
    return {"ok": True, "removed": delete_paycheck_month(dossier_id, wage_period)}


@app.post("/api/v3/worker/case-kit.zip")
def download_case_kit(req: PersonalReportExportRequest):
    case = get_dossier_if_exists(req.dossier_id)
    if not case:
        raise HTTPException(404, "empty")
    if req.expected_version and req.expected_version != case.get("version"):
        raise HTTPException(409, "version")
    try:
        data = build_kit(case, req.ui_lang)
    except ValueError as exc:
        raise HTTPException(409, "pending" if str(exc) == "pending" else "empty")
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="BayLabor-case-kit.zip"'})


@app.post("/api/v3/worker/report.docx")
async def api_v3_worker_report_docx(req: PersonalReportExportRequest) -> Response:
    dossier = get_dossier_if_exists(req.dossier_id)
    if not dossier:
        raise HTTPException(status_code=404, detail={
            "en": "Case not found. Run a check before exporting.",
            "zh-HK": "找不到個案，請先完成核對再匯出。"
        }.get(req.ui_lang, "未找到对应的个人案卷，请先完成核查后再导出。"))
    if req.export_kind == "missing_checklist":
        raw = await asyncio.to_thread(build_missing_evidence_checklist_docx, dossier, ui_lang=req.ui_lang)
        return Response(
            content=raw,
            media_type=DOCX_MIME,
            headers={"Content-Disposition": 'attachment; filename="BayLabor_Personal_Missing_Evidence_Checklist.docx"'},
        )
    try:
        raw = await asyncio.to_thread(
            build_personal_rights_report_docx,
            dossier,
            ui_lang=req.ui_lang,
            expected_version=req.expected_version,
            expected_jurisdiction=req.expected_jurisdiction,
            expected_business_date=req.expected_business_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return Response(
        content=raw,
        media_type=DOCX_MIME,
        headers={"Content-Disposition": 'attachment; filename="BayLabor_Personal_Labor_Rights_Report.docx"'},
    )


@app.post("/api/v3/worker/coach")
async def api_v3_worker_coach(req: WorkerCoachRequest) -> dict[str, Any]:
    return await asyncio.to_thread(
        run_worker_negotiation_coach,
        req.dossier_id,
        req.user_reply,
        req.turn_index,
        req.use_live_llm,
        req.ui_lang,
    )


@app.post("/api/v3/worker/offer-compare")
async def api_v3_offer_compare(req: OfferCompareRequest) -> dict[str, Any]:
    return await asyncio.to_thread(compare_personal_offers, req)


@app.post("/api/v3/worker/reminders")
async def api_v3_add_reminder(req: ReminderCreateRequest) -> dict[str, Any]:
    rem = add_dossier_reminder(
        req.dossier_id,
        category=req.category,
        title=req.title,
        due_date=req.due_date,
        notes=req.notes,
    )
    return {"ok": True, "reminder": rem}


@app.delete("/api/v3/worker/dossiers/{dossier_id}/reminders/{reminder_id}")
async def api_v3_delete_reminder(dossier_id: str, reminder_id: str) -> dict[str, Any]:
    return {"ok": True, "removed": delete_dossier_reminder(dossier_id, reminder_id)}


@app.get("/guides", response_class=HTMLResponse)
@app.get("/", response_class=HTMLResponse)
async def console_home(request: Request) -> HTMLResponse:
    space = (accounts.account(request) or "guest")[:16]
    # A direct Render visit cannot set a login-flow cookie for a different Netlify domain.
    public = accounts.public_origin()
    enabled = bool(accounts.methods()) and (not public or str(request.base_url).rstrip("/") == public)
    flags = f'data-space="{space}" data-auth="{int(enabled)}"'
    available = get_public_llm_config()["api_key_configured"]
    flags += f' data-model="{int(available)}"'
    html = CONSOLE_HTML.replace("__PUBLIC_ORIGIN__", "")
    return HTMLResponse(html.replace("<body>", "<body " + flags + ">", 1))
