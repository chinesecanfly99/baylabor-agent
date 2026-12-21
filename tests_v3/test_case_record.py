"""Use synthetic documents, no egress. Check extracted values never become inputs."""

import json
import re
from base64 import b64decode
from io import BytesIO
from zipfile import ZipFile

import pytest
from docx import Document
from fastapi.testclient import TestClient

from baylabor.api import app
from baylabor.case_record import trace
from baylabor.studio import Project


def evidence(raw):
    return {
        "name": "private.txt",
        "source": "test",
        "purpose": "pay",
        "date": "2026-10-11",
        "excerpt": raw,
    }


def payload(lang="en"):
    return {
        "region": "HK",
        "lang": lang,
        "goal": "Check pay",
        "topics": ["wages"],
        "evidence": [
            evidence("Pay period: 2026-10\n" + x)
            for x in (
                "Net pay HKD 14,000",
                "Net pay HKD 14600",
                "Amount credited HKD 15000",
            )
        ],
        "wages": [{"period": "2026-10", "due": "18000.25", "paid": "15000"}],
    }


@pytest.mark.parametrize(
    ("lang", "heading"),
    [("zh-CN", "核对记录"), ("zh-HK", "核對紀錄"), ("en", "Review trail")],
)
def test_project_trail_is_private_and_localized(lang, heading):
    with TestClient(app) as c:
        res = c.post("/api/v3/worker/desk/project", json=payload(lang))
        assert res.status_code == 200
        data = res.json()
    assert data["metrics"]["planner"] == "rules"
    assert data["metrics"]["fallbacks"] == 0
    assert "private.txt" not in str(data["metrics"])
    record = data["record"]
    assert record["action"] == "clarify" and record["pending"] >= 1
    assert record["flags"] == {"same": 1, "different": 2}
    assert all(
        x["line"] == 2 and x["worksheet"] == "15,000.00" for x in record["entries"]
    )
    assert data["reports"][0]["sheets"][heading][1][4] == "Net pay HKD 14,000"
    assert (
        next(r for r in data["reports"] if "amounts" in r)["amounts"][1] == "3,000.25"
    )
    if lang == "en":
        assert not re.search(
            "[一-鿿]",
            json.dumps(
                [r["sections"] for r in data["reports"]]
                + [data["followup"], data["gaps"]],
                ensure_ascii=False,
            ),
        )
    with ZipFile(BytesIO(b64decode(data["zip"]))) as z:

        def read(title):
            name = next(f for f in z.namelist() if f.endswith(title + ".docx"))
            return "\n".join(p.text for p in Document(BytesIO(z.read(name))).paragraphs)

        body = read(data["reports"][0]["title"])
        assert heading in body and "#1 L2" in body
        letter = read(
            next(r["title"] for r in data["reports"] if r.get("payment_letter"))
        )
        assert not any(
            x in letter
            for x in ["private.txt", "Net pay HKD", "14,000", "14600", heading]
        )


@pytest.mark.parametrize(
    ("raw", "state"),
    [
        ("实发 HKD 14000", "unclear"),
        ("工资月份 2026-10，工资月份 2026-09 实发 HKD 14000", "unclear"),
        ("Pay period: 2026-10 to 2026-11\nNet pay HKD 15000", "unclear"),
        ("Pay period: 2026-10\nNet pay CNY 15000", "other_currency"),
        ("2026年10月工资 实发 14000", "no_currency"),
        ("2026年10月工資 實發 港幣 15000", "same"),
        ("薪酬月份 2026-10 到賬 HKD 14k", "different"),
        ("Pay period: 2026-09\nGross pay HKD 18000", "no_row"),
        ("Monthly salary 18000", "terms"),
    ],
)
def test_no_inference(raw, state):
    obj = payload()
    obj["evidence"] = [evidence(raw)]
    entries, _ = trace(Project(**obj))
    assert len(entries) == 1 and entries[0]["status"] == state
    if state not in ("same", "different"):
        assert entries[0]["worksheet"] == ""


def test_cap_and_count():
    obj = payload()
    obj["evidence"] = [evidence("实发 HKD 14000\n" * 30) for _ in range(5)]
    entries, counts = trace(Project(**obj))
    assert len(entries) == 120 and counts["unclear"] == 150


@pytest.mark.parametrize("tamper", ["date", "missing", "swap", "duplicate"])
def test_wrong_timeline_stops_delivery(tamper, monkeypatch):
    from baylabor import service_mcp

    original = service_mcp.run

    async def broken(q, case):
        docs, steps = await original(q, case)
        sheet = next(
            r["sheets"]["证据时间线"] for r in docs if "证据时间线" in r["sheets"]
        )
        if tamper == "missing":
            sheet.pop()
        elif tamper == "date":
            sheet[1][1] = "2025-09-10"
        elif tamper == "swap":
            sheet[1], sheet[2] = sheet[2], sheet[1]
        else:
            sheet[2] = sheet[1]
        return docs, steps

    monkeypatch.setattr(service_mcp, "run", broken)
    with TestClient(app) as c:
        result = c.post("/api/v3/worker/desk/project", json=payload())
        assert result.status_code == 503 and "zip" not in result.json()
