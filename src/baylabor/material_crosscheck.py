"""Evidence reconciliation of one month's pay. No inferred pay rights or chat-based receipts."""
import re
import statistics
import unicodedata
from decimal import Decimal
from io import BytesIO

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

from . import scan_rows


class PaySources(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    contract: str = Field(default="", max_length=12000)
    slip: str = Field(default="", max_length=12000)
    bank: str = Field(default="", max_length=12000)
    chat: str = Field(default="", max_length=12000)


def bank_lines(raw, lang):
    """Group words by their measured position. OCR reading order can split amount and status."""
    with Image.open(BytesIO(raw), formats=("PNG", "JPEG")) as source:
        if source.width * source.height > 16_000_000 or getattr(source, "n_frames", 1) != 1:
            raise ValueError("invalid image")
        source.thumbnail((1900, 2400))
        raster = ImageOps.autocontrast(ImageOps.exif_transpose(source).convert("L"))
    words = scan_rows._words(raster, lang)
    if not 1 <= len(words) <= 6000:
        raise ValueError("check statement")
    size = statistics.median(w["h"] for w in words)
    lines = [scan_rows._text(line, size) for line in scan_rows._lines(words, size)]
    text = "\n".join(lines)
    return text[:12000], "ocr", len(text) > 12000


_MONEY = r"(?:[0-9]{1,3}(?:,[0-9]{3}){1,3}|[0-9]{1,10})(?:\.[0-9]{1,2})?"
_UNIT = r"(?:人民币|人民幣|港币|港幣|HK\$|RMB|CNY|HKD|[¥$])?"
_REF = r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,39}"
_ID = r"(?:流水(?:号|號)|交易(?:编号|編號|号|號)|ref(?:erence)?|transaction\s*id)"
_STATES = {
    "paid": r"已到账|已到賬|已到帐|已入账|已入賬|已收妥|入账成功|入賬成功|credited|paid|posted",
    "pending": r"待处理|待處理|待核|待入账|待入賬|处理中|處理中|pending|processing",
    "reversed": r"已冲销|已沖銷|已撤销|已撤銷|已退回|reversed|cancelled|canceled",
}
_STATUS = "|".join(_STATES.values())
# Permit table-style rows without headings, but never derive a reference from a malformed amount.
_ROW = re.compile(
    rf"(?:{_ID}\s*[.:#]?|[^\dA-Za-z]{{0,14}}[号號]\s*[.:#]?|)\s*({_REF})"
    rf"[\s|]+(?:金额|金額|amount)?\s*[: ]*{_UNIT}\s*({_MONEY})\s*(?:元|CNY|HKD)?"
    rf"[\s|]*(?:状态|狀態|status)?\s*:?\s*({_STATUS})[。.]?", re.IGNORECASE)
_MONTH = re.compile(r"(?<!\d)(20[0-9]{2})\s*[-./·年]\s*(0?[1-9]|1[0-2])(?![0-9])")


def _amount(s):
    return Decimal(s.replace(",", ""))


def _fmt(n):
    return None if n is None else format(n, ".2f")


def _reading(lines, label):
    pattern = re.compile(rf"(?<![未没沒不非])(?:{label})\s*(?:为|為|是|:)?\s*{_UNIT}\s*({_MONEY})(?![\d.]|,[0-9]|\s*(?:万|萬|千|[0-9]|[-~至到]\s*\d))", re.IGNORECASE)
    hits = [(i, _amount(m[1])) for i, row in enumerate(lines, 1)
            if not re.search(r"未确认|未確認|未核实|未核實|作废|作廢|待核|[?？]|\bnot\b", row, re.IGNORECASE)
            for m in pattern.finditer(row)]
    if len({value for i, value in hits}) == 1:
        return hits[0]
    return None, None


def _rows(text):
    return [" ".join(unicodedata.normalize("NFKC", s).split()) for s in text.split("\n")]


def _statement(lines):
    ledger = {}
    issues = []
    history = []
    order = {"pending": 0, "paid": 1, "reversed": 2}
    for i, row in enumerate(lines, 1):
        if len(row) > 320:
            issues.append(i)
            continue
        match = _ROW.fullmatch(row)
        if not match:
            if re.search(rf"(?:{_STATUS}|{_ID}\s*[:#.]?\s*\w+|\d+\.\d{{1,2}}\s*元|\d+\s+{_MONEY}|\d+\s*元)", row, re.IGNORECASE):
                issues.append(i)
            continue
        ref, value, status = match.groups()
        state = next(k for k, pattern in _STATES.items() if re.fullmatch(pattern, status, re.IGNORECASE))
        amount = _amount(value)
        previous = ledger.get(ref)
        if previous and (previous["amount"] != _fmt(amount) or order[previous["status"]] > order[state]):
            issues.append(i)
        entry = {"line": i, "amount": _fmt(amount), "status": state, "counted": False}
        ledger[ref] = entry
        history.append(entry)
    if issues or not ledger:
        return None, {}, history, issues
    for entry in ledger.values():
        entry["counted"] = entry["status"] == "paid"
    total = sum((Decimal(e["amount"]) for e in ledger.values() if e["counted"]), Decimal("0"))
    return total, ledger, history, issues


def reconcile(q: PaySources):
    """Return only the six readings, evidence line positions and review reasons, never raw text."""
    docs = {key: _rows(value) for key, value in q.model_dump().items()}
    lines = {}
    lines["fixed"], fixed = _reading(docs["contract"], r"固定月薪|每月固定工资|每月固定工資|fixed monthly (?:pay|salary)")
    lines["net"], net = _reading(docs["slip"], r"实发(?:合计|金额|工资)?|實發(?:合計|金額|工資)?|淨薪|net pay")
    lines["claim"], claim = _reading(docs["chat"], r"(?<![未没沒不])(?:已(?:经|經)?补发|已(?:经|經)?補發|back pay sent|top[- ]up paid)")
    refs = [(i, m[1]) for i, s in enumerate(docs["chat"], 1)
            for m in re.finditer(rf"{_ID}\s*[.:#]?\s*({_REF})(?![A-Za-z0-9_-])", s, re.IGNORECASE)]
    received, ledger, records, issues = _statement(docs["bank"])
    review = [k for k in lines if not lines[k]]
    if received is None:
        review.append("bank")
    supported = None
    if len({ref for i, ref in refs}) == 1:
        lines["ref"], ref = refs[0]
        if received is not None and claim is not None:
            match = ledger.get(ref)
            supported = bool(match and match["counted"] and match["amount"] == _fmt(claim))
    else:
        review.append("ref")
    # A bank statement date can differ from payroll month. Compare explicit payroll labels only.
    periods = {(m[1], int(m[2])) for doc in docs.values() for s in doc if re.search(
        r"工资月份|工資月份|工资单|工資單|工资入账|工資入賬|薪金月份|工资所属期|pay period|payslip", s, re.IGNORECASE)
        for m in _MONTH.finditer(s)}
    if len(periods) > 1:
        review.append("month")
    combined = "\n".join(s for doc in docs.values() for s in doc)
    if (re.search(r"港元|港币|港幣|HKD|HK\$", combined, re.IGNORECASE)
            and re.search(r"人民币|人民幣|CNY|RMB|¥", combined, re.IGNORECASE)):
        review.append("currency")
    compatible = not {"month", "currency"}.intersection(review)
    if not compatible:
        supported = None
    gap = net - received if received is not None and net is not None and compatible else None
    return {"fixed": _fmt(fixed), "net": _fmt(net), "received": _fmt(received),
            "gap": _fmt(gap), "claim": _fmt(claim), "supported": supported,
            "lines": lines, "records": records, "invalid_rows": issues, "review": review}
