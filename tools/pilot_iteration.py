"""Triage aggregate feedback without sending cases or automatically promoting rules."""

import argparse
import json
import sys
from pathlib import Path


def compare(current, baseline, counts):
    if (
        not current.get("suite")
        or current["suite"] != baseline["suite"]
        or current["mode"] != baseline["mode"]
        or current["input"] != baseline["input"]
    ):
        raise ValueError("replay the same suite and mode before comparison")

    def index(report):
        rows = {row["id"]: row for row in report["rows"]}
        if (
            not rows
            or len(rows) != len(report["rows"])
            or set(rows) != set(range(1, report["cases"] + 1))
        ):
            raise ValueError("incomplete report")
        return rows

    prev, now = index(baseline), index(current)
    if set(prev) != set(now):
        raise ValueError("inconsistent rows")
    cases = []
    for i, row in now.items():
        area, label = row["region"], row["label"]
        if any(row[k] != prev[i][k] for k in ("region", "label", "turns")):
            raise ValueError("invalid label mapping")
        old, new = (set(map(tuple, v["failed"])) for v in (prev[i], row))
        n = counts.get((area, label), 0)
        if n or old or new:
            cases.append(
                {
                    "id": i,
                    "region": area,
                    "label": label,
                    "group_feedback": n,
                    "failed": sorted(new),
                    "regressed": sorted(new - old),
                    "fixed": sorted(old - new),
                }
            )
    cases.sort(
        key=lambda x: (
            not x["regressed"],
            not x["failed"],
            -x["group_feedback"],
            x["id"],
        )
    )
    missing = [
        {"region": a, "label": k, "count": n}
        for (a, k), n in counts.items()
        if n and not any(x["region"] == a and x["label"] == k for x in cases)
    ]
    return {
        "suite": current["suite"],
        "blocked": bool(missing) or any(x["failed"] for x in cases),
        "human_review_required": True,
        "uncovered": missing,
        "review_queue": cases,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("baseline", type=Path)
    p.add_argument("current", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--aggregate",
        action="store_true",
        help="read only consented categories in the configured local operations database",
    )
    args = p.parse_args()
    counts = {}
    if args.aggregate:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
        from baylabor import learning_signals as signals

        if not signals.available():
            p.error("no local feedback store")
        for region in ("PRC", "HK", "UNSET"):
            for row in signals.summary(region):
                key = region, row["label"]
                counts[key] = counts.get(key, 0) + row["count"]
    result = compare(
        *(json.loads(path.read_text("utf8")) for path in (args.current, args.baseline)),
        counts,
    )
    result["feedback"] = "aggregate" if args.aggregate else "not_read"
    args.output.write_text(json.dumps(result, indent=2), "utf8")
    return int(result["blocked"])


if __name__ == "__main__":
    sys.exit(main())
