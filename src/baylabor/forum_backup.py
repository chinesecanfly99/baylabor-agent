"""Small, authenticated forum snapshots for transferring a pilot between empty instances."""
import base64
import hashlib
import json
import os
import secrets
import sqlite3

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from . import operations as ops

TABLES = ("community", "chosen_replies", "points", "unlocks", "simulation",
          "forum_checks", "forum_flags", "forum_mutes", "forum_policy")
VERSION = b"baylabor/forum/snapshot/v1"
LIMIT = 8 * 1024 * 1024


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    archive: str = Field(max_length=LIMIT)


def available():
    return len(os.getenv("BAYLABOR_FORUM_BACKUP_KEY", "").strip()) >= 32


def cipher():
    if not available():
        raise HTTPException(409, "请先配置独立的备份密钥")
    key = os.environ["BAYLABOR_FORUM_BACKUP_KEY"].strip().encode()
    return AESGCM(hashlib.sha256(VERSION + b"\x00" + key).digest())


def archive(db):
    box = cipher()
    # Never back up login state, application secrets or model requests.
    entries = {name:[tuple(row) for row in db.execute(f"SELECT * FROM {name} ORDER BY rowid")]
               for name in TABLES}
    entries["audit"] = [tuple(row) for row in db.execute(
        """SELECT stamp,actor,action,result,detail FROM events WHERE action GLOB 'story_*'
           OR action GLOB 'forum_*' OR action='simulated_payout' ORDER BY id""")]
    raw = json.dumps(entries, ensure_ascii=False, separators=(",", ":")).encode()
    if len(raw)+28 > LIMIT*3//4:
        raise HTTPException(413, "已超过小型备份容量，请使用数据库备份")
    nonce = secrets.token_bytes(12)
    payload = nonce + box.encrypt(nonce, raw, VERSION)
    ops._event(db,"admin","forum_export","ok",str(len(entries["community"])))
    return {"archive":base64.b64encode(payload).decode("ascii")}


def restore(db, snapshot):
    box = cipher()
    if any(db.execute(f"SELECT 1 FROM {name} LIMIT 1").fetchone() for name in TABLES):
        raise HTTPException(409, "仅可恢复到空论坛，现有内容或设置不会被覆盖")
    try:
        data = base64.b64decode(snapshot.archive, validate=True)
        entries = json.loads(box.decrypt(data[:12], data[12:], VERSION))
        if set(entries) != set(TABLES) | {"audit"}:
            raise ValueError
        for name in TABLES:
            marks = ",".join("?" for _ in db.execute(f"PRAGMA table_info({name})"))
            db.executemany(f"INSERT INTO {name} VALUES({marks})", entries[name])
        db.executemany("INSERT INTO events VALUES(NULL,?,?,?,?,?)", entries["audit"])
    except (ValueError, TypeError, InvalidTag, sqlite3.Error) as exc:
        # An exception rolls back the enclosing write transaction, including partial inserts.
        raise HTTPException(422, "备份文件无效、版本不匹配或备份密钥不同") from exc
    count = len(entries["community"])
    ops._event(db,"admin","forum_import","ok",str(count))
    return {"posts":count}
