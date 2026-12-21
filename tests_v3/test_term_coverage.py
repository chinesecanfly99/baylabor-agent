"""Confirm that genuine lines cannot hide omitted conditions or change topics."""

import asyncio
from copy import deepcopy

import pytest

from baylabor import service_mcp, term_comparison

OFFER = term_comparison.Comparison(
    kind="offer",
    before="工资10000元\n年终奖金两个月\n岗位工程师",
    after="工资10000元\n试用期底薪8000元\n年终奖只看绩效\n岗位工程师",
)
CONTRACT = term_comparison.Comparison(
    kind="contract",
    before="月薪10000元\n双休\n试用期两个月",
    after="月薪9000元\n双休\n试用期三个月",
)


def test_full_multi_line_coverage():
    result = asyncio.run(service_mcp.compare_terms(OFFER))
    pay = [r for r in result["changes"] if r["fields"] == ["pay"]]
    assert not result["partial"]
    assert [r["after"]["start"] for r in pay] == [1, 2, 3]
    assert pay[-1]["before"] is None and "绩效" in pay[-1]["after"]["text"]


def test_many_hits_keep_other_topics_and_signal_partial():
    doc = term_comparison.Comparison(
        kind="offer",
        before="Salary per year\nBonus subject to targets\nAnnual leave 20 days",
        after="月薪10000元\n" * 80 + "试用期三个月\n年假十天\n竞业限制两年",
    )
    result = asyncio.run(service_mcp.compare_terms(doc))
    assert result["partial"] and len(result["changes"]) == 40
    assert {"pay", "probation", "benefit", "limits"} <= {
        row["fields"][0] for row in result["changes"]
    }


@pytest.mark.parametrize("pair", [OFFER, CONTRACT])
@pytest.mark.parametrize("fault", ["omit", "wrong_role", "duplicate", "op", "flag"])
def test_refuse_incomplete_or_misclassified_results(pair, fault):
    result = deepcopy(term_comparison.compare(pair))
    rows = result["changes"]
    if fault == "omit":
        rows.pop()
    elif fault == "duplicate":
        rows[-1] = rows[0]
    elif fault == "wrong_role":
        rows[0]["fields"] = ["limits"]
    elif fault == "op":
        rows[0]["op"] = "delete"
    else:
        result["partial"] = True
    with pytest.raises(ValueError):
        term_comparison.verify(pair, result)
