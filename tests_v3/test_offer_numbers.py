"""Qualification before comparison and a reproducible check of gross pay per hour."""
from decimal import Decimal
import pytest

from baylabor.offer_numbers import compare, extract


@pytest.mark.parametrize("text,salary,hours",[
 ("月薪 23,451.67 元。每周工作时间为 38.5 小时。","23451.67","38.5"),
 ("月薪 18000 元（税后），每周工作44小时。",None,"44"),
 ("月薪 18000 元，每周工作约44小时。","18000",None),
 ("每周工时为37.5小时；底薪人民币1.08万","10800","37.5"),
 ("月薪HK$29,000。每週五天工作，每週工作36小時。","29000","36"),
 ("工资每月面议。每周三天 9:30 至18:30。",None,None),
 ("试用期月薪8k；转正后固定月薪10k；每周37小时。","10000","37"),
 ("每周40-46小时，月薪 9k至12k。",None,None),
 ("Monthly base salary CNY 25,555.55. 37.5 hours per week.","25555.55","37.5"),
 ("monthly salary HKD 22,500. Weekly hours: 42.","22500","42"),
 ("月薪 １２３４５ 元，每週工作 ４５ 小時。","12345","45"),
 ("月薪16500元，另付HKD450补贴，周工时42小时。",None,"42"),
 ("月薪 １４５００ 元，每周最多 42 小时。","14500",None),
 ("月薪 12000 元，每周工时 38.5 小时以上。","12000",None),
 ("月薪 25k，另有几千元奖金，未提周工时。","25000",None),
 ("月薪 8 万元，每周工作 172 小时。","80000",None),
 ("A月薪 15000 元。另一人月薪 23000 元，每周42小时。",None,"42"),
 ("月薪HKD 20000元，每週工作40小時。","20000","40"),
 ("月薪 15555.11 元，佣金不确定，每周 40 小时。","15555.11","40"),
])
def test_qualified_amounts(text,salary,hours):
    v=extract(text)
    assert v['base']==(Decimal(salary) if salary else None)
    assert v['hours']==(Decimal(hours) if hours else None)
    if not salary or not hours:
        assert v['rate'] is None


def test_no_mixed_currency_ranking():
    offers=[extract(s) for s in ('月薪12000元，每周40小时','月薪HKD18000，每周44小时')]
    assert compare(offers) is None
    assert compare(offers[:1]) is None


def test_time_and_money_are_independent():
    items=[extract('月薪 14000 元\n周工时40小时'),extract('月薪 15500 元\n周工时50小时')]
    result=compare(items)
    assert result['annual_delta']=='-18000.00' and result['annual_hours']=='-520'
    assert result['extra_hour']=='34.62'
    assert items[0]['pay_lines']==[1] and items[0]['week_lines']==[2]
    assert compare([items[0],items[0]])['extra_hour'] is None



@pytest.mark.parametrize("text,base,hours", [
    ("每月底薪港幣 21,500。每星期工作 38 小時。", "21500", "38"),
    ("基本工資每月為 HKD 18,032.60，週工時 37.5 小時。", "18032.60", "37.5"),
    ("底薪每月：人民币 ２．０５万元；每周工作 42 小时。", "20500", "42"),
    ("基本工资每月 CNY 14.75k，另发餐补 300 元。周工时 37.5 小时。", "14750", "37.5"),
    ("基本工资每月 18000 元，试用期 2 个月，薪酬不变。每周工作 40 小时。", "18000", "40"),
    ("Probationary monthly salary HKD 17500. Monthly base salary after probation: HKD 20,000. Hours per week: 39.", "20000", "39"),
    ("Trial period monthly salary CNY 12,000. Fixed hours per week: 36.", None, "36"),
    ("Monthly salary HKD 24000. At least 41.5 hours per week.", "24000", None),
    ("Weekly hours: 39. Monthly salary HKD 20,000. Annex states HKD 22,000.", None, "39"),
    ("每周工作 40 小时。附件列明 CNY 12200。", None, "40"),
    ("底薪每月 CNY 17000。附件列明 CNY 800 元餐补。每周工作 42 小时。", "17000", "42"),
    ("月薪 18800 元。每周工作 37 小时 30 分钟。", "18800", "37.5"),
    ("月薪 19800 元。每周工作 37 小时 30 分钟左右。", "19800", None),
    ("月薪 19800 元。每周工作 37 小时 65 分钟。", "19800", None),
    ("月薪 19800 元。每周工作 37.25 小时 30 分钟。", "19800", None),
    ("月薪 19800 元。每周工作 38 小时 20 分钟。", "19800", None),
    ("Monthly salary CNY 16000. 36 hours 45 minutes per week.", "16000", "36.75"),
    ("合約寫每週39小時，現行附錄寫每週45小時。每月底薪港幣20000。","20000",None),
    ("每星期工作 39 小時，固定月薪港幣22000，另有人民幣 250 津貼。",None,"39"),
    ("Monthly salary HKD 18000. 35 to 42 hours per week.","18000",None),
])
def test_independent_week_and_gross_pay_evidence(text, base, hours):
    result = extract(text)
    assert result["base"] == (Decimal(base) if base else None)
    assert result["hours"] == (Decimal(hours) if hours else None)
    assert (result["rate"] is not None) == bool(base and hours)
    if not base:
        assert result["pay_lines"] == []
    if not hours:
        assert result["week_lines"] == []


def test_probation_and_other_payment_line_positions():
    result = extract("Probationary monthly salary CNY 9500.\nMonthly salary after probation CNY 12250.\nSeparate bonus CNY 500.\nHours per week: 37.5.")
    assert result["base"] == Decimal("12250") and result["pay_lines"] == [2]
    assert result["hours"] == Decimal("37.5") and result["week_lines"] == [4]


def test_pay_immediately_before_a_clock_time():
    from baylabor.offer_numbers import extract
    for text, expected in (
        ("月薪 CNY 16250，8:45 到 18:00，休息待定",16250),
        ("底薪 HKD 23,500,12:30 至 20:30",23500),
        ("固定月薪为16800，09：30 到 18：30",16800),
        ("底薪 123,45 元",None),
    ):
        x=extract(text)
        assert x["base"] == expected
        assert x["hours"] is None and x["rate"] is None
