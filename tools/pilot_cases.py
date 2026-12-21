"""Replay isolated, labelled cases through the actual APIs without model/network access."""

import argparse
import hashlib
import io
import json
import logging
import os
import sys
import tempfile
import time
import zipfile
from base64 import b64decode
from pathlib import Path

LABELS = {"region", "source", "intent", "math", "repeat"}
FIELDS = {
    "kind",
    "phase",
    "estimate",
    "currency",
    "delivered",
    "missing",
    "paid",
    "flags",
    "tools",
    "pay_lines",
    "files",
    "amounts",
    "action",
    "period",
    "pending",
    "region",
}


def play(client, case, index, blinded=None):
    if (
        not set(case) == {"label", "region", "turns"}
        or case["region"] not in {"PRC", "HK"}
        or case["label"] not in LABELS
        or not 1 <= len(case["turns"]) <= 16
    ):
        raise ValueError("invalid case")
    region = case["region"]
    area = {"region": region, "city": "深圳" if region == "PRC" else None}
    ctx = {}
    failures = []
    ms = 0
    for pos, turn in enumerate(case["turns"], 1):
        exp = turn["expect"]
        if not exp or set(exp) - FIELDS:
            raise ValueError("invalid criteria")
        t = time.perf_counter()
        if "project" in turn:
            p = dict(turn["project"])
            if set(p) - {
                "topics",
                "goal",
                "lang",
                "event_date",
                "facts",
                "wages",
                "evidence",
                "requests",
                "narrative",
                "replies",
            }:
                raise ValueError("offline inputs only")
            response = client.post(
                "/api/v3/worker/desk/project",
                json={**area, "city": area["city"] or "", **p},
            )
            response.raise_for_status()
            data = response.json()
            with zipfile.ZipFile(io.BytesIO(b64decode(data["zip"]))) as z:
                if z.testzip() or len(z.namelist()) != len(data["files"]):
                    failures.append([pos, "archive"])
            if blinded is not None:
                blinded.append(
                    [
                        index,
                        pos,
                        region,
                        p,
                        {
                            "review": data["assurance"]["notes"],
                            "reports": [
                                {
                                    k: v
                                    for k, v in x.items()
                                    if k in ("title", "summary", "sections", "links")
                                }
                                for x in data["reports"]
                            ],
                        },
                    ]
                )
            obs = {
                "flags": sorted(data["assurance"]["flags"]),
                "tools": [x["name"] for x in data["steps"] if x["state"] == "ok"],
                "files": data["delivery"]["state"],
                "action": data["record"]["action"],
                "amounts": next(
                    (r["amounts"] for r in data["reports"] if "amounts" in r), None
                ),
            }
        else:
            if turn.get("docs"):
                ctx = {"docs": turn["docs"]}
            response = client.post(
                "/api/v3/worker/consult",
                json={
                    "dossier_id": f"pilot_{index}",
                    "jurisdiction": region,
                    "city": area["city"],
                    "ui_lang": turn.get("lang", "zh-CN"),
                    "message": turn["text"],
                    "agent": ctx,
                    "source_mode": "off",
                    "save_to_archive": False,
                    "use_live_llm": False,
                },
            )
            response.raise_for_status()
            report = response.json()["agent_report"]
            if blinded is not None:
                blinded.append(
                    [
                        index,
                        pos,
                        region,
                        turn["text"],
                        {
                            k: report[k]
                            for k in (
                                "status",
                                "items",
                                "missing",
                                "draft",
                                "wage_order",
                                "suggestion",
                            )
                            if report.get(k)
                        },
                    ]
                )
            ctx = report["state"]
            note = ctx.get("wage_note") or {}
            order = report.get("wage_order", {})
            obs = {
                **order,
                "kind": report["kind"],
                "region": report["region"],
                "missing": report["missing"],
                "paid": note.get("paid"),
                "pending": note.get("pending"),
                "tools": [s["name"] for s in order.get("steps", [])],
                "pay_lines": [
                    v["after"]["start"]
                    for v in report.get("term_diff", {}).get("changes", [])
                    if v["fields"] == ["pay"] and v["after"]
                ],
            }
            if (
                report["model_calls"]
                or order.get("phase") == "receipt"
                and ("preview" in order or "estimate" in order)
            ):
                failures.append([pos, "boundary"])
        ms += time.perf_counter() - t
        for k, value in exp.items():
            actual = obs.get(k)
            matches = (
                set(value) <= set(actual or [])
                if k in {"flags", "tools"} and value
                else value == actual
            )
            if not matches:
                failures.append([pos, k])
    return {
        "id": index,
        "label": case["label"],
        "region": region,
        "turns": len(case["turns"]),
        "failed": failures,
        "ms": round(ms * 1000),
    }


def evaluate(cases, blinded=None):
    from fastapi.testclient import TestClient

    from baylabor.api import app

    if not isinstance(cases, list) or not 1 <= len(cases) <= 2000:
        raise ValueError("expected 1..2000 cases")
    with TestClient(app, raise_server_exceptions=False) as c:
        rows = [play(c, v, i, blinded) for i, v in enumerate(cases, 1)]
    fingerprint = hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()
    return {
        "suite": fingerprint,
        "mode": "rules",
        "cases": len(rows),
        "passed": sum(not v["failed"] for v in rows),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--blind",
        type=Path,
        help="Create a local review form for the built-in synthetic fixtures only",
    )
    args = parser.parse_args()
    if args.blind and args.cases:
        parser.error("no review forms for private material")
    blinded = [] if args.blind else None
    logging.disable(logging.INFO)
    for key in list(os.environ):
        if key.startswith("BAYLABOR_") or key.endswith("API_KEY"):
            os.environ.pop(key)
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src"))
    source = args.cases or root / "tools" / "pilot_set.json"
    output = args.output.resolve()
    with tempfile.TemporaryDirectory() as temp:
        cases = json.loads(source.read_text("utf-8-sig"))
        os.environ["BAYLABOR_OPS_DB"] = str(Path(temp) / "ops.sqlite3")
        here = os.getcwd()
        try:
            os.chdir(temp)
            report = evaluate(cases, blinded)
        finally:
            os.chdir(here)
        report["input"] = "external-unverified" if args.cases else "synthetic"
        if args.blind:
            from pilot_review import write_form

            write_form(args.blind, blinded)
        output.write_text(json.dumps(report, indent=2), "utf8")
        print(
            report["passed"],
            "/",
            report["cases"],
            "cases |",
            sum(v["turns"] for v in report["rows"]),
            "turns",
        )
        return int(report["passed"] != report["cases"])


if __name__ == "__main__":
    sys.exit(main())
