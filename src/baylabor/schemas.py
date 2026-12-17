"""Strict Pydantic v2 data contracts for BayLabor Guard v2.0.

Enforces clear separation between:
- Control Plane inputs/outputs (PII vault, gates, deterministic HK/PRC calculation, guardrails)
- Reasoning Plane outputs (multimodal evidence parsing, conflict detection, adversarial rehearsal)
- White-Box Observability (TraceAuditRecord)
"""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


JurisdictionType = Literal["AUTO", "HK", "PRC"]
UserRole = Literal["hr_compliance", "worker_rights", "auditor_mcp"]
LangType = Literal["en", "zh"]


class EvidenceDocument(BaseModel):
    doc_id: str = Field(..., min_length=1, max_length=64)
    doc_type: Literal["contract", "payslip", "chat_screenshot", "attendance", "termination_notice", "other"]
    filename: str = Field(default="uploaded_doc.txt", max_length=200)
    raw_text: str = Field(default="", max_length=30000, description="Extracted text or simulated OCR text")
    image_base64: str | None = Field(default=None, description="Optional base64 image for VLM vision parsing")
    extracted_fields: dict[str, Any] = Field(default_factory=dict)


class HKCaseInput(BaseModel):
    """Structured deterministic input for Hong Kong Employment Ordinance (Cap. 57)."""
    hire_date: date
    termination_date: date
    termination_reason: Literal[
        "redundancy",
        "layoff",
        "dismissal_other",
        "summary_dismissal",
        "fixed_term_non_renewal",
        "resignation_normal",
        "resignation_age65",
        "ill_health",
    ] = "redundancy"
    last_monthly_wage_hkd: float = Field(..., gt=0)
    pre_transition_monthly_wage_hkd: float | None = Field(
        default=None,
        gt=0,
        description="Frozen monthly wage immediately preceding 1 May 2025 (defaults to last_monthly_wage_hkd if unchanged)",
    )
    employer_mandatory_mpf_hkd: float = Field(
        default=0.0, ge=0, description="Accrued benefits from Employer Mandatory MPF Contributions (ERMC)"
    )
    employer_voluntary_mpf_or_gratuity_hkd: float = Field(
        default=0.0, ge=0, description="Accrued benefits from Employer Voluntary Contributions (ERVC) or gratuity"
    )
    notice_period_months: float = Field(default=1.0, ge=0, le=12)
    notice_given_days: int = Field(default=0, ge=0, le=365)
    unused_annual_leave_days: float = Field(default=0.0, ge=0, le=60)
    unpaid_wages_hkd: float = Field(default=0.0, ge=0)
    weekly_hours_history: list[float] | None = Field(
        default=None,
        description="Optional weekly working hours to verify '468' (17h/wk or rolling 68h/4wk) continuous contract",
    )
    is_new_employment_468: bool | None = Field(
        default=None,
        description="True if weekly_hours_history starts from week 1 of employment (no 3 preceding weeks with same employer); False if prior history exists; None if unknown",
    )
    same_employer_468: bool = Field(
        default=True,
        description="Whether all weeks in weekly_hours_history are continuous employment with the same employer",
    )
    reckonable_absences_included_468: bool = Field(
        default=True,
        description="Whether statutory reckonable absences under Cap.57 First Schedule are already reflected",
    )
    prior_3w_hours_468: list[float] | None = Field(
        default=None,
        description="Optional 3 weeks immediately preceding weekly_hours_history[0] for rolling 68h verification",
    )
    hourly_wage_hkd: float | None = Field(
        default=None, gt=0, description="Optional nominal hourly rate to screen Cap. 608 Statutory Minimum Wage"
    )
    wage_period_total_hours: float | None = Field(
        default=None, gt=0, description="Actual total hours worked in the wage period for Cap. 608 SMW calculation"
    )
    wage_period_reckonable_wages_hkd: float | None = Field(
        default=None, ge=0, description="Reckonable wages for the wage period excluding non-working-hour pay (Cap. 608)"
    )
    wage_period_non_working_pay_excluded: bool = Field(
        default=False,
        description="True when rest day/holiday/leave pay & non-working-hour payments have been excluded from wage_period_reckonable_wages_hkd",
    )
    avg_monthly_wage_12m_hkd: float | None = Field(
        default=None, gt=0, description="Verified 12-month average monthly wage (713 Ordinance, excluding disregarded periods/wages)"
    )
    avg_daily_wage_12m_hkd: float | None = Field(
        default=None, gt=0, description="Verified 12-month average daily wage (713 Ordinance, excluding disregarded periods/wages)"
    )
    wage_fixed_no_713_exclusions: bool = Field(
        default=False,
        description="True only when confirmed fixed monthly wage with no variable pay/commissions and no disregarded periods in prior 12 months",
    )
    has_variable_pay_or_disregarded_periods: bool = Field(
        default=False,
        description="True when commissions/variable allowances or disregarded periods (sick/unpaid/maternity/EC leave) exist without 12-month ADW/AMW data",
    )
    employer_attempts_post_mpf_offset: bool = Field(
        default=False,
        description="Flag if HR draft/contract tries to offset post-1 May 2025 SP/LSP with mandatory MPF (unlawful!)",
    )

    @field_validator("termination_date")
    @classmethod
    def check_dates(cls, v: date, info) -> date:
        hire = info.data.get("hire_date")
        if hire and v < hire:
            raise ValueError("termination_date cannot precede hire_date")
        return v


class AnalyzeRequest(BaseModel):
    request_id: str | None = Field(default=None, max_length=128)
    tenant_id: str = Field(default="public_demo", min_length=1, max_length=64)
    role: UserRole = "hr_compliance"
    jurisdiction: JurisdictionType = "AUTO"
    lang: LangType = "zh"
    story: str = Field(..., min_length=1, max_length=15000)
    city: str | None = Field(default=None, max_length=32)
    hk_input: HKCaseInput | None = None
    documents: list[EvidenceDocument] = Field(default_factory=list)
    confirmed_overrides: dict[str, Any] = Field(
        default_factory=dict,
        description="Human-confirmed field overrides resolving pending conflicts (pending -> confirmed)",
    )
    today_override: date | None = Field(default=None, description="Optional reference date for deterministic testing")
    simulate_guardrail_fault: bool = Field(
        default=False, description="Fault-injection flag to verify Fail-Closed circuit breaker"
    )


class PIIVaultReport(BaseModel):
    redacted_count: int = 0
    entity_types: dict[str, int] = Field(default_factory=dict)
    masked_preview: str = ""
    raw_pii_sent_to_llm: bool = False
    injection_detected: bool = False
    injection_patterns: list[str] = Field(default_factory=list)


class PendingConflict(BaseModel):
    field_key: str
    field_label: str
    value_type: Literal["money", "date", "number", "text"] = "text"
    narrative_value: Any = None
    document_value: Any = None
    document_source: str
    narrative_basis_note: str = ""
    document_basis_note: str = ""
    candidates: list[dict[str, Any]] = Field(
        default_factory=list,
        description="All competing candidate readings across narrative & uploaded documents for user choice",
    )
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    reason: Literal["unconfirmed_ocr", "cross_doc_conflict", "narrative_conflict", "unverified_wage_basis"]
    resolution_hint: str


class StatutoryLineItem(BaseModel):
    code: str
    name_zh: str
    name_en: str
    amount: float
    currency: Literal["HKD", "CNY"]
    formula: str
    statute_codes: list[str] = Field(default_factory=list)
    statute_verified: bool = True
    is_preliminary_estimate: bool = False
    applicability_gaps: list[str] = Field(default_factory=list)
    notes: str = ""


class ComplianceRiskFlag(BaseModel):
    severity: Literal["P0_CRITICAL", "P1_HIGH", "P2_MEDIUM", "INFO"]
    code: str
    title: str
    detail: str
    statute_ref: str = ""
    remediation: str = ""


class GuardrailVerdict(BaseModel):
    passed: bool
    layer1_passed: bool
    layer2_semantic_passed: bool
    fail_closed_triggered: bool = False
    rewrite_attempts: int = 0
    blocked_reasons: list[str] = Field(default_factory=list)
    action: Literal["ALLOW", "REWRITTEN_ALLOW", "FAIL_CLOSED_FALLBACK"] = "ALLOW"


class TraceAuditRecord(BaseModel):
    trace_id: str
    tenant_id: str
    role: UserRole
    jurisdiction_resolved: Literal["HK", "PRC", "BLOCKED", "OUT_OF_SCOPE"]
    policy_version: str
    policy_expired_warning: bool = False
    fast_path_hit: bool = False
    cache_hit: bool = False
    llm_mode: Literal["live", "deterministic_fallback", "fast_path_zero_llm"]
    stage_latencies_ms: dict[str, float] = Field(default_factory=dict)
    total_latency_ms: float = 0.0
    estimated_cost_hkd: float = 0.0
    mcp_tools_invoked: list[str] = Field(default_factory=list)
    pii_vault: PIIVaultReport
    guardrail: GuardrailVerdict


class AnalyzeResponse(BaseModel):
    status: Literal["ok", "needs_confirmation", "need_more", "blocked", "out_of_scope"]
    jurisdiction: Literal["HK", "PRC", "UNKNOWN"]
    role: UserRole
    currency: Literal["HKD", "CNY"] = "HKD"
    headline_summary: str
    gross_entitlement: float | None = None
    mpf_offset_applied: float | None = None
    net_cash_payable: float | None = None
    pre_transition_sp_lsp: float | None = None
    post_transition_sp_lsp: float | None = None
    continuous_contract_check: dict[str, Any] | None = None
    smw_check: dict[str, Any] | None = None
    line_items: list[StatutoryLineItem] = Field(default_factory=list)
    risk_flags: list[ComplianceRiskFlag] = Field(default_factory=list)
    pending_conflicts: list[PendingConflict] = Field(default_factory=list)
    gates: dict[str, Any] | None = None
    verified_statutes: list[dict[str, str]] = Field(default_factory=list)
    reference_cases: list[dict[str, Any]] = Field(
        default_factory=list, description="Matched official precedents & desensitized real-life reference cases"
    )
    rehearsal_starter: list[dict[str, Any]] = Field(default_factory=list)
    action_checklist: list[str] = Field(default_factory=list)
    hr_decision: dict[str, Any] | None = Field(
        default=None, description="B-End exclusive Boss Cost & Compliance Comparison (Option A vs Option B)"
    )
    worker_guidance: dict[str, Any] | None = Field(
        default=None, description="C-End exclusive plain-language 3-step triage & evidence guidance"
    )
    complexity_escalation: dict[str, Any] | None = Field(
        default=None, description="90% Autonomous vs 10% Complex Non-Standard Legal Escalation detector"
    )
    prc_raw_report: dict[str, Any] | None = None
    disclaimer: str = (
        "本报告基于确定性法定口径与本地法条库生成，供合规风控与维权参考，不构成正式法律意见；"
        "涉及争议请咨询执业律师、香港劳工处劳资关系科或内地 12348 法律援助。"
    )
    audit: TraceAuditRecord


class RehearsalTurnRequest(BaseModel):
    tenant_id: str = "public_demo"
    role: UserRole = "hr_compliance"
    jurisdiction: Literal["HK", "PRC"] = "HK"
    lang: LangType = "zh"
    case_context: str = Field(..., min_length=1, max_length=6000)
    history: list[dict[str, str]] = Field(default_factory=list)
    user_message: str = Field(..., min_length=1, max_length=3000)
    turn_index: int = Field(default=1, ge=1, le=5)


class RehearsalTurnResponse(BaseModel):
    trace_id: str
    persona: str
    challenge_reply: str
    vulnerability_flagged: str
    recommended_evidence: list[str]
    guardrail: GuardrailVerdict
    pii_redacted_count: int
    latency_ms: float
    llm_mode: str
