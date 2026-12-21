from datetime import date

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from baylabor import policy_registry, policy_review, service_mcp, studio
from baylabor.api import app


@pytest.mark.parametrize(
    ("day", "state"),
    [
        ("", "missing"),
        ("2025-09-10", "earlier"),
        ("2026-12-20", "later"),
        ("2026-11-04", "same"),
        ("2027-08-09", "future"),
    ],
)
def test_event_never_determines_legal_validity(day, state):
    p = studio.Project(
        goal="pay", event_date=day, region="PRC", city="深圳", topics=["wages"]
    )
    meta = policy_review.check(p, [{"audit": {"rules": 0}}], date(2026, 12, 21))
    assert meta["state"] == state and meta["manual"]
    assert meta["rule_topics"] == 0
    assert "event_date" not in p.task().model_dump()
    assert all(
        "event_date" not in task.model_dump() for _, task in service_mcp.plan(p.task())
    )


@pytest.mark.parametrize("city", ["深圳", "杭州", "广州", "北京", "上海", ""])
def test_date_registry_scope(city):
    p = studio.Project(goal="pay", region="PRC", city=city, topics=["wages"])
    meta = policy_review.check(p, [], date(2026, 12, 21))
    key = policy_review.CITIES[city] if city else "national"
    assert meta["version"].startswith("PRC-" + key.upper() + "-")
    assert policy_review.check(p, [], date(2099, 1, 1))["state"] == "expired"


@pytest.mark.parametrize(
    "bad", ["2026-02-29", "2026-1-1", "20260102", "2026-10-09T00:00Z", 1781510400]
)
def test_date_validation(bad):
    with pytest.raises(ValidationError):
        studio.Project(goal="pay", region="HK", event_date=bad)


def test_hk_guide_and_missing_registry(monkeypatch):
    p = studio.Project(
        goal="pay", region="HK", event_date="2025-04-05", topics=["wages"]
    )
    meta = policy_review.check(p, [{"audit": {"rules": 1}}], date(2026, 12, 21))
    assert (
        meta["version"].startswith("HK-")
        and meta["manual"]
        and meta["rule_topics"] == 1
    )
    monkeypatch.setattr(
        policy_registry, "check_policy_freshness", lambda *args, **opts: {}
    )
    with TestClient(app) as client:
        res = client.post("/api/v3/worker/desk/project", json=p.model_dump())
    assert res.status_code == 200
    data = res.json()
    assert data["record"]["policy"]["state"] == "unavailable"
    assert data["record"]["policy"]["manual"]
    assert "2025-04-05" in str(data["reports"][0])
    assert "2025-04-05" not in str(data["branches"])
