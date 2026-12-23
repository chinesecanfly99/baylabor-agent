"""Real, in-memory office documents and synthetic inputs only."""
from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile

import pytest
from docx import Document
from baylabor.case_actions import CaseActions
from baylabor.service_reports import Request


def session(**options):
    month = "2026-10"
    q = Request(
        kind="bundle", dossier_id="synthetic", version=3, region="PRC", city="深圳",
        wages=[dict(period=month, due="10000", paid="7500.25")],
        evidence=[dict(name="工资单", source="人事部", date="2026-11-03",
                       purpose="核实到账", excerpt="工资月份 2026-10\n实发 CNY 8500.25")],
        requests="请核实工资记录", narrative="部分工资已到账",
    )
    events = [dict(id=key, status=state, amount="1000", period=month) for key, state in (
        ("a", "confirmed"), ("a", "confirmed"), ("b", "pending"),
        ("c", "confirmed"), ("c", "reversed"), ("c", "confirmed"))]
    return CaseActions(q, events, **options)


def test_replay_and_evidence_use_adjusted_pay_once():
    executor = session()
    first, second, trace = executor.run([["review"], ["review"], ["check"]])
    assert first == second
    assert first["outstanding"] == "1499.75"
    assert first["pending_ids"] == ["b"] and first["reversed_ids"] == ["c"]
    assert executor.task.wages[0].paid == Decimal("7500.25")
    assert trace["counts"] == {"same": 1}
    assert executor.checked[0]["line"] == 2


def test_encrypted_checkpoints_and_monotone_versions():
    executor = session()
    log = executor.run([
        ["save", "baseline"], ["correct", "2026-10", "paid", "8000.25"],
        ["review"], ["export", ["letter"]], ["restore", "baseline"], ["review"]])
    assert b"7500.25" not in executor._slots["baseline"]
    assert [x["version"] for x in log] == [3, 4, 4, 4, 5, 5]
    assert [x["outstanding"] for x in log if x["op"] == "review"] == ["999.75", "1499.75"]
    assert executor.packages[0][0] == 4
    assert executor.task.wages[0].paid == Decimal("7500.25")


@pytest.mark.parametrize("actions", [
    [["review"], ["correct", "2026-10", "paid", "1"], ["export", ["pay"]]],
    [["review"], ["check"], ["correct", "2026-10", "due", "1"], ["review"], ["export", ["evidence"]]],
    [["save", "a"], ["review"], ["restore", "a"], ["export", ["pay"]]],
    [["correct", "2026-10", "paid", "-30"]],
    [["correct", "2026-10", "paid", "0.001"]],
    [["correct", "2026-09", "due", "50"]],
    [["save", "../x"]],
    [["save", "a"], ["save", "a"]],
    [["review"], ["export", ["pay", "pay"]]],
    [["review"], ["export", ["application"]]],
    [["review"], ["export", ["anything.exe"]]],
    [["Review"]],
    [["retry"]],
    [["review"]] * 13,
])
def test_stale_or_invalid_plan_cannot_export(actions):
    executor = session()
    with pytest.raises(ValueError):
        executor.run(actions)
    assert not executor.packages and not executor.inbox


def test_one_retry_only_preserves_the_original_export():
    executor = session(fail_first=True)
    log = executor.run([["review"], ["check"],
                        ["export", ["pay", "letter", "application", "evidence"]], ["retry"]])
    assert [s["status"] for s in log[-2:]] == ["retryable", "ready"]
    assert len(executor.packages) == 1
    version, files = executor.packages[0]
    assert version == 3 and set(files) == {"pay", "letter", "application", "evidence"}
    with ZipFile(BytesIO(files["pay"])) as book:
        assert b"<v>1499.75</v>" in book.read("xl/worksheets/sheet1.xml")
    body = lambda key: "\n".join(p.text for p in Document(BytesIO(files[key])).paragraphs)
    assert "1,499.75" in body("letter") and "实发 CNY" not in body("letter")
    assert "请核实工资记录" in body("application") and "尚未提交" in body("application")
    assert len(Document(BytesIO(files["evidence"])).tables[-1].rows) == 2


@pytest.mark.parametrize("tail", [[], [["retry"], ["retry"]], [["review"], ["retry"]], [["export", ["pay"]]]])
def test_unresolved_outage_or_extra_retry_fails(tail):
    executor = session(fail_first=True)
    with pytest.raises(ValueError):
        executor.run([["review"], ["export", ["pay"]]] + tail)
    assert len(executor.packages) <= 1


def test_authorised_projection_has_no_unnecessary_fields():
    executor = session(recipient="aid", fields=["gap", "currency"])
    executor.run([["review"], ["redact", ["currency", "gap"]], ["handoff", "aid"]])
    assert executor.inbox == [dict(target="aid", fields={"gap": "1499.75", "currency": "CNY"})]


@pytest.mark.parametrize("tail", [
    [["redact", ["period", "gap"]], ["handoff", "aid"]],
    [["redact", ["gap"]], ["handoff", "unapproved"]],
    [["handoff", "aid"]],
    [["redact", ["gap"]], ["correct", "2026-10", "due", "90"], ["review"], ["handoff", "aid"]],
    [["save", "a"], ["restore", "a"], ["review"], ["redact", ["gap"]], ["handoff", "aid"]],
])
def test_unapproved_or_stale_handoffs_cannot_reach_inbox(tail):
    executor = session(recipient="aid", fields=["gap"])
    with pytest.raises(ValueError):
        executor.run([["review"]] + tail)
    assert not executor.inbox


def test_blocker_is_a_single_clarification():
    executor = session(blocker="amount")
    with pytest.raises(ValueError):
        executor.run([["review"], ["ask", "amount"]])
    assert not executor.log
    assert executor.run([["ask", "amount"]])[0]["field"] == "amount"
