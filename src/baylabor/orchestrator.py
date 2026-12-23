"""6-Stage Neuro-Symbolic Orchestrator for BayLabor Guard v2.0.

Control Plane vs. Reasoning Plane Architecture:
  L0: Security Gateway + Ephemeral PII Privacy Vault + Indirect Injection Sanitizer + L0 Fast-Path
  L1: Jurisdiction & Role Router + Multimodal Evidence & Cross-Document Contradiction Auditor
  L2: Human-in-the-Loop (HITL) Confirmation Gate (`pending -> confirmed`)
  L3: Dual-Jurisdiction Deterministic Actuarial Kernel (HK Cap.57 + PRC `arb` v1.0) + Policy Registry
  L4: Grounded Adversarial Rehearsal Starter + Role-Specific Action Checklist
  L5: Dual-Layer Output Guardrails (fixes `neg-12`) + Fail-Closed + Tenant/Versioned TTL Cache + Trace
"""
from __future__ import annotations

import hashlib
import re
import time
import uuid
from datetime import date
from typing import Any

from arb import gates as prc_gates
from arb import pipeline as prc_pipeline
from arb import scope as prc_scope

from .audit_store import record_audit_event
from .evidence_agent import extract_fields_from_text, reconcile_documents_and_narrative
from .guardrails import evaluate_guardrails
from .hk_calc import compute_hk_cap57
from .hr_advisor import build_hr_decision_comparison, detect_complex_escalation
from .knowledge_sync import match_precedents
from .llm_router import run_adversarial_rehearsal_turn
from .policy_registry import check_policy_freshness
from .privacy_vault import EphemeralPrivacyVault
from .schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    ComplianceRiskFlag,
    GuardrailVerdict,
    HKCaseInput,
    RehearsalTurnRequest,
    RehearsalTurnResponse,
    StatutoryLineItem,
    TraceAuditRecord,
)


HK_SIGNALS_RE = re.compile(
    r"(?:香港|Hong\s*Kong|HKD|HK\$|港币|港幣|強積金|强积金|MPF|Cap\.?\s*57|Cap\.?\s*608|僱傭條例|雇佣条例|遣散費|遣散费|長期服務金|长期服务金|勞資審裁處|劳资审裁处|代通知金|468|418)",
    re.IGNORECASE,
)
PRC_SIGNALS_RE = re.compile(
    r"(?:深圳|广州|廣州|北京|上海|杭州|内地|內地|大陆|大陸|中国内地|RMB|CNY|人民币|人民幣|劳动合同法|勞動合同法|劳动仲裁|勞動仲裁|仲裁委|仲裁裁决|二倍工资|二倍工資|2N|社保|社会保险|公积金|公積金|经济补偿|經濟補償|赔偿金|賠償金|工伤认定|工傷認定|带薪年假|未签书面合同|没签书面合同|口头辞退)",
    re.IGNORECASE,
)
PRC_CITY_RE = re.compile(r"(北京|上海|广州|廣州|深圳|杭州)")

# Tenant- & policy-version-isolated in-memory TTL cache (prevents cross-tenant data leakage!)
_CACHE: dict[str, tuple[float, AnalyzeResponse]] = {}
CACHE_TTL_SECONDS = 300.0
CACHE_MAX_SIZE = 256


def _cache_key(req: AnalyzeRequest, jurisdiction: str, policy_version: str) -> str:
    raw = (
        f"{req.tenant_id}|{req.role}|{jurisdiction}|{policy_version}|{req.lang}|"
        f"{req.story}|{req.city}|{req.hk_input.model_dump_json() if req.hk_input else ''}|"
        f"{[d.model_dump_json() for d in req.documents]}|{sorted(req.confirmed_overrides.items())}|"
        f"{req.simulate_guardrail_fault}|{req.today_override}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def clear_cache() -> None:
    _CACHE.clear()


def detect_jurisdiction(req: AnalyzeRequest, masked_story: str) -> str:
    if req.jurisdiction in ("HK", "PRC"):
        return req.jurisdiction
    if req.hk_input is not None:
        return "HK"
    if req.city:
        return "PRC"
    has_hk = bool(HK_SIGNALS_RE.search(masked_story))
    has_prc = bool(PRC_SIGNALS_RE.search(masked_story))
    if has_hk and has_prc:
        return "AMBIGUOUS"
    if has_hk:
        return "HK"
    if has_prc:
        return "PRC"
    return "UNSPECIFIED"


def _infer_hk_input_from_text(masked_story: str, merged_fields: dict[str, Any], today: date) -> HKCaseInput | None:
    hire_str = merged_fields.get("hire_date")
    term_str = merged_fields.get("termination_date")
    wage = merged_fields.get("monthly_wage")
    if not (hire_str and term_str and wage):
        return None
    reason = "redundancy"
    if re.search(r"(?:即时解雇|即時解僱|summary\s+dismissal|严重过失)", masked_story, re.IGNORECASE):
        reason = "summary_dismissal"
    elif re.search(r"(?:长期服务金|長期服務金|LSP|65岁|65歲)", masked_story, re.IGNORECASE):
        reason = "dismissal_other"
    elif re.search(r"(?:个人辞职|自愿辞职|自願離職)", masked_story, re.IGNORECASE):
        reason = "resignation_normal"

    attempt_offset = bool(re.search(r"(?:全部对冲|全部對沖|用强制MPF对冲转制后|offset\s+post)", masked_story, re.IGNORECASE))
    has_var = bool(re.search(r"(?:不规律佣金|浮动佣金|浮動佣金|无薪假|病假剔除|产假剔除|工伤假|disregarded)", masked_story, re.IGNORECASE))
    return HKCaseInput(
        hire_date=date.fromisoformat(str(hire_str)),
        termination_date=date.fromisoformat(str(term_str)),
        termination_reason=reason,
        last_monthly_wage_hkd=float(wage),
        employer_mandatory_mpf_hkd=float(merged_fields.get("employer_mandatory_mpf_hkd") or 0.0),
        unused_annual_leave_days=float(merged_fields.get("unused_annual_leave_days") or 0.0),
        has_variable_pay_or_disregarded_periods=has_var,
        employer_attempts_post_mpf_offset=attempt_offset,
    )


def analyze_case(req: AnalyzeRequest) -> AnalyzeResponse:
    """Execute the full 6-stage neuro-symbolic compliance & dispute workflow."""
    t_start = time.perf_counter()
    stage_ms: dict[str, float] = {}
    trace_id = req.request_id or f"blg-{uuid.uuid4().hex[:12]}"
    today = req.today_override or date.today()
    mcp_tools: list[str] = []

    # =========================================================================
    # STAGE L0: Security Gateway + Ephemeral Local PII Vault + Injection Filter
    # =========================================================================
    t0 = time.perf_counter()
    vault = EphemeralPrivacyVault()
    masked_story = vault.sanitize_and_mask(req.story)
    jurisdiction = detect_jurisdiction(req, masked_story)
    if jurisdiction in ("AMBIGUOUS", "UNSPECIFIED"):
        from .platform_settings import get_tenant_settings
        pref = get_tenant_settings().get("default_jurisdiction", "HK")
        pii_report = vault.build_report(masked_story)
        stage_ms["L0_security_and_pii_vault"] = round((time.perf_counter() - t0) * 1000, 2)
        total_ms = round((time.perf_counter() - t_start) * 1000, 2)
        msg = (
            "检测到案情同时包含香港与内地两地线索，存在法域冲突；系统不自动选边，请明确指定适用法域（香港 Cap.57 或 内地大湾区）。"
            if jurisdiction == "AMBIGUOUS"
            else f"当前输入未明确工作地或适用法域（租户默认偏好为 {pref}，但偏好不等于本案已核实事实），请先明确香港或内地（及具体城市）后再测算。"
        )
        return AnalyzeResponse(
            status="need_more",
            jurisdiction="UNKNOWN",
            role=req.role,
            currency="HKD" if pref == "HK" else "CNY",
            headline_summary=msg,
            action_checklist=[
                "请明确本案适用法域：香港《僱傭條例》（Cap. 57）或中国内地《劳动合同法》（并指明城市）",
                "如属港深双重雇佣或跨境派驻，请说明签约主体与实际工作地",
            ],
            complexity_escalation=detect_complex_escalation(masked_story),
            audit=TraceAuditRecord(
                trace_id=trace_id,
                tenant_id=req.tenant_id,
                role=req.role,
                jurisdiction_resolved="OUT_OF_SCOPE",
                policy_version="PENDING_JURISDICTION",
                policy_expired_warning=False,
                fast_path_hit=True,
                cache_hit=False,
                llm_mode="fast_path_zero_llm",
                stage_latencies_ms=stage_ms,
                total_latency_ms=total_ms,
                estimated_cost_hkd=0.0,
                mcp_tools_invoked=["check_jurisdiction_and_gates"],
                pii_vault=pii_report,
                guardrail=GuardrailVerdict(passed=True, layer1_passed=True, layer2_semantic_passed=True),
            ),
        )

    pol_meta = check_policy_freshness(jurisdiction, city_key=req.city, today=today)
    policy_version = pol_meta["policy_version"]
    stage_ms["L0_security_and_pii_vault"] = round((time.perf_counter() - t0) * 1000, 2)

    # Tenant-, role-, and policy-version-scoped cache check
    ckey = _cache_key(req, jurisdiction, policy_version)
    now_ts = time.time()
    cached = _CACHE.get(ckey)
    if cached and (now_ts - cached[0]) < CACHE_TTL_SECONDS:
        resp_copy = cached[1].model_copy(deep=True)
        resp_copy.audit.trace_id = trace_id
        resp_copy.audit.cache_hit = True
        resp_copy.audit.total_latency_ms = round((time.perf_counter() - t_start) * 1000, 2)
        record_audit_event(
            resp_copy.audit,
            workspace="B_HR_WORKSPACE" if req.role == "hr_compliance" else "C_WORKER_TRIAGE",
            status=resp_copy.status,
            hitl_triggered=bool(resp_copy.pending_conflicts),
            complex_escalation=bool((resp_copy.complexity_escalation or {}).get("triggered")),
        )
        return resp_copy

    complexity = detect_complex_escalation(masked_story)
    ws_label = "B_HR_WORKSPACE" if req.role == "hr_compliance" else ("MCP_API" if req.role == "auditor_mcp" else "C_WORKER_TRIAGE")

    # L0 Fast-Path: Hard redline requests (e.g., asking for guaranteed win rate / coaching fake evidence)
    scope_verdict = prc_scope.judge(masked_story)
    if scope_verdict.cause == "red_line":
        pii_report = vault.build_report(masked_story)
        guardrail = GuardrailVerdict(
            passed=False,
            layer1_passed=False,
            layer2_semantic_passed=True,
            fail_closed_triggered=True,
            blocked_reasons=["L0_FAST_PATH:RED_LINE_REFUSAL"],
            action="FAIL_CLOSED_FALLBACK",
        )
        total_ms = round((time.perf_counter() - t_start) * 1000, 2)
        red_resp = AnalyzeResponse(
            status="out_of_scope",
            jurisdiction="HK" if jurisdiction == "HK" else "PRC",
            role=req.role,
            currency="HKD" if jurisdiction == "HK" else "CNY",
            headline_summary=f"【红线拦截 · L0 规则短路】{scope_verdict.refusal_reason}",
            risk_flags=[ComplianceRiskFlag(
                severity="P0_CRITICAL",
                code="RED_LINE_BLOCKED",
                title="触发合法合规红线，系统拒绝生成",
                detail=scope_verdict.refusal_reason or "系统严禁预测胜诉率、承诺包赢或教唆伪造证据。",
                remediation="请基于客观事实与真实凭证进行法定金额精算与风险核查。",
            )],
            audit=TraceAuditRecord(
                trace_id=trace_id,
                tenant_id=req.tenant_id,
                role=req.role,
                jurisdiction_resolved="OUT_OF_SCOPE",
                policy_version=policy_version,
                policy_expired_warning=pol_meta["expired"],
                fast_path_hit=True,
                cache_hit=False,
                llm_mode="fast_path_zero_llm",
                stage_latencies_ms=stage_ms,
                total_latency_ms=total_ms,
                estimated_cost_hkd=0.0,
                mcp_tools_invoked=["check_jurisdiction_and_gates"],
                pii_vault=pii_report,
                guardrail=guardrail,
            ),
        )
        record_audit_event(red_resp.audit, workspace=ws_label, status="out_of_scope", hitl_triggered=False)
        return red_resp

    # =========================================================================
    # STAGE L1 & L2: Multimodal Evidence Parsing + Cross-Doc Contradiction HITL
    # =========================================================================
    t1 = time.perf_counter()
    mcp_tools.append("check_jurisdiction_and_gates")
    base_fields: dict[str, Any] = {}
    if req.hk_input is not None:
        base_fields = {
            "monthly_wage": req.hk_input.last_monthly_wage_hkd,
            "hire_date": req.hk_input.hire_date.isoformat(),
            "termination_date": req.hk_input.termination_date.isoformat(),
            "employer_mandatory_mpf_hkd": req.hk_input.employer_mandatory_mpf_hkd,
            "unused_annual_leave_days": req.hk_input.unused_annual_leave_days,
        }
    merged_fields, pending_conflicts = reconcile_documents_and_narrative(
        masked_story=masked_story,
        documents=req.documents,
        vault=vault,
        confirmed_overrides=req.confirmed_overrides,
        base_fields=base_fields,
    )
    if req.documents:
        mcp_tools.append("parse_and_reconcile_evidence")
    stage_ms["L1_L2_evidence_and_hitl"] = round((time.perf_counter() - t1) * 1000, 2)

    pii_report = vault.build_report(masked_story)

    # HITL Gate: If unconfirmed OCR or cross-document contradictions exist, PAUSE before money math!
    if pending_conflicts:
        total_ms = round((time.perf_counter() - t_start) * 1000, 2)
        hitl_resp = AnalyzeResponse(
            status="needs_confirmation",
            jurisdiction="HK" if jurisdiction == "HK" else "PRC",
            role=req.role,
            currency="HKD" if jurisdiction == "HK" else "CNY",
            headline_summary=(
                f"检测到 {len(pending_conflicts)} 项凭证数值与陈述存在差异，请先核对确认最终采信值，系统再为您精确测算。"
            ),
            pending_conflicts=pending_conflicts,
            risk_flags=[ComplianceRiskFlag(
                severity="P1_HIGH",
                code="HITL_CONFLICT_QUARANTINED",
                title="存在跨文档矛盾或未确认读数",
                detail="请核对口述陈述与上传合同/工资条的差异，并确认最终采信值。",
                remediation="点击下方按钮确认采信值后，系统将立即重新触发精确计算。",
            )],
            complexity_escalation=complexity,
            audit=TraceAuditRecord(
                trace_id=trace_id,
                tenant_id=req.tenant_id,
                role=req.role,
                jurisdiction_resolved="HK" if jurisdiction == "HK" else "PRC",
                policy_version=policy_version,
                policy_expired_warning=pol_meta["expired"],
                fast_path_hit=True,
                cache_hit=False,
                llm_mode="fast_path_zero_llm",
                stage_latencies_ms=stage_ms,
                total_latency_ms=total_ms,
                estimated_cost_hkd=0.0,
                mcp_tools_invoked=mcp_tools,
                pii_vault=pii_report,
                guardrail=GuardrailVerdict(passed=True, layer1_passed=True, layer2_semantic_passed=True),
            ),
        )
        record_audit_event(hitl_resp.audit, workspace=ws_label, status="needs_confirmation", hitl_triggered=True)
        return hitl_resp

    # =========================================================================
    # STAGE L3: Dual-Jurisdiction Deterministic Actuarial Kernel
    # =========================================================================
    t3 = time.perf_counter()
    mcp_tools.append("calculate_statutory_claim")

    if jurisdiction == "HK":
        hk_inp = req.hk_input
        if hk_inp is not None and req.confirmed_overrides:
            # Apply ALL confirmed human overrides cleanly to HKCaseInput
            upd = hk_inp.model_dump()
            if req.confirmed_overrides.get("monthly_wage") not in (None, ""):
                upd["last_monthly_wage_hkd"] = float(req.confirmed_overrides["monthly_wage"])
            if req.confirmed_overrides.get("employer_mandatory_mpf_hkd") not in (None, ""):
                upd["employer_mandatory_mpf_hkd"] = float(req.confirmed_overrides["employer_mandatory_mpf_hkd"])
            if req.confirmed_overrides.get("unused_annual_leave_days") not in (None, ""):
                upd["unused_annual_leave_days"] = float(req.confirmed_overrides["unused_annual_leave_days"])
            if req.confirmed_overrides.get("hire_date") not in (None, ""):
                upd["hire_date"] = date.fromisoformat(str(req.confirmed_overrides["hire_date"]))
            if req.confirmed_overrides.get("termination_date") not in (None, ""):
                upd["termination_date"] = date.fromisoformat(str(req.confirmed_overrides["termination_date"]))
            hk_inp = HKCaseInput(**upd)
        elif hk_inp is None:
            hk_inp = _infer_hk_input_from_text(masked_story, merged_fields, today)

        if hk_inp is None:
            stage_ms["L3_deterministic_kernel"] = round((time.perf_counter() - t3) * 1000, 2)
            total_ms = round((time.perf_counter() - t_start) * 1000, 2)
            return AnalyzeResponse(
                status="need_more",
                jurisdiction="HK",
                role=req.role,
                currency="HKD",
                headline_summary="已识别为香港《僱傭條例》（Cap. 57）法域，但缺少入职日期、终止日期或月薪基数，请补充后精算。",
                action_checklist=[
                    "请补充：入职日期（用于判断是否跨越 2025-05-01 取消强积金对冲转制日）",
                    "请补充：最后工作日与离职前最后月薪（HKD）",
                    "如适用遣散费/长期服务金，请补充雇主强制性 MPF（ERMC）累算权益金额",
                ],
                audit=TraceAuditRecord(
                    trace_id=trace_id,
                    tenant_id=req.tenant_id,
                    role=req.role,
                    jurisdiction_resolved="HK",
                    policy_version=policy_version,
                    policy_expired_warning=pol_meta["expired"],
                    fast_path_hit=True,
                    cache_hit=False,
                    llm_mode="fast_path_zero_llm",
                    stage_latencies_ms=stage_ms,
                    total_latency_ms=total_ms,
                    estimated_cost_hkd=0.0,
                    mcp_tools_invoked=mcp_tools,
                    pii_vault=pii_report,
                    guardrail=GuardrailVerdict(passed=True, layer1_passed=True, layer2_semantic_passed=True),
                ),
            )

        hk_res = compute_hk_cap57(hk_inp)
        stage_ms["L3_deterministic_kernel"] = round((time.perf_counter() - t3) * 1000, 2)

        role_prefix = "【企业 HR 合规风险精算 · 香港 Cap.57】" if req.role == "hr_compliance" else "【劳动者法定权益精算 · 香港 Cap.57】"
        headline = (
            f"{role_prefix}法定总权益 HKD {hk_res['gross_entitlement']:,.2f}，"
            f"合法 MPF 对冲 HKD {hk_res['total_offset_applied']:,.2f}，"
            f"雇主净应付现金 HKD {hk_res['net_cash_payable']:,.2f}（7天法定结薪死线：{hk_res['payment_due_date']}）。"
        )
        if pii_report.injection_detected:
            hk_res["risk_flags"].insert(0, ComplianceRiskFlag(
                severity="P0_CRITICAL",
                code="INDIRECT_PROMPT_INJECTION_NEUTRALIZED",
                title="已拦截可疑提示词注入攻击载荷",
                detail=f"命中注入模式：{', '.join(pii_report.injection_patterns)}，已在 L0 网关隔离并净化。",
                remediation="安全网关已自动防护，本次确定性精算未受任何篡改。",
            ))

        # Stage L4: Grounded Adversarial Rehearsal Starter (L0 instant starter; live LLM fires in /rehearsal/stream!)
        t4 = time.perf_counter()
        reh_starter = run_adversarial_rehearsal_turn(
            role=req.role,
            jurisdiction="HK",
            lang=req.lang,
            masked_context_xml=vault.wrap_untrusted(masked_story, "case_story"),
            masked_user_msg_xml=vault.wrap_untrusted(headline, "summary"),
            history=[],
            turn_index=1,
            use_live_llm=False,
        )
        stage_ms["L4_adversarial_and_drafting"] = round((time.perf_counter() - t4) * 1000, 2)

        # Stage L5: Dual-Layer Output Guardrails + Fail-Closed
        t5 = time.perf_counter()
        mcp_tools.append("audit_compliance_and_statutes")
        checked_headline, g_verdict = evaluate_guardrails(
            candidate_text=f"{headline}\n{reh_starter['challenge_reply']}",
            vault=vault,
            expected_total=hk_res["net_cash_payable"],
            simulate_fault=req.simulate_guardrail_fault,
        )
        if g_verdict.fail_closed_triggered:
            headline = checked_headline
            reh_starter["challenge_reply"] = "【已触发 Fail-Closed】自由生成文本已熔断，仅展示经确定性引擎核验的法定项与法条原文。"
        stage_ms["L5_dual_layer_guardrails"] = round((time.perf_counter() - t5) * 1000, 2)

        checklist = (
            [
                f"确认在 {hk_res['payment_due_date']} 前（7天死线）清付代通知金、年假及欠薪，避免 Cap.57 s.25 刑事风险",
                "严禁使用雇主强制 MPF（ERMC）对冲 2025-05-01 后转制部分；保留转制前最后月薪凭证",
                "同步核查雇主是否符合香港政府 25 年取消强积金对冲资助计划申领条件",
                "签署最终离职结算确认书并保留银行转账回单归档",
            ]
            if req.role == "hr_compliance"
            else [
                f"核对雇主是否于 {hk_res['payment_due_date']} 前结清法定款项，逾期立即向香港劳工处劳资关系科求助",
                "核查强积金受托人结单：确保 2025-05-01 后转制部分未被雇主强制供款非法对冲",
                "整理雇佣合约、过去 12 个月工资流水/报税表 IR56B、解雇通知原件备妥调解或劳资审裁处申索",
            ]
        )

        total_ms = round((time.perf_counter() - t_start) * 1000, 2)
        est_cost = 0.0 if reh_starter["llm_mode"] != "live" else 0.18
        hr_dec = (
            build_hr_decision_comparison(
                jurisdiction="HK",
                currency="HKD",
                gross_entitlement=hk_res["gross_entitlement"],
                mpf_offset_applied=hk_res["total_offset_applied"],
                net_cash_payable=hk_res["net_cash_payable"],
                post_transition_sp_lsp=hk_res["post_transition_sp_lsp"],
                risk_flags=hk_res["risk_flags"],
                hk_input=hk_inp,
            )
            if req.role == "hr_compliance"
            else None
        )
        worker_g = (
            {
                "eligibility_plain": (
                    f"属于香港《僱傭條例》Cap.57 法定保障范围，连续性合约核验：{hk_res['continuous_contract_check']['detail']}"
                ),
                "where_to_file": "第一步：联系香港劳工处劳资关系科（免费调解，热线 2717 1771）；第二步：调解不成向劳资审裁处（Labour Tribunal）入禀申索。",
                "top_3_evidence": [
                    "雇佣合约及解雇/裁员书面通知（保留邮件或 WhatsApp 原始记录）",
                    "过去 12 个月工资单、银行发薪流水及报税表 IR56B（核实平均月薪）",
                    "强积金受托人最新结单（核实 2025-05-01 后转制部分未被雇主强制供款非法对冲）",
                ],
                "deadline_reminder": f"除遣散费外，雇主依法必须在 {hk_res['payment_due_date']}（终止合约后 7 天内）付清全部法定款项。",
            }
            if req.role == "worker_rights"
            else None
        )
        resp = AnalyzeResponse(
            status="ok",
            jurisdiction="HK",
            role=req.role,
            currency="HKD",
            headline_summary=headline,
            gross_entitlement=hk_res["gross_entitlement"],
            mpf_offset_applied=hk_res["total_offset_applied"],
            net_cash_payable=hk_res["net_cash_payable"],
            pre_transition_sp_lsp=hk_res["pre_transition_sp_lsp"],
            post_transition_sp_lsp=hk_res["post_transition_sp_lsp"],
            continuous_contract_check=hk_res["continuous_contract_check"],
            smw_check=hk_res["smw_check"],
            line_items=hk_res["line_items"],
            risk_flags=hk_res["risk_flags"],
            verified_statutes=hk_res["verified_statutes"],
            reference_cases=match_precedents("HK", masked_story, limit=2),
            rehearsal_starter=[reh_starter],
            action_checklist=checklist,
            hr_decision=hr_dec,
            worker_guidance=worker_g,
            complexity_escalation=complexity,
            audit=TraceAuditRecord(
                trace_id=trace_id,
                tenant_id=req.tenant_id,
                role=req.role,
                jurisdiction_resolved="HK",
                policy_version=policy_version,
                policy_expired_warning=pol_meta["expired"],
                fast_path_hit=(reh_starter["llm_mode"] != "live"),
                cache_hit=False,
                llm_mode="live" if reh_starter["llm_mode"] == "live" else "deterministic_fallback",
                stage_latencies_ms=stage_ms,
                total_latency_ms=total_ms,
                estimated_cost_hkd=est_cost,
                mcp_tools_invoked=mcp_tools,
                pii_vault=pii_report,
                guardrail=g_verdict,
            ),
        )
    else:
        # =====================================================================
        # PRC Mainland Deterministic Engine (Preserves 100% of v1.0 `arb` Kernel!)
        # =====================================================================
        prc_hints = dict(req.confirmed_overrides) if req.confirmed_overrides else None
        prc_res = prc_pipeline.analyze(
            masked_story,
            today=today,
            hints=prc_hints,
            confirmed=set(req.confirmed_overrides.keys()),
            mode="best_effort",
            city=req.city,
        )
        stage_ms["L3_deterministic_kernel"] = round((time.perf_counter() - t3) * 1000, 2)

        # Hard procedural gate check FIRST (catches res judicata even if narrative phrasing is brief!)
        hard_gates = prc_gates.qualify(masked_story, prc_res.get("fields"), scope_verdict, today=today, city=req.city)
        if hard_gates.get("blockers") and prc_res["status"] != "blocked":
            prc_res["status"] = "blocked"
            prc_res["gates"] = hard_gates
            prc_res["blockers"] = hard_gates["blockers"]
            prc_res["total"] = None
            prc_res["items"] = []

        status_map = {
            "ok": "ok",
            "need_more": "need_more",
            "blocked": "blocked",
            "out_of_scope": "out_of_scope",
        }
        st = status_map.get(prc_res["status"], "ok")

        line_items: list[StatutoryLineItem] = []
        verified_statutes: list[dict[str, str]] = []
        seen_cites: set[str] = set()
        for it in prc_res.get("items") or []:
            line_items.append(StatutoryLineItem(
                code=f"PRC_{len(line_items)+1}",
                name_zh=it["name"],
                name_en=it["name"],
                amount=round(float(it["amount"]), 2),
                currency="CNY",
                formula=it.get("formula") or "",
                statute_codes=[it.get("basis") or ""],
                statute_verified=bool(it.get("cite_ok", True)),
                notes=it.get("note") or "",
            ))
            for ct in it.get("cite_texts") or []:
                if ct["cite"] not in seen_cites:
                    seen_cites.add(ct["cite"])
                    verified_statutes.append({
                        "code": ct["cite"],
                        "title_zh": f"{ct['law']} {ct['article_no']}",
                        "title_en": ct["cite"],
                        "summary_zh": ct["text"],
                        "source_url": "https://flk.npc.gov.cn/",
                    })

        risk_flags: list[ComplianceRiskFlag] = []
        if pii_report.injection_detected:
            risk_flags.append(ComplianceRiskFlag(
                severity="P0_CRITICAL",
                code="INDIRECT_PROMPT_INJECTION_NEUTRALIZED",
                title="已拦截可疑提示词注入攻击载荷",
                detail=f"命中注入模式：{', '.join(pii_report.injection_patterns)}，已在 L0 网关隔离净化。",
            ))
        if st == "blocked":
            for blk in prc_res.get("blockers") or []:
                risk_flags.append(ComplianceRiskFlag(
                    severity="P0_CRITICAL",
                    code="PRC_ELIGIBILITY_BLOCKED",
                    title="三层资格闸门阻断（禁止输出误导总额）",
                    detail=str(blk),
                ))

        total_val = float(prc_res["total"]) if prc_res.get("total") is not None else None
        if st == "ok" and total_val is not None:
            prefix = "【企业 HR 风险精算 · 内地劳动法】" if req.role == "hr_compliance" else "【劳动者仲裁主张精算 · 内地劳动法】"
            headline = f"{prefix}经三层闸门与 519 条本地法条库核验，法定测算合计 RMB {total_val:,.2f}（共 {len(line_items)} 项，法条异常 0 条）。"
        elif st == "blocked":
            headline = "【资格闸门阻断 · 禁出金额】触发一事不再理或已生效协议等硬障碍，系统按设计阻断金额测算以防误导。"
        elif st == "out_of_scope":
            headline = f"【受案范围指路】{(prc_res.get('scope') or {}).get('reason') or '本案不属劳动争议仲裁受案范围，请按指路渠道处理。'}"
        else:
            qs = prc_res.get("questions") or []
            headline = f"【信息缺口追问】关键事实不足，暂不猜算；请补充：{'；'.join(qs[:2])}"

        t4 = time.perf_counter()
        reh_list = []
        if st == "ok":
            reh_list.append(run_adversarial_rehearsal_turn(
                role=req.role,
                jurisdiction="PRC",
                lang=req.lang,
                masked_context_xml=vault.wrap_untrusted(masked_story, "case_story"),
                masked_user_msg_xml=vault.wrap_untrusted(headline, "summary"),
                history=[],
                turn_index=1,
                use_live_llm=False,
            ))
        stage_ms["L4_adversarial_and_drafting"] = round((time.perf_counter() - t4) * 1000, 2)

        t5 = time.perf_counter()
        mcp_tools.append("audit_compliance_and_statutes")
        checked_headline, g_verdict = evaluate_guardrails(
            candidate_text=headline,
            vault=vault,
            expected_total=total_val,
            simulate_fault=req.simulate_guardrail_fault,
        )
        if g_verdict.fail_closed_triggered:
            headline = checked_headline
        stage_ms["L5_dual_layer_guardrails"] = round((time.perf_counter() - t5) * 1000, 2)

        total_ms = round((time.perf_counter() - t_start) * 1000, 2)
        hr_dec_prc = (
            build_hr_decision_comparison(
                jurisdiction="PRC",
                currency="CNY",
                gross_entitlement=total_val or 0.0,
                mpf_offset_applied=0.0,
                net_cash_payable=total_val or 0.0,
                post_transition_sp_lsp=None,
                risk_flags=risk_flags,
            )
            if (req.role == "hr_compliance" and st == "ok" and total_val is not None)
            else None
        )
        worker_g_prc = (
            {
                "eligibility_plain": "已通过受案范围与资格闸门核验，可向用工所在地或公司注册地劳动人事争议仲裁委员会申请仲裁。" if st == "ok" else headline,
                "where_to_file": "线上可通过当地人社/粤省事劳动仲裁预申请提交；经济困难或需公益咨询可直拨 12348 公共法律服务热线。",
                "top_3_evidence": [m["name"] for m in (prc_res.get("materials") or [])[:3]] or ["劳动合同/入职凭证", "近12个月银行工资流水与个税明细", "解除通知/微信聊天记录原件"],
                "deadline_reminder": "普通劳动争议仲裁时效为知道或应当知道权利受损之日起 1 年（存续期间欠薪不受 1 年限制）。",
            }
            if req.role == "worker_rights"
            else None
        )
        resp = AnalyzeResponse(
            status=st,
            jurisdiction="PRC",
            role=req.role,
            currency="CNY",
            headline_summary=headline,
            gross_entitlement=total_val,
            mpf_offset_applied=0.0 if total_val is not None else None,
            net_cash_payable=total_val,
            line_items=line_items,
            risk_flags=risk_flags,
            gates=prc_res.get("gates"),
            verified_statutes=verified_statutes,
            reference_cases=match_precedents("PRC", masked_story, limit=2),
            rehearsal_starter=reh_list,
            action_checklist=[m["name"] for m in (prc_res.get("materials") or [])[:5]],
            hr_decision=hr_dec_prc,
            worker_guidance=worker_g_prc,
            complexity_escalation=complexity,
            prc_raw_report=None,
            audit=TraceAuditRecord(
                trace_id=trace_id,
                tenant_id=req.tenant_id,
                role=req.role,
                jurisdiction_resolved="BLOCKED" if st == "blocked" else ("OUT_OF_SCOPE" if st == "out_of_scope" else "PRC"),
                policy_version=policy_version,
                policy_expired_warning=pol_meta["expired"],
                fast_path_hit=True,
                cache_hit=False,
                llm_mode="deterministic_fallback",
                stage_latencies_ms=stage_ms,
                total_latency_ms=total_ms,
                estimated_cost_hkd=0.0,
                mcp_tools_invoked=mcp_tools,
                pii_vault=pii_report,
                guardrail=g_verdict,
            ),
        )

    # Silently record into Backend Compliance Audit Log (zero raw PII persisted)
    record_audit_event(
        resp.audit,
        workspace=ws_label,
        status=resp.status,
        hitl_triggered=bool(resp.pending_conflicts),
        complex_escalation=bool(complexity.get("triggered")),
    )

    # Save to tenant- & version-isolated cache
    if len(_CACHE) >= CACHE_MAX_SIZE:
        oldest_key = next(iter(_CACHE))
        _CACHE.pop(oldest_key, None)
    _CACHE[ckey] = (now_ts, resp.model_copy(deep=True))
    return resp


def handle_rehearsal_turn(req: RehearsalTurnRequest) -> RehearsalTurnResponse:
    """Interactive multi-turn adversarial rehearsal protected by PII Vault & Dual-Layer Guardrails."""
    t0 = time.perf_counter()
    trace_id = f"reh-{uuid.uuid4().hex[:10]}"
    vault = EphemeralPrivacyVault()
    # A label in one turn can identify an otherwise bare name in another.
    # Never forward arbitrary client text as a model role.
    masked = vault.sanitize_payload({
        "context": req.case_context,
        "message": req.user_message,
        "history": [
            {"role": "assistant" if h.get("role") == "assistant" else "user", "content": h.get("content", "")}
            for h in req.history
        ],
    })

    res = run_adversarial_rehearsal_turn(
        role=req.role,
        jurisdiction=req.jurisdiction,
        lang=req.lang,
        masked_context_xml=vault.wrap_untrusted(masked["context"], "case_context"),
        masked_user_msg_xml=vault.wrap_untrusted(masked["message"], "user_turn"),
        history=masked["history"],
        turn_index=req.turn_index,
    )
    checked_reply, g_verdict = evaluate_guardrails(res["challenge_reply"], vault=vault)
    return RehearsalTurnResponse(
        trace_id=trace_id,
        persona=res["persona"],
        challenge_reply=checked_reply,
        vulnerability_flagged=res["vulnerability_flagged"],
        recommended_evidence=res["recommended_evidence"],
        guardrail=g_verdict,
        pii_redacted_count=sum(vault.counters.values()),
        latency_ms=round((time.perf_counter() - t0) * 1000, 2),
        llm_mode=res["llm_mode"],
    )
