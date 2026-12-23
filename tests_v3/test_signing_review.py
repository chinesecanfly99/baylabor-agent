"""Pre-sign checks use only the user's two texts and source line positions."""
import json

from fastapi.testclient import TestClient
import pytest

from baylabor.api import app
from baylabor.signing_review import review

ENDPOINT = "/api/v3/worker/signing/review"


def topics(before, after, **options):
    return {x["topic"]: x for x in review(after, before, **options)["items"]}


@pytest.mark.parametrize("topic,left,right,state", [
    ("salary", "税前固定月薪 1.2 万元", "固定月薪为人民币12,000.00元", "same"),
    ("salary", "月薪 12K", "基本工资 11999.99 元", "changed"),
    ("salary", "月薪 12000", "月薪 ____ 元", "unclear"),
    ("salary", "薪资：每月10000元", "月薪人民币 10000", "same"),
    ("salary", "月薪 12000元", "税后月薪 12000元", "unclear"),
    ("salary", "月薪 12000元", "月薪 10000 至 18000元", "unclear"),
    ("salary", "月薪 HKD 22000", "月薪 CNY 22000", "conflict"),
    ("salary", "固定月薪 15000", "每周工作40小时", "absent"),
    ("salary", "岗位：教师", "固定月薪 20000元", "added"),
    ("salary", "Monthly base salary: HKD 22,500", "Monthly salary HK$22,500", "same"),
    ("probation", "试用期：无", "无试用期", "same"),
    ("probation", "試用期是兩個月", "试用期2个月", "same"),
    ("probation", "試用期兩個月", "試用期三個月", "changed"),
    ("probation", "Probation 3 months", "A 3-month probation period", "same"),
    ("probation", "试用期2个月", "试用期另行协商", "unclear"),
    ("hours", "每周工作四十小时", "每週工作40小時", "same"),
    ("hours", "每周工作40小时", "每周五天，每天八小时", "unclear"),
    ("hours", "Working hours: 45 hours per week", "Hours per week: 42", "changed"),
    ("hours", "每周正常工时 40 小时", "加班由上级批准", "absent"),
    ("location", "工作地点为深圳市", "工作地点：深圳", "same"),
    ("location", "工作地点为深圳市", "工作地点为深圳市，可按业务需要调整至全国", "changed"),
    ("location", "Work location: London", "Workplace: TBD", "unclear"),
    ("role", "职位：客户经理", "岗位：财务经理", "changed"),
    ("role", "Job title: Data Analyst", "Position: Data Analyst", "same"),
    ("employer", "甲方：远山科技有限公司", "用人单位：远山科技有限公司", "same"),
    ("employer", "签约主体：远山科技有限公司", "签约公司：深蓝技术有限公司", "changed"),
    ("bonus", "年终奖为2个月工资", "年终奖为两个月工资，发放日须在职", "changed"),
    ("bonus", "花紅兩個月", "花紅三個月", "changed"),
    ("bonus", "Annual bonus: 2 months", "Annual bonus at employer discretion", "changed"),
    ("overtime", "加班按月结算", "月薪已含加班费", "changed"),
    ("competition", "工作地点为深圳", "新增竞业限制", "added"),
    ("insurance", "社保安排另附", "工作地点为深圳", "absent"),
])
def test_clause_states(topic, left, right, state):
    row = topics(left, right, kind="contract")[topic]
    assert row["state"] == state
    assert row["before_lines"] == ([] if state == "added" else [1])
    assert row["after_lines"] == ([] if state == "absent" else [1])
    assert row["question"] and row["action"] and row["title"]


def test_keep_all_primary_evidence_with_original_positions():
    before = "\n\n税前固定月薪 18,000 元\n每周正常工时40小时"
    after = "提案\n固定月薪 18000元\n\n试用期工资 9000元\n固定月薪 17500 元\n每周工作40小时\n每周加班 5 小时"
    report = topics(before, after)
    assert report["salary"]["state"] == "conflict"
    assert report["salary"]["before_lines"] == [3] and report["salary"]["after_lines"] == [2, 5]
    assert report["hours"]["state"] == "same" and report["hours"]["after_lines"] == [6]
    assert report["overtime"]["after_lines"] == [7]


def test_bonus_measure_does_not_assign_monthly_pay_or_probation():
    result = topics("年度奖金2个月工资", "年度奖金为3个月工资")
    assert set(result) == {"bonus"} and result["bonus"]["state"] == "changed"


@pytest.mark.parametrize("heading", [
    "岗位调整通知书", "## 岗位说明", "【職位說明書】", "一、岗位与职责", "第三条 岗位说明",
    "JOB DESCRIPTION", "2. Position summary", "New job title change notice", "录用通知书",
])
def test_standalone_headings_never_supply_a_job_title(heading):
    before = "职位：采购专员"
    just_title = heading + "\n\n月薪 8000 元"
    missing = topics(before, just_title)["role"]
    assert missing["state"] == "absent" and missing["after_lines"] == []
    actual = topics(before, just_title + "\n职务：供应链主管")["role"]
    assert actual["state"] == "changed" and actual["after_lines"] == [4]


def test_nonempty_fields_and_blanks_are_not_discarded_as_headings():
    before = "岗位：采购专员"
    assert topics(before, "岗位说明：采购专员")["role"]["state"] == "same"
    for blank in ("岗位：", "职位：____", "职位待定"):
        assert topics(before, blank)["role"]["state"] == "unclear"


def test_unpaired_and_reordered_materials():
    doc = "月薪10000元\n每周工时40小时"
    single = review(doc)
    assert not single["paired"] and {r["state"] for r in single["items"]} == {"present"}
    assert "location" in single["missing"] and "salary" not in single["missing"]
    paired = topics(doc, "每周工时40小时\n月薪 10K")
    assert paired["salary"]["before_lines"] == [1] and paired["salary"]["after_lines"] == [2]
    assert paired["salary"]["state"] == paired["hours"]["state"] == "same"


def test_sensitive_inline_fields_and_long_heading_before_clause():
    result = review("文"*400+" 员工王浩签订月薪 13000 工号EMP00548",
                    "Employee: Anne Lee monthly salary 14000")
    text = json.dumps(result, ensure_ascii=False)
    assert all(item not in text for item in ("王浩","EMP00548","Anne Lee"))
    assert result["partial"] and "月薪 13000" in text


def test_single_draft_endpoint_flags_missing_and_ambiguous_information():
    with TestClient(app) as client:
        r = client.post("/api/v3/worker/signing/check",
                        data={"text":"\n\n试用期另行协商。\n每周工作四十小时。","lang":"zh-HK"})
        assert r.status_code == 200 and r.json()["items"][0]["line"] == 3
        follow = {r["topic"]:r for r in r.json()["follow_up"]}
        assert "salary" in follow and "hours" not in follow and "試用期" in follow["probation"]["question"]


def test_repeated_conditions_are_bounded_and_omission_is_signalled():
    doc = "岗位：产品经理\n" * 90 + "试用期三个月"
    result = review(doc, "岗位：产品经理\n试用期一个月")
    assert result["partial"]
    items = {i["topic"]:i for i in result["items"]}
    assert len(items["role"]["after"]) == 40 and items["probation"]["after_lines"] == [91]


@pytest.mark.parametrize("lang,label", [("zh-CN","固定月薪"), ("zh-HK","固定月薪"), ("en","Fixed monthly pay")])
def test_scope_and_risk_triggers_without_personal_data(lang, label):
    before = "员工李明月薪10000元，电话 13700005555"
    after = "月薪 11000元，工资卡号6222021122334455\n签约主体：远行贸易有限公司\n地址：香港\n工作地点：深圳"
    result = review(after, before, lang=lang)
    salary = next(r for r in result["items"] if r["topic"]=="salary")
    assert salary["title"] == label and salary["priority"] and result["region"]=="conflict"
    encoded = json.dumps(result, ensure_ascii=False)
    assert all(v not in encoded for v in ("李明","13700005555","6222021122334455","远行贸易有限公司"))


def test_browser_endpoint_is_read_only_and_does_not_call_providers(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("unexpected outbound request or save")
    monkeypatch.setattr("baylabor.llm_router.call_chat_json", fail)
    monkeypatch.setattr("baylabor.worker_archive.save_dossier_state", fail)
    monkeypatch.setattr("socket.create_connection", fail)
    with TestClient(app) as client:
        data = {"kind":"contract", "before":"试用期2个月", "after":"试用期3个月", "lang":"zh-HK"}
        r = client.post(ENDPOINT, json=data)
        assert r.status_code==200 and "no-store" in r.headers["cache-control"]
        assert r.json() == review(**data)
        assert client.post(ENDPOINT,json=data,headers={"sec-fetch-site":"cross-site"}).status_code==403
        assert client.post(ENDPOINT,json=dict(data, after="x"*200001)).status_code==413
        assert client.post(ENDPOINT,content="not json").status_code==415
        raw = '{"after":"private material","after":"other"}'
        assert client.post(ENDPOINT,content=raw,headers={"content-type":"application/json"}).status_code==422
        for change in [{"use_live_llm": True}, {"before":" "}, {"after":"x"*12001},
                       {"kind":"unsupported"}, {"after":["private material"]}, {"region":"other"}]:
            bad = client.post(ENDPOINT, json={**data,**change})
            assert bad.status_code == 422 and bad.json() == {"detail":"invalid_materials"}



@pytest.mark.parametrize("topic,distractor,actual", [
    ("role", "面试官职位：财务经理", "职位：客户主管"),
    ("role", "直屬上司職務：行政經理", "職位名稱：人事主任"),
    ("role", "Interviewer’s current job title: Recruiter", "Job title: Interviewer"),
    ("role", "Recruiter's role: Supervisor", "Position: Recruitment Lead"),
    ("role", "直属主管的职位：出纳主管", "主管岗位：财务主管"),
    ("role", "签字人职务：运营总监", "岗位：运营助理"),
    ("location", "Interview location: Central", "Work location: Kowloon"),
    ("location", "Training site location: Sheung Wan", "Workplace: Causeway Bay"),
    ("location", "面試工作地點：柴灣", "常駐地：新界"),
    ("employer", "甲方授权代表：陈大文", "甲方：某甲科技有限公司"),
    ("employer", "Employer representative: Alex Demo", "Employer: Example Industries"),
    ("hours", "Weekly training: 8 hours", "Weekly working hours: 40"),
])
def test_other_participants_or_administrative_terms_are_not_worker_terms(topic, distractor, actual):
    same = topics(distractor+"\n"+actual, actual+"\n"+distractor)[topic]
    assert same["state"] == "same"
    assert same["before_lines"] == [2] and same["after_lines"] == [1]
    assert topics(actual, distractor)[topic]["state"] == "absent"
    assert topics(distractor, actual)[topic]["state"] == "added"


@pytest.mark.parametrize("topic,first,second,expected", [
    ("probation", "Probation period: five months", "試用期五個月", "same"),
    ("probation", "A six-month probation", "试用期三个月", "changed"),
    ("probation", "Probation two to three months", "Probation 3 months", "unclear"),
    ("hours", "每周工作 37 小时 45 分钟", "每週 37.75 小時", "same"),
    ("hours", "每週工作三十八小時三十分鐘", "38.5 hours per week", "same"),
    ("hours", "Hours of work per week: 41 hours and 15 minutes", "每周41.25小时", "same"),
    ("hours", "每周工作 40 小时 30 分钟", "每周工作 40 小时", "changed"),
    ("hours", "每周工作 39 小时 65 分钟", "每周工作 39 小时", "unclear"),
    ("hours", "每周工作 39.5 小时 30 分钟", "每周工作 40 小时", "unclear"),
])
def test_mixed_language_durations(topic, first, second, expected):
    assert topics(first,second)[topic]["state"] == expected


def test_signatory_metadata_stays_masked_even_near_salary():
    report = review("甲方代表：陈大文 月薪 19500 元","Signatory: Alex Demo monthly salary 20200")
    data = json.dumps(report,ensure_ascii=False)
    assert "陈大文" not in data and "Alex Demo" not in data
    assert "19500" in data and "20200" in data
    assert "employer" in report["missing"]



@pytest.mark.parametrize("pending", [
    "雇主全称： 待确定。", "僱主全稱：尚未確認", "聘用单位：有待确认。",
    "Employer: to be determined.", "签约主体：待 確定。",
])
def test_pending_employer_is_not_a_new_entity(pending):
    employer = topics("用人单位：某甲供应有限公司", pending)["employer"]
    assert employer["state"] == "unclear"
    assert employer["after_lines"] == [1]


@pytest.mark.parametrize("lang",["zh-CN","zh-HK","en"])
def test_comparable_terms_have_signed_decimal_changes(lang):
    before="录用通知\n固定月薪 13400 元\n每周工作 39 小时\n工作地点：深圳"
    after="劳动合同\n固定月薪 12900 元\n每周工作 42 小时\n工作地点：深圳"
    result=topics(before,after,lang=lang)
    assert result["salary"]["delta"]=={"before":"13400","after":"12900","change":"-500","unit":"CNY"}
    assert result["hours"]["delta"]=={"before":"39","after":"42","change":"3","unit":"hour"}
    assert "delta" not in result["location"]
    for n,topic in enumerate(("salary","hours"),2):
        assert result[topic]["before_lines"] == result[topic]["after_lines"] == [n]


def test_contract_changes_keep_decimal_precision_and_currency():
    a="Monthly salary: HKD 27,459.90\nWeekly hours: 37.5"
    b="月薪港幣 27,809.99\n每週工作 37 小時 15 分鐘"
    result=topics(a,b)
    assert result["salary"]["delta"]["change"] == "350.09"
    assert result["salary"]["delta"]["unit"]=="HKD"
    assert result["hours"]["delta"]["change"]=="-0.25"
    assert topics("月薪 CNY 13000","月薪 CNY 13000")["salary"]["delta"]["change"]=="0"


@pytest.mark.parametrize("before,after",[
    ("月薪 13600","月薪 13400"),
    ("月薪 13000 元","月薪 12900 元"),
    ("月薪 13000 元","月薪 12900 元\n工作地点：香港"),
    ("月薪 HKD 13000","月薪 CNY 12900"),
    ("月薪 CNY 13000","每月底薪 CNY 12900"),
    ("月薪 CNY 13000","月薪 CNY 12900（税后）"),
    ("月薪 CNY 13000","月薪 CNY 12900\n以上薪酬为税后金额"),
    ("月薪 CNY 13000","月薪 CNY 12900，绩效另计 2100"),
    ("月薪 CNY 13000","月薪 CNY 12900\n月薪 12500 至 18000 元"),
    ("月薪 CNY 13000","月薪 CNY 12900\n月薪 CNY 12900"),
    ("月薪 CNY 13000","月薪 CNY 12900\n月薪 CNY 14000"),
    ("月薪 CNY 13000","月薪：[PRIVATE] 12900 元"),
    ("月薪 CNY 13000","月薪 12*** 元"),
    ("月薪 CNY 13000","工资另议"),
    ("每周 40 小时","每周最多 43 小时"),
    ("每周 40 小时","每周工作 42-45 小时"),
    ("每周 40 小时","每周 44 小时，含 5 小时待命"),
    ("每周 40 小时","每周 39 小时 20 分钟"),
    ("每周 40 小时","每周 45 小时\n每周工时另议"),
])
def test_no_unqualified_delta(before,after):
    assert all("delta" not in row for row in review(after,before)["items"])


@pytest.mark.parametrize("footer",[
    "员工姓名：陈小明", "邮箱：demo@example.invalid", "工资卡号：[ACCT_07]",
    "签字人：林小雨", "联系人手机：13300001234", "联系电话已遮罩", "Employee: Alex Demo",
    "工作地点：香港", "另付 USD 600 住宿补贴", "客户：[PRIVATE]",
])
def test_no_delta_for_sensitive_or_mixed_documents(footer):
    before="固定月薪 CNY 11000\n每周 42 小时"
    after="固定月薪 CNY 12100\n每周 40 小时\n"+footer
    assert all("delta" not in row for row in review(after,before)["items"])


def test_api_uses_same_change_guard_as_pure_comparison():
    req={"before":"月薪 10400 元\n每周 40 小时", "after":"月薪 10200 元\n每周 43 小时",
         "region":"PRC", "lang":"zh-CN"}
    with TestClient(app) as client:
        report=client.post(ENDPOINT,json=req)
        assert report.status_code==200
        assert report.json()==review(**req)
        assert {r["topic"]:r["delta"]["change"] for r in report.json()["items"]}=={"salary":"-200","hours":"3"}
