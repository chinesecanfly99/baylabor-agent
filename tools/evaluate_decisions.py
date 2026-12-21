"""Rehearse one synthetic case via ASGI and local MCP. --live explicitly enables DeepSeek."""

import argparse
import getpass
import json
import logging
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

INITIAL = "2026年10月工资同口径应付10000元，已付7000元，帮我写催付函。"


def exercise(client, service_mcp, live):
    trace = []
    context = {}

    def step(name, text):
        nonlocal context
        start = time.perf_counter()
        response = client.post(
            "/api/v3/worker/consult",
            json={
                "dossier_id": "decision-evaluation",
                "agent": context,
                "jurisdiction": "PRC",
                "city": "深圳",
                "message": text,
                "source_mode": "off",
                "save_to_archive": False,
                "use_live_llm": live,
            },
        )
        response.raise_for_status()
        report = response.json()["agent_report"]
        context = report["state"]
        order = report.get("wage_order", {})
        trace.append(
            {
                "turn": name,
                "mode": report["mode"],
                "calls": report["model_calls"],
                "phase": order.get("phase"),
                "selected": order.get("plan", {}).get("tool"),
                "delivered": order.get("delivered"),
                "recovery": order.get("recovery"),
                "tools": order.get("steps", []),
                "ms": round(1000 * (time.perf_counter() - start)),
            }
        )
        return order

    first = step("request", INITIAL)
    pending = step("additional_deposit", "今天又到账1000.25元")
    vague = step("ambiguous_reply", "是")
    updated = step("confirm_addition", "是新增的")
    real_run = service_mcp.run

    async def unavailable(q, case):
        if q.kind == "letter":
            raise TimeoutError()
        return await real_run(q, case)

    with patch.object(service_mcp, "run", unavailable):
        rescue = step("simulated_letter_outage", "请再帮我起草催付函。")
    retry = step("retry", "现在帮我写催付函")
    calls = [x["calls"] for x in trace]
    checks = {
        "request": first.get("delivered") == "letter"
        and first.get("estimate") == "3,000.00",
        "wait_no_calls": calls[1:3] == [0, 0]
        and all(
            o.get("phase") == "receipt"
            and not any(k in o for k in ("steps", "estimate", "preview"))
            for o in (pending, vague)
        ),
        "confirmed": updated.get("estimate") == "1,999.75"
        and "8,000.25" in updated.get("preview", ""),
        "safe_outage": rescue.get("estimate") == "1,999.75"
        and rescue.get("delivered") != "letter"
        and (
            rescue.get("recovery", {}).get("failed") == "letter"
            if live
            else bool(rescue.get("preview_failed"))
        ),
        "retry": retry.get("delivered") == "letter"
        and "1,999.75" in retry.get("preview", ""),
        "model_budget": calls == ([1, 0, 0, 1, 2, 1] if live else [0] * 6),
        "planner": all(
            trace[i]["mode"] == ("live" if live else "rules") for i in (0, 3, 5)
        )
        and (
            not live
            or trace[4]["mode"] == "mixed"
            and rescue.get("recovery", {}).get("by") == "model"
        ),
    }
    return {"pass": all(checks.values()), "checks": checks, "turns": trace}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Use an ephemeral key and up to 5 expected DeepSeek calls. A letter outage is injected once.",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    logging.disable(logging.INFO)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    for key in tuple(os.environ):
        if key.startswith(("BAYLABOR_", "DEEPSEEK_")) or key.endswith("API_KEY"):
            os.environ.pop(key)
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["BAYLABOR_OPS_DB"] = str(Path(tmp) / "eval.sqlite3")
        from fastapi.testclient import TestClient

        from baylabor import llm_router, operations, service_mcp
        from baylabor.api import app

        if args.live:
            if not sys.stdin.isatty():
                raise SystemExit("An interactive terminal is required")
            os.environ["DEEPSEEK_API_KEY"] = getpass.getpass(
                "Temporary DeepSeek key: "
            ).strip()
            cfg = llm_router.resolve_llm_config("fast") or {}
            if (cfg.get("provider"), cfg.get("base_url"), cfg.get("model")) != (
                "deepseek",
                "https://api.deepseek.com",
                "deepseek-flash",
            ):
                raise SystemExit("Official Flash route unavailable")
            del cfg
        try:
            with TestClient(app, raise_server_exceptions=False) as client:
                report = exercise(client, service_mcp, args.live)
        finally:
            os.environ.pop("DEEPSEEK_API_KEY", None)
        with operations.ledger() as db:
            report["meter"] = [
                dict(row)
                for row in db.execute(
                    "SELECT provider,model,result,ms,input,output FROM calls ORDER BY id"
                )
            ]
        report["live_requested"] = args.live
        if args.live:
            report["pass"] &= len(report["meter"]) == 5 and all(
                r["provider"] == "deepseek" and r["input"] for r in report["meter"]
            )
        else:
            report["pass"] &= not report["meter"]
        raw = json.dumps(report, indent=2)
        if args.output:
            args.output.write_text(raw, encoding="utf8")
        print(raw)
        return 0 if report["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
