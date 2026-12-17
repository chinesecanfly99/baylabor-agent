"""Extra checks for later corrections and post-review follow-ups. Local, synthetic API calls only."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from baylabor.api import app


PREFIX = "/api/v3/worker/"
FIRST = "我在深圳工作三年，月薪一万，公司提出给三万让我离职，应该接受吗？"


@pytest.fixture
def session():
    with TestClient(app) as c:
        did = "changes_" + uuid4().hex
        try:
            yield c, did
        finally:
            c.delete(PREFIX + "dossiers/" + did)


def turn(session, text, **more):
    client, did = session
    response = client.post(PREFIX + "consult", json=dict(
        dossier_id=did, jurisdiction="PRC", city="深圳", message=text, **more))
    assert response.status_code == 200, response.text[:150]
    return response.json()


def amount(response):
    return next((card['data'].get('total_estimated_or_verified')
                 for card in response['cards'] if card['card_type'] == 'departure_rights'), None)


def export_status(session):
    client, did = session
    return client.post(PREFIX + "report.docx", json={"dossier_id": did, "export_kind": "personal_report"}).status_code


def test_followup_after_review_and_fresh_conflict(session):
    turn(session, FIRST)
    assert turn(session, "我和香港公司签约，在深圳工作，工资由新加坡公司发放。")['status'] == 'needs_human_legal_review'
    assert amount(turn(session, "已经完成专业复核，适用内地。", confirmed_overrides={
        'resolved_entity_jurisdiction': 'PRC'})) == 30000
    assert amount(turn(session, "还要准备什么材料？")) == 30000
    assert export_status(session) == 200
    assert turn(session, "另外发现工资由另一家新加坡公司发放。")['status'] == 'needs_human_legal_review'
    assert export_status(session) == 409


def test_unresolved_result_stays_pending(session):
    turn(session, FIRST)
    turn(session, "我和香港公司签约，在深圳工作，工资由新加坡公司发放。")
    reply = turn(session, "仍不能确定适用地区。", confirmed_overrides={"resolved_entity_jurisdiction": "unknown"})
    assert reply["status"] == "needs_human_legal_review"
    assert export_status(session) == 409


def test_region_discrepancy_followup(session):
    turn(session, FIRST)
    r = turn(session, "补充一下，工资单位为港币。")
    assert r['status'] == 'needs_region_confirmation'
    r = turn(session, "需要哪些资料？")
    assert r['status'] == 'needs_region_confirmation' and export_status(session) == 409
    r = turn(session, "已确认公司发的是人民币，上次的币种是我写错了。",
             confirmed_overrides={"confirm_region_mismatch": True})
    assert amount(r) == 30000 and export_status(session) == 200
    assert amount(turn(session, "还需要核对哪一项？")) == 30000


def test_oral_change_reopens_salary_and_correct_choice_recovers(session):
    turn(session, FIRST)
    turn(session, "请核对工资。", file_name="工资单.txt", file_text="工资单，基本工资 16000 元，月薪 16000 元。")
    assert amount(turn(session, "确认并恢复计算。", confirmed_overrides={"monthly_wage": 16000},
                       resume_pending=True)) == 48000
    r = turn(session, "上次选错了，正确的月薪是12000元，请更正。")
    assert r["status"] == "needs_confirmation" and export_status(session) == 409
    assert '12000' in str(r["pending_conflicts"]) and '16000' in str(r["pending_conflicts"])
    recovered = turn(session, "确认并恢复计算。", confirmed_overrides={"monthly_wage": 12000}, resume_pending=True)
    assert amount(recovered) == 36000
    assert amount(turn(session, "我需要准备什么？")) == 36000


def test_tenure_correction_without_repeating_all_facts(session):
    turn(session, FIRST.replace("三年", "3年8个月"))
    r = turn(session, "工龄我说错了，实际是2年3个月。请重新核查。")
    assert amount(r) == 25000
    assert amount(turn(session, "是否还有需要核对的内容？")) == 25000


def test_total_career_length_does_not_replace_service_at_current_employer(session):
    turn(session, FIRST)
    assert amount(turn(session, "我的累计社会工龄是12年，年假怎样核对？")) == 30000
