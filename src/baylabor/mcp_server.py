"""Standard MCP Server (`BayLabor-MCP-Server`) exposing 4 Enterprise Compliance & Actuarial Tools.

Allows external enterprise Agents (HR/Payroll SaaS, banking SME portals such as SPD Bank HK HSIP,
law-firm copilots, or Claude/Antigravity MCP clients) to plug in our verifiable neuro-symbolic
kernel directly via Model Context Protocol (MCP).

Run standalone stdio MCP server:
    python -m baylabor.mcp_server
"""
from __future__ import annotations

from datetime import date
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer as _MCPServerClass
except ImportError:  # Backward compatibility with mcp 1.x
    from mcp.server.fastmcp import FastMCP as _MCPServerClass

from .contract_redliner import analyze_and_redline_contract
from .evidence_agent import reconcile_documents_and_narrative
from .guardrails import check_statute_claim_entailment
from .hk_calc import compute_hk_cap57
from .orchestrator import analyze_case, detect_jurisdiction
from .policy_registry import check_policy_freshness, list_all_policies
from .privacy_vault import EphemeralPrivacyVault
from .roster_radar import scan_roster_csv
from .schemas import AnalyzeRequest, EvidenceDocument, HKCaseInput


mcp = _MCPServerClass("BayLabor-Guard-MCP")


@mcp.tool()
def check_jurisdiction_and_gates(story: str, city: str | None = None, role: str = "hr_compliance") -> dict[str, Any]:
    """Tool 1: Run local PII redaction, detect HK vs PRC jurisdiction, check policy version & 3-layer gates."""
    vault = EphemeralPrivacyVault()
    masked = vault.sanitize_and_mask(story)
    req = AnalyzeRequest(story=story, city=city, role=role)
    juris = detect_jurisdiction(req, masked)
    pol = check_policy_freshness(juris, city_key=city)
    res = analyze_case(req)
    return {
        "jurisdiction": juris,
        "status": res.status,
        "policy_version": pol["policy_version"],
        "policy_expired_warning": pol["expired"],
        "pii_redacted_count": res.audit.pii_vault.redacted_count,
        "injection_detected": res.audit.pii_vault.injection_detected,
        "headline": res.headline_summary,
        "gates": res.gates,
    }


@mcp.tool()
def parse_and_reconcile_evidence(
    story: str,
    documents: list[dict[str, Any]],
    confirmed_overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Tool 2: Parse multimodal document texts (masked via PII vault) and flag cross-document contradictions."""
    vault = EphemeralPrivacyVault()
    masked_story = vault.sanitize_and_mask(story)
    docs = [EvidenceDocument(**d) for d in documents]
    merged, conflicts = reconcile_documents_and_narrative(
        masked_story=masked_story,
        documents=docs,
        vault=vault,
        confirmed_overrides=confirmed_overrides or {},
    )
    return {
        "merged_fields": merged,
        "needs_human_confirmation": bool(conflicts),
        "pending_conflicts": [c.model_dump() for c in conflicts],
        "pii_redacted_count": sum(vault.counters.values()),
        "injection_detected": bool(vault.injection_hits),
    }


@mcp.tool()
def calculate_statutory_claim(
    jurisdiction: str,
    hire_date: str,
    termination_date: str,
    monthly_wage: float,
    termination_reason: str = "redundancy",
    pre_transition_monthly_wage_hkd: float | None = None,
    employer_mandatory_mpf_hkd: float = 0.0,
    employer_voluntary_mpf_or_gratuity_hkd: float = 0.0,
    unused_annual_leave_days: float = 0.0,
    unpaid_wages: float = 0.0,
    notice_period_months: float = 1.0,
    notice_given_days: int = 0,
    city: str | None = None,
    has_written_contract: bool = True,
) -> dict[str, Any]:
    """Tool 3: 100% deterministic zero-hallucination statutory calculation (HK Cap.57 MPF Abolition or PRC 5 Cities)."""
    if jurisdiction.upper() == "HK":
        inp = HKCaseInput(
            hire_date=date.fromisoformat(hire_date),
            termination_date=date.fromisoformat(termination_date),
            termination_reason=termination_reason,
            last_monthly_wage_hkd=monthly_wage,
            pre_transition_monthly_wage_hkd=pre_transition_monthly_wage_hkd,
            employer_mandatory_mpf_hkd=employer_mandatory_mpf_hkd,
            employer_voluntary_mpf_or_gratuity_hkd=employer_voluntary_mpf_or_gratuity_hkd,
            unused_annual_leave_days=unused_annual_leave_days,
            unpaid_wages_hkd=unpaid_wages,
            notice_period_months=notice_period_months,
            notice_given_days=notice_given_days,
        )
        res = compute_hk_cap57(inp)
        return {
            "jurisdiction": "HK",
            "currency": "HKD",
            "gross_entitlement": res["gross_entitlement"],
            "pre_transition_sp_lsp": res["pre_transition_sp_lsp"],
            "post_transition_sp_lsp": res["post_transition_sp_lsp"],
            "mpf_offset_applied": res["total_offset_applied"],
            "net_cash_payable": res["net_cash_payable"],
            "payment_due_date": res["payment_due_date"],
            "line_items": [i.model_dump() for i in res["line_items"]],
            "risk_flags": [f.model_dump() for f in res["risk_flags"]],
        }

    # PRC Mainland path via verified v1.0 deterministic kernel
    contract_phrase = "签过书面合同" if has_written_contract else "一直没签书面合同"
    reason_phrase = "公司口头辞退" if termination_reason in ("redundancy", "dismissal_other") else "协商一致解除"
    city_phrase = f"在{city}工作，" if city else ""
    story = (
        f"{city_phrase}{hire_date}入职，月薪{monthly_wage}，{contract_phrase}，"
        f"{termination_date}{reason_phrase}，还有{unused_annual_leave_days}天年假没休，拖欠工资{unpaid_wages}元。"
    )
    res = analyze_case(AnalyzeRequest(story=story, jurisdiction="PRC", city=city))
    return {
        "jurisdiction": "PRC",
        "currency": "CNY",
        "status": res.status,
        "gross_entitlement": res.gross_entitlement,
        "net_cash_payable": res.net_cash_payable,
        "line_items": [i.model_dump() for i in res.line_items],
        "verified_statutes": res.verified_statutes,
    }


@mcp.tool()
def audit_compliance_and_statutes(claim_text: str) -> dict[str, Any]:
    """Tool 4: Run dual-layer output guardrail & Layer-2 semantic entailment check (blocks `neg-12` inversions)."""
    res = check_statute_claim_entailment(claim_text)
    res["active_policies"] = list_all_policies()
    return res


@mcp.tool()
def redline_employment_contract(contract_text: str, filename: str = "contract.txt") -> dict[str, Any]:
    """Tool 5: Clause-by-clause Contract X-Ray Redlining (HK 2025 MPF/2026 468/SMW 43.1/s.9/s.25 & PRC) + 2026 compliant rewrite."""
    return analyze_and_redline_contract(contract_text, filename=filename)


@mcp.tool()
def scan_roster_468_smw(csv_text: str) -> dict[str, Any]:
    """Tool 6: Batch CSV monthly attendance & payroll radar (HK 2026 '468' trigger, Cap.608 SMW 43.1, PRC 30-day contract cliff)."""
    return scan_roster_csv(csv_text)


MCP_TOOL_REGISTRY = {
    "check_jurisdiction_and_gates": {
        "fn": check_jurisdiction_and_gates,
        "description": "Local PII masking + HK/PRC jurisdiction detection + 3-layer eligibility gates + policy freshness",
    },
    "parse_and_reconcile_evidence": {
        "fn": parse_and_reconcile_evidence,
        "description": "Multimodal document parsing + cross-document contradiction audit + HITL pending quarantine",
    },
    "calculate_statutory_claim": {
        "fn": calculate_statutory_claim,
        "description": "Zero-hallucination deterministic statutory calculation for HK Cap.57 (2025 MPF abolition) & PRC 5 cities",
    },
    "audit_compliance_and_statutes": {
        "fn": audit_compliance_and_statutes,
        "description": "Dual-layer output guardrail + Layer-2 statutory semantic entailment verifier (blocks neg-12 inversions)",
    },
    "redline_employment_contract": {
        "fn": redline_employment_contract,
        "description": "Clause-by-clause Contract X-Ray Redlining + 1-click 2026 HK/PRC compliant contract rewrite (zero raw PII)",
    },
    "scan_roster_468_smw": {
        "fn": scan_roster_468_smw,
        "description": "Enterprise CSV batch scanner for HK 2026 '468' rule, Cap.608 SMW HKD 43.1, and PRC 30-day double-wage cliff",
    },
}


if __name__ == "__main__":
    mcp.run()
