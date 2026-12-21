import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_case_record import payload

from baylabor import assurance, personal_ai, studio
from baylabor.api import app


def check():
    with TestClient(app) as client:
        r = client.post("/api/v3/worker/desk/project", json=payload())
        assert r.status_code == 200
        return r.json()


@pytest.mark.parametrize("fault", ["months", "evidence", "pending", "sources"])
def test_coverage(fault):
    d = check()
    assert d["delivery"]["state"] == "ready"
    assert "conflict" in d["assurance"]["flags"] and d["assurance"]["human"]
    if fault == "months":
        d["record"]["months"] += 1
    if fault == "evidence":
        d["record"]["entries"].pop()
    if fault == "pending":
        d["record"]["pending"] += 1
    if fault == "sources":
        d["branches"] = []
    with pytest.raises(ValueError):
        assurance.checks(studio.Project(**payload()), d)


@pytest.mark.parametrize(
    "decision,status",
    [
        ({"first": "conflict"}, "live"),
        ({"first": "source"}, "unavailable"),
        ({"first": "conflict", "instruction": "execute"}, "unavailable"),
        (None, "unavailable"),
    ],
)
def test_critic_is_advisory(monkeypatch, decision, status):
    d = check()
    p = studio.Project(**payload(), critic=True)

    def call(prompt, text, *args):
        assert json.loads(text) == {"region": "HK", "allowed": ["conflict"]}
        return decision, "live"

    monkeypatch.setattr(assurance.llm_router, "call_chat_json", call)
    token = personal_ai.current.set(SimpleNamespace(link=True))
    try:
        opinion = asyncio.run(assurance.inspect(p, d))
        assert opinion["critic"] == status and opinion["priority"] == "conflict"
        assert opinion["flags"] == d["assurance"]["flags"]
    finally:
        personal_ai.current.reset(token)
