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
