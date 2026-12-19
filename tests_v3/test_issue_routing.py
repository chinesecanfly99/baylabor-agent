"""Keep employment questions on the right task even with incidental CVs or contracts."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from baylabor import agent
from baylabor.api import app


@pytest.fixture
def consult(monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("Offline routing tests must not call a model")

    monkeypatch.setattr(agent.llm_router, "call_chat_json", offline)
    with TestClient(app) as client:
        case_id = None

        def send(message, state=None, **kwargs):
            nonlocal case_id
            if state is None or case_id is None:
                case_id = "routing_" + uuid4().hex
            response = client.post(
                "/api/v3/worker/consult",
                json={
                    "message": message,
                    "agent": state or {},
                    "dossier_id": case_id,
                    "save_to_archive": False,
                    **kwargs,
                },
            )
            assert response.status_code == 200, response.text
            return response.json()

        yield send


@pytest.mark.parametrize(
    "message,lang,region,part",
    [
        ("深圳，公司拖欠工资，我有简历和合同，该怎么办", "zh-CN", "PRC", "发薪期"),
        ("深圳公司欠薪，我只有简历和劳动合同", "zh-CN", "PRC", "发薪期"),
        ("香港公司拖糧，我有履歷和合約", "zh-HK", "HK", "糧期"),
        (
            "I have my CV and contract. What about unpaid wages in Hong Kong?",
            "en",
            "HK",
            "pay periods",
        ),
    ],
)
def test_cv_is_not_a_career_request(consult, message, lang, region, part):
    result = consult(message, ui_lang=lang)
    report = result["agent_report"]
    assert report["kind"] == "worker" and report["region"] == region
    assert part in result["assistant_reply"]
    assert not result["cards"] and "career" not in report
    assert report["knowledge"]["topic"] == "wages"
    assert report["knowledge"]["region"] == region
    assert report["state"]["docs"] == {}


def test_work_location_then_oral_change(consult):
    first = consult("公司要调岗降薪，我不想签字")
    assert first["status"] == "need_region"
    next_turn = consult("深圳", first["agent_report"]["state"])
    assert "书面通知" in next_turn["assistant_reply"] and next_turn["city"] == "深圳"
    report = next_turn["agent_report"]
    assert report["state"]["issue"] == "change" and "source" not in report["knowledge"]
    follow = consult("只有口头通知，没有书面通知", report["state"], jurisdiction="PRC", city="深圳")
    assert "岗位" in follow["action_plan"]["draft"] and "薪酬" in follow["action_plan"]["draft"]
    assert not follow["cards"] and not follow["agent_report"]["state"]["issue"]


def test_missing_record_does_not_open_paycheck(consult):
    first = consult("公司欠薪，只有简历和合同")
    second = consult("我在上海工作", first["agent_report"]["state"])
    assert second["agent_report"]["state"]["issue"] == "wages"
    answer = consult("我没有工资单", second["agent_report"]["state"], jurisdiction="PRC", city="上海")
    assert answer["agent_report"]["kind"] == "worker"
    assert not answer["cards"] and "离职" not in answer["assistant_reply"]


def test_explicit_actions_override_incidental_mentions(consult):
    assert consult("上家公司欠薪，帮我优化简历，我有 SQL 项目")["agent_report"]["kind"] == "resume"
    assert consult("深圳，公司要调岗降薪，陪我练习谈判")["agent_report"]["kind"] == "coach"
    assert consult("深圳，公司拖欠工资", task_focus="paycheck")["agent_report"]["kind"] == "paycheck"
    assert consult("深圳，合同里调岗降薪条款，入职前帮我查合同")["agent_report"]["kind"] == "sign"


def test_no_wrong_regional_citation_or_context(consult, monkeypatch):
    first = consult("深圳公司要调岗降薪")
    answer = consult("没有书面通知", first["agent_report"]["state"], jurisdiction="HK")
    assert answer.get("action_plan", {}).get("topic") != "change"
    mixed = consult("深圳签合同，香港工作，公司拖欠工资")
    assert mixed["status"] == "need_region" and "knowledge" not in mixed["agent_report"]
    monkeypatch.setattr(agent.kb, "active", lambda *_: (_ for _ in ()).throw(OSError()))
    unavailable = consult("深圳，公司拖欠工资，我有简历和合同")
    report = unavailable["agent_report"]
    assert report["knowledge"]["reason"] == "unavailable"
    assert "source" not in report["knowledge"] and "发薪期" in unavailable["assistant_reply"]
