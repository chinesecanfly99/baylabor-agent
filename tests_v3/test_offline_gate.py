"""Every build runs synthetic component scenarios without any model subscription."""

from pathlib import Path
from runpy import run_path

import pytest

from baylabor import agent_evidence as ae
from baylabor import promises, service_mcp, service_reports

gate = run_path(str(Path(__file__).resolve().parents[1] / "tools/evaluate_cases.py"))


def test_full_offline_suite():
    report = gate["run"]()
    assert report["count"] == 1200
    assert report["status"] == "pass", report["failures"][:10]


def test_single_replay_and_redaction(monkeypatch):
    def broken(i):
        raise RuntimeError("private notes go here")

    monkeypatch.setitem(gate["CHECKS"], "trace", broken)
    result = gate["run"]("trace-003")
    assert result["count"] == 1 and result["status"] == "fail"
    assert result["failures"] == [{"id": "trace-003", "code": "RuntimeError"}]
    assert "private" not in str(result)
    with pytest.raises(ValueError):
        gate["run"]("trace-999")


@pytest.mark.parametrize(
    ("unit", "region"),
    [("HKD", "PRC"), ("CNY", "HK"), ("港幣", "PRC"), ("RMB", "HK"), ("人民币", "HK")],
)
def test_currency_gate_even_when_called_directly(unit, region):
    docs = {"offer": f"月薪{unit}14000，14薪", "contract": "基本工资13000，12薪"}
    assert not ae.inputs(docs, region)
    assert not ae.review_math({}, docs, region)
    assert not promises.cash(docs, region)
    assert not ae.inputs(
        {"offer": "约定14薪", "contract": "约定12薪"},
        region,
        f"两份月薪都按{unit}14000",
    )


def test_recipient_text_only_for_explicit_letter_request():
    inputs = {
        "summary": "private",
        "region": "PRC",
        "wages": [{"period": "2026-11", "due": "19000", "paid": "10000"}],
    }
    for kind in ("bundle", "letter"):
        q = service_reports.Request(kind=kind, **inputs)
        actions = dict(service_mcp.plan(q))
        assert (
            "private" in str(service_mcp.payment_letter(actions["payment_letter"]))
        ) == (kind == "letter")
