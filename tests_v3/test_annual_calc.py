"""Run the actual offline script under Node and compare every field to the Decimal engine."""
import json
from pathlib import Path
from random import Random
import re
import shutil
import subprocess

import pytest

from baylabor.annual_audit import audit


NODE = shutil.which("node")
SCRIPT = Path(__file__).resolve().parents[1] / "src" / "baylabor" / "annual_calc.js"
pytestmark = pytest.mark.skipif(NODE is None, reason="offline JS tests need Node")
# The script gets no filesystem, network, document, storage or process globals.
DRIVER = """
const fs = require('node:fs');
const vm = require('node:vm');
const inputs = JSON.parse(fs.readFileSync(0, 'utf8'));
const context = vm.createContext({window: {}, TextEncoder});
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), context);
const audit = context.window.auditPayrollText;
if (typeof audit !== 'function') throw new Error('missing auditPayrollText');
const outputs = inputs.map(text => {
  try { return {rows: audit(text)}; }
  catch (e) { return {name: e.name, message: e.message}; }
});
process.stdout.write(JSON.stringify(outputs));
"""


def execute(texts):
    result = subprocess.run(
        [NODE, "-e", DRIVER, str(SCRIPT)], input=json.dumps(texts),
        encoding="utf8", capture_output=True, timeout=30, check=True,
    )
    return json.loads(result.stdout)


def encode(data):
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False)


def compare(*cases):
    actual = execute([encode(case) for case in cases])
    assert actual == [audit(case) for case in cases]
    return [item["rows"] for item in actual]


def rejected(texts):
    errors = execute(texts)
    for i, result in enumerate(errors):
        assert result.get("name") == "Error", (i, result.get("name"))
        assert re.search(r"[\u4e00-\u9fff]", result["message"])
        assert "DO_NOT_ECHO" not in result["message"]
    return [item["message"] for item in errors]


def month(period="2025-01", **extra):
    return dict({"month": period, "base": "8000", "hours": "10.5", "rate": "32",
                 "ot_paid": "300", "allowed": "500", "deducted": "550", "bank": "7600",
                 "slip": "凭证 A", "clock": "核时 B", "flow": "流水 C"}, **extra)


def event(ref="R1", status="paid", amount="10", period="2025-01"):
    return {"month": period, "id": ref, "amount": amount, "status": status}


def test_nonchronological_ids_duplicates_private_fields_and_exact_order():
    payload = {"months": [month(**{"__proto__": {"note": "DO_NOT_ECHO"}})],
               "events": [event("12", "pending"), event("3"), event("核时 B", "reversed"),
                          event("12", amount="010.00"), event("12"), event("3", "reversed"),
                          event("constructor", "pending"), event("__proto__")],
               "private": {"notes": 'DO_NOT_ECHO "]},\\" : "{"'}}
    payload["events"][0]["details"] = "DO_NOT_ECHO"
    (rows,) = compare(payload)
    assert rows[0]["flags"] == ["OT", "DED", "BANK", "PEND", "REV", "SHORT"]
    assert rows[0]["refs"] == ["凭证 A", "核时 B", "流水 C", "12", "3", "constructor", "__proto__"]
    assert "DO_NOT_ECHO" not in encode(rows)


def test_rounding_half_cent_sign_and_upper_bound():
    huge = "999999999999999999.99"
    payload = {"months": [
        month("2024-12", hours="0.50", rate="0.01", ot_paid="0", deducted="500", bank="7500"),
        month(ot_paid="336", deducted="500", bank="7836"),
        month("2025-02", hours=huge, rate=huge, bank=huge, allowed=huge, base=huge),
        month("2025-03", hours="0.49", rate="0.01", base="0", allowed=huge)],
        "events": [event(amount="0.01"), event("Z", amount=huge, period="2025-02")]}
    (rows,) = compare(payload)
    assert [r["gap"] for r in rows[:2]] == ["0.01", "-0.01"]
    assert rows[3]["ot_due"] == "0.00"
    assert rows[3]["due"] == "-" + huge


def test_seeded_three_year_history_and_unicode_references():
    rng = Random(1948)
    months, events = [], []
    for i in range(36):
        period = f"{2024 + i//12}-{i%12+1:02}"
        fields = {}
        for field in ("base", "hours", "rate", "ot_paid", "allowed", "deducted", "bank"):
            fields[field] = f"{rng.randrange(10**15)}.{rng.randrange(100):02}"
        months.append(month(period, **fields))
        for j in range(3):
            ref = f"{i}-{j} 甲 💳"
            for status in ("pending", "paid", "reversed")[:rng.randrange(1, 4)]:
                events.append(event(ref, status, "12.05", period))
    compare({"months": months, "events": events},
            {"months": [month("0001-01", flow="💳"*256, clock='ABC "a":null \\ { }')]},
            {"months": [month("9999-12", base="000000000000000000")]})


def test_invalid_months_money_references_and_inherited_names():
    cases = [[], None, {"months": None}, {"months": []}, {"months": [None]},
             {"months": [month(), month()]}, {"months": [month(), month("2025-03")]},
             {"months": [month("2025-02"), month()]},
             {"months": [month(f"{2024+i//12}-{i%12+1:02}") for i in range(37)]}]
    for key, values in [
        ("month", ["2025-1", "0000-01", "2025-00", "2025-13", "2025-02\n", "DO_NOT_ECHO"]),
        ("base", [None, True, 1.2, ["1"], "５", "+3", "-0.1", "2e3", "00.", "1.000",
                  "1000000000000000000", "1\n", "DO_NOT_ECHO", "NaN", "Infinity"]),
        ("clock", ["", " ", "a\u200db", "\n", " a", "b ", "甲\u00a0乙", "a\u202eb",
                   "x"*257, "💳"*257, 123, None, "DO_NOT_ECHO\u0000"]),
    ]:
        cases.extend({"months": [month(**{key: value})]} for value in values)
    missing = month()
    del missing["bank"]
    missing["__proto__"] = {"bank": "9000"}
    cases.append({"months": [missing]})
    for case in cases:
        with pytest.raises(ValueError):
            audit(case)
    rejected([encode(case) for case in cases])


def test_invalid_receipts_fail_without_partial_output():
    inputs = [None, {}, [None], [event(status="confirmed")], [event(status="__proto__")],
              [event(status=["paid"])], [event(amount="0")], [event(amount=1)],
              [event(ref="DO_NOT_ECHO\n")], [event(period="2024-12")],
              [event(), event(period="2025-02")], [event(), event(amount="10.01")],
              [event(), event(status="pending")], [event(status="reversed"), event()],
              [event(status="reversed"), event(status="pending")]]
    cases = [{"months": [month(), month("2025-02")], "events": events} for events in inputs]
    for case in cases:
        with pytest.raises(ValueError):
            audit(case)
    rejected([encode(case) for case in cases])


def test_receipt_upper_bound_and_repeated_ids():
    data = {"months": [month()], "events": [event()]*10000}
    (rows,) = compare(data)
    assert rows[0]["confirmed"] == "10.00"
    data["events"].append(event())
    with pytest.raises(ValueError):
        audit(data)
    assert "10000" in rejected([encode(data)])[0]


def test_duplicate_json_keys_are_rejected_before_field_projection():
    clean = encode({"months": [month()], "events": [event()]})
    attempts = [
        '{"months":[],' + clean[1:],
        clean.replace('"base":"8000"', '"base":"DO_NOT_ECHO","b\\u0061se":"8000"'),
        clean.replace('"id":"R1"', '"id":"X","id":"R1"'),
        '{"note":{"a":0,"\\u0061":1},' + clean[1:],
        '{"notes":[{"💳":1,"\\ud83d\\udcb3":2}],' + clean[1:],
        '{"note":{"__proto__":0,"__proto__":1},' + clean[1:],
    ]
    assert all("重复" in msg for msg in rejected(attempts))
    # The same property name may legitimately recur in a different object.
    compare({"months": [month()], "metadata": [{"a":1}, {"a":2}]})


def test_utf8_length_limit_malformed_input_and_no_echo():
    template = encode({"months": [month()], "unused": "资料"})
    boundary = template + " " * (1024*1024-len(template.encode("utf8")))
    assert execute([boundary]) == [audit(json.loads(template))]
    assert "1 MiB" in rejected([boundary+" "])[0]
    rejected([None, 100, {}, "", '{"DO_NOT_ECHO":', 'DO_NOT_ECHO', '{"months":NaN}',
              "["*80+'"DO_NOT_ECHO"'+"]"*80, '{"months":[1,]}'])
