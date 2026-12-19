"""Opt-in feedback labels only. Never train on user messages."""

from __future__ import annotations

import os
import re
import sqlite3
import time
from pathlib import Path

from .regional_knowledge import CITIES

LABELS = {
    "region": ("地区错了", "地區錯了", "wrong region", "按工作地和雇主所在地重做冲突测试"),
    "source": ("资料不相关", "資料不相關", "irrelevant source", "核对主题与引用材料的匹配条件"),
    "intent": ("理解错了", "理解錯了", "misunderstood", "补充改口、假设、他人陈述的对照题"),
    "math": ("算错了", "算錯了", "wrong amount", "复核计算输入、单位及互斥项目"),
    "repeat": ("重复追问", "重複追問", "asked twice", "增加多轮追问测试，检查已有事实是否被覆盖"),
}


def category(text):
    m = re.fullmatch(r"(?:反馈|反饋|feedback)\s*[:：]\s*(.{1,30})[。.]?", text.strip(), re.IGNORECASE)
    if m:
        return next((k for k, v in LABELS.items() if m[1].lower().rstrip("。.") in v[:3]), None)


def record(region, city, code):
    from . import operations

    if region not in ("PRC", "HK"):
        region = "UNSET"
    if region != "PRC" or city not in CITIES:
        city = "-"
    if code not in LABELS:
        raise ValueError("invalid label")
    operations.audit("aggregate", "case_feedback", f"{region}.{city}.{code}")


def path():
    return Path(os.getenv("BAYLABOR_OPS_DB") or ".baylabor/operations.sqlite3").resolve()


def available():
    return path().is_file()


def summary(region):
    if not available():
        return []
    db = sqlite3.connect(path().as_uri() + "?mode=ro", uri=True)
    try:
        if not db.execute("select 1 from sqlite_master where name='events'").fetchone():
            return []
        rows = db.execute(
            """SELECT result,COUNT(*) FROM events WHERE action='case_feedback' AND actor='aggregate'
                           AND stamp>=? GROUP BY result ORDER BY COUNT(*) DESC""",
            (int(time.time()) - 30 * 86400,),
        )
        result = []
        for item, count in rows:
            parts = item.split(".")
            if len(parts) != 3:
                continue
            scope, city, code = parts
            if region == scope and city in (*CITIES, "-") and code in LABELS:
                result.append(
                    {"region": scope, "city": city, "label": code, "count": count, "review": LABELS[code][3]}
                )
        return result
    finally:
        db.close()
