"""Measure local project requests (ASGI, MCP, exports). No secrets, model or network."""

import argparse
import io
import json
import logging
import os
import sys
import tempfile
import time
from base64 import b64decode
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zipfile import ZipFile


def sample(i):
    hk = i % 2
    currency = "HKD" if hk else "CNY"
    region = "HK" if hk else "PRC"
    lang = ["zh-CN", "zh-HK", "en"][i % 3]
    count = 50 if i >= 12 else 3
    evidence = [
        {
            "name": f"sample-{j + 1}.txt",
            "date": "2026-11-04",
            "source": "Example",
            "purpose": "Pay record",
            "excerpt": (
                "Pay month: 2026-10\nNet pay " + currency + " 14000"
                if not j
                else (
                    "Pay month: 2026-10\nBank deposit " + currency + " 15000"
                    if j == 1
                    else "Sample entry " + str(j)
                )
            ),
        }
        for j in range(count)
    ]
    return {
        "region": region,
        "city": "" if hk else "深圳",
        "lang": lang,
        "goal": "Review payroll",
        "event_date": "2026-10-31",
        "facts": "Private sample notes",
        "topics": ["wages"],
        "evidence": evidence,
        "wages": [
            {"period": "2026-10", "due": "18000.25", "paid": "15000"},
            {"period": "2026-11", "due": "20000", "paid": "22500.05"},
        ],
    }


def measure(client, i, example, baseline):
    params = sample(i)
    if baseline:
        params.pop("event_date")
    start = time.perf_counter()
    result = client.post("/api/v3/worker/desk/project", json=params)
    ms = round(1000 * (time.perf_counter() - start), 1)
    if result.status_code != 200:
        raise RuntimeError(f"HTTP {result.status_code}")
    data = result.json()
    states = {x["name"]: x["state"] for x in data["steps"]}
    names = [
        "prepare_consultation",
        "build_timeline",
        "reconcile_pay",
        "payment_letter",
        "office_directory",
    ]
    if any(states.get(name) != "ok" for name in names):
        raise RuntimeError("MCP unavailable")
    if not baseline:
        record = data["record"]
        if (
            data["delivery"]["state"] != "ready"
            or record["flags"] != {"same": 1, "different": 1}
            or record["policy"]["manual"] is not True
        ):
            raise RuntimeError("incomplete")
        if data["metrics"]["planner"] != "rules" or data["metrics"]["failed_steps"]:
            raise RuntimeError("unexpected planner or failed tool")
    if "Private sample notes" in str(
        next(x for x in data["reports"] if x.get("payment_letter"))
    ):
        raise RuntimeError("disclosure")
    raw = b64decode(data["zip"])
    with ZipFile(io.BytesIO(raw)) as archive:
        if archive.testzip() or len(archive.namelist()) != len(data["files"]):
            raise RuntimeError("invalid export")
    if i == 0 and example:
        example.write_bytes(raw)
    return {
        "i": i,
        "region": params["region"],
        "lang": params["lang"],
        "entries": len(params["evidence"]),
        "ms": ms,
        "files": len(data["files"]),
        "mcp_ok": len(names),
        "metrics": data.get("metrics", {}),
    }


def run(client, example, baseline):
    groups = {}
    for name, ids, workers in [
        ("sequential", range(6), 1),
        ("parallel", range(6, 12), 3),
        ("large", range(12, 14), 1),
    ]:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            rows = list(pool.map(lambda i: measure(client, i, example, baseline), ids))
        times = sorted(x["ms"] for x in rows)
        groups[name] = {
            "concurrency": workers,
            "n": len(rows),
            "median_ms": round(
                (times[len(times) // 2] + times[(len(times) - 1) // 2]) / 2, 1
            ),
            "max_ms": max(times),
            "runs": rows,
        }
    return groups


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--output", type=Path, required=True)
    cmd.add_argument("--example", type=Path)
    cmd.add_argument(
        "--baseline",
        action="store_true",
        help="For older releases missing the metrics and date fields only.",
    )
    args = cmd.parse_args()
    for key in list(os.environ):
        if key.startswith("BAYLABOR_") or key.endswith("API_KEY"):
            os.environ.pop(key)
    logging.disable(logging.INFO)
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["BAYLABOR_OPS_DB"] = str(Path(tmp) / "sample.sqlite3")
        from fastapi.testclient import TestClient

        from baylabor.api import app

        with TestClient(app) as client:
            groups = run(client, args.example, args.baseline)
        args.output.write_text(
            json.dumps(
                {
                    "baseline": args.baseline,
                    "scope": "synthetic_asgi_mcp",
                    "groups": groups,
                },
                indent=2,
            )
            + "\n",
            "utf8",
        )
        print({k: [v["median_ms"], v["max_ms"]] for k, v in groups.items()})
