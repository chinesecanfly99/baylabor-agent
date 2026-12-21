"""Single-instance, opt-in pilot ledger. The database belongs outside the web root."""

import hashlib
import math
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ROLES = ("intake", "review", "audit")
SCHEMA = """
CREATE TABLE IF NOT EXISTS memberships(
    org TEXT, actor TEXT, role TEXT NOT NULL, PRIMARY KEY(org,actor));
CREATE TABLE IF NOT EXISTS history(
    id INTEGER PRIMARY KEY, stamp INTEGER, org TEXT, actor TEXT, action TEXT, ticket TEXT);
CREATE INDEX IF NOT EXISTS by_org ON history(org,stamp);
CREATE TABLE IF NOT EXISTS runtime(
    day INTEGER, status TEXT, upper_ms INTEGER, runs INTEGER,
    PRIMARY KEY(day,status,upper_ms));
CREATE TABLE IF NOT EXISTS tickets(
    id TEXT PRIMARY KEY, org TEXT, owner TEXT, created INTEGER, region TEXT,
    topics TEXT, flags TEXT, state TEXT, handler TEXT, decision TEXT, revision INTEGER);
CREATE INDEX IF NOT EXISTS queue ON tickets(org,state,created);
CREATE INDEX IF NOT EXISTS own ON tickets(owner,created);
"""


def member(account):
    return hashlib.sha256(("baylabor-referral-v1/" + account).encode()).hexdigest()


def location():
    name = os.getenv("BAYLABOR_PILOT_DB", "")
    p = Path(name)
    if not name or not p.is_absolute() or p.is_symlink():
        raise ValueError("absolute pilot database path required")
    return p.resolve()


def provision(path):
    if not path.is_absolute() or path.is_symlink():
        raise ValueError("unsafe destination")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.touch(exist_ok=False, mode=0o600)


def initialize():
    path = location()
    provision(path)
    with ledger() as db:
        db.executescript(SCHEMA)
        db.execute("PRAGMA application_id=1112297521")


def enabled():
    try:
        return location().is_file()
    except (ValueError, OSError):
        return False


@contextmanager
def ledger(write=False):
    db = sqlite3.connect(
        location().as_uri() + "?mode=rw", uri=True, isolation_level=None, timeout=0.5
    )
    db.row_factory = sqlite3.Row
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if write:
            now = int(time.time())
            db.execute("DELETE FROM history WHERE stamp<?", (now - 90 * 86400,))
            db.execute("DELETE FROM tickets WHERE created<?", (now - 30 * 86400,))
        yield db
        db.commit()
    finally:
        db.close()


def log(db, org, actor, action, ticket=""):
    db.execute(
        "INSERT INTO history(stamp,org,actor,action,ticket) VALUES (?,?,?,?,?)",
        (int(time.time()), org, actor, action, ticket),
    )


def role_of(db, org, actor):
    row = db.execute(
        "SELECT role FROM memberships WHERE org=? AND actor=?", (org, actor)
    ).fetchone()
    return row[0] if row else None


def permission(org, actor, role):
    if (
        not re.fullmatch(r"[a-z][a-z0-9-]{2,39}", org)
        or not re.fullmatch("[a-f0-9]{64}", actor)
        or role not in (*ROLES, "revoke")
    ):
        raise ValueError("invalid grant")
    with ledger(True) as db:
        db.execute("DELETE FROM memberships WHERE org=? AND actor=?", (org, actor))
        if role != "revoke":
            db.execute("INSERT INTO memberships VALUES(?,?,?)", (org, actor, role))
        log(db, org, actor, role)


def capture(status, ms):
    if status not in ("ready", "partial", "failed", "degraded"):
        raise ValueError("unknown metric")
    today = int(time.time()) // 86400
    bucket = next(
        (x for x in (250, 500, 1000, 2000, 4000, 8000, 12000, 19000) if ms <= x), 20000
    )
    with ledger(True) as db:
        db.execute("DELETE FROM runtime WHERE day<?", (today - 29,))
        db.execute(
            """INSERT INTO runtime VALUES(?,?,?,1) ON CONFLICT(day,status,upper_ms)
                   DO UPDATE SET runs=runs+1""",
            (today, status, bucket),
        )


def metrics():
    total = unsuccessful = degraded = 0
    with ledger() as db:
        rows = db.execute(
            "SELECT * FROM runtime WHERE day>=? ORDER BY upper_ms",
            (int(time.time()) // 86400 - 29,),
        ).fetchall()
    total = sum(row["runs"] for row in rows)
    unsuccessful = sum(
        row["runs"] for row in rows if row["status"] in ("partial", "failed")
    )
    degraded = sum(row["runs"] for row in rows if row["status"] == "degraded")
    threshold = math.ceil(0.95 * total)
    p95 = None
    for row in rows:
        threshold -= row["runs"]
        if threshold <= 0:
            p95 = row["upper_ms"]
            break
    alerts = []
    if total and unsuccessful / total >= 0.05:
        alerts.append("incomplete>=5%")
    if total and degraded / total >= 0.1:
        alerts.append("degraded>=10%")
    if p95 and p95 > 8000:
        alerts.append("slow-p95")
    return {
        "days": 30,
        "total": total,
        "incomplete": unsuccessful,
        "degraded": degraded,
        "p95_bucket_ms": p95,
        "alerts": alerts,
    }


def snapshot(source, destination):
    """Never replace a live file. Restore into an empty location and inspect before switching."""
    src = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        if src.execute("PRAGMA application_id").fetchone()[0] != 1112297521:
            raise ValueError("not a pilot ledger")
        provision(destination)
        dst = sqlite3.connect(destination)
        try:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("damaged copy")
        finally:
            dst.close()
    finally:
        src.close()
