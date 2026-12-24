"""Single-instance usage ledger. No prompts, responses, documents, raw identities or secrets."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock

from pydantic import BaseModel, ConfigDict, Field

owner = ContextVar("owner", default="local")
network = ContextVar("network", default="local")
feature = ContextVar("feature", default="legacy")
moderation_cap = ContextVar("moderation_cap", default=0)
CST = timezone(timedelta(hours=8))
_ready = set()
_init = Lock()


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    enabled: bool = True
    daily: int = Field(2000, ge=0, le=100000)
    per_user: int = Field(200, ge=0, le=10000)
    sponsor: bool = True
    # Optional overrides are tied to the active provider by the server.
    fast: str = Field("", max_length=96, pattern=r"^[A-Za-z0-9._:/-]*$")
    flagship: str = Field("", max_length=96, pattern=r"^[A-Za-z0-9._:/-]*$")


def db_path():
    return Path(os.getenv("BAYLABOR_OPS_DB") or ".baylabor/operations.sqlite3").resolve()


@contextmanager
def ledger(write=False):
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(path, timeout=1.0, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        with _init:
            ver = db.execute("PRAGMA user_version").fetchone()[0]
            if path not in _ready or ver < 2:
                db.executescript("""
                CREATE TABLE IF NOT EXISTS config(id INTEGER PRIMARY KEY, provider TEXT, settings TEXT);
                CREATE TABLE IF NOT EXISTS interest(day INTEGER, kind TEXT, visits INTEGER, PRIMARY KEY(day,kind));
                CREATE TABLE IF NOT EXISTS events(
                    id INTEGER PRIMARY KEY, stamp INTEGER, actor TEXT, action TEXT, result TEXT, detail TEXT);
                CREATE TABLE IF NOT EXISTS calls(
                    id INTEGER PRIMARY KEY, stamp INTEGER, actor TEXT, net TEXT, feature TEXT, tier TEXT,
                    provider TEXT, model TEXT, result TEXT, ms INTEGER, input INTEGER, output INTEGER, cost REAL);
                CREATE INDEX IF NOT EXISTS call_day ON calls(stamp);
                CREATE TABLE IF NOT EXISTS bandit_arms(
                    context TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, tier TEXT NOT NULL,
                    alpha REAL NOT NULL, beta REAL NOT NULL, total_pulls INTEGER NOT NULL,
                    avg_ms REAL NOT NULL, recent_failures INTEGER NOT NULL, updated_at INTEGER NOT NULL,
                    PRIMARY KEY(context, provider, model, tier));
                PRAGMA user_version=2;
                """)
                _ready.add(path)
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        if write:
            cutoff = int(time.time()) - 30 * 86400
            db.execute("DELETE FROM interest WHERE day<?", (cutoff,))
            db.execute("DELETE FROM events WHERE stamp<?", (cutoff,))
            db.execute("DELETE FROM calls WHERE stamp<?", (cutoff,))
        yield db
        db.commit()
    finally:
        db.close()


def _event(db, actor, action, result, detail=""):
    db.execute("INSERT INTO events VALUES(NULL,?,?,?,?,?)",
               (int(time.time()), actor, action, str(result), detail))


def audit(actor, action, result):
    with ledger(True) as db:
        _event(db, actor, action, result)


def limits(db, provider):
    row = db.execute("SELECT * FROM config WHERE id=1").fetchone()
    cfg = Limits.model_validate_json(row["settings"]) if row else Limits()
    if row and row["provider"] != provider:
        cfg.fast = cfg.flagship = ""
    return cfg


def configure(new, provider, actor):
    with ledger(True) as db:
        old = limits(db, provider).model_dump()
        changed = {k: [old[k], v] for k, v in new.model_dump().items() if old[k] != v}
        db.execute("REPLACE INTO config VALUES(1,?,?)", (provider, new.model_dump_json()))
        _event(db, actor, "update_limits_models", "saved", json.dumps(changed, ensure_ascii=False))


def midnight():
    return int(datetime.now(CST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def reserve(cfg, tier):
    """Serialize the decision and debit before I/O. Even failed requests spend an attempt."""
    with ledger(True) as db:
        policy = limits(db, cfg["provider"])
        if not policy.enabled:
            return None, "disabled"
        total, personal, subnet = db.execute(
            "SELECT count(*),sum(actor=?),sum(net=?) FROM calls WHERE stamp>=?",
            (owner.get(), network.get(), midnight())).fetchone()
        reason = ("site_limit" if total >= policy.daily else
                  "user_limit" if (personal or 0) >= policy.per_user else
                  "network_limit" if (subnet or 0) >= policy.per_user * 3 else None)
        if not reason and feature.get() == "moderation":
            used = db.execute("SELECT count(*) FROM calls WHERE stamp>=? AND feature='moderation'",
                              (midnight(),)).fetchone()[0]
            if used >= moderation_cap.get():
                reason = "moderation_limit"
        if reason:
            _event(db, "visitor", feature.get(), reason)
            return None, reason
        if not cfg.get("personal") and feature.get() != "moderation":
            cfg["model"] = getattr(policy, tier) or cfg["model"]
        # User-defined deployment names can contain private project identifiers.
        model_log = "custom" if cfg.get("personal") and cfg.get("custom") else cfg["model"]
        row = db.execute("INSERT INTO calls VALUES(NULL,?,?,?,?,?,?,?,'pending',NULL,NULL,NULL,NULL)",
                         (int(time.time()), owner.get(), network.get(), feature.get(), tier,
                          ("personal:" if cfg.get("personal") else "") + cfg["provider"], model_log))
        return row.lastrowid, ""


def finish(call_id, cfg, result, started, usage):
    elapsed = round((time.monotonic() - started) * 1000)
    counts = [usage.get(k) for k in ("prompt_tokens", "completion_tokens")]
    inp, out = [v if type(v) is int and 0 <= v <= 10**9 else None for v in counts]
    # Conservative estimate at published peak, non-cached CNY per million tokens (2026-12-17).
    prices = {"deepseek-flash": (2, 8), "deepseek-v4-pro": (9, 27)}
    rate = prices.get(cfg["model"]) if cfg["provider"] == "deepseek" and not cfg.get("personal") else None
    cost = None if not rate or None in (inp, out) else (rate[0]*inp + rate[1]*out)/1_000_000
    with ledger(True) as db:
        db.execute("UPDATE calls SET result=?,ms=?,input=?,output=?,cost=? WHERE id=?",
                   (result, elapsed, inp, out, cost, call_id))


def overview(provider):
    with ledger() as db:
        policy = limits(db, provider)
        interest = dict(db.execute("SELECT kind,visits FROM interest WHERE day=?", (midnight(),)))
        totals = db.execute("""SELECT count(*) AS calls, sum(result='ok') AS ok,
            sum(result NOT IN ('ok','pending')) AS errors, round(avg(ms)) AS avg_ms,
            sum(input) AS input, sum(output) AS output, sum(cost) AS cost, count(cost) AS priced
            FROM calls WHERE stamp>=?""", (midnight(),)).fetchone()
        logs = db.execute("""SELECT stamp,feature,tier,model,result,ms,input,output,cost
                              FROM calls ORDER BY id DESC LIMIT 60""").fetchall()
        events = db.execute("SELECT stamp,actor,action,result,detail FROM events ORDER BY id DESC LIMIT 60").fetchall()
    return {"policy": policy.model_dump(), "totals": dict(totals), "interest": interest,
            "calls": [dict(r) for r in logs], "events": [dict(r) for r in events]}
