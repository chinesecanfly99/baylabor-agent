"""Regression tests for the public case adaptation and multilingual work products."""

import base64
import re
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfReader

from baylabor import agent, agent_evidence, tool_locale
from baylabor.api import app
from baylabor.desk_topics import TOPICS

ROOT = "/api/v3/worker/desk/"
HAN = re.compile("[一-鿿]")
ROW = {"period": "2026-10", "due": "18000", "paid": "15000"}


def run(path, **payload):
    with TestClient(app) as client:
        response = client.post(ROOT + path, json=payload)
        assert response.status_code == 200
        return response.json()


def visible(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from visible(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from visible(v)
    elif isinstance(obj, str):
        yield obj


@pytest.mark.parametrize(
    "lang,header,sheet",
    [
        ("en", "Payment request", "Monthly pay"),
        ("zh-HK", "工資核對與催款信", "月度工資"),
        ("zh-CN", "工资核对与催付函", "月度工资"),
    ],
)
def test_pay_packet(lang, header, sheet):
    result = run(
        "project",
        lang=lang,
        region="HK",
        goal="Check pay",
        wages=[ROW],
        topics=["wages"],
    )
    docs = result["reports"]
    pay = next(x for x in docs if "月度工资" in x["sheets"])
    assert pay["amounts"] == ["HKD", "3,000.00", "0.00"]
    assert pay["sheets"]["月度工资"][1][4] == 3000
    assert next(x for x in docs if x.get("payment_letter"))["title"] == header
    with ZipFile(BytesIO(base64.b64decode(result["zip"]))) as z:
        assert z.testzip() is None
        word = z.read(next(k for k in z.namelist() if k.endswith(header + ".docx")))
        contents = "\n".join(p.text for p in Document(BytesIO(word)).paragraphs)
        assert header in contents and "3,000.00" in contents
        xls = z.read(next(k for k in z.namelist() if k.endswith(".xlsx")))
        with ZipFile(BytesIO(xls)) as book:
            assert sheet in book.read("xl/workbook.xml").decode()
        if lang == "en":
            assert not HAN.search(contents + "".join(z.namelist()))
            for name in z.namelist():
                if name.endswith(".pdf"):
                    pdf = PdfReader(BytesIO(z.read(name)))
                    body = "".join(page.extract_text() for page in pdf.pages)
                    assert not HAN.search(body)
                    if header in name:
                        assert "3,000.00" in body and "deductions" in body


@pytest.mark.parametrize("region", ["PRC", "HK"])
def test_local_topics_and_follow_up(region):
    topics = sorted(TOPICS[region])
    for offset in range(0, len(topics), 3):
        res = run(
            "project",
            region=region,
            lang="en",
            goal="Check my terms",
            facts="They said N2." if region == "PRC" else "Please check.",
            topics=topics[offset : offset + 3],
            replies={
                "latest": "Payment on 2027-01-18.",
                "previous": "Payment on 2027-01-01.",
            },
        )
        for key in ("reports", "gaps", "branches", "followup"):
            assert not [v for v in visible(res[key]) if HAN.search(v)]
        if region == "PRC":
            assert res["followup"]["issues"][0]["code"] == "n2"


def test_cv_raw_content_and_editor():
    res = run(
        "run",
        kind="resume",
        region="PRC",
        city="深圳",
        lang="en",
        targets="工资",
        cv="工资\n核对团队的薪资明细",
    )
    doc = res["reports"][0]
    assert doc["resume"] and doc["title"] == "Targeted CV"
    assert doc["sections"][0]["heading"] == "工资"
    assert "工资" in doc["sections"][0]["lines"]
    assert doc["sections"][1]["heading"] == "Editing notes"
    copy = run(
        "edition", region="PRC", city="深圳", lang="en", title="Edited", content="工资"
    )
    contents = Document(BytesIO(base64.b64decode(copy["docx"])))
    assert "Shenzhen" in contents.paragraphs[0].text
    assert contents.paragraphs[-1].text == "工资"
    assert tool_locale.text("en", "第 1 行「工资」") == "Line 1 “工资”"


def test_suzhou_offer_missing_term_no_invented_twelfth_month():
    ctx = SimpleNamespace(
        docs={
            "offer": "Engineer\nMonthly salary CNY 19000\n13 months’ salary per year",
            "contract": "Three-year employment contract\nBase pay CNY 5000 + position pay CNY 5000\nPerformance pay CNY 9000",
        },
        focus="auto",
    )
    rows = agent_evidence.inspect(ctx, "PRC", "compare")
    bonus = next(x for x in rows if x["topic"] == "bonus")
    assert bonus["state"] == "absent" and bonus["refs"][0]["months"] == 13
    assert not agent_evidence.inputs(ctx.docs, "PRC", None)
    messages = agent.draft_question(rows, "salary", False)
    assert all("13" in message for message in messages.values())
    assert "partial year" in messages["en"]
    assert "12 months" not in messages["en"]
    assert not HAN.search(messages["en"])
