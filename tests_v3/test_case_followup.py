"""Adversarial and multi-turn review tests. No live model, mail or private documents."""

import asyncio
import json
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from docx import Document
from fastapi.testclient import TestClient

from baylabor import case_followup, service_files, service_mcp, studio
from baylabor.api import app
from baylabor.pay_mentions import pay_mentions

URL = "/api/v3/worker/desk/project"
AREA = {"region": "PRC", "city": "深圳", "goal": "公司要给我N2，该怎么回？"}
OFFER = {
    "name": "录用通知",
    "date": "2026-10-01",
    "source": "HR",
    "purpose": "核对金额",
    "excerpt": "月薪1.2万元",
}
PAY = {"period": "2026-09", "due": "11000", "paid": "7500"}
TERMS = {"n": "3", "base": "10000", "extra": "8500"}


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def run(client, **kwargs):
    response = client.post(URL, json=AREA | kwargs)
    assert response.status_code == 200, response.text[:90]
    return response.json()


@pytest.mark.parametrize(
    "text,expected",
    [
        ("N2就是2N", "twice"),
        ("公司说N2\nN+2", "plus_two"),
        ("我说的N2其实是N+2", "plus_two"),
        ("N2\n是2N吗", None),
        ("HR说的是N＋2，不是2N", "plus_two"),
        ("N2是2N吗？", None),
        ("如果公司给N+2我就签", None),
        ("对方给2N还是N+2", None),
        ("N2是N+2？", None),
        ("公司说是2N。更正，是N+2吗？", None),
        ("N2就是2N，实际是N+2", "plus_two"),
        ("我不确定HR说的是2N", None),
        ("N2是2N，但不是2N", None),
    ],
)
def test_question_never_answers_itself(text, expected):
    assert case_followup.clarification(text) == expected


@pytest.mark.parametrize(
    "text,expect",
    [
        ("月薪1.2万，月薪12K，月薪人民币12,000元，月薪12千", [12000] * 4),
        ("月薪9-12k，月薪12 千 至 13 千，月薪3 亿，月薪80％，月薪10,00", []),
        ("月薪USD12000港币，月薪HKD9.8萬元", [98000]),
        ("實發 8，400.25元，到账￥7500.1", [8400.25, 7500.1]),
    ],
)
def test_pay_units(text, expect):
    assert [float(x.value) for x in pay_mentions(text, "PRC")] == expect


def test_answers_and_revisions(client):
    initial = run(client, proposal=TERMS)
    first = initial["followup"]["issues"][0]
    assert first["code"] == "n2" and not first["choice"]
    compare = next(x for x in initial["reports"] if "方案试算" in x["sheets"])
    assert [x[-1] for x in compare["sheets"]["方案试算"][1:]] == [60000, 47000, 13000]
    answers = [{"id": first["id"], "choice": "plus_two"}]
    result = run(client, answers=answers)
    assert (
        not result["gaps"] and result["followup"]["issues"][0]["choice"] == "plus_two"
    )
    assert "N+2 方案" in str(result["reports"][-1])
    with (
        ZipFile(BytesIO(b64decode(result["zip"]))) as z,
        ZipFile(BytesIO(z.read("核对明细.xlsx"))) as book,
    ):
        assert "争议对照" in book.read("xl/workbook.xml").decode()
    revised = run(client, answers=answers, facts="新通知又写了N2，意思不清楚")
    assert revised["followup"]["ignored"] == 1 and revised["gaps"]
    invalid = run(client, answers=[{"id": first["id"], "choice": "period"}])
    assert invalid["followup"]["ignored"] == 1 and invalid["gaps"]
    ask = run(client, answers=[{"id": first["id"], "choice": "ask"}])
    assert "待 HR" in ask["gaps"][0] and "具体指" in str(ask["reports"][-1])
    known = run(
        client, facts="HR说的是N+2，不是2N。私密备注不要外发。", answers=answers
    )
    assert known["followup"]["issues"][0]["origin"] == "text"
    assert not known["gaps"] and "私密备注" not in str(known["reports"][-1])


@pytest.mark.parametrize(
    "proposal",
    [
        {"n": 0},
        {"n": True},
        {"base": "1.232"},
        {"extra": -1},
        {"extra": "NaN"},
        {"n": 101},
        {"expr": "n*2"},
    ],
)
def test_invalid_scenarios(client, proposal):
    assert (
        client.post(URL, json=AREA | {"proposal": TERMS | proposal}).status_code == 422
    )


def test_isolation_and_precision(client):
    assert not run(client, region="HK", city="")["followup"]["issues"]
    assert (
        client.post(
            URL, json=AREA | {"region": "HK", "city": "", "proposal": TERMS}
        ).status_code
        == 422
    )
    evidence = [OFFER, OFFER | {"excerpt": "月薪12000元；工资月份2026-09，实发8千元"}]
    r = run(client, evidence=evidence, wages=[PAY])
    issues = r["followup"]["issues"]
    assert [x["code"] for x in issues] == ["n2", "pay"]
    assert "2026-09" in issues[1]["detail"] and "实发8千元" in issues[1]["detail"]
    choice = {"id": issues[1]["id"], "choice": "basis"}
    assert (
        run(client, evidence=evidence, wages=[PAY], answers=[choice])["followup"][
            "ignored"
        ]
        == 0
    )
    assert (
        run(
            client, evidence=evidence, wages=[PAY | {"paid": "7999"}], answers=[choice]
        )["followup"]["ignored"]
        == 1
    )
    for raw in [
        "工资月份2026-09，实发港币8200",
        "工资月份2026-09，工资月份2026-10，实发8200",
    ]:
        x = run(client, evidence=[OFFER | {"excerpt": raw}], wages=[PAY])
        assert all(i["code"] != "pay" for i in x["followup"]["issues"])


def test_planner_is_scoped_and_optional(monkeypatch):
    p = studio.Project(
        **AREA,
        facts="PRIVATE-秘密",
        evidence=[OFFER, OFFER | {"excerpt": "月薪9600"}],
        topics=["wages"],
    )
    responses = []

    def model(system, message, tier, timeout):
        assert (
            "PRIVATE" not in message and "9600" not in message and "秘密" not in message
        )
        assert json.loads(message) == {
            "region": "PRC",
            "topics": ["wages"],
            "checks": ["n2", "terms"],
        }
        assert case_followup.llm_router.agent_role.get() == "execution" and timeout <= 3
        return responses.pop(0)

    monkeypatch.setattr(case_followup.llm_router, "call_chat_json", model)

    def prioritize():
        q = p.task()
        review, _ = case_followup.examine(p, q, [service_mcp.build_timeline(q)])
        asyncio.run(case_followup.prioritize(p, review))
        return review

    token = case_followup.personal_ai.current.set(None)
    try:
        assert prioritize()["planner"] == "rules"
        p.use_live_llm = True
        assert prioritize()["planner"] == "fallback"
        case_followup.personal_ai.current.set(SimpleNamespace(link=True))
        for invalid in [
            None,
            {"first": True, "strategy": "records"},
            {"first": 3, "strategy": "details"},
            {"first": 1, "strategy": "send"},
            {"first": 1, "strategy": "details", "url": "x"},
        ]:
            responses.append((invalid, "live"))
            assert prioritize()["planner"] == "fallback"
        responses.append(({"first": 1, "strategy": "records"}, "live"))
        r = prioritize()
        assert r["planner"] == "live" and [i["code"] for i in r["issues"]] == [
            "terms",
            "n2",
        ]
        assert case_followup.llm_router.agent_role.get() == "interaction"
    finally:
        case_followup.personal_ai.current.reset(token)


def test_local_alternative_and_partial_download(client, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("down")

    monkeypatch.setattr(service_mcp, "Client", fail)
    monkeypatch.setattr(service_files, "pdf", fail)
    r = run(client, evidence=[OFFER], wages=[PAY])
    assert all(x["state"] == "fallback" for x in r["steps"][:-1])
    assert "3,500.00" in str(r["reports"])
    assert r["missing"] and all(f.endswith(".pdf") for f in r["missing"])
    with ZipFile(BytesIO(b64decode(r["zip"]))) as z:
        assert "01-办事复核单.docx" in z.namelist() and "核对明细.xlsx" in z.namelist()
        assert not any(f.endswith(".pdf") for f in z.namelist())


def test_guard_against_bad_scenario_tool(client, monkeypatch):
    terms = {"n": "0.5", "base": "1234.57", "extra": "1.23"}
    result = run(client, proposal=terms)
    table = next(
        x["sheets"]["方案试算"] for x in result["reports"] if "方案试算" in x["sheets"]
    )
    assert [x[-1] for x in table[1:]] == [1234.57, 619.75, 614.82]
    compare = case_followup.Proposal.compare

    def faulty(self):
        result = compare(self)
        result["sheets"]["方案试算"][1][2] = 0
        return result

    monkeypatch.setattr(case_followup.Proposal, "compare", faulty)
    response = client.post(URL, json=AREA | {"proposal": terms})
    assert response.status_code == 503 and "zip" not in response.json()


def test_shared_word_styles_have_no_shared_content():
    def render(i):
        value = f"案卷-{i:04}-<标记>&薪酬\n下一行\t单列"
        data = service_files.word([(0, "工作区"), (1, "标题"), (3, "原文"), (2, value)])
        with ZipFile(BytesIO(data)) as archive:
            assert archive.testzip() is None
            assert archive.namelist().count("word/document.xml") == 1
            assert archive.read("word/document.xml").decode().count("案卷-") == 1
        doc = Document(BytesIO(data))
        assert [x.text for x in doc.paragraphs] == ["工作区", "标题", "原文", value]
        assert doc.paragraphs[1].runs[0].bold
        assert "BayLabor" in doc.sections[0].footer.paragraphs[0].text

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(render, range(12)))
    for part in service_files._blank_word():
        assert "案卷-".encode() not in part


def test_employer_note_groups_repeated_requests(client):
    response = run(
        client,
        topics=["wages", "dismissal"],
        facts="私人想法不要透露",
        wages=[PAY],
        evidence=[OFFER | {"excerpt": "2026年9月工资，实发8千元"}],
    )
    note = next(r for r in response["reports"] if r["title"] == "书面确认草稿")
    lines = note["sections"][0]["lines"]
    assert len(lines) == 3
    assert lines[0].startswith("1. ") and "2026-09" in lines[1] and "扣款" in lines[1]
    assert "私人想法" not in str(note) and "原件" not in str(note)
