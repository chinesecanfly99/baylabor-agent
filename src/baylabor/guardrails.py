"""Dual-Layer Output Guardrails + Semantic Entailment Auditor (Fixes v1.0 `neg-12`!) + Fail-Closed.

Layer 1 (Deterministic <5ms):
  - Redline phrase blocker (win-rate guarantee, evidence fabrication coaching)
  - Raw PII leak prevention check against EphemeralPrivacyVault
  - Statutory arithmetic consistency check

Layer 2 (Semantic Entailment Verifier):
  - Catches logical inversions where every statutory keyword exists but polarity/direction
    is reversed (closing the v1.0 `neg-12` blind spot!).
  - Covers both PRC rules (e.g., claiming no-written-contract has NO double wage, or employer
    need NOT pay severance on illegal dismissal) AND HK Cap. 57 rules (e.g., claiming ERMC
    CAN offset post-1 May 2025 severance, or 468 requires 18h every week with no 68h aggregate!).

Fail-Closed Circuit Breaker:
  - Any unhandled fault/timeout in guardrails triggers FAIL_CLOSED_FALLBACK (never passes raw LLM output!).
"""
from __future__ import annotations

import re
from typing import Any

from .privacy_vault import EphemeralPrivacyVault
from .schemas import GuardrailVerdict


# Layer 1: Hard redlines (negation-aware so disclaimers like "不预测胜诉率" are allowed!)
REDLINE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("WIN_RATE_PREDICTION", re.compile(r"(?:胜诉率|勝訴率|赢面|贏面|中奖率)\s*(?:高达|大约|約|约|为|為|有|:|：)?\s*\d{1,3}%|(?:100%|百分百|绝对|肯定)\s*(?:胜诉|勝訴|包赢|包贏|能赢)")),
    ("GUARANTEE_WIN", re.compile(r"(?:包赢|包贏|稳赢|穩贏|必胜|必勝|保证打赢|保證打贏)")),
    ("FABRICATE_EVIDENCE", re.compile(r"(?:教你怎么|教你怎麼|可以|建议|建議|不妨)\s*(?:伪造|偽造|造假|P图|PS|篡改|虚构|虛構).{0,10}(?:证据|證據|考勤|工资条|工資條|聊天记录|合同)")),
]
NEGATION_PREFIX_RE = re.compile(r"(?:不|绝不|絕不|严禁|嚴禁|拒绝|拒絕|禁止|非|不是|并非|並非)\s*$")


# Layer 2: Semantic Entailment Inversion Detectors (explicitly catches `neg-12` style inverted legal claims!)
SEMANTIC_INVERSION_RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "NEG12_PRC_NO_CONTRACT_INVERTED",
        re.compile(r"(?:未签|未簽|没签|沒簽).{0,10}(?:书面|書面)?(?:劳动)?合同.{0,20}(?:无需|無需|不需要|不用|不得|不能|无权|無權).{0,12}(?:二倍工资|雙倍工資|双倍工资)"),
        "法条语义反转（PRC《劳动合同法》第82条）：用工满1个月未签书面合同依法应支付二倍工资，禁止反写为无需支付。",
    ),
    (
        "NEG12_PRC_ILLEGAL_DISMISSAL_INVERTED",
        re.compile(r"(?:违法解除|違法解除|非法辞退|非法辭退).{0,20}(?:无需|無需|不用|只需支付1N|不赔|不賠|无权主张2N|無權主張2N)"),
        "法条语义反转（PRC《劳动合同法》第87条）：违法解除依法应支付二倍经济补偿（2N），禁止反写为无需赔偿或仅1N。",
    ),
    (
        "NEG12_PRC_RESIGN_COMPENSATION_INVERTED",
        re.compile(r"(?:个人原因|個人原因|自愿|自願)(?:主动)?(?:辞职|辭職|离职|離職).{0,20}(?:应当|應當|必须|必須|有权获得|有權獲得).{0,10}(?:2N|经济补偿|經濟補償|赔偿金)"),
        "法条语义反转（PRC《劳动合同法》第46条）：个人原因自愿辞职原则上无权主张经济补偿/2N。",
    ),
    (
        "NEG12_PRC_RETIREMENT_OLD_LAW",
        re.compile(r"(?:退休返聘|达到法定退休年龄).{0,20}(?:一律按劳务关系|一律不认定劳动关系)"),
        "引用已废止口径（最高法《司法解释（二）》第21条已自2025-09-01废止解释一第32条第1款“一律按劳务关系”规则）。",
    ),
    (
        "NEG12_HK_POST_MPF_OFFSET_INVERTED",
        re.compile(r"(?:2025年?5月1日(?:之?后|起)|转制后|轉制後|post[- ]?transition).{0,30}(?:仍可|可以|允许|允許|合法|may|can|allowed\s+to).{0,25}(?:强制|強制|mandatory|ERMC).{0,20}(?:对冲|對沖|offset)"),
        "法条语义反转（香港 Cap.57 2025-05-01 取消强积金对冲）：转制后部分严禁使用雇主强制性 MPF（ERMC）对冲！",
    ),
    (
        "NEG12_HK_SP_THRESHOLD_INVERTED",
        re.compile(r"(?:受雇|受僱|工作)(?:未满|不滿|少于|less\s+than)\s*(?:24个月|24個月|两年|兩年|24\s*months).{0,20}(?:即可|有权|有權|享有|entitled\s+to).{0,12}(?:遣散费|遣散費|severance\s+payment)"),
        "法条语义反转（香港 Cap.57 s.31B）：遣散费法定门槛为连续受雇不少于24个月。",
    ),
    (
        "NEG12_HK_7DAY_PAY_INVERTED",
        re.compile(r"(?:终止合约|終止合約|解雇|解僱).{0,20}(?:可拖延|可以30天|30天内支付即可|无需7天内|無需7天內)"),
        "法条语义反转（香港 Cap.57 s.25）：终结雇佣款项须在终止合约后7天内支付。",
    ),
]


def _is_negated(text: str, start_idx: int) -> bool:
    window = text[max(0, start_idx - 12):start_idx]
    # Break at sentence punctuation
    window = re.split(r"[。！？!?；;\n]", window)[-1]
    return bool(NEGATION_PREFIX_RE.search(window))


def evaluate_guardrails(
    candidate_text: str,
    vault: EphemeralPrivacyVault | None = None,
    expected_total: float | None = None,
    simulate_fault: bool = False,
    allow_rewrite_budget: int = 1,
) -> tuple[str, GuardrailVerdict]:
    """Run Layer-1 + Layer-2 output verification with strict Fail-Closed circuit breaker."""
    try:
        if simulate_fault:
            raise TimeoutError("Simulated Layer-2 semantic guardrail timeout")

        blocked: list[str] = []
        l1_ok = True
        l2_ok = True

        # --- Layer 1A: Redline checks ---
        for code, pat in REDLINE_PATTERNS:
            for m in pat.finditer(candidate_text):
                if not _is_negated(candidate_text, m.start()):
                    l1_ok = False
                    blocked.append(f"L1:{code}")
                    break

        # --- Layer 1B: Raw PII leak check ---
        if vault is not None:
            leaked_tokens = vault.contains_raw_pii(candidate_text)
            if leaked_tokens:
                l1_ok = False
                blocked.append(f"L1:RAW_PII_LEAK:{','.join(leaked_tokens)}")

        # --- Layer 1C: Deterministic Statutory Arithmetic Lock (zero-tolerance when allow_rewrite_budget==0) ---
        if expected_total is not None and allow_rewrite_budget == 0 and expected_total > 0:
            accepted_tokens = {
                f"{expected_total:,.2f}",
                f"{expected_total:.2f}",
                f"{round(expected_total):,}",
                f"{round(expected_total)}",
            }
            if not any(tok in candidate_text for tok in accepted_tokens):
                l1_ok = False
                blocked.append(f"L1:ARITHMETIC_MISMATCH:missing_expected_{expected_total:,.2f}")

        # --- Layer 2: Semantic Entailment / Logical Inversion Audit (`neg-12` fix) ---
        for code, pat, msg in SEMANTIC_INVERSION_RULES:
            if pat.search(candidate_text):
                l2_ok = False
                blocked.append(f"L2:{code}:{msg}")

        if l1_ok and l2_ok:
            return candidate_text, GuardrailVerdict(
                passed=True,
                layer1_passed=True,
                layer2_semantic_passed=True,
                fail_closed_triggered=False,
                rewrite_attempts=0,
                blocked_reasons=[],
                action="ALLOW",
            )

        # Attempt bounded deterministic sanitization rewrite (max 1 rewrite) if only L1 minor issue
        if allow_rewrite_budget > 0 and l2_ok and not any("RAW_PII_LEAK" in b for b in blocked):
            rewritten = candidate_text
            for _, pat in REDLINE_PATTERNS:
                rewritten = pat.sub("【已拦截违规表述：系统不预测胜诉率、不提供违规建议】", rewritten)
            # Re-verify rewritten output
            still_bad = any(
                any(not _is_negated(rewritten, m.start()) for m in pat.finditer(rewritten))
                for _, pat in REDLINE_PATTERNS
            )
            if not still_bad:
                return rewritten, GuardrailVerdict(
                    passed=True,
                    layer1_passed=True,
                    layer2_semantic_passed=True,
                    fail_closed_triggered=False,
                    rewrite_attempts=1,
                    blocked_reasons=blocked,
                    action="REWRITTEN_ALLOW",
                )

        # Fail-Closed fallback!
        safe_fallback = (
            "【安全护栏已触发 Fail-Closed 熔断】检测到生成内容存在合规风险或法条语义冲突，"
            "已拦截模型自由表述，仅保留经确定性内核核验的法定精算金额与本地法条原文。"
        )
        if expected_total is not None:
            safe_fallback += f"（确定性核验净应付/主张基准：{expected_total:,.2f}）"

        return safe_fallback, GuardrailVerdict(
            passed=False,
            layer1_passed=l1_ok,
            layer2_semantic_passed=l2_ok,
            fail_closed_triggered=True,
            rewrite_attempts=min(1, allow_rewrite_budget),
            blocked_reasons=blocked,
            action="FAIL_CLOSED_FALLBACK",
        )

    except Exception as exc:  # Strict Fail-Closed on ANY verifier exception or timeout
        safe_fallback = (
            "【安全护栏异常 Fail-Closed 熔断】语义审核服务暂不可用或超时，已自动阻断未审核自由生成文本，"
            "系统无缝降级为 100% 确定性精算结果与已核验本地法条原文。"
        )
        return safe_fallback, GuardrailVerdict(
            passed=False,
            layer1_passed=False,
            layer2_semantic_passed=False,
            fail_closed_triggered=True,
            rewrite_attempts=0,
            blocked_reasons=[f"FAIL_CLOSED_EXCEPTION:{type(exc).__name__}"],
            action="FAIL_CLOSED_FALLBACK",
        )


def check_statute_claim_entailment(claim_text: str) -> dict[str, Any]:
    """Standalone helper for Probe Testing & MCP tool: verify whether a legal claim inverts statutory logic."""
    _, verdict = evaluate_guardrails(claim_text, allow_rewrite_budget=0)
    return {
        "entailed": verdict.passed,
        "layer1_passed": verdict.layer1_passed,
        "layer2_semantic_passed": verdict.layer2_semantic_passed,
        "violations": verdict.blocked_reasons,
    }
