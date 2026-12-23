"""Synthetic single-period checks, including layout reordering and partial evidence."""
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from baylabor import scan_rows
from baylabor.api import app
from baylabor.material_crosscheck import PaySources, reconcile


REVIEW = "/api/v3/worker/review/"
BASE = dict(
    contract="甲方 示例\n固定月薪：8,500.35 元人民币\n餐补 300 元",
    slip="工资单 2026-02\n实发工资 7780．70 元",
    bank="工资入账 2026-02\n流水号 M62 7500.45 元 已到账\n流水号 N93 280.25 元 待处理",
    chat="人事 已补发 280.25 元\n流水号 N93，查收",
)


def check(**overrides):
    return reconcile(PaySources(**{**BASE, **overrides}))


def test_no_chat_receipt_and_source_lines():
    r = check()
    assert [r[k] for k in ("fixed", "net", "received", "gap", "claim", "supported")] == [
        "8500.35", "7780.70", "7500.45", "280.25", "280.25", False]
    assert r["lines"] == {"fixed": 2, "net": 2, "claim": 1, "ref": 2}
    assert r["records"][1] == {"line": 3, "amount": "280.25", "status": "pending", "counted": False}


@pytest.mark.parametrize("states,gap,supported", [
    (["已到账", "已到账"], "0.00", True),
    (["已到账", "已冲销"], "280.25", False),
    (["已到账", "待处理"], None, None),
    (["已到账", "已冲销", "已到账"], None, None),
])
def test_only_last_state_of_the_same_payment_counts(states, gap, supported):
    r = check(bank=BASE["bank"] + "".join("\n流水号 N93 280.25 元 " + s for s in states))
    assert r["gap"] == gap and r["supported"] is supported
    if supported:
        assert sum(e["counted"] for e in r["records"]) == 2


@pytest.mark.parametrize("bad", [
    "流水号 N93 282.25 元 已到账", "流水号 B63 200 元 未到账",
    "流水号 A68 700.235 元 已到账", "流水号 X189 1,00 元 已到账",
    "流水号 Z654 12.50 元", "流水号 X4 600 元\n已到账",
])
def test_unsupported_rows_do_not_silently_disappear(bad):
    r = check(bank=BASE["bank"] + "\n" + bad)
    assert r["invalid_rows"] and r["received"] is r["gap"] is r["supported"] is None


def test_negative_gap_wrong_reference_and_unconfirmed_chat():
    r = check(bank="流水号 81035 7500.45 元 已到账\n流水号 70922 300 元 已到账")
    assert r["gap"] == "-19.75" and r["supported"] is False
    assert check(chat="是否已补发 300 元？")["claim"] is None
    assert check(chat="人事尚未补发 300 元")["claim"] is None
    assert check(chat="人事已补发 280.25 元")["supported"] is None
    assert check(bank="")["received"] is None


def test_ambiguous_salary_and_mismatched_period_or_currency():
    assert check(contract="固定月薪 12000.999 元")["fixed"] is None
    assert check(contract="固定月薪 8000-9000")["fixed"] is None
    assert check(slip="实发 50 元\n实发 60 元")["gap"] is None
    assert check(slip="工资单 2026-01\n实发 8000 元")["gap"] is None
    assert check(slip="实发 8000 港元")["gap"] is None


@pytest.mark.parametrize("contract,slip,bank,chat", [
    ("Fixed monthly salary: 50", "Net pay: 45", "Ref 40 45.00 paid", "Top-up paid 45.00 Ref 40"),
    ("固定月薪 50", "實發工資 45", "流水號 40 45.00 已入賬", "已補發 45 元 流水號 40"),
])
def test_traditional_and_english(contract, slip, bank, chat):
    r = check(contract=contract, slip=slip, bank=bank, chat=chat)
    assert r["gap"] == "0.00" and r["fixed"] == "50.00" and r["supported"] is True


def test_http_in_memory_layout_and_privacy(monkeypatch, caplog):
    def blocked(*args, **kwargs):
        pytest.fail("no models or remote connections")
    monkeypatch.setattr("socket.create_connection", blocked)
    monkeypatch.setattr("baylabor.llm_router.call_chat_json", blocked)
    def measured(bitmap, lang):
        assert bitmap.getextrema() == (255, 255)
        return [dict(x=x, y=y, t=t, h=20, w=65) for x, y, t in [
            (210, 70, "已到账"), (10, 20, "工资明细"), (110, 70, "23.10"), (10, 70, "流水号R23")]]
    monkeypatch.setattr(scan_rows, "_words", measured)
    img = BytesIO()
    Image.new("RGBA", (350, 180), (40, 40, 40, 0)).save(img, format="PNG")
    with TestClient(app) as c:
        m = c.post(REVIEW + "material?layout=statement", files={"file": ("file.png", img.getvalue())})
        assert m.status_code == 200 and m.json()["text"] == "工资明细\n流水号R23 23.10 已到账"
        url = REVIEW + "crosscheck"
        r = c.post(url, json={"bank": m.json()["text"], "slip": "PRIVATE_NOTE\n实发 60.00"})
        assert r.status_code == 200 and r.json()["gap"] == "36.90"
        assert "PRIVATE_NOTE" not in r.text + caplog.text and "R23" not in r.text
        assert "no-store" in r.headers["cache-control"]
        assert c.post(url, json=BASE, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
        assert c.post(url, json={"bank": "a"*12001}).status_code == 422
        assert c.post(url, json={"unexpected": "note"}).status_code == 422
