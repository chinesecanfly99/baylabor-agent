"""Pydantic v2 Data Contracts for BayLabor Guard v3.0 (Worker-First Personal AI Labor Rights Advisor).

Strictly separates:
- Personal dossier identity, region/city, business date & policy version (NEVER mixed with UI language)
- Field provenance (`user_input` | `uploaded_document` | `confirmed_by_user` | `llm_extracted_unverified`)
- Verification status (`已核实` | `条件性估算` | `待补资料` | `待专业复核`)
- Personal-only outputs (ZERO enterprise boss approvals, company savings, or HR admin data)
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from .agent_memory import Objective, Kind, Memory, Topic


WorkerJurisdiction = Literal["UNSET", "HK", "PRC"]
SupportedPRCCity = Literal["北京", "上海", "广州", "深圳", "杭州"]
VerificationStatus = Literal["已核实", "条件性估算", "待补资料", "待专业复核"]
FieldSource = Literal["user_input", "uploaded_document", "confirmed_by_user", "llm_extracted_unverified", "sample_demo"]


class AdviceOptions(BaseModel):
    defer_guidance: bool = False
    ui_lang: Literal["zh-CN", "zh-HK", "en"] | None = None
    use_live_llm: bool = False
    guidance_goal: Literal["next", "evidence", "negotiation"] = "next"


class PaycheckEntryInput(AdviceOptions):
    dossier_id: str = Field(..., min_length=1, max_length=80)
    wage_period: str | None = Field(
        default=None,
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="YYYY-MM salary period (01-12); None triggers follow-up question",
    )
    jurisdiction: WorkerJurisdiction = "UNSET"
    city: str | None = Field(default=None, max_length=32)
    contract_basic_salary: float | None = Field(default=None, ge=0)
    payslip_basic_salary: float | None = Field(default=None, ge=0)
    gross_pay: float | None = Field(default=None, ge=0)
    net_pay: float | None = Field(default=None, ge=0)
    allowances: float | None = Field(default=None, ge=0)
    reimbursements: float | None = Field(default=None, ge=0)
    deductions: float | None = Field(default=None, ge=0)
    hours_worked: float | None = Field(default=None, ge=0)
    weekly_hours: list[float] | None = Field(default=None)
    is_new_employment_468: bool | None = Field(default=None)
    prior_3w_hours_468: list[float] | None = Field(default=None)
    non_working_pay_excluded: bool = False
    employment_start_date: str | None = Field(default=None, max_length=20)
    contract_status: str | None = Field(default=None, max_length=40)
    absence_or_adjustment_note: str | None = Field(default=None, max_length=1000)
    absence_days: float | None = Field(default=None, ge=0, le=31)
    attendance_status: Literal["unknown", "full_attendance", "has_absence"] | None = None
    has_written_adjustment_proof: bool | None = Field(default=None)
    written_adjustment_status: Literal["unknown", "none", "has_proof"] | None = None
    clear_attendance: bool = False
    confirmed_overrides: dict[str, Any] = Field(default_factory=dict)
    raw_document_text: str | None = Field(default=None, max_length=40000)
    filename: str | None = Field(default=None, max_length=200)
    use_sample: bool = False


class WageNote(BaseModel):
    """A worker's editable statement. Never an archived or confirmed amount."""
    model_config = {"extra": "forbid"}
    dossier: str = Field(min_length=1, max_length=80)
    region: Literal["PRC", "HK"]
    city: str = Field("", max_length=32)
    year: str = Field("", pattern=r"^(?:20[0-9]{2})?$")
    month: str = Field("", pattern=r"^(?:0[1-9]|1[0-2])?$")
    due: str = Field("", pattern=r"^(?:[0-9]{1,7}(?:\.[0-9]{1,2})?)?$")
    paid: str = Field("", pattern=r"^(?:[0-9]{1,7}(?:\.[0-9]{1,2})?)?$")
    same: bool = Field(False, strict=True)
    priority: Literal["bank", "hours", "deduction", "payroll"] | None = None
    requested: Literal["letter", "bundle", "review"] = "review"
    pending: Literal["", "receipt", "promise", "other"] = ""
    candidate: str = Field("", pattern=r"^(?:[0-9]{1,7}(?:\.[0-9]{1,2})?)?$")
    # Same period only. No raw bank records, account numbers or conversation
    # excerpts. A newly confirmed total supersedes all older incremental rows.
    previous_due: list[Annotated[str, Field(pattern=r"^[0-9]{1,7}(?:\.[0-9]{1,2})?$")]] = Field(default_factory=list, max_length=12)
    credits: list[Annotated[str, Field(pattern=r"^[0-9]{1,7}(?:\.[0-9]{1,2})?$")]] = Field(default_factory=list, max_length=24)


class AgentContext(BaseModel):
    """Only the current conversation supplies resumable, untrusted evidence."""
    model_config = {"extra": "forbid"}
    # An accidental-mixup check for a returned state, never an authentication
    # credential. Empty is accepted for new requests and older saved drafts.
    dossier_tag: str = Field("", pattern=r"^(?:[0-9a-f]{24})?$")
    kind: Kind = "auto"
    pending_probation: int | None = Field(None, ge=0, le=120, strict=True)
    wage_note: WageNote | None = None
    # One-use comparison, excluded from the resumable state and all model payloads.
    prior_contract: str = Field("", max_length=12000, exclude=True)
    objective: Objective = "review"
    issue: str = Field(default="", max_length=32, pattern=r"^[a-z_]*$")
    dialogue: list[Annotated[str,Field(max_length=520)]]=Field(default_factory=list,max_length=4)
    issue_city: str = Field(default="", max_length=12)
    memory: Memory = Field(default_factory=Memory)
    docs: dict[Literal["listing", "chat", "offer", "contract"], Annotated[str, Field(min_length=1, max_length=12000)]] = Field(default_factory=dict, max_length=4)
    reported: list[Literal["listing", "chat", "offer", "contract"]] = Field(default_factory=list, max_length=4)
    region: WorkerJurisdiction = "UNSET"
    focus: Topic = "auto"
    pending_sources: list[Literal["listing", "chat", "offer", "contract"]] = Field(default_factory=list, max_length=4)
    common_pay: str = Field("", max_length=240)
    pending_pay: str = Field("", max_length=480)
    no_money: bool = False
    short: bool = False
    notes: str = Field("", max_length=12000)


class WorkerConsultRequest(AdviceOptions):
    source_mode: Literal["off","official","public"] = "off"
    agent: AgentContext | None = None
    dossier_id: str = Field(default="wrk_default", min_length=1, max_length=80)
    message: str = Field(..., min_length=1, max_length=12000)
    jurisdiction: WorkerJurisdiction = "UNSET"
    city: str | None = Field(default=None, max_length=32)
    business_date: str | None = Field(default=None, max_length=20)
    task_focus: Literal["auto", "contract", "paycheck", "departure"] = "auto"
    file_name: str | None = Field(default=None, max_length=200)
    file_text: str | None = Field(default=None, max_length=120000)
    confirmed_overrides: dict[str, Any] = Field(default_factory=dict)
    withdraw_confirmations: list[str] = Field(default_factory=list)
    use_sample: bool = False
    resume_pending: bool = False
    save_to_archive: bool = True


class WorkerRegionUpdateRequest(BaseModel):
    dossier_id: str = Field(..., min_length=1, max_length=80)
    jurisdiction: WorkerJurisdiction
    city: str | None = Field(default=None, max_length=32)
    business_date: str | None = Field(default=None, max_length=20)


class WorkerContractCheckRequest(BaseModel):
    dossier_id: str = Field(default="wrk_default", min_length=1, max_length=80)
    raw_text: str = Field(..., min_length=5, max_length=80000)
    filename: str = Field(default="contract.txt", max_length=200)
    jurisdiction: WorkerJurisdiction = "UNSET"
    city: str | None = Field(default=None, max_length=32)
    use_sample: bool = False


class WorkerCoachRequest(AdviceOptions):
    dossier_id: str = Field(..., min_length=1, max_length=80)
    user_reply: str = Field(..., min_length=1, max_length=4000)
    turn_index: int = Field(default=1, ge=1, le=8)


class OfferItemInput(BaseModel):
    label: str = Field(default="Offer", max_length=80)
    jurisdiction: Literal["HK", "PRC"] = "HK"
    city: str | None = Field(default=None, max_length=32)
    currency: Literal["HKD", "CNY"] = "HKD"
    monthly_base_salary: float | None = Field(default=None, gt=0)
    months_per_year: float | None = Field(default=None, ge=1, le=24)
    annual_bonus_target: float | None = Field(default=None, ge=0)
    weekly_hours: float | None = Field(default=None, gt=0, le=120)
    annual_leave_days: float | None = Field(default=None, ge=0, le=60)
    monthly_housing_cost: float | None = Field(default=None, ge=0)
    monthly_commute_cost: float | None = Field(default=None, ge=0)
    benefits_note: str = Field(default="", max_length=400)


class OfferCompareRequest(BaseModel):
    offer_a: OfferItemInput
    offer_b: OfferItemInput
    fx_hkd_to_cny: float = Field(default=0.92, ge=0.5, le=1.5)


class ReminderCreateRequest(BaseModel):
    dossier_id: str = Field(..., min_length=1, max_length=80)
    category: Literal["contract_expiry", "missing_evidence", "review_date", "paycheck_followup"]
    title: str = Field(..., min_length=1, max_length=200)
    due_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    notes: str = Field(default="", max_length=500)


class PersonalReportExportRequest(BaseModel):
    ui_lang: Literal["zh-CN", "zh-HK", "en"] | None = None
    dossier_id: str = Field(..., min_length=1, max_length=80)
    export_kind: Literal["personal_report", "missing_checklist"] = "personal_report"
    expected_version: int | None = None
    expected_jurisdiction: WorkerJurisdiction | None = None
    expected_business_date: str | None = None
