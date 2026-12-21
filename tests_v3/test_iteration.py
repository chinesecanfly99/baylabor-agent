import json
import subprocess
import sys
from pathlib import Path
from runpy import run_path

import pytest

from baylabor import learning_signals

tool = Path(__file__).resolve().parents[1] / "tools" / "pilot_iteration.py"
compare = run_path(str(tool))["compare"]


def report(failed=False):
    return {
        "mode": "rules",
        "input": "synthetic",
        "cases": 2,
        "suite": "abc",
        "rows": [
            {
                "id": i,
                "region": region,
                "label": "repeat",
                "turns": 3,
                "failed": [[2, "amounts"]] if failed and i == 1 else [],
            }
            for i, region in enumerate(["PRC", "HK"], 1)
        ],
    }


def test_priority_and_regression():
    output = compare(report(True), report(), {("HK", "repeat"): 23})
    assert output["blocked"] and output["review_queue"][0]["regressed"] == [
        (2, "amounts")
    ]
    assert output["review_queue"][0]["group_feedback"] == 0
    assert not compare(report(), report(True), {})["blocked"]
    assert compare(report(), report(), {("PRC", "math"): 1})["uncovered"]
    with pytest.raises(ValueError):
        compare(report(), {**report(), "suite": "other"}, {})


def test_consent_categories(tmp_path, monkeypatch):
    monkeypatch.setenv("BAYLABOR_OPS_DB", str(tmp_path / "learning.db"))
    learning_signals.record("HK", "-", "repeat")
    base = tmp_path / "report.json"
    result = tmp_path / "result.json"
    base.write_text(json.dumps(report()))
    cmd = [sys.executable, str(tool), str(base), str(base), "--output", str(result)]
    subprocess.run(cmd, check=True)
    assert not json.loads(result.read_text())["review_queue"]
    subprocess.run(cmd + ["--aggregate"], check=True)
    queue = json.loads(result.read_text())["review_queue"]
    assert len(queue) == 1 and queue[0]["id"] == 2 and queue[0]["group_feedback"] == 1


def test_blind_review_does_not_silently_pass_unanswered_or_disputed_scores(tmp_path):
    review = run_path(str(tool.with_name("pilot_review.py")))
    path = tmp_path / "blind.html"
    review["write_form"](path, [[1, 1, "PRC", "<script>private()</script>", "review"]])
    assert "<script>private()" not in path.read_text("utf8")
    left = {"run": "a", "scores": {"1-1-0": 1, "1-1-1": 0, "1-1-2": 1}}
    right = {"run": "a", "scores": {"1-1-0": 1, "1-1-1": 1, "1-1-2": 3}}
    report = review["compare"](left, right)
    assert report["unscored"] == ["1-1-1"]
    assert report["disagreements"] == report["review"] == ["1-1-2"]
    assert report["human_signoff_required"]
    with pytest.raises(ValueError):
        review["compare"](left, right | {"run": "b"})
