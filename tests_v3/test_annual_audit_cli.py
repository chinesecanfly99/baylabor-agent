"""Process-level checks for the offline JSON entry point."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from baylabor.annual_audit import audit


CLI = Path(__file__).resolve().parents[1] / "tools" / "annual_audit.py"
SAMPLE = {"months": [{"month": "2025-01", "base": "8000.00", "hours": "10.50", "rate": "32.00",
                      "ot_paid": "300.00", "allowed": "500.00", "deducted": "550.00", "bank": "7600.00",
                      "slip": "单1", "clock": "表1", "flow": "款1"}],
          "events": [], "private_note": "SENSITIVE"}
PAYLOAD = json.dumps(SAMPLE, ensure_ascii=False).encode("utf-8")


def run(*args, payload=b""):
    result = subprocess.run([sys.executable, "-I", "-B", str(CLI), *args], input=payload,
                            capture_output=True, timeout=12)
    assert b"SENSITIVE" not in result.stdout + result.stderr
    assert b"Traceback" not in result.stderr
    return result


def test_new_output_and_no_overwrite(tmp_path):
    source, target = tmp_path / "SENSITIVE.in", tmp_path / "SENSITIVE.out"
    source.write_bytes(b"\xef\xbb\xbf" + PAYLOAD)
    success = run(source, target)
    assert success.returncode == 0 and not success.stdout and not success.stderr
    raw = target.read_bytes()
    assert json.loads(raw) == audit(SAMPLE) and b"SENSITIVE" not in raw
    assert run(source, target).returncode == 1 and target.read_bytes() == raw
    assert run(source, source).returncode == 1 and source.read_bytes() == b"\xef\xbb\xbf" + PAYLOAD


@pytest.mark.parametrize("args", [("-",), ("-", "-")])
def test_pipes_contain_only_the_audit_result(args):
    success = run(*args, payload=PAYLOAD)
    assert success.returncode == 0 and success.stderr == b""
    assert json.loads(success.stdout.decode("utf8")) == audit(SAMPLE)


@pytest.mark.parametrize("bad", [
    PAYLOAD.replace(b'"events": []', b'"events": [], "events": []'),
    PAYLOAD.replace(b'"base":', b'"b\\u0061se": "9", "base":'),
    PAYLOAD.replace(b'"SENSITIVE"', b'{"SENSITIVE":1,"SENSITIVE":2}'),
    PAYLOAD.replace(b'"SENSITIVE"', b'NaN'),
    PAYLOAD.replace(b'8000.00', b'SENSITIVE'),
    PAYLOAD + b" " * (2 * 1024 * 1024), b'{"private_note":"SENSITIVE', b"\xff", b"[" * 1500,
])
def test_invalid_input_writes_neither_partial_result_nor_diagnostics_with_content(tmp_path, bad):
    output = tmp_path / "SENSITIVE.json"
    failed = run("-", output, payload=bad)
    assert failed.returncode == 2 and not failed.stdout and not output.exists()
    assert failed.stderr.strip() == b"invalid or unreadable payroll input"


def test_path_size_bound_and_missing_file(tmp_path):
    path = tmp_path / "SENSITIVE.json"
    assert run(path).returncode == 2
    path.write_bytes(PAYLOAD.ljust(2*1024*1024))
    assert run(path).returncode == 0
    with path.open("ab") as out:
        out.write(b" ")
    assert run(path).returncode == 2
    assert run(path, "-", "SENSITIVE").returncode == 2
