"""Compare redacted lines. A text change is not a finding of illegality."""

import re
from difflib import SequenceMatcher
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
    "pay": r"工[资資]|月薪|年薪|薪酬|[0-9]+薪|薪金|salary|wages?",
    "probation": r"试用|試用|probation",
    "hours": r"休息|双休|單休|单休|雙休|工时|工時|加班|小时|小時|overtime|working hours",
    "location": r"工作地|调岗|調職|远程|遠程|办公地|remote|work location",
    "benefit": r"补助|補助|津贴|津貼|福利|补贴|補貼|年假|allowance|benefit|insurance",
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
        # Show the lines side by side. Do not infer a conflict from differing wording.
        for k, pat in FIELDS.items():

            def first(lines, pattern=pat):
                return next(
                    (
                        _ref(lines, i, i + 1)
                        for i, s in enumerate(lines)
                        if re.search(pattern, s, re.IGNORECASE)
                    ),
                    None,
                )

            x, y = first(left), first(right)
            if x or y:
                changes.append({"op": "check", "fields": [k], "before": x, "after": y})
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
                and type(ref["start"]) is int
                and type(ref["end"]) is int
                and 1 <= ref["start"] <= ref["end"] <= len(source)
                and (not ref["partial"] or result["partial"])
                and ref == _ref(source, ref["start"] - 1, ref["end"])
            ):
                raise ValueError("unverified excerpt")
    return result
