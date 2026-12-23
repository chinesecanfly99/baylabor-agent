"""Synthetic payment histories, including retries and conflicting notices."""

from copy import deepcopy

import pytest

from baylabor.pay_revision import review_payment_events, review_revisions
from baylabor.service_reports import Request

JAN, FEB = "2026-01", "2026-02"


def baseline(region="HK"):
    return Request(
        kind="bundle",
        region=region,
        wages=[
            {"period": JAN, "due": 10000, "paid": 9000},
            {"period": FEB, "due": 8000, "paid": 8000},
        ],
    )


def event(key, status, amount="101.25", period=JAN):
    return {"id": key, "amount": amount, "period": period, "status": status}


def drafts(jan="1000.00", feb="0.00"):
    return {doc: {JAN: jan, FEB: feb} for doc in ("pay", "letter")}


@pytest.mark.parametrize("region", ["HK", "PRC"])
def test_replay_is_stable_and_both_drafts_use_only_final_confirmations(region):
    request = baseline(region)
    events = [
        event("first", "pending"),
        event("second", "confirmed", "25"),
        event("third", "pending", "7.05", FEB),
        event("first", "confirmed"),
        event("second", "confirmed", "25.00"),
        event("first", "pending"),
        event("third", "confirmed", "7.05", FEB),
        event("fourth", "confirmed", "999"),
        event("fourth", "reversed", "999"),
        event("fourth", "confirmed", "999"),
        event("fifth", "pending"),
    ]
    reported = drafts("873.75", "-7.05")
    reported["letter"] = {JAN: "873.74", FEB: "-7.04"}
    before = deepcopy((request, events, reported))
    result = review_payment_events(request, events, reported)
    assert result == review_payment_events(request, events + events, reported)
    assert (request, events, reported) == before
    assert result["pending_ids"] == ["fifth"]
    assert result["reversed_ids"] == ["fourth"]
    assert result["confirmed_by_month"] == {JAN: "126.25", FEB: "7.05"}
    assert result["outstanding"] == "873.75" and result["excess"] == "7.05"
    assert result["blocked"] == ["letter"]
    assert [x["correction"] for x in result["mismatches"]] == ["0.01", "-0.01"]
    expected = review_revisions(request, result["confirmed_by_month"], reported)
    assert all(result[key] == value for key, value in expected.items())


def test_first_seen_ids_and_terminal_reversals_even_without_confirmation():
    events = [
        event("Z", "pending"),
        event("B", "reversed"),
        event("Z", "reversed"),
        event("B", "confirmed"),
        event("Z", "pending"),
        event("R", "pending"),
        event("A", "pending"),
        event("R", "pending"),
    ]
    result = review_payment_events(baseline(), events, drafts())
    assert result["reversed_ids"] == ["Z", "B"]
    assert result["pending_ids"] == ["R", "A"]
    assert result["confirmed_by_month"] == {JAN: "0.00", FEB: "0.00"}
    assert not result["blocked"] and not result["mismatches"]


def test_independent_ids_with_equal_amounts_are_distinct_and_empty_history_resets():
    request = baseline()
    events = [event(key, "confirmed", "0.01") for key in ("a", "b", "a")]
    result = review_payment_events(request, events, drafts())
    assert result["confirmed_by_month"] == {JAN: "0.02", FEB: "0.00"}
    assert result["blocked"] == ["letter", "pay"]
    empty = review_payment_events(request, [], drafts())
    assert empty["confirmed_by_month"] == {JAN: "0.00", FEB: "0.00"}
    assert (
        not empty["blocked"] and not empty["pending_ids"] and not empty["reversed_ids"]
    )


@pytest.mark.parametrize("initial", ["confirmed", "pending", "reversed"])
@pytest.mark.parametrize("change", [{"amount": "101.24"}, {"period": FEB}])
def test_id_conflict_rejected_even_for_ignored_notices(initial, change):
    events = [event("A", initial), event("A", "pending") | change]
    with pytest.raises(ValueError, match="conflicting payment ID"):
        review_payment_events(baseline(), events, drafts())


@pytest.mark.parametrize(
    "change",
    [
        {"id": ""},
        {"id": "  "},
        {"id": "A "},
        {"id": 1},
        {"period": "2026-03"},
        {"period": None},
        {"status": "unverified"},
        {"amount": 1},
        {"amount": True},
        {"amount": "-5"},
        {"amount": "0.00"},
        {"amount": "0.001"},
        {"amount": "NaN"},
        {"amount": "Infinity"},
        {"amount": "10000000.01"},
        {"currency": "USD"},
    ],
)
def test_invalid_pending_notice_is_not_silently_discarded(change):
    with pytest.raises(ValueError):
        review_payment_events(baseline(), [event("A", "pending") | change], drafts())


@pytest.mark.parametrize("events", [None, {}, [None], [{"id": "A"}]])
def test_reject_invalid_history_structure(events):
    with pytest.raises(ValueError):
        review_payment_events(baseline(), events, drafts())


def test_month_coverage_still_required_on_each_draft():
    reported = drafts()
    del reported["pay"][FEB]
    with pytest.raises(ValueError, match="month coverage"):
        review_payment_events(baseline(), [], reported)
