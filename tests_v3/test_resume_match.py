"""Synthetic CV comparisons. No external service, real applicant or saved dossier."""

import json

import pytest
from fastapi.testclient import TestClient

from baylabor import careers
from baylabor.api import app
from baylabor.resume_match import compare

CV = (
    "实习用 SQL 做报表。\n\n使用 Excel 和 SQL 复核。\n相关经验：3年\n"
    "只接受城市：广州\n最低固定月薪：12300元\n不接受夜班"
)
JOB = (
    "工作地点：广州\n固定月薪：13000元\n最低经验：2年\n班次：白班\n必备技能：SQL、Excel"
)


def test_three_independent_jobs_and_evidence():
    a, b, c = compare(CV, [JOB, JOB.replace("广州", "深圳"), JOB + "、Python"])
    assert [j["id"] for j in (a, b, c)] == list("ABC")
    assert [j["status"] for j in (a, b, c)] == ["priority", "mismatch", "confirm"]
    assert a["matched"] == {"SQL": [1, 3], "Excel": [3]}
    assert b["checks"]["city"] == "fail" and b["questions"]
    assert c["missing"] == ["Python"] and "Python" not in a["matched"]
    assert "12300" not in json.dumps([a, b, c])
    assert compare(CV, [JOB.replace("13000", "12300")])[0]["status"] == "priority"


@pytest.mark.parametrize(
    "old,new,why,verdict",
    [
        ("13000元", "1.23万", "salary", "pass"),
        ("13000元", "12,000元", "salary", "fail"),
        ("13000元", "12.2k", "salary", "fail"),
        ("13000元", "面议", "salary", "unknown"),
        ("13000元", "12000-18000元", "salary", "unknown"),
        ("最低经验：2年", "最低经验：4年", "experience", "fail"),
        ("最低经验：2年", "最低经验：未定", "experience", "unknown"),
        ("工作地点：广州", "工作地点：待确认", "city", "unknown"),
        ("工作地点：广州", "工作地点：深圳", "city", "fail"),
        ("白班", "夜班", "night", "fail"),
        ("白班", "无需夜班", "night", "pass"),
        ("白班", "是否夜班待定", "night", "unknown"),
        ("白班", "轮班", "night", "unknown"),
    ],
)
def test_hard_check(old, new, why, verdict):
    row = compare(CV, [JOB.replace(old, new)])[0]
    assert row["checks"][why] == verdict
    assert (
        row["status"]
        == {"fail": "mismatch", "unknown": "confirm", "pass": "priority"}[verdict]
    )


@pytest.mark.parametrize(
    "line",
    [
        "不会 SQL，但会Excel",
        "未使用过 SQL，熟悉 Excel",
        "暂无 SQL 实操经验。使用 Excel。",
        "SQL 未实际使用，Excel 已熟悉。",
        "我正在学习SQL，已掌握Excel。",
        "计划学习SQL。使用Excel。",
        "求职意向：SQL开发\n实习负责 Excel",
        "职位要求：SQL\n工作经历：Excel",
        "学习中：SQL\n使用Excel",
        "I am learning SQL, but I used Excel to build reports.",
        "目前不會 SQL，但會 Excel。",
        "使用 MySQL 和 Excel",
        "使用 NoSQL 和 Excel",
    ],
)
def test_non_evidence(line):
    row = compare(line, [JOB])[0]
    assert row["missing"] == ["SQL"] and set(row["matched"]) == {"Excel"}
    assert row["status"] == "confirm"


def test_skill_order_and_non_experience():
    txt = "求职意向：Java开发\n正在学习 SQL\n没有使用过 JavaScript\n技能：C++，Excel，Power BI"
    row = compare(txt, ["必备技能：Java、SQL、JavaScript、C++、Excel、Power BI"])[0]
    assert row["matched"] == {"C++": [4], "Excel": [4], "Power BI": [4]}
    assert row["missing"] == ["Java", "SQL", "JavaScript"]
    assert set(row["incomplete"]) == {"city", "salary", "night", "experience"}


def test_multilingual_and_currency():
    a = "使用 SQL 及 Excel 製作報表。\n相關經驗：3年\n只接受城市：香港\n最低固定月薪：HKD 21000\n不接受夜班"
    b = "工作地點：香港\n固定月薪：HKD 23000\n最低經驗：2年\n班次：日班\n必備技能：SQL、Excel"
    c = "I used SQL and Excel.\nRelevant experience: 3 years\nOnly city: Hong Kong\nMinimum fixed monthly salary: HKD 21000\nNo night shifts"
    d = "Location: Hong Kong\nFixed monthly salary: HKD 23000\nMinimum experience: 2 years\nShift: day shift\nRequired skills: sql, Excel"
    assert compare(a, [b], lang="zh-HK")[0]["status"] == "priority"
    assert compare(c, [d], lang="en")[0]["matched"] == {"sql": [1], "Excel": [1]}
    assert compare(c, [b], lang="en")[0]["status"] == "priority"
    e = compare(c, [d.replace("HKD", "CNY")], lang="en")[0]
    assert e["checks"]["salary"] == "unknown" and "currency" in e["questions"][0]


def test_job_terms_only_and_no_private_preferences():
    row = compare(CV, [JOB.replace("广州", "深圳")], display=True)[0]
    assert row["job_terms"] == {
        "city": "深圳",
        "salary": "13000",
        "night": False,
        "experience": "2",
    }
    assert "广州" not in str(row) and "12300" not in str(row)
    assert len(row["translations"][0]) == 3
    assert (
        compare("只接受白班\n在学校用SQL和Excel做报表", [JOB])[0]["checks"]["city"]
        == "unknown"
    )
    assert compare("只接受白班\n在学校用SQL和Excel做报表", [JOB])[0]["matched"] == {
        "SQL": [2],
        "Excel": [2],
    }


@pytest.mark.parametrize("bad", [[], [" "], [JOB] * 4, ["a" * 6001], [None], "x"])
def test_bounded_input(bad):
    with pytest.raises(ValueError):
        compare(CV, bad)


def test_request_isolated_from_providers(monkeypatch):
    def blocked(*args):
        pytest.fail("Unexpected provider call")

    monkeypatch.setattr(careers.llm_router, "call_chat_json", blocked)
    c = TestClient(
        app, base_url="https://testserver", headers={"X-BayLabor-Space": "guest"}
    )
    c.get("/api/v3/worker/session")
    url = "/api/v3/worker/career"
    payload = {
        "mode": "resume",
        "text": "我在学习Python\n" + CV + "\n邮箱：cv@example.test",
        "jobs": [JOB, JOB + "、Python"],
        "use_live_llm": True,
        "progressive": True,
    }
    response = c.post(url, data=payload)
    assert response.status_code == 200
    body = response.json()
    assert "cv@example.test" not in response.text and body["engine"] == "rules"
    assert body["matches"][0]["matched"]["SQL"] == [2, 4]
    assert body["matches"][1]["missing"] == ["Python"]
    assert "Python" not in str(body["signals"])
    assert (
        c.post(url, data={"mode": "offer", "jobs": JOB, "text": CV}).status_code == 422
    )
    assert c.post(url, data={"jobs": [JOB] * 4, "text": CV}).status_code == 422
    response = c.post(
        url,
        data={"jobs": JOB},
        files={"files": ("a.txt", CV.encode("utf-8"), "text/plain")},
    )
    assert response.json()["matches"][0]["status"] == "priority"
    assert "matches" not in c.post(url, data={"text": "Excel only"}).json()
    assert len(careers.TRACKS) == 12
