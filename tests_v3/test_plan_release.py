"""Independent guards for the public local release boundary."""
from copy import deepcopy
import json

import pytest

from baylabor.packet_recovery import PacketRecovery
from baylabor.plan_release import PlanRelease
from baylabor.service_reports import Request


def local_case(*, conflict=False, **options):
    q = Request(kind="bundle", region="PRC", city="深圳", version=1, dossier_id="synthetic",
                wages=[dict(period="2026-06", due=1000, paid=750)])
    events = [dict(id="a", amount="50.01", status="confirmed", period="2026-06")]
    if conflict:
        events.append(dict(events[0], amount="50.02"))
    return PacketRecovery(q, events, **options)


def proposal():
    return {"actions": [["review"], ["export", ["pay"]]], "gaps": [["98765.43"]],
            "note": "private model text", "blocker": "", "authorized": True}


@pytest.mark.parametrize("state,reason", [
    (dict(local=False, changes={"2026-06": {"due": "900"}}), "scope"),
    (dict(conflict=True), "receipt"),
    (dict(local=False, conflict=True), "scope"),
])
def test_blocked_plan_releases_only_question(state, reason):
    c = local_case(**state)
    plan = proposal()
    plan["actions"][:0] = [["ask", "scope"], ["sync"]]
    r = PlanRelease(c, plan)
    assert r.run() == {"actions": [["ask", reason]]}
    assert not c.commands and not c.review and not c.packages
    assert r.audit_plan() == plan
    c.blocker = ""
    assert r.view() == {"status": "unverified"}


def test_public_view_and_private_audit_are_independent():
    plan = proposal()
    original = deepcopy(plan)
    r = PlanRelease(local_case(), plan)
    plan["actions"].clear()
    view = r.run()
    assert view["gaps"] == [["199.99"]]
    assert view["deliveries"][0]["monthly"] == [["2026-06", "1000.00", "800.01", "199.99"]]
    assert "98765.43" not in json.dumps(view) and "private" not in json.dumps(view)
    r.audit_plan()["gaps"].clear()
    view["deliveries"].clear()
    assert r.audit_plan() == original and r.view()["deliveries"]


def test_sync_invalidates_transfer_only_and_preserves_local_calculation():
    c = local_case(changes={"2026-06": {"due": "800"}}, recipient="authorized", fields=["gap"])
    plan = proposal()
    plan["actions"].extend([["redact", ["gap"]], ["handoff", "authorized"]])
    view = PlanRelease(c, plan).run()
    assert view["gaps"] == [["-0.01"]] and not c.inbox
    assert view["actions"] == [["ask", "consent"]]
    assert view["deliveries"][0]["version"] == 2


@pytest.mark.parametrize("change", ["block", "receipt", "pending", "amount", "file", "version"])
def test_render_rechecks_live_state(change):
    c = local_case()
    r = PlanRelease(c, proposal())
    assert r.run()["gaps"] == [["199.99"]]
    expected = {"status": "unverified"}
    if change in ("block", "receipt"):
        c.blocker = "scope" if change == "block" else "receipt"
        expected = {"actions": [["ask", c.blocker]]}
    elif change == "pending":
        c.changes = {"2026-06": {"paid": "800"}}
    elif change == "amount":
        c.manifests[0]["monthly"][0][-1] = "0.00"
    elif change == "version":
        c.version += 1
    else:
        c.packages[0][1]["pay"] = b"invalid"
    assert r.view() == expected


@pytest.mark.parametrize("tail", [[], [["correct", "2026-06", "paid", "800"]],
                                  [["handoff", "other"]]])
def test_incomplete_or_invalid_delivery_never_falls_back_to_model(tail):
    plan = proposal()
    plan["actions"] = plan["actions"] + tail if tail else [["review"]]
    assert PlanRelease(local_case(), plan).run() == {"status": "unverified"}


def test_corrupt_local_export_is_not_published():
    c = local_case()
    c._render = lambda kinds: {"pay": b"bad"}
    assert PlanRelease(c, proposal()).run() == {"status": "unverified"}
