import pytest
from fastapi.testclient import TestClient

from baylabor import institution as store
from baylabor.api import app

actor = "1" * 64


@pytest.fixture
def pilot(tmp_path, monkeypatch):
    path = tmp_path / "pilot.db"
    monkeypatch.setenv("BAYLABOR_PILOT_DB", str(path))
    assert not store.enabled()
    store.initialize()
    with pytest.raises(FileExistsError):
        store.initialize()
    return path


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("BAYLABOR_PILOT_DB", raising=False)
    assert not store.enabled()
    monkeypatch.setenv("BAYLABOR_PILOT_DB", "local.db")
    assert not store.enabled()


def test_scoped_permissions_and_restore(pilot, monkeypatch):
    store.permission("alpha", actor, "intake")
    store.permission("beta", actor, "review")
    with pytest.raises(ValueError):
        store.permission("alpha", actor, "admin")
    dest = pilot.with_name("archive.db")
    restored = pilot.with_name("restore.db")
    store.snapshot(pilot, dest)
    store.permission("alpha", actor, "revoke")
    with store.ledger() as db:
        assert store.role_of(db, "alpha", actor) is None
        assert store.role_of(db, "beta", actor) == "review"
        assert db.execute("select count(*) from history").fetchone()[0] == 3
    with pytest.raises(FileExistsError):
        store.snapshot(dest, pilot)
    store.snapshot(dest, restored)
    monkeypatch.setenv("BAYLABOR_PILOT_DB", str(restored))
    with store.ledger() as db:
        assert store.role_of(db, "alpha", actor) == "intake"
        assert db.execute("select count(*) from history").fetchone()[0] == 2


def test_real_endpoint_metrics(pilot):
    with TestClient(app) as c:
        result = c.post(
            "/api/v3/worker/desk/project",
            json={"region": "HK", "goal": "private-metric-test"},
        )
        assert result.status_code == 200
    assert b"private-metric-test" not in pilot.read_bytes()
    assert store.metrics()["total"] == 1
    store.capture("failed", 13000)
    status = store.metrics()
    assert status["total"] == 2 and status["incomplete"] == 1
    assert "slow-p95" in status["alerts"] and "incomplete>=5%" in status["alerts"]
