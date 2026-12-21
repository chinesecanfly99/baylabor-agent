"""Financial consistency across both endpoints and generated artifacts."""

from base64 import b64decode
from io import BytesIO
from zipfile import ZipFile

import pytest
from docx import Document
from fastapi.testclient import TestClient

from baylabor import service_files, service_mcp
from baylabor.api import app

ROOT = "/api/v3/worker/desk/"
PAY = [
    {"period": "2026-11", "due": "20000", "paid": "22500.05"},
    {"period": "2026-10", "due": "18000.25", "paid": "15000"},
]


@pytest.mark.parametrize("path", ["project", "run"])
@pytest.mark.parametrize("region", ["PRC", "HK"])
def test_periods_never_cancel(path, region):
    with TestClient(app) as c:
        opts = {"goal": "Check pay"} if path == "project" else {"kind": "bundle"}
        result = c.post(
            ROOT + path, json=dict(region=region, lang="en", wages=PAY, **opts)
        )
        assert result.status_code == 200
        data = result.json()
        assert data["delivery"]["state"] == "ready"
        pay = next(r for r in data["reports"] if "amounts" in r)
        assert pay["amounts"] == [
            "HKD" if region == "HK" else "CNY",
            "3,000.25",
            "0.00",
        ]
        assert pay["excess"] == "2,500.05"
        assert pay["sheets"]["月度工资"][2][4] == -2500.05
        with ZipFile(BytesIO(b64decode(data["zip"]))) as z:
            name = next(n for n in z.namelist() if n.endswith("Pay and overtime.docx"))
            doc = Document(BytesIO(z.read(name)))
            body = "\n".join(x.text for x in doc.paragraphs)
            assert "3,000.25" in body and "2,500.05" in body and "offset" in body
            assert "500.20" not in body


@pytest.mark.parametrize(
    "target", ["title_amount", "table", "letter", "letter_month", "archive", "drop"]
)
def test_no_download_if_inconsistent(monkeypatch, target):
    run = service_mcp.run
    make = service_files.make_files

    async def changed(q, case):
        reports, log = await run(q, case)
        pay = next(x for x in reports if "amounts" in x)
        letter = next(x for x in reports if x.get("payment_letter"))
        if target == "title_amount":
            pay["amounts"][1] = "0.00"
        if target == "table":
            pay["sections"][0]["lines"][1] = "unchecked"
        if target == "letter":
            letter["sections"][1]["lines"][0] += " GBP"
        if target == "letter_month":
            letter["sections"].pop(1)
        return reports, log

    def incomplete(*args, **kwargs):
        files = make(*args, **kwargs)
        if target == "archive":
            files[0]["base64"] = "YWJj"
        if target == "drop":
            files.pop()
        return files

    monkeypatch.setattr(service_mcp, "run", changed)
    monkeypatch.setattr(service_files, "make_files", incomplete)
    with TestClient(app) as client:
        response = client.post(
            ROOT + "run", json={"kind": "bundle", "region": "HK", "wages": PAY}
        )
        assert response.status_code == 503 and "zip" not in response.json()


@pytest.mark.parametrize(
    "target", ["swapped_docx", "changed_xlsx", "unknown_file", "truncated_zip"]
)
def test_verify_output_content(monkeypatch, target):
    from base64 import b64encode

    make = service_files.make_files

    def changed(*args, **kwargs):
        exports = make(*args, **kwargs)
        if target == "swapped_docx":
            a, b, *_ = [x for x in exports if x["name"].endswith(".docx")]
            a["base64"] = b["base64"]
        if target == "changed_xlsx":
            sheet = next(x for x in exports if x["name"].endswith(".xlsx"))
            sheet["base64"] = b64encode(
                service_files.excel({"Other": [["test"], [10]]})
            ).decode()
        if target == "unknown_file":
            exports.append(dict(exports[0], name="other.docx"))
        return exports

    monkeypatch.setattr(service_files, "make_files", changed)
    if target == "truncated_zip":
        monkeypatch.setattr(service_files, "archive", lambda files: "YWJj")
    with TestClient(app) as client:
        response = client.post(
            ROOT + "project", json={"goal": "Check pay", "region": "HK", "wages": PAY}
        )
        assert response.status_code == 503 and "zip" not in response.json()
