"""Public API and unit checks for bounded local labor-rights replies."""

import json

import pytest
from fastapi.testclient import TestClient

from baylabor.api import app
from baylabor.consult_rights import check


@pytest.mark.parametrize(
    "term, limit", [(2, 0), (3, 1), (11, 1), (12, 2), (35, 2), (36, 6), (48, 6)]
)
@pytest.mark.parametrize("proposed", [1, 2, 4, 7])
def test_limits(term, limit, proposed):
    r = check(
        f"北京，首次固定期限合同{term}个月，试用期{proposed}个月，合规吗？", "zh-CN"
    )
    assert r["amount"] == str(limit)
    assert r["outcome"] == ("shortfall" if proposed > limit else "sufficient")
    assert r["sources"][0]["url"].startswith("https://www.samr.gov.cn/")


def test_mixed_hours():
    msg = "我在上海实行标准工时，3笔加班。工作日2小时，休息日无法补休3小时，法定假日4小时。加班时薪30元，给了410元，够吗？"
    r = check(msg, "zh-CN")
    assert r["amount"] == "630.00" and "220.00" in r["summary"]
    assert check(msg.replace("无法补休", "补休待核"), "zh-CN")["amount"] is None


@pytest.mark.parametrize(
    "ask",
    [
        "上海，加班工资怎么算？",
        "广州，试用期月薪怎么算？",
        "深圳，工龄2年违法解除赔偿金额？",
    ],
)
def test_do_not_invent_missing_salary(ask):
    answer = check(ask, "zh-CN")
    assert answer["questions"] and answer["amount"] is None


def test_separation_is_not_a_single_pay_base():
    a = check(
        "深圳，非过失解除，选择代通知金，工龄3年5个月，补偿月基数5100元，上月工资标准7200元，无封顶。经济补偿和代通知金合计？",
        "zh-CN",
    )
    assert a["amount"] == "25050.00" and "7200" in a["formula"]


def test_boundaries():
    assert check("深圳签约，香港轮班。加班工资按哪里算？", "zh-CN")["region"] == "UNSET"
    assert check("深圳，试用期2个月，受伤后帮我写催付函", "zh-CN") is None
    assert check("香港工作，合同2年试用期三个月。", "zh-HK") is None
    assert (
        check("上海，公司说劳动合同法第223条剥夺工资", "zh-CN")["outcome"]
        == "unsupported"
    )


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BAYLABOR_OPS_DB", str(tmp_path / "rights.sqlite3"))
    with TestClient(app) as c:
        yield c


def test_one_followup_only(client):
    def send(s, state, stream=False):
        resp = client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": "consult-clarification",
                "agent": state,
                "message": s,
                "ui_lang": "zh-CN",
                "jurisdiction": "PRC",
                "source_mode": "off",
                "use_live_llm": False,
                "save_to_archive": False,
            },
            headers={
                "Accept": "application/x-ndjson" if stream else "application/json"
            },
        )
        assert resp.status_code == 200
        data = json.loads(resp.text.splitlines()[-1])["data"] if stream else resp.json()
        return data["agent_report"]

    a = send("广州，首次没有写明合同期限，3个月试用行吗？", {})
    assert a["state"]["pending_probation"] == 3
    b = send("两年", a["state"], True)
    assert (
        b["rights_check"]["amount"] == "2"
        and b["rights_check"]["outcome"] == "shortfall"
    )
    assert b["state"]["pending_probation"] is None
    d = send("3年", b["state"])
    assert "rights_check" not in d


def test_no_cross_dossier_pay_injection(client):
    res = client.post(
        "/api/v3/worker/consult",
        json={
            "dossier_id": "other-case",
            "message": "深圳合同2年试用3个月",
            "agent": {"dossier_tag": "a" * 24, "pending_probation": 5},
            "save_to_archive": False,
        },
    )
    assert res.status_code == 422


@pytest.mark.parametrize("region", ["HK", "UNSET"])
def test_hk_minimum_precedes_manual_payroll(client, region):
    reply = client.post(
        "/api/v3/worker/consult",
        json={
            "dossier_id": "hk-rate-check-" + region,
            "agent": {},
            "jurisdiction": region,
            "message": "香港旧粮单工作日在2023年4月28日做了2小时，5月3日做了4小时，都是应计工时。可计工资共220港元。当时最低工资和差额呢？",
            "save_to_archive": False,
            "use_live_llm": False,
        },
    )
    assert reply.json()["agent_report"]["rights_check"]["amount"] == "235.00"


def test_adjacent_overtime_clauses():
    question = "合肥，标准工时，工作日两个半小时，另有休息日3小时，无法安排补休。加班的小时工资32元，单位给了300元。"
    report = check(question, "zh-CN")
    assert report["amount"] == "312.00" and "12.00" in report["summary"]
    assert (
        check(question.replace("无法安排补休", "补休待核"), "zh-CN")["amount"] is None
    )


def test_pay_in_lieu_with_extra_pay():
    report = check(
        "我在宁波，非过失解除，只提前三天书面通知，另行足额支付按上月工资标准算的一个月工资。",
        "zh-CN",
    )
    assert report["outcome"] == "sufficient"
