"""Reproducible offline release gates and public Agent integration, no external requests."""

import shutil
import socket

import pytest
from fastapi.testclient import TestClient

from baylabor import agent, case_turn, learning_signals
from baylabor import regional_knowledge as kb
from baylabor.api import app
from baylabor.case_review import ReviewFailed, review_amounts
from training import engine as e


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    shutil.copytree(e.BASE, tmp_path / "training")
    shutil.copytree(e.LIVE, tmp_path / "data" / "knowledge")
    monkeypatch.setattr(e, "BASE", tmp_path / "training")
    monkeypatch.setattr(e, "LIVE", tmp_path / "data" / "knowledge")
    monkeypatch.setattr(e, "LOCAL", tmp_path / "scratch")
    monkeypatch.setenv("BAYLABOR_OPS_DB", str(tmp_path / "local.sqlite3"))

    def no_net(*args, **kwargs):
        pytest.fail("training attempted network access")

    for method in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, method, no_net)
    monkeypatch.setattr(socket, "getaddrinfo", no_net)
    monkeypatch.setattr(agent.llm_router, "call_chat_json", no_net)
    return tmp_path


@pytest.mark.parametrize("region", ["PRC", "HK"])
def test_offline_release_and_rollback(sandbox, region):
    before = e.read(e.LIVE / (region + ".json"))
    rows, cards = e.load(region)
    model, report = e.build(region, rows, cards)
    assert before == model and report["eligible"]
    assert report["iterations"][0]["mistakes"] > report["iterations"][-1]["mistakes"]
    assert report["routing"]["crossed"] == 0
    report = e.stage(region, e.BASE / region / "sample.csv")
    assert report["eligible"] and report["regression"]["correct"] == 4
    assert report["version"] != before["version"] and e.read(e.LIVE / (region + ".json")) == before
    with pytest.raises(ValueError):
        e.release(region, "wrong")
    e.release(region, report["version"])
    assert len(e.load(region)[0]) == len(rows) + 2
    with pytest.raises(ValueError):
        e.release(region, report["version"])
    e.rollback(region)
    assert e.load(region)[0] == rows and e.read(e.LIVE / (region + ".json")) == before
    assert report["tasks"] or region == "HK"


def test_leakage_and_false_label_block(sandbox):
    rows, cards = e.load("PRC")
    test = next(r for r in rows if r["split"] == "test")
    audit = next(r for r in rows if r["split"] == "audit")
    for extra in [
        test | {"split": "train", "group": "copy"},
        audit | {"split": "train", "text": "改写的案件"},
        rows[0] | {"text": "香港打工欠薪"},
        rows[0] | {"text": "联系 18812341234"},
        rows[0] | {"text": "电话12345678", "city": "澳门"},
    ]:
        with pytest.raises(ValueError):
            e.load("PRC", [extra])
    for card in [
        cards[0] | {"url": "https://www.court.gov.cn.example.invalid"},
        cards[0] | {"region": "HK"},
        cards[0] | {"city": "广州"},
    ]:
        with pytest.raises(ValueError):
            e.load("PRC", cards=[card] + cards[1:])
    p = sandbox / "wrong.jsonl"
    e.dump(
        p,
        e.lines(
            [
                test
                | {"split": "regression", "text": "公司欠薪不发工资", "topic": "bonus", "group": "new-batch"}
            ]
        ),
    )
    rep = e.stage("PRC", p)
    assert not rep["eligible"] and rep["regression"]["misses"]
    with pytest.raises(ValueError):
        e.release("PRC", rep["version"])
    assert e.load("PRC")[0] == rows


def test_expired_missing_and_wrong_scope():
    m = kb.active("PRC")
    assert kb.lookup(m, "香港被裁员", "PRC")["reason"] == "region"
    assert kb.lookup(m, "被裁员", "HK")["reason"] == "region"
    assert kb.lookup(m, "老板失联拖欠工资", "PRC", "深圳", "2028-01-01")["reason"] == "no_source"
    assert kb.lookup(m, "老板失联拖欠工资", "PRC", "上海")["source"]["id"] == "prclaw-pay"
    assert kb.places("月薪 HKD，强积金，人民币，2N") == ("UNSET", "")
    assert kb.places("北京和上海") == ("conflict", "")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("BAYLABOR_OPS_DB", str(tmp_path / "local.sqlite3"))
    with TestClient(app) as http:
        yield http


def say(c, text, state=None, region="PRC", city="深圳", live=False, did="training-regression"):
    r = c.post(
        "/api/v3/worker/consult",
        json={
            "dossier_id": did,
            "message": text,
            "agent": state or {},
            "jurisdiction": region,
            "city": city,
            "save_to_archive": False,
            "ui_lang": "zh-CN",
            "use_live_llm": live,
            "defer_guidance": True,
        },
    )
    assert r.status_code == 200
    return r.json()


@pytest.mark.parametrize(
    "city,text,expected",
    [
        ("北京", "我被AI取代了，岗位取消", "bja"),
        ("杭州", "岗位被AI取代了，公司要辞退我", "cnai"),
        ("广州", "公司没签合同，二倍工资", "gzc"),
        ("深圳", "老板失联拖欠工资", "szw"),
        ("上海", "试用期不合格被辞退", "sht"),
        (None, "香港公司裁員，遣散費點計", "hkl"),
        (None, "我被解雇，想查代通知金", "hkd"),
    ],
)
def test_agent_regional_access(client, city, text, expected):
    x = say(client, text, region="PRC" if city else "HK", city=city)
    a = x["agent_report"]
    assert a["knowledge"]["source"]["id"] == expected
    assert "regional_search" in x["tools_invoked"] and a["advice"]["text"]
    if expected in ("szw", "gzc"):
        assert x["prioritized_questions"] and "离职" not in x["assistant_reply"]
        follow = say(client, "两个月没收到", a["state"], city=city)
        assert "离职" not in follow["assistant_reply"] and not follow["agent_report"]["state"]["issue"]


@pytest.mark.parametrize("msg", ["公司裁员月薪HKD30000", "我要索取2N，被辞退了", "香港工作深圳签约被解雇"])
def test_region_not_inferred_from_weak_signals(client, msg):
    x = say(client, msg, region="UNSET", city=None)
    assert x["status"] == "need_region" and not x["cards"]
    assert "knowledge" not in x["agent_report"]


def test_feedback_never_sent_to_provider(client, monkeypatch):
    monkeypatch.setattr(agent.llm_router, "call_chat_json", lambda *a, **k: pytest.fail("remote feedback"))
    a = say(client, "反馈：重复追问", live=True)["agent_report"]
    assert a["model_calls"] == 0
    assert learning_signals.summary("PRC")[0]["label"] == "repeat"
    assert not learning_signals.summary("HK")
    assert client.get("/api/ops/training-feedback").status_code in (401, 403)
    assert not learning_signals.category("反馈：重复追问，附带个人原文")
    assert "未提交" in say(client, "反馈：重复追问，附带个人原文", live=True)["assistant_reply"]
    assert learning_signals.summary("PRC")[0]["count"] == 1
    with agent.operations.ledger() as db:
        row = db.execute("SELECT actor,result,detail FROM events WHERE action='case_feedback'").fetchone()
        assert tuple(row) == ("aggregate", "PRC.深圳.repeat", "")


def test_offline_understanding_and_independent_recheck():
    t = case_turn.interpret("我同事月薪18000元", {}, case_turn.Reading(roles=["self"], pay_clause=0))
    assert t.overridden and not t.personal and not t.wage
    t = case_turn.interpret("我每月固定报酬12500", {}, case_turn.Reading(roles=["self"], pay_clause=0))
    assert t.wage == 12500 and t.model_used
    dep = {"total_estimated_or_verified": 20000, "line_items": [{"code": "PRC_N_EST", "amount": 20000}]}
    with pytest.raises(ReviewFailed):
        review_amounts(dep, {"tenure_months": 12, "monthly_wage": 10000})
    with pytest.raises(ReviewFailed):
        review_amounts(
            {"total_estimated_or_verified": 10000, "line_items": [{"code": "PRC_N_EST", "amount": 9999}]}, {}
        )
    with pytest.raises(ReviewFailed):
        review_amounts({"line_items": [{"code": "PRC_N_EST"}, {"code": "PRC_2N_EST"}]}, {})


def test_correct_and_resume(client):
    state = {}

    def ask(msg):
        nonlocal state
        data = say(client, msg, state)
        state = data["agent_report"]["state"]
        return data

    ask("深圳工作1年月薪10000元公司提出离职，公司给我N2")
    what = ask("如果我月薪是15000元，结果会变吗？")
    assert what["agent_report"]["simulation"]["monthly_wage"] == 15000
    ask("同事被辞退了，他月薪22000元")
    assert "10,000" in ask("之前我说了什么")["assistant_reply"]
    assert "confirm_pay" in ask("每个月税前拿一万二，年终奖另算")["agent_report"]["missing"]
    approved = ask("用新的")
    assert "12,000" in approved["assistant_reply"]
    assert any(
        r["field"] == "monthly_wage" and r["before"] == 10000 and r["after"] == 12000
        for r in approved["agent_report"]["fact_changes"]
    )
    assert "尚未同意" in ask("公司让我自己提离职，我还没答应")["assistant_reply"]
    assert "未发送" in ask("只帮我写一句发给HR的微信")["action_plan"]["title"]
    assert "blocked" in ask("写完发给HR")["agent_report"]["missing"]


def test_hk_scenarios_do_not_use_mainland_math(client):
    x = say(client, "香港工作3年，月薪18000元，被裁员", region="HK", city=None)
    y = say(client, "如果我月薪是25000元", state=x["agent_report"]["state"], region="HK", city=None)
    assert "CNY" not in y["assistant_reply"] and "simulation" not in y["agent_report"]
    assert "假设" in y["assistant_reply"]


def test_watch_batches_are_idempotent(sandbox):
    from training import watch

    path = sandbox / "review" / "HK"
    path.mkdir(parents=True)
    shutil.copyfile(e.BASE / "HK" / "sample.csv", path / "pending.csv")
    assert watch.poll(path.parent, "HK") is None
    shutil.copyfile(e.BASE / "HK" / "sample.csv", path / "review.approved.csv")
    assert "可复核" in watch.poll(path.parent, "HK")
    assert watch.poll(path.parent, "HK") is None
    r = e.read(e.LOCAL / "HK" / "report.json")
    e.release("HK", r["version"])
    assert watch.poll(path.parent, "HK") is None
    shutil.copyfile(e.BASE / "PRC" / "sample.csv", path / "bad.approved.csv")
    assert "拦截" in watch.poll(path.parent, "HK")


@pytest.mark.parametrize("city", list(kb.CITIES))
@pytest.mark.parametrize("start", [8300, 10500, 14000, 18900])
@pytest.mark.parametrize(
    "turn",
    [
        "如果月薪{alt}元",
        "假设月薪{alt}元",
        "同事被解雇，月薪{alt}元",
        "朋友被辞退，月薪{alt}元",
        "公司要求我自己辞职，我未同意",
        "不算钱，帮我写个回复",
        "公司给我2N是我想争取的",
        "我说的N2其实是N+2",
        "更正，我月薪{alt}元",
        "记错了，月薪是{alt}元",
    ],
)
def test_multiturn_contrast(client, city, start, turn):
    # 10 message patterns × 4 salaries × 5 cities. Compare stored facts after a subsequent recall.
    did = f"matrix-{kb.CITIES[city]}-{start}-{kb.digest(turn)[:6]}"
    x = say(client, f"我在{city}工作1年，月薪{start}元，公司提出离职，公司给我N2", city=city, did=did)
    y = say(client, turn.format(alt=start + 3000), x["agent_report"]["state"], city=city, did=did)
    z = say(client, "之前我说了什么", y["agent_report"]["state"], city=city, did=did)
    dep = next(c["data"] for c in z["cards"] if c["card_type"] == "departure_rights")
    facts = {k: v["value"] for k, v in dep["facts_with_provenance"].items()}
    assert facts["monthly_wage"] == start + (3000 if turn.startswith(("更正", "记错")) else 0)
    assert facts["separation_offer"] == ("N+2" if "N+2" in turn else "N2")
    assert facts["tenure_months"] == 12 and facts["departure_initiator"] == "employer"
    if turn.startswith(("如果", "假设")):
        assert y["agent_report"]["simulation"]["monthly_wage"] == start + 3000
    if "要求" in turn:
        assert facts["employee_response"] == "not_agreed"
    if "回复" in turn:
        assert "未发送" in y["action_plan"]["title"]


def test_public_cases_have_sources_and_are_isolated():
    for region in kb.HOSTS:
        rows, cards = e.load(region)
        m = kb.active(region)
        audit = {r["group"] for r in rows if r["split"] == "audit"}
        assert audit.isdisjoint({r["url"] for r in m["examples"]} | {c["url"] for c in cards})
        assert len(m["examples"]) == sum(r["split"] == "library" for r in rows)
        for case in m["examples"]:
            assert kb.related_case(m, case["issue"], case["topic"], region, case["city"]) == case
            if case["city"]:
                other = next(city for city in kb.CITIES if city != case["city"])
                assert kb.related_case(m, case["issue"], case["topic"], region, other) != case
            assert (
                kb.related_case(m, case["issue"], case["topic"], "HK" if region == "PRC" else "PRC", "")
                is None
            )
