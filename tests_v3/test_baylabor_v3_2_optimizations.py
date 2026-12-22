"""Dedicated v3.2 Optimization & Recovery Regression Tests (v3.2 optimization brief, document 11).

Verifies v3.2 enhancements beyond B01-B15 & J01-J15:
- Single-step rounding (8000 / 21.75 * 1.5 = 551.72) and natural over-deduction wording (no negative "-51.72 unexplained")
- Inverted date guard (termination_date < hire_date never crashes or computes negative tenure)
- Explicit human release of cross-border hold restores normal calculation cleanly
- Paycheck file upload endpoint accepts unsaved form fields and merges in a single step
- Human-readable withdrawal & diff labels (never leaks raw `monthly_wage` in reply text)
- Multi-candidate conflict list (original narrative + old confirmed doc + revised doc) in both JSON & DOCX checklist
- English input spelled years + English summary parity
"""
from __future__ import annotations

from io import BytesIO
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    with pytest.MonkeyPatch.context() as mp:
        for key in ("SCNET_API_KEY", "DASHSCOPE_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ARB_LLM_API_KEY"):
            mp.delenv(key, raising=False)
        from baylabor.api import app
        with TestClient(app, raise_server_exceptions=False) as cli:
            yield cli


def _docx_text(raw_bytes: bytes) -> str:
    with ZipFile(BytesIO(raw_bytes)) as zf:
        return "".join(ElementTree.fromstring(zf.read("word/document.xml")).itertext())


def test_v32_01_paycheck_single_step_rounding_551_72_and_positive_wording(client):
    did = "v32_" + uuid4().hex[:10]
    try:
        r1 = client.post(
            "/api/v3/worker/paycheck-check",
            json={
                "dossier_id": did,
                "wage_period": "2026-11",
                "jurisdiction": "PRC",
                "city": "深圳",
                "contract_basic_salary": 8000,
                "payslip_basic_salary": 7500,
                "attendance_status": "has_absence",
                "absence_days": 1.5,
            },
        )
        assert r1.status_code == 200
        body = r1.json()
        chk = next(c for c in body["checks"] if c["code"] == "BASIC_SALARY_DIFF_ABSENCE_RECHECKED")
        combined = chk["title"] + " " + chk["detail"]
        assert "551.72" in combined
        assert "51.72" in combined
        assert "-51.72" not in combined
        assert "-51.73" not in combined
    finally:
        client.delete(f"/api/v3/worker/dossiers/{did}")


def test_v32_02_inverted_dates_never_crash_hk_or_prc(client):
    did_hk = "v32_" + uuid4().hex[:10]
    did_prc = "v32_" + uuid4().hex[:10]
    try:
        r_hk = client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did_hk,
                "jurisdiction": "HK",
                "message": "我在香港工作，2026-08-01入职，2022-05-01离职，月薪 HKD 22000，公司裁员。",
            },
        )
        assert r_hk.status_code == 200
        b_hk = r_hk.json()
        dep_hk = next(c["data"] for c in b_hk["cards"] if c["card_type"] == "departure_rights")
        assert dep_hk["total_estimated_or_verified"] is None
        assert "晚于" in str(dep_hk)

        r_prc = client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did_prc,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": "我在深圳工作，2026-11-30入职，2023-05-01离职，月薪10000元，双方协商一致。",
            },
        )
        assert r_prc.status_code == 200
        b_prc = r_prc.json()
        dep_prc = next(c["data"] for c in b_prc["cards"] if c["card_type"] == "departure_rights")
        assert dep_prc["total_estimated_or_verified"] is None
        assert "倒置" in str(dep_prc) or "晚于" in str(dep_prc)
    finally:
        client.delete(f"/api/v3/worker/dossiers/{did_hk}")
        client.delete(f"/api/v3/worker/dossiers/{did_prc}")


def test_v32_03_cross_border_hold_can_be_explicitly_released_and_recovered(client):
    did = "v32_" + uuid4().hex[:10]
    try:
        client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": "我在深圳工作三年，月薪一万，公司提出给三万让我离职。",
            },
        )
        r_hold = client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": "签约公司是香港公司，工资由新加坡公司发放。",
            },
        ).json()
        assert r_hold["status"] == "needs_human_legal_review"

        # Explicit human legal confirmation releases hold cleanly
        r_rel = client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": "经专业律师确认适用中国内地深圳劳动法，请继续核算离职补偿。",
                "confirmed_overrides": {"resolved_entity_jurisdiction": "PRC"},
            },
        ).json()
        assert r_rel["status"] == "ok"
        dep = next(c["data"] for c in r_rel["cards"] if c["card_type"] == "departure_rights")
        assert dep["total_estimated_or_verified"] == 30000
    finally:
        client.delete(f"/api/v3/worker/dossiers/{did}")


def test_v32_04_paycheck_upload_merges_unsaved_form_fields_in_one_step(client):
    did = "v32_" + uuid4().hex[:10]
    try:
        r = client.post(
            "/api/v3/worker/paycheck-check/upload",
            data={
                "dossier_id": did,
                "wage_period": "2026-11",
                "jurisdiction": "PRC",
                "city": "深圳",
                "contract_basic_salary": "8000",
            },
            files={"file": ("nov_payslip.txt", "2026-11 工资单：基本工资 7500 元，应发合计 7900 元。".encode("utf-8"), "text/plain")},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["components"]["contract_basic_salary"]["value"] == 8000
        assert body["components"]["payslip_basic_salary"]["value"] == 7500
        assert any(c["code"] == "BASIC_SALARY_DIFF_PENDING" for c in body["checks"])
    finally:
        client.delete(f"/api/v3/worker/dossiers/{did}")


def test_v32_05_multi_candidate_conflict_and_human_withdrawal_labels(client):
    did = "v32_" + uuid4().hex[:10]
    try:
        client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": "我在深圳工作三年，月薪一万，公司提出给三万让我离职。",
            },
        )
        client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": "上传工资单核对。",
                "file_name": "工资单_2026_11.txt",
                "file_text": "2026-11 工资单，月薪 16000 元，基本工资 16000 元。",
            },
        )
        client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": "确认按 16000 重算。",
                "confirmed_overrides": {"monthly_wage": 16000},
                "resume_pending": True,
            },
        )
        r3 = client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": "这是更正后的工资单。",
                "file_name": "更正工资单.txt",
                "file_text": "2026-11 更正工资单，月薪 12000 元，基本工资 12000 元。",
            },
        ).json()
        assert r3["status"] == "needs_confirmation"
        cands = r3["pending_conflicts"][0]["candidates"]
        cand_vals = {float(c["value"]) for c in cands}
        assert {10000.0, 16000.0, 12000.0}.issubset(cand_vals)

        chk_res = client.post("/api/v3/worker/report.docx", json={"dossier_id": did, "export_kind": "missing_checklist"})
        assert chk_res.status_code == 200
        chk_txt = _docx_text(chk_res.content).replace(",", "")
        assert "10000" in chk_txt and "16000" in chk_txt and "12000" in chk_txt

        # Re-confirm 12000 then withdraw -> verify human-readable withdrawal reply (NO raw 'monthly_wage')
        client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": "按 12000 确认。",
                "confirmed_overrides": {"monthly_wage": 12000},
                "resume_pending": True,
            },
        )
        r_wd = client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": "撤回月薪确认。",
                "withdraw_confirmations": ["monthly_wage"],
            },
        ).json()
        assert "月薪基数" in r_wd["assistant_reply"]
        assert "monthly_wage" not in r_wd["assistant_reply"]
    finally:
        client.delete(f"/api/v3/worker/dossiers/{did}")


def test_v32_06_english_spelled_years_and_english_summary_and_release_health(client):
    h = client.get("/health").json()
    assert h["version"] == "3.7.0"
    assert "v3.7" in h["service"]
    did = "v32_" + uuid4().hex[:10]
    try:
        r = client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": did,
                "jurisdiction": "PRC",
                "city": "深圳",
                "ui_lang": "en",
                "message": "I worked in Shenzhen for three years and eight months. My monthly salary is CNY 10000. My employer offered CNY 30000 to leave.",
            },
        )
        assert r.status_code == 200
        body = r.json()
        dep = next(c["data"] for c in body["cards"] if c["card_type"] == "departure_rights")
        assert dep["total_estimated_or_verified"] == 40000
        assert "English Summary" in body["assistant_reply"]
    finally:
        client.delete(f"/api/v3/worker/dossiers/{did}")
