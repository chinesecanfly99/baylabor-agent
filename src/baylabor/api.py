"""Production-Hardened FastAPI Async Server for BayLabor Guard (湾劳智核) v2.0.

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
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from .audit_store import list_audit_events, record_module_audit_event
from .contract_redliner import (
    SAMPLE_HK_LEGACY_CONTRACT,
    analyze_and_redline_contract,
    parse_uploaded_file_bytes,
)
from .crossborder_tco import build_hr_compliance_calendar, compare_hk_vs_sz_tco
from .docx_exporter import (
    build_approval_sheet_docx,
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
    update_llm_gateway_config,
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


app = FastAPI(
    title="BayLabor Guard (湾劳智核) v2.0 API",
    description="GBA Cross-Border Labor Compliance & Dispute Neuro-Symbolic Multi-Agent Platform",
    version="2.0.0",
)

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

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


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
    tenant_id: str = Field(default="demo_sme_hk", max_length=64)


class RosterScanRequest(BaseModel):
    csv_text: str = Field(..., min_length=5, max_length=200000)
    tenant_id: str = Field(default="demo_sme_hk", max_length=64)


class WarRoomRequest(BaseModel):
    jurisdiction: str = Field(default="HK", pattern="^(HK|PRC)$")
    user_side: str = Field(default="hr_compliance", pattern="^(hr_compliance|worker_rights)$")
    story: str = Field(default="香港裁员与强积金对冲谈判沙盘推演", max_length=6000)
    hk_input: HKCaseInput | None = None
    prc_total_cny: float | None = Field(default=None, ge=0.0)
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
    file_name: str | None = Field(default=None, max_length=200)
    file_text: str | None = Field(default=None, max_length=120000)
    confirmed_overrides: dict[str, Any] = Field(default_factory=dict)
    tenant_id: str = Field(default="demo_sme_hk", max_length=64)
    thread_id: str | None = Field(default=None, max_length=80)


class PrePayrollGatewayRequest(BaseModel):
    batch_name: str = Field(default="2026-12 港深跨境发薪批次 #HSIP-20261225", max_length=160)
    csv_text: str | None = Field(default=None, max_length=200000)


class LLMGatewayUpdateRequest(BaseModel):
    provider: str = Field(default="scnet", max_length=40)
    base_url: str | None = Field(default=None, max_length=300)
    api_key: str | None = Field(default=None, max_length=300)
    flagship_model: str | None = Field(default=None, max_length=120)
    fast_model: str | None = Field(default=None, max_length=120)
    enabled: bool = True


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
        "service": "BayLabor Guard v2.3 (Agent-Native)",
        "jurisdictions": ["HK (Cap. 57 / Cap. 608)", "PRC (BJ/SH/GZ/SZ/HZ)"],
        "mcp_tools_count": len(MCP_TOOL_REGISTRY),
        "llm_mode": llm_pub["active_mode"],
        "llm_provider": llm_pub["provider"],
        "llm_configured": llm_pub["api_key_configured"],
        "llm_source": llm_pub["source"],
    }


@app.get("/api/v2/policies")
async def get_policies() -> dict[str, Any]:
    return {"policies": list_all_policies()}


@app.post("/api/v2/analyze", response_model=AnalyzeResponse)
async def api_analyze(req: AnalyzeRequest) -> AnalyzeResponse:
    return await asyncio.to_thread(analyze_case, req)


@app.post("/api/v2/hr/approval-sheet", response_class=PlainTextResponse)
async def api_hr_approval_sheet(req: AnalyzeRequest) -> PlainTextResponse:
    req.role = "hr_compliance"
    res = await asyncio.to_thread(analyze_case, req)
    txt = render_hr_approval_sheet(res.model_dump())
    return PlainTextResponse(txt, headers={"Content-Disposition": 'attachment; filename="HR_Compliance_Approval_Sheet.txt"'})


@app.post("/api/v2/hr/termination-letter", response_class=PlainTextResponse)
async def api_hr_termination_letter(req: AnalyzeRequest) -> PlainTextResponse:
    req.role = "hr_compliance"
    res = await asyncio.to_thread(analyze_case, req)
    txt = render_termination_notice_draft(res.model_dump())
    return PlainTextResponse(txt, headers={"Content-Disposition": 'attachment; filename="Compliant_Termination_Notice_Draft.txt"'})


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@app.post("/api/v2/hr/approval-sheet.docx")
async def api_hr_approval_sheet_docx(req: AnalyzeRequest) -> Response:
    req.role = "hr_compliance"
    res = await asyncio.to_thread(analyze_case, req)
    raw = await asyncio.to_thread(build_approval_sheet_docx, res.model_dump())
    return Response(content=raw, media_type=DOCX_MIME, headers={"Content-Disposition": 'attachment; filename="BayLabor_Executive_Approval_Sheet.docx"'})


@app.post("/api/v2/hr/termination-letter.docx")
async def api_hr_termination_letter_docx(req: AnalyzeRequest) -> Response:
    req.role = "hr_compliance"
    res = await asyncio.to_thread(analyze_case, req)
    raw = await asyncio.to_thread(build_termination_letter_docx, res.model_dump())
    return Response(content=raw, media_type=DOCX_MIME, headers={"Content-Disposition": 'attachment; filename="BayLabor_Compliant_Termination_Notice.docx"'})


@app.post("/api/v2/hr/contract-redline.docx")
async def api_hr_contract_redline_docx(req: ContractRedlineRequest) -> Response:
    red = await asyncio.to_thread(analyze_and_redline_contract, req.raw_text, req.filename)
    raw = await asyncio.to_thread(build_revised_contract_docx, red)
    return Response(content=raw, media_type=DOCX_MIME, headers={"Content-Disposition": 'attachment; filename="BayLabor_2026_Compliant_Contract.docx"'})


# ==================== Module 2: Contract X-Ray Redliner & 2026 Rewrite ====================

@app.get("/api/v2/hr/contract-sample")
async def api_contract_sample() -> dict[str, str]:
    return {"filename": "2023_HK_Legacy_Employment_Contract.txt", "raw_text": SAMPLE_HK_LEGACY_CONTRACT}


@app.post("/api/v2/hr/contract-redline")
async def api_contract_redline(req: ContractRedlineRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    result = await asyncio.to_thread(analyze_and_redline_contract, req.raw_text, req.filename)
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="B_END_CONTRACT_REDLINE",
        role="hr_compliance",
        jurisdiction="HK+PRC",
        module_name="redline_employment_contract",
        pii_redacted_count=result["pii_redacted_count"],
        status="TOXIC_DETECTED" if result["p0_critical_count"] > 0 else "CLEAN",
        latency_ms=ms,
        masked_preview=f"file={req.filename}, score={result['compliance_score']}, P0={result['p0_critical_count']}",
        tenant_id=req.tenant_id,
    )
    result["latency_ms"] = round(ms, 2)
    return result


@app.post("/api/v2/hr/contract-redline/upload")
async def api_contract_redline_upload(file: UploadFile = File(...)) -> dict[str, Any]:
    filename = file.filename or "uploaded_contract.txt"
    low = filename.lower()
    if not (low.endswith(".docx") or low.endswith(".pdf") or low.endswith(".txt")):
        raise HTTPException(status_code=400, detail="仅支持上传 .docx / .pdf / .txt 合同文件")
    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 5MB 上限")
    t0 = time.perf_counter()
    extracted = await asyncio.to_thread(parse_uploaded_file_bytes, filename, raw_bytes)
    if not extracted.strip():
        raise HTTPException(status_code=400, detail="未能从文件中提取到有效文字内容，请检查是否为纯图片扫描件")
    result = await asyncio.to_thread(analyze_and_redline_contract, extracted, filename)
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="B_END_CONTRACT_REDLINE",
        role="hr_compliance",
        jurisdiction="HK+PRC",
        module_name="redline_employment_contract_upload",
        pii_redacted_count=result["pii_redacted_count"],
        status="TOXIC_DETECTED" if result["p0_critical_count"] > 0 else "CLEAN",
        latency_ms=ms,
        masked_preview=f"upload={filename}, score={result['compliance_score']}, P0={result['p0_critical_count']}",
    )
    result["latency_ms"] = round(ms, 2)
    return result


# ==================== Module 3: Monthly Roster '468' & SMW 43.1 Batch CSV Radar ====================

@app.get("/api/v2/hr/roster-sample")
async def api_roster_sample() -> dict[str, str]:
    return {"filename": "2026_12_GBA_Attendance_Roster.csv", "csv_text": SAMPLE_ROSTER_CSV}


@app.post("/api/v2/hr/roster-scan")
async def api_roster_scan(req: RosterScanRequest) -> dict[str, Any]:
    t0 = time.perf_counter()
    result = await asyncio.to_thread(scan_roster_csv, req.csv_text)
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="B_END_ROSTER_RADAR",
        role="hr_compliance",
        jurisdiction="HK+PRC",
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
async def api_roster_scan_upload(file: UploadFile = File(...)) -> dict[str, Any]:
    filename = file.filename or "roster.csv"
    if not filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="请上传标准 .csv 格式的排班考勤花名册")
    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="CSV 文件超过 5MB 上限")
    csv_text = decode_csv_bytes(raw_bytes)
    t0 = time.perf_counter()
    result = await asyncio.to_thread(scan_roster_csv, csv_text)
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="B_END_ROSTER_RADAR",
        role="hr_compliance",
        jurisdiction="HK+PRC",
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
    )
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="B_END_WAR_ROOM" if req.user_side == "hr_compliance" else "C_END_WAR_ROOM",
        role=req.user_side,
        jurisdiction=req.jurisdiction,
        module_name="three_agent_war_room_zopa",
        pii_redacted_count=result["pii_redacted_count"],
        status="ADJUDICATED",
        latency_ms=ms,
        masked_preview=f"side={req.user_side}, anchor={result['zopa']['statutory_anchor']} {result['currency']}",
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
    )
    ms = (time.perf_counter() - t0) * 1000.0
    record_module_audit_event(
        workspace="B_END_WAR_ROOM" if req.user_side == "hr_compliance" else "C_END_WAR_ROOM",
        role=req.user_side,
        jurisdiction=req.jurisdiction,
        module_name="three_agent_war_room_sse",
        pii_redacted_count=result["pii_redacted_count"],
        status="ADJUDICATED_SSE",
        latency_ms=ms,
        masked_preview=f"side={req.user_side}, anchor={result['zopa']['statutory_anchor']} {result['currency']}",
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
    raw_bytes = await file.read()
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
        masked_preview=f"upload={filename}, chars={len(extracted)}, pii_masked={pii_cnt}",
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
        raise HTTPException(status_code=404, detail=f"Unknown MCP tool: {payload.tool_name}")
    try:
        result = await asyncio.to_thread(entry["fn"], **payload.arguments)
        return {"tool_name": payload.tool_name, "ok": True, "result": result}
    except TypeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid tool arguments: {exc}")


# ==================== Agent-Native Supervisor & Pre-Payroll Compliance Firewall ====================

@app.post("/api/v2/agent/turn")
async def api_agent_turn(req: AgentTurnRequest) -> dict[str, Any]:
    return await asyncio.to_thread(
        run_supervisor_turn,
        message=req.message,
        mode=req.mode,
        role=req.role,
        file_name=req.file_name,
        file_text=req.file_text,
        confirmed_overrides=req.confirmed_overrides,
        tenant_id=req.tenant_id,
        thread_id=req.thread_id,
    )


@app.post("/api/v2/agent/turn-with-file")
async def api_agent_turn_with_file(
    message: str = Form("请帮我分析这份上传的文件并给出合规建议"),
    mode: str = Form("enterprise_copilot"),
    role: str = Form("hr_compliance"),
    thread_id: str | None = Form(None),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    filename = file.filename or "upload.txt"
    low = filename.lower()
    if not (low.endswith(".docx") or low.endswith(".pdf") or low.endswith(".csv") or low.endswith(".txt")):
        raise HTTPException(status_code=400, detail="仅支持上传 .docx / .pdf / .csv / .txt 文件")
    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 5MB 上限")
    if low.endswith(".csv"):
        extracted = decode_csv_bytes(raw_bytes)
    else:
        extracted = await asyncio.to_thread(parse_uploaded_file_bytes, filename, raw_bytes)
    if not extracted.strip():
        raise HTTPException(status_code=400, detail="未能从文件中提取到有效文字，请确认非纯图片扫描件")
    return await asyncio.to_thread(
        run_supervisor_turn,
        message=message,
        mode=mode,
        role=role,
        file_name=filename,
        file_text=extracted,
        thread_id=thread_id,
    )


@app.delete("/api/v2/agent/threads/{thread_id}")
async def api_delete_thread(thread_id: str, tenant_id: str = "demo_sme_hk") -> dict[str, Any]:
    removed = delete_thread_state(tenant_id, thread_id)
    return {"ok": True, "thread_id": thread_id, "removed_memory": removed}


@app.post("/api/v2/gateway/pre-payroll-check")
async def api_pre_payroll_gateway(req: PrePayrollGatewayRequest) -> dict[str, Any]:
    return await asyncio.to_thread(run_pre_payroll_gateway, req.csv_text, req.batch_name)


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
async def api_update_llm_gateway(req: LLMGatewayUpdateRequest) -> dict[str, Any]:
    cfg = update_llm_gateway_config(
        provider=req.provider,
        base_url=req.base_url,
        api_key=req.api_key,
        flagship_model=req.flagship_model,
        fast_model=req.fast_model,
        enabled=req.enabled,
    )
    return {"llm_gateway": cfg}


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


@app.get("/", response_class=HTMLResponse)
async def console_home() -> HTMLResponse:
    return HTMLResponse(CONSOLE_HTML)
