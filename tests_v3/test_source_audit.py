"""Local tests for the isolated citation catalogue. Never call an external service."""

import pytest
from baylabor.citation_audit import (
    BASIC,
    CATALOGUE,
    CONTRACT,
    ENDS,
    HOURS,
    LAW,
    URLS,
    lookup,
    resolve_citation,
    review_messages,
)


def test_each_excerpt_is_independently_locatable_and_linked():
    for item in CATALOGUE:
        hits = lookup(item.title, item.article, item.text)
        assert hits and hits[0]["start"] == 0 and hits[0]["end"] > 0
        assert hits[0]["extract"] == item.text and hits[0]["url"] == item.url
        maximum, source = ENDS[item.title]
        assert 0 < item.article <= maximum and URLS[source].startswith("https://")


def test_source_query_keeps_versions_distinct_and_tolerates_quotation_marks():
    versions = lookup(HOURS, 3)
    assert len({x["url"] for x in versions}) == 2
    assert len(lookup(HOURS, "第3条", "平均每周工作44小时")) == 1
    assert not lookup(HOURS, 3, "平均每周工作40小时")
    assert lookup("《香港特别行政区基本法》", 33, "选择职业的自由") == lookup(
        BASIC, 33, "选择职业的自由"
    )


def test_no_splicing_or_renumbering_of_excerpts():
    assert not lookup(CONTRACT, 62, "用工单位应当履行下列义务支付加班费")
    assert not lookup(CONTRACT, 70, "可以约定试用期")
    assert not lookup(CONTRACT, 107)
    assert not lookup(CONTRACT, True)
    assert not lookup(CONTRACT, 62, "。")
    assert not lookup(BASIC, 36, "退休保障受劳动合同法保护")


def test_raw_material_does_not_modify_or_enter_review_guidance():
    marker = "TOP-SECRET-SYNTHETIC-EXTRACT"
    messages = review_messages(marker + "，请联系13800138000")
    assert [x["role"] for x in messages] == ["system", "user"]
    assert marker not in messages[0]["content"] and marker in messages[1]["content"]
    assert "13800138000" not in messages[1]["content"]
    assert messages[0] == review_messages("another voucher")[0]


@pytest.mark.parametrize("bad", [None, "", " \n", "x" * 60001])
def test_bad_text_refused(bad):
    with pytest.raises(ValueError, match="Invalid material"):
        review_messages(bad)


def test_historical_locator_is_exact_and_does_not_copy_proposed_text():
    candidate = "职工平均每周44小时"
    old = resolve_citation(HOURS, 3, "1994-11", "当时实行的每周工时制度", candidate)
    new = resolve_citation(
        HOURS, "第3条", "2001-07", "职工每日工作和每周工时制度", candidate
    )
    for result, expected in [(old, "44小时"), (new, "40小时")]:
        assert result["status"] == "extracted" and expected in result["quote"]
        assert result["extract"][result["start"] : result["end"]] == result["quote"]
        assert (
            result["version_start"]
            <= result["event_from"]
            <= result["event_through"]
            <= result["covered_through"]
        )
    assert old["url"] != new["url"]
    repeated = resolve_citation(
        HOURS, 3, "1994-11", "当时实行的每周工时制度", old["quote"]
    )
    assert repeated["status"] == "verified"


@pytest.mark.parametrize("period", ["", "1993", "1995", "1995-02-29", "2027-01", None])
def test_unknown_or_straddling_version_never_promotes_an_excerpt(period):
    result = resolve_citation(HOURS, 3, period, "当时实行的每周工时制度")
    assert result["status"] == "refused" and not result["quote"]


def test_policy_effective_date_and_employer_category_are_distinct():
    corp = resolve_citation(HOURS, 9, "1995", "企业因新规施行困难最迟何时实施")
    assert "企业最迟" in corp["quote"] and "事业单位" not in corp["quote"]
    mixed = resolve_citation(HOURS, 9, "1995-09", "企业和事业单位的最迟实施日期")
    assert mixed["status"] == "refused"


def test_actual_duty_is_located_instead_of_the_heading():
    result = resolve_citation(
        CONTRACT,
        62,
        "2022",
        "想找派遣员工绩效奖金的支付义务",
        "用工单位应当履行下列义务",
    )
    assert "绩效奖金" in result["quote"] and "下列" not in result["quote"]
    assert result["status"] == "extracted"


@pytest.mark.parametrize(
    "title,num,issue",
    [
        ("不明条例", 23, "法定休假日安排劳动者工作"),
        (LAW, 999, "法定休假日安排劳动者工作"),
        (LAW, 44, "普通休息日和法定休假日的工资有什么不同"),
        (LAW, 44, "工资报酬支付标准"),
        (CONTRACT, 62, "上班途中发生交通事故"),
        (BASIC, 147, ""),
    ],
)
def test_wrong_source_or_unsupported_topic_abstains(title, num, issue):
    result = resolve_citation(title, num, "2025", issue)
    assert result["status"] == "refused" and not result["quote"]


@pytest.mark.parametrize(
    "facts",
    [
        "劳动合同期限为三个月，首次试用期上限怎么定",
        "签订了11个月的固定期限劳动合同，想核对试用期",
        "工龄四年，劳动合同期限：８个月，试用期1个月",
        "合同期十一个月，首次试用期的规定",
    ],
)
def test_fixed_contract_exact_months_in_recorded_branch(facts):
    response = resolve_citation(CONTRACT, 19, "2025", facts)
    assert response["status"] == "extracted"
    assert "三个月以上不满一年" in response["quote"]


@pytest.mark.parametrize(
    "facts",
    [
        "劳动合同期限2个月",
        "合同期限12个月",
        "劳动合同期限为一年",
        "固定期限四年的劳动合同",
        "无固定期限劳动合同",
        "只知工龄八个月",
        "试用期3个月的劳动合同",
        "劳动合同期限不满三个月",
        "劳动合同期限至少3个月",
        "合同3个月以上",
        "合同7个月或2年",
        "合同期3.5个月",
        "劳动合同期限10个月零20天",
        "合同3个月，后续合同三年",
        "合同期8个月，续签",
        "非全日制劳动合同8个月",
        "工龄3个月的合同",
        "如果合同期8个月",
        "合同期8个月，双方对此有争议",
        "合同期8个月，第二次试用",
        "劳动合同期限三个月以上不满一年的，试用期不得超过一个月",
    ],
)
def test_partial_catalogue_refuses_wrong_or_missing_contract_duration(facts):
    r = resolve_citation(
        CONTRACT,
        19,
        "2024",
        facts,
        "试用期不得超过一个月",
        issue="合同八个月，试用期几个月",
    )
    assert (
        r["status"] == "refused"
        and r["reason"] == "unconfirmed_scope"
        and not r["quote"]
    )


@pytest.mark.parametrize(
    "elapsed,expected",
    [
        ("用工满一个月", False),
        ("用工满两个月", True),
        ("入职11个月", True),
        ("工龄12个月", False),
        ("工作满一年", False),
        ("前单位工作八个月，现单位", False),
        ("累计工龄十个月，入职时间不明，", False),
        ("入职三个月，公司否认", False),
        ("入职三个月，并非", False),
        ("用工两个月，工龄八个月，", False),
        ("工龄六个月或两年", False),
        ("劳动合同期8个月", False),
        ("工作一个月零五天", False),
        ("用工超过3个月", False),
    ],
)
def test_unsigned_contract_requires_explicit_elapsed_months(elapsed, expected):
    r = resolve_citation(
        CONTRACT, 82, "2025", elapsed + "未签书面劳动合同", issue="二倍工资怎么支付"
    )
    assert (r["status"] == "extracted") == expected


def test_statement_cannot_supply_the_missing_service_history():
    r = resolve_citation(
        CONTRACT,
        82,
        "2024",
        "入职日期不明",
        issue="工作满三个月未签书面劳动合同，应支付二倍工资",
    )
    assert r["reason"] == "unconfirmed_scope"


@pytest.mark.parametrize("update", ["双方已签合同", "后来补签", "是否签订存疑"])
def test_conflicting_unsigned_status_needs_review(update):
    r = resolve_citation(
        CONTRACT,
        82,
        "2025",
        "入职三个月未签书面劳动合同，" + update,
        issue="要求二倍工资",
    )
    assert r["reason"] == "unconfirmed_scope" and not r["quote"]
