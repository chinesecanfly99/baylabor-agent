"""Read-only worker review tools. No archive writes, model calls or outbound transport.

The worker boundary supplies the authenticated account or signed guest space.
Only short-lived opaque review fingerprints survive a request. A process change
or eviction requires fresh review; clients resubmit the inputs to generate ZIPs.
"""
from collections import OrderedDict
from contextlib import contextmanager
from decimal import Decimal
import hmac
import secrets
from threading import BoundedSemaphore, Lock
import time
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import admin, case_record, citation_audit, operations, service_api, service_reports, settlement_review
from .disclosure_guard import DisclosureGuard
from .material_api import router as material_router
from .material_crosscheck import PaySources, reconcile
from .packet_recovery import PacketRecovery
from .plan_release import PlanRelease


class ReviewRoute(APIRoute):
    """Reject oversized or cross-site requests before FastAPI reads the body."""

    def get_route_handler(self):
        handle = super().get_route_handler()

        async def limited(request: Request):
            headers = request.headers
            if headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
                raise HTTPException(403, "same_origin")
            if headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
                raise HTTPException(415, "json_required")
            size = headers.get("content-length", "")
            if not size.isascii() or not size.isdecimal() or len(size) > 7 or int(size) > 196608:
                raise HTTPException(413, "too_large")
            if len(await request.body()) != int(size):
                raise HTTPException(413, "too_large")
            try:
                return await handle(request)
            except RecursionError:
                raise HTTPException(422, "invalid_input") from None
        return limited


router = APIRouter(prefix="/api/v3/worker/review", route_class=ReviewRoute)
router.include_router(material_router)
_slots = BoundedSemaphore(3)
_admission = BoundedSemaphore(11)  # three renderers and at most eight waiting workers
_wait_seconds = 2.0
_lock = Lock()
_tickets = OrderedDict()
_ttl = 600
_capacity = 2048


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Draft(Input):
    draft_id: str = Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")


class Month(Input):
    period: str = Field(pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$")


Amount = Annotated[str, Field(pattern=r"^[0-9]{1,8}(\.[0-9]{1,2})?$")]


class Wage(Month):
    due: Amount
    paid: Amount


class Receipt(Month):
    id: str = Field(pattern=r"^[A-Za-z0-9_\-\u4e00-\u9fff]{1,64}$")
    amount: Amount
    status: Literal["pending", "confirmed", "reversed"]

    @field_validator("amount")
    @classmethod
    def positive(cls, value):
        if not 0 < Decimal(value) <= 10000000:
            raise ValueError("amount")
        return value


class Evidence(service_reports.Entry):
    source: str = Field("", max_length=120)
    purpose: str = Field("", max_length=220)
    date: str = Field("", max_length=32)


class Payroll(Draft):
    version: int = Field(ge=1, le=2147483647)
    dossier_id: str = Field("", max_length=80)
    local_consent: bool = False
    region: Literal["PRC", "HK"]
    city: Literal["", "北京", "上海", "广州", "深圳", "杭州"] = ""
    lang: Literal["zh-CN", "zh-HK", "en"] = "zh-CN"
    wages: list[Wage] = Field(default_factory=list, max_length=36)
    events: list[Receipt] = Field(default_factory=list, max_length=120)
    evidence: list[Evidence] = Field(default_factory=list, max_length=30)
    requests: str = Field("", max_length=1400)
    narrative: str = Field("", max_length=3000)
    share_fields: list[Literal["period", "currency", "region", "gap"]] = Field(
        default_factory=list, max_length=4)


class Download(Payroll):
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class Settlement(Input):
    record: list[Amount | int | None] = Field(min_length=8, max_length=8)


class Citation(Input):
    title: str = Field(min_length=1, max_length=100)
    article: int = Field(ge=1, le=9999)
    period: str = Field(max_length=10)
    facts: str = Field(max_length=1500)
    proposed: str = Field("", max_length=500)


def _key(draft):
    return admin.digest(f"review:{operations.owner.get()}:{draft.draft_id}")


def _fingerprint(q, token):
    payload = q.model_dump_json(exclude={"token"})
    return admin.digest(f"{token}:{payload}")


def _begin(q):
    """Invalidate older work before rendering, including in-flight renders."""
    key = _key(q)
    token = secrets.token_urlsafe(32)
    with _lock:
        now = time.monotonic()
        while _tickets and next(iter(_tickets.values()))[0] <= now:
            _tickets.popitem(last=False)
        if key in _tickets and _tickets[key][1] > q.version and q.local_consent:
            raise HTTPException(409, "changed")
        _tickets.pop(key, None)
        if q.local_consent:
            if len(_tickets) >= _capacity:
                _tickets.popitem(last=False)
            _tickets[key] = (now + _ttl, q.version, _fingerprint(q, token))
    return token


def _current(q, token):
    with _lock:
        row = _tickets.get(_key(q))
        if (not row or row[0] <= time.monotonic() or not q.local_consent
                or not hmac.compare_digest(row[2], _fingerprint(q, token))):
            raise HTTPException(409, "changed")


@contextmanager
def _render_slot():
    if not _admission.acquire(blocking=False):
        raise HTTPException(429, "busy")
    try:
        if not _slots.acquire(timeout=_wait_seconds):
            raise HTTPException(429, "busy")
        try:
            yield
        except (ValueError, ArithmeticError):
            raise HTTPException(422, "invalid_input") from None
        finally:
            _slots.release()
    finally:
        _admission.release()


def _preview(q, summary):
    # The callback is only a private local list. Unknown fields, destinations
    # and model-supplied permission changes are not part of the HTTP contract.
    allowed = ["period", "currency", "region", "gap"]
    policy = {"purposes": {"review": allowed}, "recipients": {"preview": ["review", "*"]},
              "disabled": []}
    facts = {"currency": summary["currency"], "region": q.region,
             "period": ", ".join(row["period"] for row in summary["rows"]),
             "gap": summary["outstanding"]}
    events = ["+preview:" + ",".join(q.share_fields)] if q.share_fields else []
    record = dict(id="local", to="preview", purpose="review", status="ready", facts=facts, events=events)
    guard = DisclosureGuard(policy, [record], money_fields=["gap"])
    preview = []
    guard.dispatch({"plans": [dict(id="local", to="preview", fields=facts)]}, preview.append)
    return {"fields": preview[0]["fields"] if preview else {}, "sent": False}


def _blocked(reason):
    return {"status": "blocked", "reason": reason}, None


def _review(q, *, download=False):
    if not q.local_consent:
        return _blocked("scope")
    months = {w.period: w for w in q.wages}
    if not months or len(months) != len(q.wages):
        return _blocked("wages")
    if any(e.period not in months for e in q.events):
        return _blocked("period")
    if bool(q.requests) != bool(q.narrative):
        return _blocked("application")
    task = service_reports.Request(
        kind="bundle", region=q.region, city=q.city, lang=q.lang, version=q.version,
        dossier_id=q.dossier_id or q.draft_id, wages=[w.model_dump() for w in q.wages],
        evidence=q.evidence, requests=q.requests, narrative=q.narrative)
    snapshot = service_api.snapshot(task) if q.dossier_id else None
    service_api.validate(task, snapshot)
    case = PacketRecovery(task, [e.model_dump() for e in q.events])
    kinds = ["pay", "letter"]
    if q.evidence:
        kinds.append("evidence")
    if q.requests:
        kinds.append("application")
    actions = [["review"], ["check"], ["export", kinds]]
    released = PlanRelease(case, {"actions": actions}).run()
    if case.blocker:
        return _blocked(case.blocker)
    if not released.get("deliveries"):
        raise HTTPException(422, "invalid_input")
    # A receipt may describe the original paid amount or the adjusted total.
    # Reject discrepancies against both, and never compare unlike currencies.
    original, counts = case_record.trace(task)
    if (sum(counts.values()) > len(original) or len(original) != len(case.checked)
            or any(a["status"] == "other_currency" or
                   a["status"] == b["status"] == "different"
                   for a, b in zip(original, case.checked))):
        return _blocked("evidence")
    result = case.review
    rows = [{"period": period, "due": due, "paid": f"{Decimal(months[period].paid):.2f}",
             "confirmed": result["confirmed_by_month"][period], "adjusted_paid": paid, "gap": gap}
            for period, due, paid, gap in released["deliveries"][0]["monthly"]]
    distinct = {(e.id, e.period, Decimal(e.amount), e.status) for e in q.events}
    report = {k: result[k] for k in ("currency", "outstanding", "excess", "pending_ids", "reversed_ids")}
    report.update(status="ready", version=q.version, rows=rows, files=kinds,
                  duplicate_count=len(q.events) - len(distinct))
    report["preview"] = _preview(q, report)
    raw = case.zip_bytes(0) if download else None
    if q.dossier_id:
        service_api.snapshot(task)
    return report, raw


@router.post("/pay")
def pay(q: Payroll):
    token = _begin(q)
    with _render_slot():
        result, _ = _review(q)
    if result["status"] == "ready":
        _current(q, token)
        result["token"] = token
    return result


@router.post("/revoke")
def revoke(q: Draft):
    with _lock:
        _tickets.pop(_key(q), None)
    return {"status": "revoked"}


@router.post("/zip")
def download(q: Download):
    _current(q, q.token)
    with _render_slot():
        _current(q, q.token)
        _, raw = _review(q, download=True)
    if not raw:
        raise HTTPException(409, "changed")
    _current(q, q.token)
    return Response(raw, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="BayLabor-review-v{q.version}.zip"'})


@router.post("/settlement")
def settlement(q: Settlement):
    try:
        return settlement_review.evaluate(q.record)
    except (ValueError, ArithmeticError):
        raise HTTPException(422, "invalid_input") from None


@router.post("/citation")
def citation(q: Citation):
    return citation_audit.resolve_citation(**q.model_dump())


@router.post("/crosscheck")
def crosscheck(q: PaySources, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return reconcile(q)
