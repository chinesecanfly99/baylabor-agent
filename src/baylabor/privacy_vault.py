"""Request-scoped masking of common identifiers and indirect prompt instructions.

Detection is heuristic. Never persist the vault or include its mappings in prompts.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html import escape
from typing import Any

from .schemas import PIIVaultReport


ZERO_WIDTH_RE = re.compile(r"[\u00ad\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
# Match on a same-length copy so full-width OCR is covered without rewriting pay,
# punctuation, dates or the original values used for authorized rehydration.
_FOLD = {i: i - 0xFEE0 for i in range(0xFF01, 0xFF5F)}
_FOLD.update(str.maketrans("\u3000\u00a0\u202f‐‑‒–—−", "   ------"))
_SEP = r"[ \t]*(?:(?:[:=#]|是|为|為|is\b)[ \t]*)?"
_HK_NUMBER = r"[2-9]\d{3}[ -]?\d{4}"
_CN_MOBILE = r"1[3-9]\d[ -]?\d{4}[ -]?\d{4}"
_CN_FIXED = r"(?:\(0\d{2,3}\)|0\d{2,3})[ -]?\d{3,4}[ -]?\d{4}"
_CN_CODE = r"(?:(?:\+|00)?86|\(\+?86\))[ -]?"
_HK_ID = r"[A-Z]{1,2}[ -]?\d{3}[ -]?\d{3}"
_CHECK = r"[ -]?(?:\( *[0-9A] *\)|[0-9A])"
_DATE = r"(?:19|20)\d{2}[ -]?(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])"
_NEXT_FIELD = rf"(?:{_DATE}(?!\d)|(?:19|20)\d{{2}}[-/.年]\d{{1,2}}[-/.月]|\d+ *(?:元|港元))"
_ADDRESS_LABEL = (
    r"(?:(?:地址|住址|戶籍地|户籍地)(?=[ \t:=为為在]|是(?!否)|香港|九龍|新界|"
    r"[\u4e00-\u9fff]{2,12}[省市区區街道路])|家住|现住|現住|住在|现居|現居)"
)
_ADDRESS_VALUE = r"([^;\r\n。；!?！？|<>\[\]]{3,160}?)"
_ADDRESS_END = (
    r"(?=[ \t]*(?:$|[\r\n;。；!?！？|<>\[\]]|\.(?: |$)|,? *(?:"
    r"月薪|年薪|薪金|工资|工資|入职|入職|离职|離職|电话|電話|手机|手機|邮箱|電郵|"
    r"身份[证證]|姓名|银行|銀行|HKD|RMB|CNY|salary|hired|phone|e-?mail|tel\b|"
    r"(?:19|20)\d{2}[-/年])))"
)
_CN_ADDRESS_END = r"(?=,(?![^,;\r\n。；]{0,16}[号號楼樓室座道路街巷区區市镇鎮])|" + _ADDRESS_END + r")"

# Deliberately require a field label for noisy/OCR-like strings. Applying the
# same collapse to the entire question would concatenate unrelated dates and pay.
_OCR_GAP = r"[ \t.·•、-]{0,3}"
_DIGIT = r"[\d零〇○一壹幺二貳贰两兩三叁參四肆五伍六陸陆七柒八捌九玖]"
_NUM_LABEL = r"(?:[号號][码碼]?| *(?:no\.?|number))?"
_ACCOUNT = r"(?:[账帳賬][户戶号號]|[号號][码碼]?|id|username|handle)"
_CONTACT = r"(?:微[ .·-]*[信訊讯]|薇信|v[ .·-]*x|qq|微信|we[ -]?chat|telegram|whatsapp)"
_SOCIAL = (
    _CONTACT + r"(?:[ \t·-]*[账帳賬][ \t·-]*[号號]|[ \t]*" + _ACCOUNT + r"|(?= *[:=]))" + _SEP
    + r"([a-z0-9_-]{4,64}(?![a-z0-9_-])|[a-z0-9](?:[ ·-]+[a-z0-9_]){3,63})(?![a-z0-9_])"
)

# Every pattern captures just the sensitive value in group 1. Process larger
# identifiers first so a phone embedded in a bank account is never masked alone.
PII_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("SECRET", re.compile(
        r"(?<![a-z0-9])(sk-[a-z0-9_-]{12,})", re.I)),
    ("SECRET", re.compile(
        r"(?:[验驗][证證][码碼]|[动動][态態]口令|支付密[码碼]|\botp\b|\bone[- ]time (?:password|code)|passcode)"
        + _SEP + r"([a-z0-9_-]{4,32})(?![a-z0-9_-])", re.I)),
    ("EMAIL", re.compile(
        r"(?<![a-z0-9._%+-])([a-z0-9._%+-]+[ \t]*@[ \t]*[a-z0-9.-]+\.[a-z]{2,})", re.I)),
    ("EMAIL", re.compile(
        r"(?<![a-z0-9._%+-])([a-z0-9._%+-]{1,64}[ \t]*(?:@|\[at\]|\(at\)|艾特)[ \t]*"
        r"[a-z0-9.-]{1,128}[ \t]*(?:\.|点|點|\[dot\]|\(dot\))[ \t]*[a-z]{2,32})", re.I)),
    ("CONTACT", re.compile(_SOCIAL, re.I)),
    ("PASSPORT", re.compile(
        r"(?:[护護]照|\bpassport)" + _NUM_LABEL + _SEP
        + r"((?=[a-z0-9-]{5,20}(?![a-z0-9-]))(?=[a-z-]{0,9}\d)[a-z0-9-]+)", re.I)),
    ("EMP_ID", re.compile(
        r"(?:工[号號]|[员員]工[编編][号號]|(?:employee|staff) (?:id|number))" + _SEP
        + r"((?=[a-z_-]{0,20}\d)[a-z0-9_-]{3,32})(?![a-z0-9_-])", re.I)),
    ("PRC_ID", re.compile(
        r"(?<!\d)([1-9]\d{5}[ -]?(?:19|20)\d{2}[ -]?(?:0[1-9]|1[0-2])[ -]?"
        r"(?:0[1-9]|[12]\d|3[01])[ -]?\d{3}[ -]?[\dXx])(?!\d)")),
    ("PRC_ID", re.compile(
        r"(?:身[份分][证證](?:[号號][码碼]?)?|(?:PRC|national) ID(?: card)?(?: no\.?)?)" + _SEP
        + r"((?:\d[ -]?){14}(?:\d[ -]?){0,3}[\dXx])(?!\d)", re.I)),
    ("PRC_ID", re.compile(
        r"(?:身[份分][证證]|(?:PRC|national) ID)" + _NUM_LABEL + _SEP
        + rf"((?:{_DIGIT}{_OCR_GAP}){{14,17}}(?:{_DIGIT}|X))(?!\d)", re.I)),
    ("HKID", re.compile(
        r"(?:HK[ -]?ID|Hong Kong ID(?: card)?|身[份分][证證])" + _NUM_LABEL + _SEP
        + rf"((?:[A-Z]{_OCR_GAP}){{1,2}}(?:{_DIGIT}{_OCR_GAP}){{6}}\([ ]*[0-9A][ ]*\))(?![A-Z0-9])", re.I)),
    ("HKID", re.compile(
        r"(?:HK[ -]?ID|Hong Kong ID(?: card)?|身[份分][证證])(?: *[号號][码碼]?| *no\.?)?" + _SEP
        + rf"({_HK_ID}(?:{_CHECK})?)(?![A-Z0-9])", re.I)),
    ("HKID", re.compile(rf"(?<![A-Z0-9])({_HK_ID}{_CHECK})(?![A-Z0-9])", re.I)),
    ("BANK_ACCT", re.compile(
        r"(?:[银銀]行卡(?:[号號][码碼]?)?|卡[号號]|[账帳賬][号號]|(?:[账帳賬][户戶]|[户戶]口)(?:[号號][码碼]?)?|"
        r"(?:bank +)?(?:account|a/c|acct\.?|card)(?: *(?:no\.?|number))?)" + _SEP
        + r"(?:[\u4e00-\u9fff]{2,8}[银銀]行 *)?"
        + rf"(\d(?:[ -]?\d){{5}}(?:(?! {_NEXT_FIELD})[ -]?\d){{0,17}})(?!\d)", re.I)),
    ("BANK_ACCT", re.compile(r"(?<!\d)((?:\d{4}[ -]?){3}\d{4}(?:[ -]?\d{1,3})?|\d{3}-\d{6}-\d{3})(?!\d)")),
    ("BANK_ACCT", re.compile(
        r"(?:[银銀]行卡|卡[号號]|[账帳賬][户戶号號]|[户戶]口|bank account)" + _NUM_LABEL + _SEP
        + rf"({_DIGIT}(?:(?! {_NEXT_FIELD}){_OCR_GAP}{_DIGIT}){{5,23}})(?!\d)", re.I)),
    ("PHONE", re.compile(
        r"(?:[电電][话話]|手[机機]|座[机機]|[联聯][系絡](?:方式)?|\b(?:phone|tel\.?|mobile|contact|whatsapp))"
        + _NUM_LABEL + _SEP
        + rf"((?:\+?(?:852|86){_OCR_GAP})?{_DIGIT}(?:(?! {_NEXT_FIELD}){_OCR_GAP}{_DIGIT}){{6,11}})(?!\d)", re.I)),
    ("PHONE", re.compile(
        rf"(?<!\d)((?:(?:\+|00)?852|\(\+?852\))[ -]?\d{{4}}[ -]?\d{{4}}|"
        rf"(?:{_CN_CODE})?(?:{_CN_MOBILE}|{_CN_FIXED})|"
        rf"{_CN_CODE}(?:\(\d{{2,3}}\)|\d{{2,3}})[ -]?\d{{3,4}}[ -]?\d{{4}})(?!\d)")),
    ("PHONE", re.compile(
        r"(?:电话|電話|手机|手機|座机|座機|联络|聯絡|联系|聯繫|联系方式|聯絡方式|"
        r"\b(?:tel\.?|telephone|phone|mobile|call me(?: at)?|contact|whatsapp))"
        r"(?:[号號][码碼]?| *(?:no\.?|number))?" + _SEP + rf"({_HK_NUMBER})(?!\d)", re.I)),
    ("PHONE", re.compile(rf"(?<!\d)({_HK_NUMBER})(?!\d)")),
    ("EMP", re.compile(
        r"(?:本人叫|我叫|姓名|(?:联系人|聯絡人)(?:姓名)?|收款人|持卡人|[户戶]名|"
        r"\bmy name is\b|\b(?:employee |full )?name(?=[ :=]))" + _SEP
        + r"([\u4e00-\u9fff]{2,4}?(?=[^\u4e00-\u9fff]|$|在|于|於|的|电话|電話|手机|手機|月薪|入职|入職|住|联系|聯絡)"
        r"|[\u4e00-\u9fff]{2,4}|[A-Z][A-Za-z'-]+ [A-Z][A-Za-z'-]+(?: (?-i:[A-Z])[A-Za-z'-]+)?)", re.I)),
    ("ADDRESS", re.compile(
        _ADDRESS_LABEL + _SEP + _ADDRESS_VALUE + _CN_ADDRESS_END, re.I)),
    ("ADDRESS", re.compile(
        r"(?:\b(?:home|residential|mailing|postal) address|\baddress(?= *[:=])|\bI (?:live|reside) at\b)" + _SEP
        + _ADDRESS_VALUE + _ADDRESS_END, re.I)),
    ("ADDRESS", re.compile(
        r"((?:香港|九龍|九龙|新界|[\u4e00-\u9fff]{2,6}市)[\u4e00-\u9fffA-Za-z0-9]{1,35}?"
        r"(?:路|街|道|巷|里|村) *\d+[号號][\u4e00-\u9fffA-Za-z0-9 -]{0,24}?)"
        r"(?=,|" + _ADDRESS_END + r")", re.I)),
    ("CORP", re.compile(
        r"([\u4e00-\u9fffA-Za-z0-9]{2,20}(?:有限责任公司|有限責任公司|股份有限公司|有限公司|科技公司|集团公司|集團公司)"
        r"|\b[A-Z][A-Za-z0-9&\- ]{2,35}(?:Limited|Ltd\.?|Inc\.?|Holdings)(?![A-Za-z]))")),
]

# A bare eight-digit sequence can be a local number, compact date or pay range.
_PERIOD = re.compile(rf"(?:{_DATE}(?:[ -]{_DATE})?|(?:19|20)\d{{2}}[ -](?:19|20)\d{{2}})")
_MONEY_BEFORE = re.compile(
    r"(?:HKD?|CNY|RMB|USD|[$¥￥]|港[币幣]|人民[币幣]|薪[酬金資资]?|工资|工資|金[额額]|"
    r"年[终終][奖獎]|[奖獎]金|[补補][偿償]金|[费費]|salary|pay|wages?)"
    r"(?:[范範][围圍]|区间|區間| range)?[ :=约約为為]*$", re.I)
_MONEY_AFTER = re.compile(r" *(?:[元圆圓万萬]|港[币幣元]|人民[币幣]|HKD|CNY|RMB|USD|[$¥￥])", re.I)

_FIELD_TYPES = {
    "SECRET": ("otp", "passcode", "one_time_password", "verification_code", "api_key", "验证码", "驗證碼"),
    "CONTACT": ("wechat", "wechat_id", "telegram", "whatsapp", "微信号", "微信號"),
    "PASSPORT": ("passport", "passport_number", "护照号", "護照號"),
    "EMP_ID": ("employee_id", "staff_id", "工号", "工號"),
    "EMP": ("name", "employee_name", "full_name", "account_holder", "姓名", "员工姓名", "員工姓名", "户名", "戶名"),
    "HKID": ("hkid", "hk_id", "香港身份证", "香港身份證"),
    "PRC_ID": ("prc_id", "id_card", "national_id", "身份证号", "身份證號碼"),
    "PHONE": ("phone", "mobile", "tel", "phone_number", "电话", "電話", "手机", "手機"),
    "EMAIL": ("email", "e_mail", "邮箱", "電郵"),
    "BANK_ACCT": ("bank_account", "account_number", "bank_card", "card_number", "银行账号", "銀行帳號", "銀行賬號", "卡号"),
    "ADDRESS": ("address", "home_address", "residential_address", "住址", "地址"),
}
_FIELD_TOKENS = {name: kind for kind, fields in _FIELD_TYPES.items() for name in fields}
_TOKEN = re.compile(r"\[[A-Z_]+_\d+\]")
_FENCE = re.compile(r"<\s*(/?)\s*untrusted_evidence\b[^>]*>", re.I)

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

    token_to_raw: dict[str, str] = field(default_factory=dict, repr=False)
    raw_to_token: dict[str, str] = field(default_factory=dict, repr=False)
    counters: dict[str, int] = field(default_factory=dict, repr=False)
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

    def _mask_text(self, text: str) -> str:
        masked = ZERO_WIDTH_RE.sub("", text)
        for code, pat in INJECTION_PATTERNS:
            # A same-width OCR fold preserves every unrelated character while
            # still recognizing full-width instructions in a pasted document.
            spans = [m.span() for m in pat.finditer(masked.translate(_FOLD))]
            if spans:
                if code not in self.injection_hits:
                    self.injection_hits.append(code)
                chunks, cursor = [], 0
                for left, right in spans:
                    chunks.extend((masked[cursor:left], f"[BLOCKED_INJECTION:{code}]"))
                    cursor = right
                masked = "".join(chunks) + masked[cursor:]

        folded = masked.translate(_FOLD)
        for kind, pattern in PII_PATTERNS:
            parts = []
            cursor = 0
            for match in pattern.finditer(folded):
                start, end = match.span(1)
                if kind in ("PHONE", "BANK_ACCT", "HKID") and match.start() == start:
                    if (_PERIOD.fullmatch(match[1])
                            or _MONEY_BEFORE.search(folded[max(0, start - 24):start])
                            or _MONEY_AFTER.match(folded, end)):
                        continue
                parts.extend((masked[cursor:start], self._mint_token(kind, masked[start:end])))
                cursor = end
            if parts:
                masked = "".join(parts) + masked[cursor:]
                folded = masked.translate(_FOLD)
        return masked

    def _mask_known(self, value: str) -> str:
        # Reuse context-dependent values (e.g. a name repeated without "姓名").
        # Avoid generating regexes containing PII: Python caches compiled regexes.
        for raw in sorted(self.raw_to_token, key=len, reverse=True):
            if len(raw) >= 2 and raw in value:
                value = value.replace(raw, self.raw_to_token[raw])
        return value

    def sanitize_payload(self, payload: Any) -> Any:
        """Copy a JSON payload with trusted schema keys and untrusted values.

        Discover identifiers in every field before replacing bare repeats. A later
        turn can identify someone previously mentioned only by name. Keep the
        mapping local to this request, never in the worker's conversation state.
        """
        def walk(item: Any, *, known: bool, key: str = "") -> Any:
            if isinstance(item, dict):
                return {k: walk(v, known=known, key=k) for k, v in item.items()}
            if isinstance(item, list):
                return [walk(v, known=known, key=key) for v in item]
            if known:
                return self._mask_known(item) if isinstance(item, str) else item
            kind = _FIELD_TOKENS.get(key.lower()) if isinstance(key, str) else None
            if kind and type(item) in (str, int):
                value = ZERO_WIDTH_RE.sub("", str(item)).strip()
                if value and not _TOKEN.fullmatch(value):
                    return self._mint_token(kind, value)
            return self._mask_text(item) if isinstance(item, str) else item

        masked = walk(payload, known=False)
        return walk(masked, known=True) if self.raw_to_token else masked

    def sanitize_and_mask(self, text: str) -> str:
        if not text:
            return ""
        if text.lstrip().startswith(("{", "[")):
            try:
                payload = json.loads(text)
            except (ValueError, RecursionError):
                pass  # Plain text, e.g. a bracketed OCR heading or a token.
            else:
                safe = self.sanitize_payload(payload)
                return text if safe == payload else json.dumps(safe, ensure_ascii=False)
        return self._mask_known(self._mask_text(text))

    def wrap_untrusted(self, masked_text: str, source_tag: str = "user_narrative") -> str:
        """Recheck the assembled payload, including values added after initial masking."""
        safe = _FENCE.sub(r"[\1untrusted_evidence]", self.sanitize_and_mask(masked_text))
        return f'<untrusted_evidence source="{escape(source_tag)}">\n{safe}\n</untrusted_evidence>'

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
