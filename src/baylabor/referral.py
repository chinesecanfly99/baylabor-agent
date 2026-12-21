"""Category-only, worker-authorized referrals. No documents, private narratives or forwarding."""

import json
import sqlite3
import time
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import accounts, assurance
from . import institution as store
from .desk_topics import TOPICS

router = APIRouter(prefix="/api/v3/worker/desk")
Org = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{2,39}$")]
Ticket = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Overview(Command):
    op: Literal["overview"]
    region: Literal["PRC", "HK"]


class Send(Command):
    op: Literal["send"]
    id: Ticket
    org: Org
    region: Literal["PRC", "HK"]
    topics: list[str] = Field(max_length=3)
    flags: list[str] = Field(max_length=len(assurance.LABELS))
    consent: bool

    @model_validator(mode="after")
    def allowed(self):
        for values, allowed in [
            (self.topics, TOPICS[self.region]),
            (self.flags, assurance.LABELS),
        ]:
            if len(set(values)) != len(values) or not set(values) <= set(allowed):
                raise ValueError("invalid field")
        if not self.consent or not (self.topics or self.flags):
            raise ValueError("consent required")
        return self


class Update(Command):
    op: Literal["accept", "approve", "return", "withdraw"]
    id: Ticket
    org: Org
    revision: int = Field(ge=1, le=3)
    decision: Literal["", "originals", "dates", "assistance", "talk"] = ""

    @model_validator(mode="after")
    def reason(self):
        if self.op in ("approve", "return") and self.decision not in (
            ("originals", "dates") if self.op == "return" else ("assistance", "talk")
        ):
            raise ValueError("next step required")
        if self.op in ("accept", "withdraw") and self.decision:
            raise ValueError("unexpected decision")
        return self


class Stats(Command):
    op: Literal["stats"]
    org: Org


def recipients(db):
    return [
        x[0]
        for x in db.execute("""SELECT org FROM memberships WHERE role IN ('intake','review')
        GROUP BY org HAVING COUNT(DISTINCT role)=2 ORDER BY org""")
    ]


def overview(db, actor, region):
    rows = db.execute(
        """SELECT t.*, m.role FROM tickets t LEFT JOIN memberships m
        ON m.org=t.org AND m.actor=? WHERE t.region=? AND (t.owner=? OR
        (t.owner<>? AND ((m.role='intake' AND t.state='sent') OR
        (m.role='review' AND t.state='accepted' AND t.handler<>?))))
        ORDER BY (t.owner=?) DESC,t.created,t.id LIMIT 100""",
        (actor, region, actor, actor, actor, actor),
    )
    queue = []
    for row in rows:
        data = {
            k: row[k]
            for k in ("org", "id", "state", "revision", "decision", "region", "created")
        }
        data.update(
            topics=json.loads(row["topics"]),
            flags=json.loads(row["flags"]),
            access="owner" if row["owner"] == actor else row["role"],
        )
        queue.append(data)
    audits = [
        x[0]
        for x in db.execute(
            "SELECT org FROM memberships WHERE actor=? AND role='audit'", (actor,)
        )
    ]
    return {
        "member": actor,
        "recipients": [
            org for org in recipients(db) if not store.role_of(db, org, actor)
        ],
        "queue": queue,
        "audits": audits,
    }


def dispatch(db, actor, p):
    now = int(time.time())
    if p.op == "overview":
        return overview(db, actor, p.region)
    role = store.role_of(db, p.org, actor)
    if p.op == "stats":
        if role != "audit":
            raise HTTPException(403, "role")
        return {
            "days": 30,
            "events": dict(
                db.execute(
                    """SELECT action,count(*) FROM history
            WHERE org=? AND stamp>=? AND ticket<>'' GROUP BY action""",
                    (p.org, now - 30 * 86400),
                )
            ),
        }
    if p.op == "send":
        if p.org not in recipients(db) or role:
            raise HTTPException(403, "unavailable")
        if db.execute("SELECT 1 FROM history WHERE ticket=?", (p.id,)).fetchone():
            raise HTTPException(409, "duplicate")
        if (
            db.execute(
                "SELECT count(*) FROM history WHERE actor=? AND action='send' AND stamp>=?",
                (actor, now - 86400),
            ).fetchone()[0]
            >= 3
        ):
            raise HTTPException(429, "limit")
        db.execute(
            "INSERT INTO tickets VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                p.id,
                p.org,
                actor,
                now,
                p.region,
                json.dumps(p.topics),
                json.dumps(p.flags),
                "sent",
                "",
                "",
                1,
            ),
        )
    else:
        row = db.execute(
            "SELECT * FROM tickets WHERE org=? AND id=?", (p.org, p.id)
        ).fetchone()
        if not row:
            raise HTTPException(404, "unavailable")
        if p.op == "withdraw":
            permitted = row["owner"] == actor
        elif p.op == "accept":
            permitted = (
                role == "intake" and row["owner"] != actor and row["state"] == "sent"
            )
        else:
            permitted = (
                role == "review"
                and row["state"] == "accepted"
                and actor not in (row["handler"], row["owner"])
            )
        if not permitted:
            raise HTTPException(404, "unavailable")
        if row["revision"] != p.revision:
            raise HTTPException(409, "stale")
        if p.op == "withdraw":
            db.execute("DELETE FROM tickets WHERE id=?", (p.id,))
        else:
            state = {"accept": "accepted", "approve": "reviewed", "return": "returned"}[
                p.op
            ]
            db.execute(
                "UPDATE tickets SET state=?,handler=?,decision=?,revision=revision+1 WHERE id=?",
                (
                    state,
                    actor if p.op == "accept" else row["handler"],
                    p.decision,
                    p.id,
                ),
            )
    store.log(db, p.org, actor, p.op, p.id)
    return {"ok": True}


@router.post("/pilot")
def pilot(req: Request, p: Overview | Send | Update | Stats):
    if not store.enabled():
        raise HTTPException(404, "disabled")
    user = accounts.account(req)
    if not user:
        raise HTTPException(401, "login")
    if (
        not accounts.public_origin()
        or req.headers.get("origin") != accounts.public_origin()
        or req.headers.get("sec-fetch-site", "same-origin") != "same-origin"
        or req.headers.get("x-baylabor-pilot") != "1"
        or req.headers.get("x-baylabor-space") != user[:16]
    ):
        raise HTTPException(403, "origin")
    try:
        with store.ledger(True) as db:
            return dispatch(db, store.member(user), p)
    except (sqlite3.Error, OSError, ValueError):
        raise HTTPException(503, "retry") from None
