"""Real ASGI routing/transactions, test login identities. No real identity provider."""

import pytest
from fastapi.testclient import TestClient

from baylabor import accounts
from baylabor import institution as db
from baylabor.api import app

route = "/api/v3/worker/desk/pilot"
origin = "https://pilot.invalid"
plan = {
    "op": "send",
    "org": "abc",
    "id": "a" * 32,
    "region": "PRC",
    "topics": ["dismissal"],
    "flags": ["source"],
    "consent": True,
}
overview = {"op": "overview", "region": "PRC"}


@pytest.fixture
def portal(tmp_path, monkeypatch):
    monkeypatch.setenv("BAYLABOR_PILOT_DB", str(tmp_path / "pilot.db"))
    db.initialize()
    monkeypatch.setattr(accounts, "public_origin", lambda: origin)
    current = [None]
    monkeypatch.setattr(accounts, "account", lambda _req: current[0])
    for who, role in [("1", "intake"), ("2", "review"), ("3", "audit")]:
        db.permission("abc", db.member(who * 64), role)
    db.permission("xyz", db.member("5" * 64), "intake")
    with TestClient(app) as client:

        def run(user, command, **headers):
            current[0] = user * 64 if user else None
            return client.post(
                route,
                json=command,
                headers={
                    "x-baylabor-space": user * 16 if user else "guest",
                    "x-baylabor-pilot": "1",
                    "origin": origin,
                    **headers,
                },
            )

        yield run


def test_boundary(portal, monkeypatch):
    assert portal(None, overview).status_code == 401
    assert portal("4", plan, origin="https://other.invalid").status_code == 403
    for args in [
        {"consent": False},
        {"consent": 1},
        {"topics": ["notice"]},
        {"notes": "never-echo"},
        {"flags": ["private"]},
        {"flags": [], "topics": []},
    ]:
        res = portal("4", plan | args)
        assert res.status_code == 422 and "never-echo" not in res.text
    assert portal("1", plan).status_code == 403
    assert portal("4", plan | {"org": "xyz"}).status_code == 403
    assert not portal("4", overview).json()["queue"]
    monkeypatch.delenv("BAYLABOR_PILOT_DB")
    assert portal("4", overview).status_code == 404


@pytest.mark.parametrize(
    "verdict,decision,state",
    [("return", "dates", "returned"), ("approve", "assistance", "reviewed")],
)
def test_workflow(portal, verdict, decision, state):
    assert portal("4", plan).status_code == 200
    assert portal("4", plan).status_code == 409
    assert not portal("4", overview | {"region": "HK"}).json()["queue"]
    accept = {"op": "accept", "org": "abc", "id": plan["id"], "revision": 1}
    review = dict(**{**accept, "op": verdict, "revision": 2}, decision=decision)
    for user in ("2", "3", "5", "6"):
        assert not portal(user, overview).json()["queue"]
        assert portal(user, accept).status_code == 404
    assert portal("1", accept).status_code == 200
    db.permission("abc", db.member("1" * 64), "review")
    assert portal("1", review).status_code == 404
    db.permission("abc", db.member("2" * 64), "revoke")
    assert portal("2", review).status_code == 404
    db.permission("abc", db.member("2" * 64), "review")
    assert portal("2", review).status_code == 200
    ticket = portal("4", overview).json()["queue"][0]
    assert ticket["state"] == state and ticket["decision"] == decision
    stats = {"op": "stats", "org": "abc"}
    assert portal("2", stats).status_code == 403
    assert portal("3", stats).json()["events"] == dict(send=1, accept=1, **{verdict: 1})
    remove = {**accept, "op": "withdraw", "revision": 3}
    assert portal("4", remove | {"revision": 2}).status_code == 409
    assert portal("5", remove).status_code == 404
    assert portal("4", remove).status_code == 200
    assert not portal("4", overview).json()["queue"]
    assert portal("2", review).status_code == 404


def test_expiry_and_separate_audit_retention(portal):
    assert portal("4", plan).status_code == 200
    with db.ledger(True) as con:
        con.execute("UPDATE tickets SET created=created-31*86400")
    assert portal("4", overview).json()["queue"] == []
    assert portal("4", plan).status_code == 409
    with db.ledger(True) as con:
        assert (
            con.execute("SELECT count(*) FROM history WHERE ticket<>''").fetchone()[0]
            == 1
        )
        con.execute("UPDATE history SET stamp=stamp-91*86400")
    with db.ledger(True) as con:
        assert not con.execute("SELECT 1 FROM history").fetchone()
