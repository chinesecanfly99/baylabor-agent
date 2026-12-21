"""Compare redacted lines. A text change is not a finding of illegality."""

import re
from difflib import SequenceMatcher
from itertools import zip_longest
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Comparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["contract", "offer"]
    before: str = Field(min_length=1, max_length=12000)
    after: str = Field(min_length=1, max_length=12000)


FIELDS = {
    "party": r"\[CORP_\d+\]|有限公司|雇主|僱主|甲方|签约主体|employer|limited\b",
    "role": r"岗位|职位|職位|职务|经理|工程师|工程師|manager|engineer|job title|position|role\b",
    "pay": r"工[资資]|月薪|年薪|薪酬|[0-9]+薪|薪金|底薪|基本薪|奖金|獎金|年[终終]|提成|佣金|绩效|績效|[折減减]薪|salary|wages?|base pay|bonus|commission|pay cut",
    "probation": r"试用|試用|probation",
    "hours": r"休息|双休|單休|单休|雙休|工时|工時|加班|小时|小時|overtime|working hours",
    "location": r"工作地|调岗|調職|远程|遠程|办公地|remote|work location",
    "benefit": r"补助|補助|津贴|津貼|福利|补贴|補貼|年假|社保|公[积積]金|年休|年[度]?[有]?薪假|annual leave|paid leave|MPF|allowance|benefit|insurance",
    "limits": r"违约金|違約金|竞业|競業|竞争限制|non.?compete|liquidated damages",
}


def _ref(lines, start, end):
    if start == end:
        return None
    # Keep page size bounded. Report truncation explicitly, retain original line numbers.
    value = "\n".join(lines[start:end])
    return {
        "start": start + 1,
        "end": end,
        "text": value[:300],
        "partial": len(value) > 300,
    }


def compare(task: Comparison):
    left, right = task.before.splitlines(), task.after.splitlines()
    if not task.before.strip() or not task.after.strip():
        raise ValueError("two versions required")
    changes = []
    if task.kind == "contract":
        for op, i, j, a, b in SequenceMatcher(
            None, left, right, autojunk=True
        ).get_opcodes():
            if op == "equal":
                continue
            raw = "\n".join(left[i:j] + right[a:b])
            fields = [
                k for k, pat in FIELDS.items() if re.search(pat, raw, re.IGNORECASE)
            ]
            changes.append(
                {
                    "op": op,
                    "fields": fields,
                    "before": _ref(left, i, j),
                    "after": _ref(right, a, b),
                }
            )
            if len(changes) > 40:
                break
    else:
        # Take one match per topic before taking the next. A long salary section
        # must not crowd out the employer, restrictions or other conditions.
        topics = {}
        for key, pattern in FIELDS.items():
            matcher = re.compile(pattern, re.IGNORECASE)
            matches = [
                [i for i, line in enumerate(lines) if matcher.search(line)][:41]
                for lines in (left, right)
            ]
            topics[key] = list(zip_longest(*matches))
        for index in range(max(map(len, topics.values()))):
            for key, pairs in topics.items():
                if index < len(pairs):
                    x, y = pairs[index]
                    changes.append(
                        {
                            "op": "check",
                            "fields": [key],
                            "before": _ref(left, x, x + 1) if x is not None else None,
                            "after": _ref(right, y, y + 1) if y is not None else None,
                        }
                    )
            if len(changes) > 40:
                break
    return {
        "kind": task.kind,
        "partial": len(changes) > 40
        or any(
            side and side["partial"]
            for row in changes
            for side in (row["before"], row["after"])
        ),
        "changes": changes[:40],
    }


def verify(task, result):
    if (
        not isinstance(result, dict)
        or set(result) != {"kind", "partial", "changes"}
        or type(result.get("partial")) is not bool
        or result.get("kind") != task.kind
        or not isinstance(result.get("changes"), list)
        or len(result["changes"]) > 40
    ):
        raise ValueError("shape")
    if (
        task.kind == "contract"
        and not result["changes"]
        and task.before.splitlines() != task.after.splitlines()
    ):
        raise ValueError("missing comparison")
    lines = {k: getattr(task, k).splitlines() for k in ("before", "after")}
    for row in result["changes"]:
        if (
            not isinstance(row, dict)
            or set(row) != {"op", "fields", "before", "after"}
            or row["op"] not in {"replace", "insert", "delete", "check"}
            or not isinstance(row["fields"], list)
            or not set(row["fields"]) <= FIELDS.keys()
            or not (row["before"] or row["after"])
        ):
            raise ValueError("operation")
        for k, source in lines.items():
            ref = row[k]
            if ref is not None and not (
                isinstance(ref, dict)
                and set(ref) == {"start", "end", "text", "partial"}
                and type(ref["partial"]) is bool
                and type(ref["start"]) is int
                and type(ref["end"]) is int
                and 1 <= ref["start"] <= ref["end"] <= len(source)
                and (not ref["partial"] or result["partial"])
                and ref == _ref(source, ref["start"] - 1, ref["end"])
            ):
                raise ValueError("unverified excerpt")
    # Valid excerpts alone do not prove coverage. Check operations, topics,
    # omissions and truncation against the original bounded request as well.
    if result != compare(task):
        raise ValueError("comparison coverage")
    return result
