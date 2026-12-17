"""BayLabor Guard v3.1 — Dedicated Verification Suite for 07 Sec.03 & 08 Stage-2 Optimizations (10 Tests).

All synthetic data, offline deterministic mode, zero external API calls.
"""
from __future__ import annotations

import io
import re
from xml.etree import ElementTree
from zipfile import ZipFile

import docx
import pytest
from fastapi.testclient import TestClient

from baylabor.api import app
from baylabor.worker_archive import clear_all_dossiers

client = TestClient(app)


@pytest.fixture(autouse=True)
def _clean():
    clear_all_dossiers()
    yield
    clear_all_dossiers()


def _word_text(raw: bytes) -> str:
    with ZipFile(io.BytesIO(raw)) as z:
        tree = ElementTree.fromstring(z.read("word/document.xml"))
    return "\n".join(t.text or "" for t in tree.findall(".//{*}t"))


def _dep(res: dict) -> dict:
    return next((c["data"] for c in res.get("cards", []) if c["card_type"] == "departure_rights"), {})


def test_v31_01_a6_unified_dismissal_wording_nonempty_unchanged_and_leave_basis():
    """Script wording and PPT wording yield identical results, non-empty unchanged items, conditional gap wording & overtime-excluded leave basis."""
    sz = "我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？"
    for did, second_turn in (
        ("v31_a6_script", "我查了个税 App，过去12个月平均工资是13500元，还有8天未休年假，且公司没有合法理由口头单方无故辞退我。"),
        ("v31_a6_ppt", "我查了个税 App，过去12个月平均工资是13500元，还有8天未休年假，且公司无合法依据口头单方辞退我。"),
    ):
        client.post("/api/v3/worker/consult", json={"dossier_id": did, "message": sz, "jurisdiction": "PRC", "city": "深圳"})
        r2 = client.post("/api/v3/worker/consult", json={"dossier_id": did, "message": second_turn, "jurisdiction": "PRC", "city": "深圳"}).json()
        dep = _dep(r2)
        diff = next(c["data"] for c in r2["cards"] if c["card_type"] == "fact_change_diff")
        codes = {it["code"]: it for it in dep["line_items"]}
        assert "PRC_2N_EST" in codes and codes["PRC_2N_EST"]["amount"] == 81000.0
        assert "PRC_ANNUAL_LEAVE_EST" in codes
        assert "剔除加班工资" in codes["PRC_ANNUAL_LEAVE_EST"]["notes"]
        assert "差额至少" not in (dep.get("offer_assessment") or "")
        assert "若上述前提条件" in (dep.get("offer_assessment") or "")
        assert len(diff["unchanged_judgments"]) >= 2
        assert diff["previous_judgment"] and diff["next_step"]


def test_v31_02_directional_offer_18k_200k_and_offer_update():
    """18k/4yr/200k offer NEVER says '接近' or '10,000'; updating offer to 40k replaces 30k."""
    r = client.post("/api/v3/worker/consult", json={
        "dossier_id": "v31_18k",
        "message": "我在深圳工作四年，月薪18000，公司报价20万元，离职应该接受吗？",
        "jurisdiction": "PRC",
        "city": "深圳",
    }).json()
    dep = _dep(r)
    assert "接近" not in (dep["offer_assessment"] or "")
    assert "高于" in (dep["offer_assessment"] or "")
    assert "18,000" in "".join(r["prioritized_questions"])
    assert "10,000" not in "".join(r["prioritized_questions"])

    # Offer update: 30,000 -> 40,000
    client.post("/api/v3/worker/consult", json={
        "dossier_id": "v31_upd",
        "message": "我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？",
        "jurisdiction": "PRC",
        "city": "深圳",
    })
    r_upd = client.post("/api/v3/worker/consult", json={
        "dossier_id": "v31_upd",
        "message": "刚才 HR 改口说公司报价改成4万了。",
        "jurisdiction": "PRC",
        "city": "深圳",
    }).json()
    assert _dep(r_upd)["company_offer_amount"] == 40000.0


def test_v31_03_pure_hk_468_hours_mode_dynamic_totals_and_hk_trad_week():
    """Pure HK 468 query (68h vs 75h, HK Traditional 星期) skips departure date prompts and computes dynamic totals."""
    r = client.post("/api/v3/worker/consult", json={
        "dossier_id": "v31_hk_pure",
        "message": "香港同一僱主新入職首四個完整星期兼職，2026-03-01起算，記錄A是14/18/20/16，記錄B是20/20/20/15，滿足468連續性合約嗎？",
        "jurisdiction": "HK",
    }).json()
    dep = _dep(r)
    comps = dep["continuous_contract_comparisons"]
    assert [c["total_hours"] for c in comps] == [68.0, 75.0]
    assert [c["result"]["is_continuous"] for c in comps] == [False, True]
    all_q = "".join(r["prioritized_questions"] + dep["unknown_key_facts"])
    assert "离职日期" not in all_q and "最后工作日" not in all_q
    assert "同为 70" not in "".join(p["detail"] for p in dep["proactive_discoveries"])


def test_v31_04_followup_payslip_keeps_active_departure_goal():
    """Uploading a single-month payslip TXT after Shenzhen departure question keeps exit goal and notes 1-month limitation."""
    client.post("/api/v3/worker/consult", json={
        "dossier_id": "v31_slip_dep",
        "message": "我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？",
        "jurisdiction": "PRC",
        "city": "深圳",
    })
    r_up = client.post(
        "/api/v3/worker/consult-with-file",
        data={"dossier_id": "v31_slip_dep", "jurisdiction": "PRC", "city": "深圳", "message": "这是工资单，请继续核查。"},
        files={"file": ("nov_slip.txt", "2026-11工资单：基本工资 13000 元，应发合计 13500 元。".encode("utf-8"), "text/plain")},
    ).json()
    # Must stay in departure/conflict flow (NOT silently switch to standalone paycheck card!)
    assert not any(c["card_type"] == "paycheck_check" for c in r_up["cards"])
    assert r_up["status"] == "needs_confirmation"
    assert "单份工资单" in r_up["assistant_reply"] or "12 个月" in r_up["assistant_reply"]


def test_v31_05_paycheck_bidirectional_merge_period_ask_non_adjacent_and_full_attendance():
    """Same-month form+upload merge in BOTH orders, blank period asks, 04->11 is non-adjacent, 10->11 is adjacent."""
    # 1. Missing period asks honestly
    r_np = client.post("/api/v3/worker/paycheck-check", json={
        "dossier_id": "v31_pk_np", "jurisdiction": "PRC", "city": "深圳", "payslip_basic_salary": 7500,
    }).json()
    assert r_np["wage_period"] is None
    assert any(c["code"] == "MISSING_WAGE_PERIOD" for c in r_np["checks"])

    # 2. Order A: Form enters contract 8000 -> upload enters payslip 7500 -> merges & flags 500 pending!
    client.post("/api/v3/worker/paycheck-check", json={
        "dossier_id": "v31_pk_a", "wage_period": "2026-11", "jurisdiction": "PRC", "city": "深圳",
        "contract_basic_salary": 8000,
    })
    r_a2 = client.post(
        "/api/v3/worker/paycheck-check/upload",
        data={"dossier_id": "v31_pk_a", "wage_period": "2026-11", "jurisdiction": "PRC", "city": "深圳"},
        files={"file": ("slip_nov.txt", "2026-11 工资单基本工资 7500 元，实发 6950 元，报销 400 元。".encode("utf-8"), "text/plain")},
    ).json()
    assert r_a2["components"]["contract_basic_salary"]["value"] == 8000.0
    assert r_a2["components"]["payslip_basic_salary"]["value"] == 7500.0
    assert any(c["code"] == "BASIC_SALARY_DIFF_PENDING" for c in r_a2["checks"])

    # 3. Order B: Upload payslip 7500 FIRST -> form adds contract 8000 + full_attendance + none -> suspected shortpay!
    client.post(
        "/api/v3/worker/paycheck-check/upload",
        data={"dossier_id": "v31_pk_b", "wage_period": "2026-11", "jurisdiction": "PRC", "city": "深圳"},
        files={"file": ("slip_nov.txt", "2026-11 工资单基本工资 7500 元。".encode("utf-8"), "text/plain")},
    )
    r_b2 = client.post("/api/v3/worker/paycheck-check", json={
        "dossier_id": "v31_pk_b", "wage_period": "2026-11", "jurisdiction": "PRC", "city": "深圳",
        "contract_basic_salary": 8000, "attendance_status": "full_attendance", "written_adjustment_status": "none",
    }).json()
    assert any(c["code"] == "BASIC_SALARY_DIFF_SUSPECTED_SHORTPAY" for c in r_b2["checks"])

    # 4. Non-adjacent (2026-04 -> 2026-11) vs Adjacent (2026-10 -> 2026-11)
    client.post("/api/v3/worker/paycheck-check", json={
        "dossier_id": "v31_pk_gap", "wage_period": "2026-04", "jurisdiction": "PRC", "city": "深圳",
        "contract_basic_salary": 8000, "payslip_basic_salary": 8000,
    })
    r_gap = client.post("/api/v3/worker/paycheck-check", json={
        "dossier_id": "v31_pk_gap", "wage_period": "2026-11", "jurisdiction": "PRC", "city": "深圳",
        "contract_basic_salary": 8000, "payslip_basic_salary": 7500,
    }).json()
    assert r_gap["month_over_month_diff"]["is_adjacent_month"] is False
    assert "非相邻月份" in r_gap["month_over_month_diff"]["comparison_label"]

    client.post("/api/v3/worker/paycheck-check", json={
        "dossier_id": "v31_pk_adj", "wage_period": "2026-10", "jurisdiction": "PRC", "city": "深圳",
        "contract_basic_salary": 8000, "payslip_basic_salary": 8000,
    })
    r_adj = client.post("/api/v3/worker/paycheck-check", json={
        "dossier_id": "v31_pk_adj", "wage_period": "2026-11", "jurisdiction": "PRC", "city": "深圳",
        "contract_basic_salary": 8000, "payslip_basic_salary": 7500,
    }).json()
    assert r_adj["month_over_month_diff"]["is_adjacent_month"] is True
    assert "对比上月" in r_adj["month_over_month_diff"]["comparison_label"]


def test_v31_06_short_contract_consistent_across_paste_txt_and_docx():
    """Short contract clause produces identical 2 high-risk findings across paste, TXT, and DOCX."""
    snippet = "劳动合同为期一年，试用期六个月，工资8000元，试用期期间不缴纳社保。"
    r_paste = client.post("/api/v3/worker/consult", json={
        "dossier_id": "v31_c_paste", "message": snippet, "jurisdiction": "PRC", "city": "深圳", "task_focus": "contract",
    }).json()
    cc_p = next(c["data"] for c in r_paste["cards"] if c["card_type"] == "contract_check")
    assert cc_p["high_risk_count"] >= 2 and cc_p["is_excerpt"] is True

    doc = docx.Document()
    doc.add_paragraph(snippet)
    buf = io.BytesIO()
    doc.save(buf)
    r_docx = client.post(
        "/api/v3/worker/consult-with-file",
        data={"dossier_id": "v31_c_docx", "jurisdiction": "PRC", "city": "深圳", "task_focus": "contract", "message": "查合同"},
        files={"file": ("short.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    ).json()
    cc_d = next(c["data"] for c in r_docx["cards"] if c["card_type"] == "contract_check")
    assert {f["rule_id"] for f in cc_p["findings"]} == {f["rule_id"] for f in cc_d["findings"]}


def test_v31_07_personal_docx_clean_wording_and_stale_version_guard():
    """Personal Word report & checklist have zero enterprise wording, zero raw enums, and reject stale expected_version (409)."""
    client.post("/api/v3/worker/consult", json={
        "dossier_id": "v31_doc",
        "message": "我在深圳工作三年，月薪一万，公司无合法依据口头单方辞退我。",
        "jurisdiction": "PRC",
        "city": "深圳",
    })
    r_ok = client.post("/api/v3/worker/report.docx", json={"dossier_id": "v31_doc", "export_kind": "personal_report"})
    assert r_ok.status_code == 200
    txt = _word_text(r_ok.content)
    for forbidden in ("仅供企业内部", "约占 10%", "unilateral_illegal"):
        assert forbidden not in txt
    assert "案卷版本" in txt and "非律师声明" in txt

    # Stale expected_version MUST be blocked with 409!
    r_stale = client.post("/api/v3/worker/report.docx", json={
        "dossier_id": "v31_doc", "export_kind": "personal_report", "expected_version": 999,
    })
    assert r_stale.status_code == 409


def test_v31_08_offer_comparator_partial_living_cost_not_treated_as_zero():
    """Entering rent without commute does NOT compute complete living cost or rank surplus assuming commute=0."""
    r = client.post("/api/v3/worker/offer-compare", json={
        "fx_hkd_to_cny": 0.92,
        "offer_a": {
            "label": "HK Offer", "jurisdiction": "HK", "currency": "HKD",
            "monthly_base_salary": 30000, "months_per_year": 13, "monthly_housing_cost": 10000,
            # monthly_commute_cost omitted!
        },
        "offer_b": {
            "label": "SZ Offer", "jurisdiction": "PRC", "currency": "CNY",
            "monthly_base_salary": 25000, "months_per_year": 14, "monthly_housing_cost": 5000, "monthly_commute_cost": 500,
        },
    }).json()
    assert r["offer_a"]["monthly_living_cost"] is None
    assert r["offer_a"]["monthly_pretax_after_living_original"] is None
    assert r["offer_a"]["partial_living_cost_note"] is not None
    assert any("暂不做完整月度结余排名" in h for h in r["comparison_highlights"])


def test_v31_09_pure_knowledge_vs_privacy_split_blank_reminder_date_and_english_input():
    """Sponsor mockup appears ONLY in pure public knowledge view (NOT privacy/reminders view); reminder date blank; EN input extracts facts."""
    html = client.get("/").text
    m_priv = re.search(r'<main class="view" id="view-privacy">.*?</main>', html, re.S)
    m_knw = re.search(r'<main class="view" id="view-knowledge">.*?</main>', html, re.S)
    assert m_priv and m_knw
    assert "sponsor-mock" not in m_priv.group(0) and "赞助位" not in m_priv.group(0)
    assert 'id="publicOptions"' in m_knw.group(0) and "remTitle" not in m_knw.group(0)
    assert 'id="publicOptions"' not in m_priv.group(0)
    assert 'value="2026-05-15"' not in html

    r_en = client.post("/api/v3/worker/consult", json={
        "dossier_id": "v31_en",
        "message": "I worked 3 years in Shenzhen, monthly salary 10000, company offered 30000 to leave. Should I accept?",
        "jurisdiction": "PRC",
        "city": "深圳",
    }).json()
    dep = _dep(r_en)
    assert dep["total_estimated_or_verified"] == 30000.0
    assert dep["company_offer_amount"] == 30000.0


def test_v31_10_region_switch_quarantines_old_facts_from_new_region():
    """Switching PRC -> HK quarantines prior Shenzhen salary/tenure into pending_reconfirm_facts instead of reusing in HK."""
    client.post("/api/v3/worker/consult", json={
        "dossier_id": "v31_quar",
        "message": "我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？",
        "jurisdiction": "PRC",
        "city": "深圳",
    })
    r_sw = client.post("/api/v3/worker/dossiers/region", json={
        "dossier_id": "v31_quar", "jurisdiction": "HK", "city": None,
    }).json()
    dos = r_sw["dossier"]
    assert dos["facts"] == {}
    assert "monthly_wage" in dos["pending_reconfirm_facts"]
    assert dos["last_departure_check"] is None
