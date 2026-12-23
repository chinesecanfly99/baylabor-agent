"""Offline worker endpoints, signed guest isolation and actual Office packages."""
from io import BytesIO
from zipfile import ZipFile

from docx import Document
from fastapi.testclient import TestClient
import pytest

from baylabor import review_api as module
from baylabor.api import app

ROOT = "/api/v3/worker/review/"
DOSSIERS = "/api/v3/worker/dossiers"


def event(key="a", amount="200.01", status="confirmed", period="2026-03"):
    return dict(id=key, amount=amount, status=status, period=period)


def payroll(**changes):
    data = dict(draft_id="draft_001", version=1, region="PRC", city="深圳", local_consent=True,
                wages=[dict(period="2026-04", due="100", paid="120"),
                       dict(period="2026-03", due="10000", paid="7000")],
                events=[event(), event(), event("b", "80"), event("b", "80", "reversed"),
                        event("b", "80"), event("待核", "250", "pending")])
    return {**data, **changes}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(module, "_tickets", module.OrderedDict())
    with TestClient(app) as c:
        yield c


def reviewed(client, data):
    r = client.post(ROOT + "pay", json=data)
    assert r.status_code == 200 and r.json()["status"] == "ready", r.text
    return dict(data, token=r.json()["token"])


def test_payments_and_real_package_are_consistent(client, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("network, archive write or third-party action")
    monkeypatch.setattr("baylabor.worker_archive.save_dossier_state", forbidden)
    monkeypatch.setattr("baylabor.llm_router.call_chat_json", forbidden)
    monkeypatch.setattr("socket.create_connection", forbidden)
    data = payroll(share_fields=["currency", "period"], requests="核对补发",
                   narrative="三月工资明细待核", evidence=[dict(name="工资单", source="人事部",
                                                          excerpt="工资月份 2026-03\n实发 CNY 7000")])
    original = client.get(DOSSIERS).json()
    r = client.post(ROOT + "pay", json=data)
    assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
    result = r.json()
    assert result["rows"] == [
        dict(period="2026-03", due="10000.00", paid="7000.00", confirmed="200.01",
             adjusted_paid="7200.01", gap="2799.99"),
        dict(period="2026-04", due="100.00", paid="120.00", confirmed="0.00",
             adjusted_paid="120.00", gap="-20.00")]
    assert result["outstanding"] == "2799.99" and result["excess"] == "20.00"
    assert result["pending_ids"] == ["待核"] and result["reversed_ids"] == ["b"]
    assert result["duplicate_count"] == 2
    assert result["preview"] == dict(fields=dict(period="2026-03, 2026-04", currency="CNY"), sent=False)
    z = client.post(ROOT + "zip", json=dict(data, token=result["token"]))
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    assert "no-store" in z.headers["cache-control"]
    with ZipFile(BytesIO(z.content)) as pack:
        assert not pack.testzip()
        assert set(pack.namelist()) == {"pay.xlsx", "evidence.docx", "letter.docx", "application.docx"}
        with ZipFile(BytesIO(pack.read("pay.xlsx"))) as book:
            xml = book.read("xl/worksheets/sheet1.xml")
            assert b"<v>2799.99</v>" in xml and b"<v>-20</v>" in xml and b"<f>" not in xml
        with ZipFile(BytesIO(pack.read("evidence.docx"))) as evidence:
            assert "工资单" in evidence.read("word/document.xml").decode()
        for name, text in (("letter", "2,799.99"), ("application", "核对补发")):
            doc = Document(BytesIO(pack.read(name + ".docx")))
            assert text in "\n".join(p.text for p in doc.paragraphs)
    assert client.get(DOSSIERS).json() == original
    assert all(s not in repr(module._tickets) for s in ("工资单", "核对补发", "draft_001", "200.01"))


def test_minimal_hk_draft_no_fabricated_documents_or_transfer(client):
    data = payroll(region="HK", city="", lang="zh-HK",
                   events=[event(status="pending"), event(status="confirmed")])
    r = client.post(ROOT + "pay", json=data).json()
    assert r["currency"] == "HKD" and r["pending_ids"] == [] and r["duplicate_count"] == 0
    assert r["preview"] == {"fields": {}, "sent": False}
    assert r["files"] == ["pay", "letter"]
    with ZipFile(BytesIO(client.post(ROOT + "zip", json=dict(data, token=r["token"])).content)) as z:
        assert sorted(z.namelist()) == ["letter.docx", "pay.xlsx"]


@pytest.mark.parametrize("changes,reason", [
    ({"local_consent": False}, "scope"), ({"wages": []}, "wages"),
    ({"wages": [payroll()["wages"][0]] * 2}, "wages"),
    ({"events": [event(period="2026-06")]}, "period"),
    ({"events": [event(), event(amount="200.02")]}, "receipt"),
    ({"events": [event(), event(period="2026-04")]}, "receipt"),
    ({"requests": "补发工资"}, "application"),
    ({"evidence": [dict(name="工资单", excerpt="工资月份 2026-03\n实发 CNY 7001")]}, "evidence"),
    ({"evidence": [dict(name="工资单", excerpt="工资月份 2026-03\n实发 HKD 7000")]}, "evidence"),
])
def test_blocked_no_money_no_token(client, changes, reason):
    r = client.post(ROOT + "pay", json=payroll(**changes))
    assert r.json() == {"status": "blocked", "reason": reason}


@pytest.mark.parametrize("changes", [
    {"events": [event(amount="0")]}, {"events": [event(amount="0.011")]},
    {"events": [event(amount="1e6")]}, {"events": [event(amount="10000001")]},
    {"events": [event()] * 121}, {"wages": [payroll()["wages"][0]] * 37},
    {"evidence": [{"name": "凭证"}] * 31}, {"local_consent": "true"},
    {"region": "HK"}, {"share_fields": ["name"]}, {"to": "private-identifier"},
    {"actions": [["handoff", "private-identifier"]]}, {"engines": ["exa"]},
])
def test_invalid_data_never_echoed(client, changes):
    r = client.post(ROOT + "pay", json=payroll(**changes))
    assert r.status_code == 422 and r.json() == {"detail": "invalid_input"}


def test_draft_version_and_scope(client):
    old = reviewed(client, payroll())
    for changes in [dict(events=[]), dict(version=2), dict(draft_id="different"),
                    dict(share_fields=["gap"]), dict(local_consent=False)]:
        assert client.post(ROOT + "zip", json={**old, **changes}).status_code == 409
    latest = reviewed(client, payroll(version=2))
    assert client.post(ROOT + "pay", json=payroll()).status_code == 409
    assert client.post(ROOT + "zip", json=old).status_code == 409
    assert client.post(ROOT + "zip", json=latest).status_code == 200
    assert client.post(ROOT + "revoke", json={"draft_id": old["draft_id"]}).status_code == 200
    assert client.post(ROOT + "zip", json=latest).status_code == 409


def test_recheck_conflict_invalidates_previous_success(client):
    prev = reviewed(client, payroll())
    conflict = payroll(events=[event(), event(amount="300")])
    assert client.post(ROOT + "pay", json=conflict).json()["reason"] == "receipt"
    assert client.post(ROOT + "zip", json=prev).status_code == 409


def test_independent_guest_spaces_and_session_guard(client):
    first = reviewed(client, payroll())
    with TestClient(app) as other:
        assert other.post(ROOT + "zip", json=first).status_code == 409
        assert other.post(ROOT + "revoke", json=dict(draft_id="draft_001")).status_code == 200
    assert client.post(ROOT + "zip", json=first).status_code == 200
    assert client.post(ROOT + "zip", json=first, headers={"x-baylabor-space": "different"}).status_code == 409


def test_reviewed_dossier_is_read_only_and_must_remain_current(client):
    editor = dict(dossier_id="test-dossier", jurisdiction="PRC", city="深圳")
    d = client.post(DOSSIERS + "/region", json=editor).json()["dossier"]
    data = payroll(dossier_id=d["dossier_id"], version=d["version"])
    before = client.get(DOSSIERS + "/test-dossier").json()
    reviewed_data = reviewed(client, data)
    assert client.post(ROOT + "zip", json=reviewed_data).status_code == 200
    assert client.get(DOSSIERS + "/test-dossier").json() == before
    client.post(DOSSIERS + "/region", json=dict(editor, city="北京"))
    assert client.post(ROOT + "zip", json=reviewed_data).status_code == 409


def test_revocation_while_rendering_blocks_zip(client, monkeypatch):
    data = reviewed(client, payroll())
    original = module.PacketRecovery.zip_bytes

    def render(case, index):
        raw = original(case, index)
        module.revoke(module.Draft(draft_id=data["draft_id"]))
        return raw
    monkeypatch.setattr(module.PacketRecovery, "zip_bytes", render)
    assert client.post(ROOT + "zip", json=data).status_code == 409


def test_rate_and_ticket_bounds(client, monkeypatch):
    monkeypatch.setattr(module, "_capacity", 1)
    first = reviewed(client, payroll())
    reviewed(client, payroll(draft_id="second-draft"))
    assert client.post(ROOT + "zip", json=first).status_code == 409
    monkeypatch.setattr(module, "_ttl", -1)
    assert client.post(ROOT + "pay", json=payroll()).status_code == 409
    monkeypatch.setattr(module, "_slots", module.BoundedSemaphore(0))
    monkeypatch.setattr(module, "_wait_seconds", .001)
    assert client.post(ROOT + "pay", json=payroll()).status_code == 429
    monkeypatch.setattr(module, "_admission", module.BoundedSemaphore(0))
    assert client.post(ROOT + "pay", json=payroll()).status_code == 429
    assert client.post(ROOT + "pay", json={"x": "X"*200_000}).status_code == 413
    assert client.post(ROOT + "pay", content="{}").status_code == 415
    assert client.post(ROOT + "pay", json={}, headers={"sec-fetch-site": "cross-site"}).status_code == 403


def test_settlement_requires_complete_agreed_inputs(client):
    values = ["20000", "22000", 36, 12, "2000", "1000", "200", "500"]
    endpoint = ROOT + "settlement"
    r = client.post(endpoint, json={"record": values}).json()
    assert r["result"] == ["40000.00", "14666.67", "2000.00", "53366.67"]
    values[0] = None
    assert client.post(endpoint, json={"record": values}).json() == {"status": "pending", "missing": ["前薪"]}
    values[0] = "1.001"
    assert client.post(endpoint, json={"record": values}).status_code == 422


def test_citation_is_bounded_and_refuses_unknown_provisions(client):
    query = dict(title="中华人民共和国劳动合同法", article=24, period="2026-03", facts="竞业限制期限多久")
    endpoint = ROOT + "citation"
    r = client.post(endpoint, json=query).json()
    assert r["status"] == "extracted" and r["quote"] == r["extract"][r["start"]:r["end"]]
    r2 = client.post(endpoint, json=dict(query, proposed=r["quote"])).json()
    assert r2["status"] == "verified" and r2["url"].startswith("https://")
    for changes in (dict(article=999), dict(period="2099"), dict(period="2026-02-30")):
        denied = client.post(endpoint, json={**query, **changes}).json()
        assert denied["status"] == "refused" and denied["quote"] == ""
