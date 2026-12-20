"""Audit visible, approved sources. Never count headlines or indices as checked evidence."""

from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from .service_reports import block, link

KINDS = {
    "law": "法规",
    "guide": "官方指引",
    "case": "案例",
    "award": "裁决",
    "example": "案例线索",
    "headline": "动态",
    "other": "其他",
}
STATES = {
    "match": "正文命中",
    "title": "仅标题",
    "library": "本地索引",
    "unchecked": "未找到关键词",
    "unavailable": "页面未读到",
}
REASONS = {
    "slow": "原站响应较慢",
    "unavailable": "原站未读到",
    "unmatched": "原站未命中",
}
ACTIONS = {
    "local": "本次仅查索引。可直接打开原文，或勾选联网后重查。",
    "none": "缺少相关正文。请到主管部门官网核对原文及适用时间。",
    "example": "只有案例等线索。先补查法规或官方指引，再判断与本人的关系。",
    "rule": "查到法规或指引。先核对适用日期及条件，尚无跨站案例对照。",
    "paired": "已找到不同站点的法规或指引与案例线索。请核对条文版本和关键事实是否一致。",
}


def checked_at(value):
    if not value or not isinstance(value, str):
        return ""
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return ""
    if stamp.tzinfo is None:
        return stamp.date().isoformat() if len(value) == 10 else ""
    return stamp.astimezone(timezone(timedelta(hours=8))).strftime(
        "%Y-%m-%d %H:%M UTC+8"
    )


def classify(rows, online):
    rules, examples = set(), set()
    counts = {"rules": 0, "examples": 0, "missed": 0, "alternate": 0, "recovered": 0}
    for row in rows:
        if row.get("via"):
            counts["alternate"] += 1
            if row["state"] == "match":
                counts["recovered"] += 1
        if row["state"] in ("unchecked", "unavailable"):
            counts["missed"] += 1
        if row["state"] != "match" or not online:
            continue
        host = urlsplit(row["url"]).netloc
        if row["kind"] in ("law", "guide"):
            counts["rules"] += 1
            rules.add(host)
        elif row["kind"] in ("case", "award", "example"):
            counts["examples"] += 1
            examples.add(host)
    level = "local" if not online else "none"
    if rules:
        level = "paired" if any(a != b for a in rules for b in examples) else "rule"
    elif examples:
        level = "example"
    return dict(counts, level=level)


def include(report, label, branch, status):
    audit = branch["audit"]
    lines = [ACTIONS[audit["level"]]]
    if audit["alternate"]:
        lines.append(
            f"补查 {audit['alternate']} 页，命中 {audit['recovered']} 页。原来源状态单列。"
        )
    sheet = report["sheets"].setdefault(
        "来源核查",
        [
            [
                "主题",
                "来源",
                "类型",
                "读取结果",
                "日期或时间",
                "依据",
                "补查原因",
                "原文链接",
            ]
        ],
    )
    for row in branch["rows"]:
        title = row["title"]
        kind = KINDS[row["kind"]]
        state = STATES[row["state"]]
        via = REASONS.get(row["via"], "")
        if via:
            state = "补查 · " + state
        lines.append(
            " · ".join(
                filter(None, (kind, state, title, via, row["at"], row["excerpt"]))
            )
        )
        link(report, title, row["url"])
        sheet.append(
            [label, title, kind, state, row["at"], row["excerpt"], via, row["url"]]
        )
    if not branch["rows"]:
        sheet.append([label, "未找到可列来源", "", "待查", "", "", "", ""])
    block(report, label + " · " + status, *lines)
