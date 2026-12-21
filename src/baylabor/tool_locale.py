"""Localize generated work products only, after verification and before export."""

import re

from .case_record import FIELDS
from .tool_messages import MESSAGES

_TEMPLATES = [(key.split("{}"), pair) for key, pair in MESSAGES.items() if "{}" in key]
_CJK = re.compile(r"[\u3400-\u9fff]")
_NUMBER = re.compile(r"^((?:\d+\. )+)(.+)$")


def text(lang, value):
    """Match complete product messages. Unknown text (including quotations) passes through."""
    if lang == "zh-CN" or not isinstance(value, str) or not _CJK.search(value):
        return value
    idx = 1 if lang == "en" else 0
    if value in MESSAGES:
        return MESSAGES[value][idx]
    mismatch = "出现不同记录，请核对原件、版本与适用期间。"
    if mismatch in value and " · " not in value:
        field, _, quotes = value.partition(mismatch)
        match = re.fullmatch(r"(\S+?)(?:（参考月 (\d{4}-\d\d)）)? (HKD|CNY|USD)", field)
        if match and match[1] in FIELDS:
            field = " ".join(
                filter(None, (FIELDS[match[1]][idx + 1], match[2], match[3]))
            )
        else:
            field = MESSAGES.get(field, (field, field))[idx]
        return MESSAGES["{}" + mismatch][idx].format(field) + " " + quotes
    # Never translate an excerpt, even if it happens to be a product label.
    for prefix in ("前信 · ", "本次 · "):
        if value.startswith(prefix + "第 "):
            return MESSAGES[prefix + "{}"][idx].format(text(lang, value[len(prefix) :]))
    if value.startswith("第 ") and value.endswith("」") and " 行「" in value:
        number, quote = value[2:-1].split(" 行「", 1)
        if number.isdigit():
            return MESSAGES["第 {} 行「{}」"][idx].format(number, quote)
    if value.startswith("原文片段 · "):
        return MESSAGES["原文片段 · {}"][idx].format(value[len("原文片段 · ") :])
    if "\n" in value:
        return "\n".join(text(lang, part) for part in value.split("\n"))
    number = _NUMBER.match(value)
    if number:
        return number[1] + text(lang, number[2])
    # Literal separators, no regex backtracking on document contents.
    for parts, pair in _TEMPLATES:
        if " · " in value and not any(" · " in part for part in parts):
            continue
        if not value.startswith(parts[0]) or not value.endswith(parts[-1]):
            continue
        tail = value[len(parts[0]) :]
        args = []
        for sep in parts[1:-1]:
            field, found, tail = tail.partition(sep)
            if not found:
                break
            args.append(field)
        else:
            args.append(tail.removesuffix(parts[-1]))
            return pair[idx].format(
                *(MESSAGES[a][idx] if a in MESSAGES else a for a in args)
            )
    if " · " in value:
        parts = value.split(" · ")
        translated = []
        while parts:
            width = next(
                (
                    n
                    for n in (3, 2)
                    if len(parts) >= n and " · ".join(parts[:n]) in MESSAGES
                ),
                1,
            )
            translated.append(text(lang, " · ".join(parts[:width])))
            del parts[:width]
        return " · ".join(translated)
    return value


def _report(q, doc, pairs):
    lang = q.lang
    title = doc["title"]
    doc["title"] = text(lang, title)
    if title == "律师咨询准备单" and not q.summary:
        doc["summary"] = text(lang, doc["summary"])
    elif title == "工资核对与催付函" and q.employer:
        doc["summary"] = MESSAGES["致 {}"][int(lang == "en")].format(q.employer)
    elif title == "雇主核对报告":
        doc["summary"] = q.employer + " · " + text(lang, "请核实签约、用工及收款主体。")
    elif title not in ("办事复核单", "律师咨询准备单"):
        doc["summary"] = text(lang, doc["summary"])
    for i, part in enumerate(doc["sections"]):
        head = part["heading"]
        if title == "岗位定制简历" and i % 2 == 0:
            continue  # verbatim target role and CV text
        if title == "证据时间线" and i < len(q.evidence):
            if head.startswith("日期待核   /   "):
                part["heading"] = text(lang, "日期待核") + head[4:]
            continue
        if title != "岗位与薪资对照" or head not in {
            row[0] for row in doc["sheets"]["岗位对照"][1:]
        }:
            part["heading"] = text(lang, head)
        if head == "本人提供 · 尚待对照原件" and part["lines"] != ["尚未单列事实。"]:
            continue
        if head == "优先核对":
            part["lines"] = [
                pairs.get(line) or text(lang, line) for line in part["lines"]
            ]
            continue
        part["lines"] = [
            line
            if title == "工资核对与催付函" and line == q.summary
            else text(lang, line)
            for line in part["lines"]
        ]
        if title == "岗位与薪资对照" and lang == "en" and len(part["lines"]) == 2:
            part["lines"][1] = part["lines"][1].replace("、", ", ")
    for item in doc["links"]:
        if title == "岗位与薪资对照" and item["url"].startswith(
            "https://csboa2.csb.gov.hk/"
        ):
            continue
        item["title"] = text(lang, item["title"])
    # Sheet identifiers and numeric types are part of the calculation contract.
    for name, rows in doc["sheets"].items():
        for index, row in enumerate(rows):
            for col, cell in enumerate(row):
                if index and (
                    (name == "岗位对照" and col < 4)
                    or (name == "证据时间线" and col >= 2)
                    or (name == "来源核查" and col in (5, 7))
                ):
                    continue
                if name == "复核清单" and cell in pairs:
                    row[col] = pairs[cell]
                else:
                    row[col] = text(lang, cell)


def present(q, reports, result=None):
    lang = q.lang
    if lang == "zh-CN":
        return
    if result is None:
        for doc in reports:
            _report(q, doc, {})
        return
    result["needs_evidence"] = any(
        re.search("目录|材料|原件|日期与|不同记录", line) for line in result["gaps"]
    )
    follow = result["followup"]
    pairs = {}
    for issue in follow["issues"]:
        before = issue["detail"] + " " + issue["question"]
        for key in ("detail", "question", "request", "label"):
            issue[key] = text(lang, issue[key])
        for item in issue["options"]:
            item["label"] = text(lang, item["label"])
        pairs[before] = issue["detail"] + " " + issue["question"]
    for doc in reports:
        _report(q, doc, pairs)
    result["gaps"] = [pairs.get(x) or text(lang, x) for x in result["gaps"]]
    if "outgoing" in follow:
        follow["outgoing"] = text(lang, follow["outgoing"])
    for row in follow.get("correspondence", []):
        for key in ("title", "note", "request", "ask", "old", "source"):
            if key in row:
                row[key] = text(lang, row[key])
    for branch in result["branches"]:
        branch["rows"] = [
            dict(row, title=text(lang, row["title"])) for row in branch["rows"]
        ]
