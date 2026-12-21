"""Offline release checks. Synthetic component tests, never model/field accuracy.

Run from the checkout with python tools/evaluate_cases.py --output file.json
Replay by providing --case offer-017. No documents, prompts or secrets are logged.
"""

import argparse
import json
import os
import sys
import time
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

if __name__ == "__main__":
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    for key in list(os.environ):
        if key.startswith("BAYLABOR_") or key.endswith("API_KEY"):
            os.environ.pop(key)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from baylabor import agent_evidence as ae
from baylabor import (
    case_record,
    case_review,
    delivery_review,
    service_mcp,
    service_reports,
    studio,
)

N = 240


def require(test, reason):
    if not test:
        raise AssertionError(reason)


def money(cents):
    return f"{cents // 100:,}.{cents % 100:02}"


def payroll(i):
    region = "HK" if i % 2 else "PRC"
    rate = 1001 + i
    rows = []
    short = above = ot = 0
    for k in range(1, 2 + i % 12):
        due = 500000 + i * 129 + k * 103
        change = (i + 1) * 137 + k if k % 3 == 1 else -k * 11929 if k % 3 == 2 else 0
        paid = due - change
        hours = (k + i) % 9
        short += max(0, change)
        above += max(0, -change)
        ot += (rate * hours * (2 if region == "HK" else 3) + 1) // 2
        rows.append(
            {
                "period": f"2026-{k:02}",
                "due": Decimal(due) / 100,
                "paid": Decimal(paid) / 100,
                "hourly": Decimal(rate) / 100,
                "weekday": hours,
            }
        )
    q = service_reports.Request(
        kind="bundle", region=region, wages=rows[::-1], standard=True
    )
    doc = service_reports.payroll(q)
    letter = service_mcp.payment_letter(q)
    require(
        doc["amounts"] == ["HKD" if region == "HK" else "CNY", money(short), money(ot)],
        "monthly_sum",
    )
    require(doc["excess"] == money(above), "extra_payment")
    delivery_review.check_pay(q, [doc, letter], studio.math_review)
    if i % 2:
        letter["sections"][1]["lines"][0] += "0"
    else:
        doc["sheets"]["月度工资"][1][4] += 1
    try:
        delivery_review.check_pay(q, [doc, letter], studio.math_review)
    except ValueError:
        return
    raise AssertionError("alteration_accepted")


def trace(i):
    region = "HK" if (i // 8) % 2 else "PRC"
    unit, other = ("HKD", "CNY") if region == "HK" else ("CNY", "HKD")
    period = f"2026-{i % 12 + 1:02}"
    amount = 12500 + 31 * i
    marker = ("Pay period: ", "工資月份 ", "工资月份 ")[(i // 2) % 3] + period
    label = ("Net pay ", "實發 ", "实发 ", "Amount credited ")[(i // 6) % 4]
    cases = [
        (marker, unit, amount, "same"),
        (marker, unit, amount + 1, "different"),
        ("", unit, amount, "unclear"),
        (marker, other, amount, "other_currency"),
        (marker, "", amount, "no_currency"),
        (marker + "\nPay month: 2024-02", unit, amount, "unclear"),
        ("Pay month: 2025-11", unit, amount, "no_row"),
        (marker, unit, 0, "different"),
    ]
    marker, currency, num, expected = cases[i % len(cases)]
    quote = label + currency + str(num)
    lines = "Header\n" + marker + "\n" + quote
    p = studio.Project(
        region=region,
        lang=("en", "zh-HK", "zh-CN")[i % 3],
        goal="Verify",
        wages=[{"period": period, "due": amount, "paid": amount}],
        evidence=[
            {
                "name": "sample",
                "purpose": "Pay",
                "date": period + "-14",
                "source": "sample",
                "excerpt": lines,
            }
        ],
    )
    entries, counts = case_record.trace(p)
    require(counts == {expected: 1}, "link")
    e = entries[0]
    require(
        e["quote"] == quote and lines.splitlines()[e["line"] - 1] == quote, "locator"
    )
    require(bool(e["worksheet"]) == (expected in ("same", "different")), "inference")


def offer(i):
    hk = (i // 6) % 2
    region = "HK" if hk else "PRC"
    unit, other = ("HKD", "CNY") if hk else ("CNY", "HKD")
    rate = 12000 + i * 7
    base = 9300 + i * 13
    kind = i % 6
    english = (i // 12) % 2
    count = 13 + i % 3
    label = "Monthly salary " if english else "月薪"
    suffix = f"{count} months’ salary per year" if english else f"{count}薪"
    contract = "12 months’ salary per year" if english else "12薪"
    suffix2 = [contract, "", "视绩效发放13薪", contract, contract, contract][kind]
    offer_currency = [unit, unit, unit, other, "USD", unit][kind]
    docs = {
        "offer": f"{label}{offer_currency}{rate}\n{suffix}",
        "contract": f"{label}{unit}{base}\n{suffix2}",
    }
    items = ae.inspect(SimpleNamespace(docs=docs, focus="auto"), region, "compare")
    bonus = next(x for x in items if x["topic"] == "bonus")
    require(
        bonus["state"] == {1: "absent", 2: "ambiguous"}.get(kind, "months"), "bonus"
    )
    require(
        all(
            ref["quote"] in docs[ref["source"]].splitlines()[ref["line"] - 1]
            for item in items
            for ref in item["refs"]
        ),
        "reference",
    )
    basis = ae.inputs(docs, region)
    if kind in (1, 2, 3, 4):
        require(not basis, "uncertain_cash")
        return
    require(bool(basis), "missing_cash")
    result = ae.calculate(basis, region)
    require(
        Decimal(result["gap"]) == rate * count - base * 12
        and ae.review_math(result, docs, region),
        "annual_gap",
    )
    result["gap"] = "0"
    require(not ae.review_math(result, docs, region), "altered_gap")


def exit_review(i):
    illegal = (i // 6) % 2
    wage = 8000 + 17 * i
    months = i + 1
    whole, remainder = divmod(months, 12)
    half_units = 2 * whole + int(remainder > 0) + int(remainder >= 6)
    amount = half_units * wage / (1 if illegal else 2)
    facts = {
        "tenure_months": months,
        "avg_wage_12m": wage,
        "dismissal_nature": "unilateral_illegal" if illegal else "mutual",
    }
    code = "PRC_2N_EST" if illegal else "PRC_N_EST"
    row = {"code": code, "amount": amount}
    result = {"line_items": [row], "total_estimated_or_verified": amount}
    case_review.review_amounts(result, facts)
    if i % 3 == 0:
        result["line_items"].append(dict(row))
        result["total_estimated_or_verified"] *= 2
    elif i % 3 == 1:
        result["line_items"].append(
            {"code": "PRC_N_EST" if illegal else "PRC_2N_EST", "amount": amount}
        )
        result["total_estimated_or_verified"] *= 2
    else:
        row["amount"] += 1
        result["total_estimated_or_verified"] += 1
    try:
        case_review.review_amounts(result, facts)
    except case_review.ReviewFailed:
        return
    raise AssertionError("altered_exit_estimate")


def privacy(i):
    from pydantic import ValidationError

    hk = (i // 4) % 2
    private = f"personal notes {i}"
    raw = f"Private extract {17 * i}"
    region = "HK" if hk else "PRC"
    city = "" if hk else ("北京", "上海", "杭州", "广州", "深圳")[i % 5]
    p = studio.Project(
        region=region,
        city=city,
        goal="Check pay",
        facts=private,
        evidence=[
            {
                "name": f"sheet{i}.txt",
                "purpose": "",
                "source": "",
                "date": "",
                "excerpt": raw,
            }
        ],
        wages=[{"period": f"2026-{i % 12 + 1:02}", "due": 17000 + i, "paid": 10000}],
    )
    actions = dict(service_mcp.plan(p.task()))
    require(
        set(actions)
        == {
            "prepare_consultation",
            "payment_letter",
            "reconcile_pay",
            "build_timeline",
        },
        "scope",
    )
    for name, task in actions.items():
        body = task.model_dump_json()
        require((private in body) == (name == "prepare_consultation"), "private_notes")
        require((raw in body) == (name == "build_timeline"), "extract_scope")
        require(
            (task.region, task.city) == (region, city) and not task.engines, "outbound"
        )
    bad = [
        {"region": "HK", "city": "深圳"},
        {"online": True},
        {"reviewLog": [private]},
        {"wages": p.wages * 2},
    ][i % 4]
    try:
        studio.Project(**(p.model_dump() | bad))
    except ValidationError:
        return
    raise AssertionError("invalid_request")


CHECKS = {
    "pay": payroll,
    "trace": trace,
    "offer": offer,
    "exit": exit_review,
    "privacy": privacy,
}


def run(selected=None):
    summary = {}
    failures = []
    for group, check in CHECKS.items():
        elapsed = []
        failed = 0
        for i in range(N):
            key = f"{group}-{i:03}"
            if selected and key != selected:
                continue
            start = time.perf_counter()
            try:
                check(i)
            except Exception as exc:  # noqa: BLE001 - count failed fixtures without logging their content.
                reason = (
                    str(exc)
                    if type(exc) is AssertionError and str(exc).isidentifier()
                    else type(exc).__name__
                )
                failures.append({"id": key, "code": reason})
                failed += 1
            elapsed.append(1000 * (time.perf_counter() - start))
        if elapsed:
            elapsed.sort()
            summary[group] = {
                "count": len(elapsed),
                "failed": failed,
                "p95_ms": round(elapsed[(len(elapsed) * 95 - 1) // 100], 3),
            }
    if not summary:
        raise ValueError("unknown case")
    return {
        "scope": "synthetic_components_v1",
        "count": sum(x["count"] for x in summary.values()),
        "status": "fail" if failures else "pass",
        "groups": summary,
        "failures": failures,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run(args.case)
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", "utf8")
    print(report["status"], report["count"], report["groups"])
    print("Failing cases:", len(report["failures"]), report["failures"][:5])
    sys.exit(int(report["status"] != "pass"))
