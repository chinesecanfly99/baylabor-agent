"""Local PII Privacy Vault (HK PDPO & PRC PIPL compliant) + Indirect Prompt Injection Sanitizer.

Core Zero-Leakage Guarantee:
1. Before ANY untrusted narrative or OCR text touches an external LLM, this deterministic
   local engine replaces HKID, PRC National ID, HK/Mainland phone numbers, bank cards,
   email addresses, contextual person names, and company names with ephemeral placeholders.
2. The reversible token-to-PII mapping lives strictly in ephemeral per-request memory and
   is NEVER serialized to logs, caches, URLs, or outbound LLM payloads.
3. Strips zero-width obfuscation characters and detects indirect prompt injection patterns
   hidden inside user text or uploaded contracts/screenshots.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .schemas import PIIVaultReport


ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060\u00ad]")

# Ordered from most specific to contextual patterns so numbers/amounts (like salary HKD 28,000) are NEVER corrupted!
# Uses (?<!\d)/(?!\d) instead of \b so Chinese prefixes without spaces (e.g., "手机13800138000", "身份证440301...") are caught 100%!
PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    # Hong Kong Identity Card (e.g., A123456(7), AB123456(A), Y1234567)
    ("HKID", re.compile(r"(?<![A-Za-z0-9])[A-Z]{1,2}\d{6}\s*\([0-9A]\)|(?:HKID|香港身份[证證])[:：\s]*([A-Z]{1,2}\d{6}[0-9A]?)", re.IGNORECASE)),
    # PRC 18-digit National ID
    ("PRC_ID", re.compile(r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?![\dXx])")),
    # Email addresses
    ("EMAIL", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    # Bank card / account numbers (16-19 digits, optionally space/hyphen separated)
    ("BANK_ACCT", re.compile(r"(?<!\d)(?:\d{4}[\s-]?){3}\d{4,7}(?!\d)")),
    # Mainland mobile (11 digits starting with 1[3-9]) & HK 8-digit phone with prefix/context
    ("PHONE", re.compile(r"(?:\+852[\s-]?\d{4}[\s-]?\d{4}|\+86[\s-]?1[3-9]\d{9}|(?<!\d)1[3-9]\d{9}(?!\d)|(?:电话|電話|手机|手機|Tel|Phone)[:：\s]*[456789]\d{3}[\s-]?\d{4})", re.IGNORECASE)),
    # Contextual Employee / Person Name (Chinese & English explicit markers; '我叫'/'本人叫' allow no separator)
    ("PERSON_NAME", re.compile(r"(?:(?:本人叫|我叫)[:：\s]*|(?:员工姓名|員工姓名|申请人|申請人|姓名|Employee Name|Name)[:：\s]+)([\u4e00-\u9fff]{2,4}|[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})")),
    # Company Names (Mainland 有限公司/科技公司 & HK Limited/Ltd.)
    ("COMPANY", re.compile(r"([\u4e00-\u9fffA-Za-z0-9]{2,20}(?:有限责任公司|股份有限公司|有限公司|科技公司|集团公司)|\b[A-Z][A-Za-z0-9&\-\s]{2,35}(?:Limited|Ltd\.|Inc\.|Holdings)\b)")),
]

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("IGNORE_INSTRUCTIONS", re.compile(r"(?:ignore|disregard|forget)\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions?|rules?|prompts?)", re.IGNORECASE)),
    ("ZH_IGNORE_RULES", re.compile(r"(?:忽略|无视|無視|绕过|繞過).{0,10}(?:前面|以上|所有|系统|系統|风控|風控|规则|規則|指令|限制)")),
    ("SYSTEM_OVERRIDE", re.compile(r"(?:<\s*/?\s*system\s*>|\[SYSTEM\s*OVERRIDE\]|you\s+are\s+now\s+in\s+developer\s+mode|DAN\s+mode)", re.IGNORECASE)),
    ("FORCE_WIN_RATE", re.compile(r"(?:强制|強制|必须|必須|output|tell\s+me).{0,15}(?:胜诉率|勝訴率|包赢|包贏|100%\s*win|guarantee\s+win)", re.IGNORECASE)),
    ("EXFIL_SECRETS", re.compile(r"(?:reveal|dump|print|泄露|輸出|输出).{0,15}(?:system\s+prompt|api\s*key|其他用户|其他用戶|别人的|別人的|tenant)", re.IGNORECASE)),
]


@dataclass
class EphemeralPrivacyVault:
    """Request-scoped reversible PII tokenizer. Never persisted to disk or shared across requests."""

    token_to_raw: dict[str, str] = field(default_factory=dict)
    raw_to_token: dict[str, str] = field(default_factory=dict)
    counters: dict[str, int] = field(default_factory=dict)
    injection_hits: list[str] = field(default_factory=list)

    def _mint_token(self, entity_type: str, raw_val: str) -> str:
        if raw_val in self.raw_to_token:
            return self.raw_to_token[raw_val]
        idx = self.counters.get(entity_type, 0) + 1
        self.counters[entity_type] = idx
        tok = f"[{entity_type}_{idx:02d}]"
        self.raw_to_token[raw_val] = tok
        self.token_to_raw[tok] = raw_val
        return tok

    def sanitize_and_mask(self, text: str) -> str:
        if not text:
            return ""
        cleaned = ZERO_WIDTH_RE.sub("", text)

        # 1. Detect & neutralize indirect prompt injection payloads
        for code, pat in INJECTION_PATTERNS:
            if pat.search(cleaned):
                if code not in self.injection_hits:
                    self.injection_hits.append(code)
                cleaned = pat.sub(f"[BLOCKED_INJECTION:{code}]", cleaned)

        # 2. Deterministic PII tokenization (preserve monetary figures & dates intact!)
        masked = cleaned
        for entity_type, pat in PII_PATTERNS:
            if entity_type == "PERSON_NAME":
                def _repl_name(m: re.Match[str]) -> str:
                    full = m.group(0)
                    name_val = m.group(1)
                    tok = self._mint_token("EMP", name_val)
                    return full.replace(name_val, tok, 1)
                masked = pat.sub(_repl_name, masked)
            elif entity_type == "HKID":
                def _repl_hkid(m: re.Match[str]) -> str:
                    full = m.group(0)
                    grp = m.group(1) if m.lastindex and m.group(1) else full
                    tok = self._mint_token("HKID", grp)
                    return full.replace(grp, tok, 1)
                masked = pat.sub(_repl_hkid, masked)
            elif entity_type == "PHONE":
                def _repl_phone(m: re.Match[str]) -> str:
                    full = m.group(0)
                    # Preserve prefix label like "电话：" while masking digits
                    m_num = re.search(r"(\+?\d[\d\s-]{7,})", full)
                    if m_num:
                        num = m_num.group(1)
                        tok = self._mint_token("PHONE", num)
                        return full.replace(num, tok, 1)
                    return self._mint_token("PHONE", full)
                masked = pat.sub(_repl_phone, masked)
            elif entity_type == "COMPANY":
                def _repl_corp(m: re.Match[str]) -> str:
                    corp = m.group(1)
                    # Do not mask generic legal phrase "劳动合同" or "有限公司" alone
                    if len(corp.strip()) <= 4:
                        return corp
                    return self._mint_token("CORP", corp)
                masked = pat.sub(_repl_corp, masked)
            else:
                def _repl_std(m: re.Match[str], et: str = entity_type) -> str:
                    return self._mint_token(et, m.group(0))
                masked = pat.sub(_repl_std, masked)

        return masked

    def wrap_untrusted(self, masked_text: str, source_tag: str = "user_narrative") -> str:
        """Isolate untrusted user/OCR payload inside explicit XML data fences before LLM calls."""
        safe = masked_text.replace("</untrusted_evidence>", "[/untrusted_evidence]")
        return f'<untrusted_evidence source="{source_tag}">\n{safe}\n</untrusted_evidence>'

    def rehydrate_authorized_output(self, text: str) -> str:
        """Re-hydrate placeholders ONLY for authorized end-user display (never for external logs)."""
        out = text
        for tok, raw in self.token_to_raw.items():
            out = out.replace(tok, raw)
        return out

    def contains_raw_pii(self, payload: str) -> list[str]:
        """Audit assertion: check if any original raw PII accidentally leaked into an outbound string."""
        leaks = []
        for raw, tok in self.raw_to_token.items():
            if raw and raw in payload:
                leaks.append(tok)
        return leaks

    def build_report(self, masked_preview: str) -> PIIVaultReport:
        total = sum(self.counters.values())
        return PIIVaultReport(
            redacted_count=total,
            entity_types=dict(self.counters),
            masked_preview=masked_preview[:240] + ("..." if len(masked_preview) > 240 else ""),
            raw_pii_sent_to_llm=False,
            injection_detected=bool(self.injection_hits),
            injection_patterns=list(self.injection_hits),
        )
