"""Aggregate user-exported work timings locally. No network, raw text, model or training writes."""

import argparse
import json
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path

TOOLS = {
    "prepare_consultation",
    "build_timeline",
    "reconcile_pay",
    "payment_letter",
    "office_directory",
    "independent_review",
    "compare_replies",
}
TOPICS = {
    "dismissal",
    "notice",
    "severance",
    "offset",
    "maternity",
    "continuous",
    "leave",
    "contract",
    "relationship",
    "social",
    "protected",
    "noncompete",
    "wages",
    "bonus",
    "overtime",
}
STATES = {
    "ok",
    "review",
    "failed",
    "partial",
    "fallback",
    "multi",
    "match",
    "title",
    "library",
    "empty",
}


def validate(data):
    if not isinstance(data, dict) or set(data) != {
        "schema",
        "mode",
        "elapsed_ms",
        "steps",
    }:
        return False
    if (
        data["schema"] != 1
        or data["mode"] != "rules"
        or type(data["elapsed_ms"]) is not int
        or not 0 <= data["elapsed_ms"] <= 120000
    ):
        return False
    steps = data["steps"]
    if not isinstance(steps, list) or not 1 <= len(steps) <= 12:
        return False
    for row in steps:
        if not isinstance(row, dict) or set(row) != {"name", "state", "ms"}:
            return False
        if (
            not isinstance(row["name"], str)
            or not isinstance(row["state"], str)
            or type(row["ms"]) is not int
            or not 0 <= row["ms"] <= 120000
        ):
            return False
        source = row["name"].startswith("sources/") and row["name"][8:] in TOPICS
        if not source and row["name"] not in TOOLS or row["state"] not in STATES:
            return False
    return steps[-1]["name"] == "independent_review"


def aggregate(paths):
    counts = Counter()
    issues = Counter()
    times = defaultdict(list)
    for path in paths:
        try:
            if path.stat().st_size > 16384:
                raise ValueError
            data = json.loads(path.read_text(encoding="utf8"))
            if not validate(data):
                raise ValueError
        except (ValueError, OSError, RecursionError):
            counts["rejected"] += 1
            continue
        counts["accepted"] += 1
        times["overall"].append(data["elapsed_ms"])
        for row in data["steps"]:
            name, state = row["name"], row["state"]
            times[name].append(row["ms"])
            if state in ("failed", "fallback", "empty", "title", "partial"):
                issues[name + " / " + state] += 1
            if state == "review":
                counts["needs_review"] += 1
            if state == "library":
                counts["index_only"] += 1
    percentiles = {
        key: sorted(seq)[ceil(0.95 * len(seq)) - 1] for key, seq in times.items()
    }
    return {
        "counts": dict(counts),
        "p95_ms": percentiles,
        "investigate": dict(issues.most_common()),
        "slow_steps": [
            key for key, ms in percentiles.items() if key != "overall" and ms > 3000
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    print(json.dumps(aggregate(parser.parse_args().files), indent=2))
