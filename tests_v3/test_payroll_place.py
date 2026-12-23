"""Synthetic, offline single-month consultations with an unselected workplace."""
import pytest
from fastapi.testclient import TestClient

from baylabor.api import app

PAY = "2026年8月工资同口径应付8624.13元，累计实收5310.02元，请核对差额。"


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def consult(client, text, region="UNSET", **opts):
    payload = dict(dossier_id="test-pay-place", jurisdiction=region, message=text, agent={},
                   use_live_llm=False, source_mode="off", save_to_archive=False)
    r = client.post("/api/v3/worker/consult", json=payload | opts)
    assert r.status_code == 200
    return r.json()


@pytest.mark.parametrize("region,place,city", [
    ("PRC", "我在深圳，", "深圳"),
    ("UNSET", "我在深圳，", "深圳"),
    ("UNSET", "工作地点是杭州市，", "杭州"),
    ("PRC", "我现在在广州上班。", "广州"),
    ("UNSET", "我在香港工作。", ""),
])
def test_named_place_for_complete_gap_only(client, region, place, city):
    result = consult(client, place + PAY, region)
    report = result["agent_report"]
    note = report["state"]["wage_note"]
    order = report["wage_order"]
    assert note["city"] == city and note["region"] == ("PRC" if city else "HK")
    assert order["estimate"] == "3,314.11" and "3,314.11" in result["assistant_reply"]
    assert order["currency"] == ("CNY" if city else "HKD")
    assert order["steps"][0]["name"] == "reconcile_pay"
    assert "preview" not in order and report["model_calls"] == 0


@pytest.mark.parametrize("region,place,city", [
    ("UNSET", "", None), ("UNSET", "人民币，", None),
    ("UNSET", "深圳的公司，", None), ("PRC", "公司注册在广州，", None),
    ("UNSET", "我在深圳，香港公司派驻，", None),
    ("UNSET", "我在广州，跨境工作，", None),
    ("PRC", "我在深圳，上海出差。", None),
    ("HK", "我在深圳，", None), ("PRC", "我在香港，", None),
    ("PRC", "我在深圳，", "杭州"), ("PRC", "我在深圳，", "未知"),
    ("UNSET", "我在深圳，实际工作地不在深圳。", None),
])
def test_ambiguous_conflicting_and_indirect_places_do_not_authorize_payroll(client, region, place, city):
    r = consult(client, place + PAY, region, city=city)
    assert not r["agent_report"].get("wage_order")


@pytest.mark.parametrize("change", [
    PAY.replace("同口径", "口径不同"), PAY.replace("同口径", ""),
    PAY.replace("2026年", ""), PAY.replace("实收5310.02元", "实收待核"),
    PAY + "帮我写催付函。", PAY + "帮我整证据材料。", PAY.replace("元", "港元"),
])
def test_place_does_not_bypass_verification_or_enable_delivery(client, change):
    r = consult(client, "我在深圳，" + change)
    card = r["agent_report"].get("wage_order") or {}
    assert "estimate" not in card and "preview" not in card


def test_explicit_selection_still_works_for_delivery(client):
    r = consult(client, PAY + "请写催付函。", "PRC", city="深圳")
    assert "3,314.11" in r["agent_report"]["wage_order"]["preview"]


@pytest.mark.parametrize("region", ["UNSET", "PRC"])
@pytest.mark.parametrize("period", ["2026-08", "2026年8月", "2026年08月"])
@pytest.mark.parametrize("paid", ["累计实际已到账", "已付", "累计实收"])
def test_payroll_gap_is_not_a_contract_prompt(client, region, period, paid):
    text = f"我在深圳，{period}工资同口径应付 15200 元，{paid} 12304 元。请核对工资差额。"
    result = consult(client, text, region)
    assert "2,896.00" in result.get("assistant_reply", "")
    assert result["agent_report"]["wage_order"]["estimate"] == "2,896.00"
