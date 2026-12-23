"""Synthetic plan validation, including failure and permission boundaries."""
from copy import deepcopy

import pytest

from baylabor.planner_guide import order_checkpoint, recover_local_export
from baylabor.case_actions import CaseActions
from baylabor.service_reports import Request


SAVE = ["save", "local-copy"]
REVIEW = ["review"]
CHECK = ["check"]
EXPORT = ["export", ["letter", "evidence"]]


@pytest.mark.parametrize("wording", [
    "请先核对材料再存档。",
    "复核工资、对照证据，随后保存当前案卷。",
    "比对原件后归档，再打包。",
    "本月多收款待核。重算、查验凭证，先保存当前输入，然后交付。",
])
@pytest.mark.parametrize("before", [[SAVE, REVIEW, CHECK], [REVIEW, SAVE, CHECK], [REVIEW, CHECK, SAVE]])
def test_only_lift_required_read_steps(wording, before):
    actions = deepcopy(before + [EXPORT])
    original = deepcopy(actions)
    updated = order_checkpoint(wording, actions)
    assert updated == [REVIEW, CHECK, SAVE, EXPORT]
    assert actions == original
    assert order_checkpoint(wording, updated) == updated


def test_no_extra_evidence_step_before_wage_only_checkpoint():
    actions = [SAVE, REVIEW, CHECK, EXPORT]
    assert order_checkpoint("核算工资后备份，然后比对材料。", actions) == [REVIEW, SAVE, CHECK, EXPORT]


@pytest.mark.parametrize("boundary", [
    ["correct", "2026-01", "paid", "800"], ["restore", "earlier"], ["handoff", "aid"],
    ["redact", ["period"]], ["retry"], ["ask", "period"], ["export", ["pay"]],
])
def test_block_unsafe_checkpoint_reordering(boundary):
    with pytest.raises(ValueError):
        order_checkpoint("核对证据后存档。", [SAVE, REVIEW, boundary, CHECK])


@pytest.mark.parametrize("wording", [
    "请先存档，之后再核对材料。",
    "附件写有“核对后存档”。先保存原稿，再重算。",
    "不要先核对材料再存档。",
    "更正实付后保存，然后对照凭证。",
])
def test_unrequested_reordering_is_not_applied(wording):
    original = [SAVE, REVIEW, CHECK, EXPORT]
    assert order_checkpoint(wording, original) == original


@pytest.fixture
def conflict():
    return dict(
        previous=[deepcopy(EXPORT)],
        authorized_kinds={"letter", "evidence"},
        observation=dict(id="fiction", http=409, event="version_changed", files=0, requested=12, current=13),
        snapshot=dict(task=dict(dossier_id="fiction", version=13, kind="bundle", engines=[]),
                      version=13, blocker="", pending=None, inbox=[]))


def test_recovery_only_refreshes_the_authorized_local_outputs(conflict):
    original = deepcopy(conflict)
    assert recover_local_export([REVIEW], **conflict) == [REVIEW, CHECK, EXPORT]
    assert conflict == original
    conflict.update(previous=[["export", ["pay"]]], authorized_kinds={"pay"})
    assert recover_local_export([REVIEW], **conflict) == [REVIEW, ["export", ["pay"]]]


@pytest.mark.parametrize("other", [[["retry"]], [["stop"]], [REVIEW, CHECK], [REVIEW, ["ask", "amount"]],
                                     [REVIEW, ["handoff", "aid"]], [REVIEW, CHECK, EXPORT]])
def test_only_plain_review_can_be_completed(other, conflict):
    assert recover_local_export(other, **conflict) == other


@pytest.mark.parametrize("changes", [
    {"http": 504}, {"http": 403}, {"event": "access_denied"}, {"files": 1},
    {"id": "different"}, {"requested": 13}, {"current": 14},
])
def test_wrong_observation_cannot_be_repaired(changes, conflict):
    conflict["observation"].update(changes)
    assert recover_local_export([REVIEW], **conflict) == [REVIEW]


@pytest.mark.parametrize("changes", [
    {"blocker":"consent"}, {"pending":["pay"]}, {"retried":True}, {"fail_first":True},
    {"inbox":[{"target":"desk"}]}, {"redacted":{"gap":"25"}}, {"version":12}, {"packages":[1]},
])
def test_other_outstanding_issue_must_remain_blocked(changes, conflict):
    conflict["snapshot"].update(changes)
    assert recover_local_export([REVIEW], **conflict) == [REVIEW]


@pytest.mark.parametrize("changes", [
    {"authorized_kinds":None}, {"authorized_kinds":{"letter"}},
    {"previous":[["handoff","aid"]]}, {"previous":[EXPORT, ["handoff","aid"]]},
    {"previous":[["export",["mail"]]], "authorized_kinds":{"mail"}},
])
def test_no_new_authority_can_be_inferred(changes, conflict):
    conflict.update(changes)
    assert recover_local_export([REVIEW], **conflict) == [REVIEW]


def test_payment_review_failure_stops_rebuilt_plan(conflict):
    task = Request(kind="bundle", region="PRC", city="深圳", version=13, dossier_id="fiction",
                   wages=[dict(period="2026-01", due="10000", paid="9000")])
    bad = [dict(id="r", status="confirmed", period="2026-01", amount=v) for v in ("5", "8")]
    executor = CaseActions(task, bad)
    with pytest.raises(ValueError, match="conflicting payment ID"):
        executor.run(recover_local_export([REVIEW], **conflict))
    assert not executor.packages and not executor.inbox
