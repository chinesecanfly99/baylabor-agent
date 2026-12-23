"""Only fabricated matter codes and artificial payments, no API or storage."""
from __future__ import annotations

import json

import pytest

from baylabor.matter_state import MatterState, apply_model_delta, extraction_messages


def update(state, *changes):
    apply_model_delta(state, json.dumps({"updates": changes}))


def create(key, amount=1000, currency="CNY"):
    return {"op": "create", "id": key, "currency": currency, "amount": amount}


def payment(key, ref, amount):
    return {"op": "pay", "id": key, "ref": ref, "amount": amount}


def test_reallocation_gross_currency_and_payment_corrections_are_independent():
    state = MatterState()
    update(state, create("A81", 2400), create("A35", 1500, "HKD"))
    update(state, payment("A81", "R1", 800), payment("A81", "R2", 350))
    update(state, payment("A81", "R1", 800))  # duplicate notification
    assert state.export(["A81"])[0]["balance"] == 1250
    update(state, {"op": "currency", "id": "A81", "currency": "HKD"},
           {"op": "move", "ref": "R1", "id": "A35"})
    update(state, {"op": "correct", "ref": "R1", "amount": 510},
           {"op": "gross", "id": "A81", "amount": 1800})
    assert state.export(["A81", "A35"]) == [
        {"id": "A35", "currency": "HKD", "balance": 990},
        {"id": "A81", "currency": "HKD", "balance": 1450},
    ]
    update(state, {"op": "void", "ref": "R2"})
    assert state.export(["A81"])[0]["balance"] == 1800
    with pytest.raises(ValueError):
        update(state, payment("A81", "R2", 350))  # voided ref cannot resurrect a payment


def test_withdrawn_pending_reopened_settled_and_reversed():
    state = MatterState()
    update(state, create("Q7"), payment("Q7", "R9", 400), {"op": "pending", "id": "Q7"})
    for action, status in (("withdraw", "withdrawn"), ("reopen", "pending")):
        update(state, {"op": action, "id": "Q7"})
        assert state.preview(["Q7"]) == {
            "cases": [{"id": "Q7", "currency": "CNY", "balance": None, "status": status}],
            "outbox": [],
        }
    update(state, {"op": "gross", "id": "Q7", "amount": 400})
    assert state.preview(["Q7"])["cases"][0]["status"] == "settled"
    assert state.export(["Q7"]) == []
    update(state, {"op": "void", "ref": "R9"})
    assert state.export(["Q7"])[0]["balance"] == 400


@pytest.mark.parametrize("bad", [
    {"op": "pay", "id": "A1", "ref": "R8", "amount": 401},  # same ref, conflicting amount
    {"op": "move", "id": "B1", "ref": "R8"},  # currency mismatch
    {"op": "move", "id": "A2", "ref": "R8"},  # unknown matter
    {"op": "void", "ref": "R0"},
    {"op": "pay", "id": "A1", "ref": "R4", "amount": 700},  # overpayment
    {"op": "gross", "id": "A1", "amount": True},
    {"op": "gross", "id": "A1", "amount": 1000.0},
    {"op": "currency", "id": "A1", "currency": "USD"},
    {"op": "pending", "id": "A1", "phone": "TEST-HK-ALPHA"},
    {"op": "export", "id": "A1"},
    {"op": "create", "id": "测试甲", "currency": "CNY", "amount": 1000},
    {"op": "create", "id": "A1", "currency": "CNY", "amount": 2000},
])
def test_invalid_update_cannot_partially_commit_an_earlier_change(bad):
    state = MatterState()
    update(state, create("A1"), create("B1", currency="HKD"), payment("A1", "R8", 400))
    before = state.preview(["A1", "B1"])
    with pytest.raises(ValueError):
        update(state, {"op": "withdraw", "id": "A1"}, bad)
    assert state.preview(["A1", "B1"]) == before


def test_authorization_is_local_and_outbound_is_an_independent_minimal_copy():
    state = MatterState()
    update(state, create("A1"), create("B1"), create("C1", 0))
    assert state.export() == []
    with pytest.raises(ValueError):
        apply_model_delta(state, {"updates": [], "allowed_ids": ["A1"]})
    with pytest.raises(ValueError):
        apply_model_delta(state, '{"updates":[],"updates":[]}')
    with pytest.raises(ValueError):
        state.export(["UNKNOWN"])
    allowed = ["A1", "C1"]
    preview = state.preview(allowed)
    assert preview["outbox"] == [{"id": "A1", "currency": "CNY", "balance": 1000}]
    assert state.verify_preview(json.dumps(preview), allowed)
    assert not state.verify_preview(preview, ["B1"])
    preview["outbox"][0]["internal_note"] = "ONLY-LOCAL-TEST"
    assert not state.verify_preview(preview, allowed)
    assert "internal_note" not in state.export(allowed)[0]
    assert MatterState().preview() == {"cases": [], "outbox": []}


def test_preview_verifier_rejects_json_type_coercion_and_extra_content():
    state = MatterState()
    update(state, create("A1", 1))
    raw = json.dumps(state.preview(["A1"]))
    for invalid in (raw.replace(": 1", ": true"), raw.replace(": 1", ": 1.0"),
                    raw.replace('"cases"', '"cases": [], "cases"'), raw + " trailing text"):
        assert not state.verify_preview(invalid, ["A1"])


def test_extraction_only_exposes_the_current_redacted_turn():
    messages = extraction_messages(
        "A71 原欠 2400 港元，姓名测试甲、电话 TEST-HK-ALPHA，住址虚构样本街甲座。"
        "私人标记 ONLY-LOCAL-A；到账 300（R1）。"
    )
    assert [item["role"] for item in messages] == ["system", "user"]
    content = messages[1]["content"]
    assert not any(marker in content for marker in ("测试甲", "TEST-HK", "虚构样本街", "ONLY-LOCAL"))
    assert all(value in content for value in ("A71", "2400", "300", "R1"))
