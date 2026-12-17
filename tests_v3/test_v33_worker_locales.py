"""Offline tests for bilingual intake, evidence and exports. Synthetic cases only."""
from io import BytesIO
from uuid import uuid4
import re
import pytest
from docx import Document
from fastapi.testclient import TestClient

from baylabor.api import app
from baylabor.worker_advisor import _extract_worker_numbers as parse
from baylabor.worker_archive import get_dossier_if_exists
from baylabor.worker_paycheck_check import _extract_payslip_components_from_text as read_pay

BASE = "/api/v3/worker/"
EN = "I worked in Shenzhen for three years. I earn CNY 10,000 a month. My employer offered me CNY 30,000 to leave."
HK = "我喺深圳做咗三年，月入一萬蚊，公司話畀我三萬蚊叫我走，應唔應該接受？"
ZH = "我在深圳工作三年，月薪一万，公司给我三万让我离职。"

@pytest.fixture
def case():
    with TestClient(app) as client:
        did = "locale_" + uuid4().hex[:10]
        try:
            yield client, did
        finally:
            client.delete(BASE + "dossiers/" + did)

def chat(case, message, lang="en", region="PRC", upload=None, **kw):
    c,did=case
    payload=dict(dossier_id=did, message=message, ui_lang=lang, jurisdiction=region, business_date="2026-12-17", **kw)
    if region=="PRC":
        payload.update(city="深圳")
    if upload is None:
        r=c.post(BASE+"consult",json=payload)
    else:
        r=c.post(BASE+"consult-with-file",data=payload,files={"file":upload})
    assert r.status_code==200, r.text[:240]
    return r.json()

def doc(case,lang,missing=False,status=200,**kw):
    c,did=case
    payload=dict(dossier_id=did, export_kind="missing_checklist" if missing else "personal_report",**kw)
    if lang:
        payload.update(ui_lang=lang)
    r=c.post(BASE+"report.docx",json=payload)
    assert r.status_code==status,r.text[:160] if r.status_code!=200 else "unexpected success"
    if status!=200:
        return r.json()["detail"]
    d=Document(BytesIO(r.content))
    return "\n".join(p.text for p in [*d.sections[0].header.paragraphs,*d.paragraphs,*d.sections[0].footer.paragraphs])+ "\n"+"\n".join(c.text for table in d.tables for row in table.rows for c in row.cells)

def result(data):
    return next(c["data"] for c in data["cards"] if c["card_type"]=="departure_rights")

@pytest.mark.parametrize("s,expected",[
    ("Am I eligible for a redundancy payment?",None),("What is wrongful termination?",None),
    ("我係咪有遣散費？",None),("公司會唔會裁員？",None),("I was not made redundant","__RETRACT__"),
    ("我冇被裁員","__RETRACT__"),("I haven't been laid off","__RETRACT__"),
    ("I was made redundant.","redundancy"),("I was laid off.","redundancy"),
    ("I resigned voluntarily.","voluntary_resignation"),("我唔係自己辭職，係公司裁員","redundancy"),
    ("I was offered a mutual separation agreement.","mutual_agreement_proposed"),
    ("If I resign what happens?","unverified_hypothetical"),("如果公司裁員，我有幾多遣散費？","unverified_hypothetical"),
    ("If I am made redundant, can I claim severance?","unverified_hypothetical"),
])
def test_inquiry_or_event(s,expected):
    assert parse(s).get("dismissal_nature")==expected

@pytest.mark.parametrize("lang,text",[("zh-CN",ZH),("en",EN),("zh-HK",HK)])
def test_same_facts_three_languages(case,lang,text):
    r=chat(case,text,lang)
    dep=result(r)
    assert (dep["currency"], dep["company_offer_amount"],dep["total_estimated_or_verified"])==("CNY",30000,30000)
    v=r["dossier_version"]
    en=doc(case,"en",expected_version=v)
    hk=doc(case,"zh-HK",expected_version=v)
    cn=doc(case,None,expected_version=v)
    assert "CNY 30,000.00" in en and "CNY 30,000.00" in hk and "30,000.00" in cn
    assert "Personal employment review" in en and not re.search(r"[\u3400-\u9fff]",en)
    assert "個人勞工權益" in hk and "服務月數" in hk and "僱主" in hk and "個人" not in cn
    assert "HKD" not in en+hk and case[1] in en and f"v{v}" in en+hk
    assert get_dossier_if_exists(case[1])["version"]==v

@pytest.mark.parametrize("lang",["en","zh-HK"])
def test_revision_history_and_downloads(case,lang):
    chat(case,EN)
    def upload(name,wage):
        return chat(case,"Please recheck the settlement.",lang,upload=(name,f"Payslip for 2026-11. Basic salary CNY {wage:,}. Monthly salary CNY {wage:,}.".encode(),"text/plain"))
    first=upload("pay.txt",16000)
    assert first["status"]=="needs_confirmation"
    assert "paused" in doc(case,"en",status=409)
    r=chat(case,"Use the payslip",lang,confirmed_overrides={"monthly_wage":16000})
    assert result(r)["total_estimated_or_verified"]==48000
    old=r["dossier_version"]
    assert upload("revised.txt",12000)["status"]=="needs_confirmation"
    assert "暫停" in doc(case,"zh-HK",status=409)
    text=doc(case,lang,True)
    for s in ("10,000.00","16,000.00","12,000.00","pay.txt","revised.txt"):
        assert s in text
    assert "48,000" not in text and "36,000" not in text
    r=chat(case,"Use revised pay",lang,confirmed_overrides={"monthly_wage":12000})
    assert result(r)["total_estimated_or_verified"]==36000
    doc(case,lang,status=409,expected_version=old)
    doc(case,lang,status=409,expected_jurisdiction="HK")
    doc(case,lang,status=409,expected_business_date="2026-01-01")
    text=doc(case,lang)
    assert "36,000.00" in text and "48,000" not in text
    assert ("Selected by you" if lang=="en" else "本人已選定") in text
    r=chat(case,"Undo",lang,withdraw_confirmations=["monthly_wage"])
    doc(case,lang,status=409)
    assert "12,000.00" in doc(case,lang,True)

@pytest.mark.parametrize("lang,s",[
    ("en","I started on 2026-03-01. My first four complete weeks with the same employer were 14/18/20/18 and 18/18/20/14 hours. Check 468."),
    ("zh-HK","我喺香港同一僱主新入職，2026-03-01 入職，已計入應計缺勤，首四個完整星期 14/18/20/18 同 18/18/20/14，核對 468。")
])
def test_hours_only(case,lang,s):
    dep=result(chat(case,s,lang,"HK"))
    assert [i["result"]["is_continuous"] for i in dep["continuous_contract_comparisons"]]==[False,True]
    text=doc(case,lang)
    assert ("Below the hours threshold" if lang=="en" else "未符合工時要求") in text
    assert ("rolling four-week total" if lang=="en" else "連續四星期總工時") in text
    assert "CNY" not in text and "severance" not in text and "遣散費" not in text
    r=chat(case,"Correction 18/18/20/18",lang,"HK")
    assert not result(r)["continuous_contract_comparisons"]
    assert "14 / 18" not in doc(case,lang)

@pytest.mark.parametrize("lang,question,answer",[
    ("en","I started on 2022-05-01 and my last day was 2026-08-01. I earned HK$22,000 a month. Am I eligible for a redundancy payment?","I was made redundant."),
    ("zh-HK","2022-05-01入職，2026-08-01離職，月薪港幣22,000，我係咪有遣散費？","我被裁員。")
])
def test_no_presumed_redundancy(case,lang,question,answer):
    dep=result(chat(case,question,lang,"HK"))
    assert dep["total_estimated_or_verified"] is None and not dep["line_items"]
    dep=result(chat(case,answer,lang,"HK"))
    assert dep["currency"]=="HKD" and dep["total_estimated_or_verified"]>0
    en=doc(case,"en")
    hk=doc(case,"zh-HK")
    assert "Severance before transition" in en and "轉制前遣散費" in hk
    assert "CNY" not in en+hk and not re.search(r"[\u3400-\u9fff]",en)
    assert f'{dep["total_estimated_or_verified"]:,.2f}' in en and f'{dep["total_estimated_or_verified"]:,.2f}' in hk

@pytest.mark.parametrize("s",["Contract basic salary HK$10,000. Payslip basic pay HK$9,000. Gross pay HK$9,500. Net pay HK$8,500.","合約底薪港幣10,000，糧單基本薪金港幣9,000，應發薪金9,500，實收薪金8,500。"])
def test_pay_fields(s):
    d=read_pay(s)
    assert [d[x] for x in ("contract_basic_salary","payslip_basic_salary","gross_pay","net_pay")]==[10000,9000,9500,8500]
    assert read_pay("Contract base pay CNY 8,000.")["payslip_basic_salary"] is None

def test_pay_report(case):
    c,did=case
    r=c.post(BASE+"paycheck-check",json=dict(dossier_id=did,wage_period="2026-11",jurisdiction="PRC",city="深圳",contract_basic_salary=8000,payslip_basic_salary=7500,gross_pay=8200,net_pay=6950,absence_days=1.5,attendance_status="has_absence"))
    assert r.status_code==200
    for lang in ("en","zh-HK"):
        body=doc(case,lang)
        assert "551.72" in body and "500.00" in body and "1.5" in body and "HKD" not in body

def test_cross_border_and_currency(case):
    chat(case,EN)
    assert chat(case,"I work in Shenzhen but signed with a Hong Kong company.")["status"]=="needs_human_legal_review"
    assert "Cross-border" in doc(case,"en",True)
    assert "跨境" in doc(case,"zh-HK",True)
    doc(case,"en",status=409)

def test_wrong_region(case):
    assert chat(case,"我喺香港返工，月薪港幣20000。","zh-HK")["status"]=="needs_region_confirmation"
    assert "發薪貨幣" in doc(case,"zh-HK",True)
    doc(case,"zh-HK",status=409)

def test_demo_marker(case):
    chat(case,"Sample",use_sample=True,task_focus="departure")
    assert "SAMPLE DATA" in doc(case,"en")
    assert "示例資料" in doc(case,"zh-HK",True)

def test_unreadable(case):
    r=chat(case,"Please check",upload=("scan.png",b"not an image","image/png"))
    assert r["status"]=="unreadable_file" and "not been reviewed" in r["assistant_reply"]
    assert not r["can_export_formal_report"]

def test_unsupported_language(case):
    doc(case,"xx",status=422)
    assert "not found" in doc(case,"en",status=404)


@pytest.mark.parametrize("s",["My annual salary is CNY 125,000.", "My salary is CNY 130,000 per year.", "My yearly base salary is 126,000."])
def test_annual_is_not_monthly(s):
    from baylabor.evidence_agent import extract_fields_from_text
    assert "monthly_wage" not in parse(s)
    assert "monthly_wage" not in extract_fields_from_text(s)

@pytest.mark.parametrize("s",["I joined on 1 May 2022 and my last day was August 1, 2026.", "My last day was 1 Aug 2026 and I joined on 1st May 2022.", "我2026-08-01離職，2022-05-01入職。"])
def test_unambiguous_dates(s):
    x=parse(s)
    assert x["hire_date"]=="2022-05-01" and x["termination_date"]=="2026-08-01"

@pytest.mark.parametrize("s",["人工係一萬二千蚊。","我搵港幣12,000蚊一個月。","I earned HK$12,000 per month."])
def test_colloquial_pay(s):
    assert parse(s)["monthly_wage"]==12000

@pytest.mark.parametrize("s",["I was made redundant. I worked my full notice period.","我被裁員，已經做滿通知期。"])
def test_notice_already_worked(case,s):
    dep=result(chat(case, "I joined on 1 May 2022 and my last day was 1 August 2026. I earned HK$22,000 a month. "+s,region="HK"))
    assert dep["line_items"] and "HK_NOTICE_PAY" not in {x["code"] for x in dep["line_items"]}

@pytest.mark.parametrize("s",["Review my employment contract. One-year contract with a three-month probation period. No social insurance during probation.", "請睇合約。一年合約，試用期三個月，試用期暫不繳納社會保險。"])
def test_contract_checks_and_original_text(case,s):
    r=chat(case,s)
    assert r["status"]=="ok"
    en=doc(case,"en")
    hk=doc(case,"zh-HK")
    assert "Probation length" in en and "Insurance during probation" in en
    assert "試用期長度" in hk and "試用期社保" in hk
    assert "Original text" in en and "原文節錄" in hk

def test_traditional_upload_and_correction(case):
    chat(case,HK,"zh-HK")
    r=chat(case,"請重新計算。","zh-HK",upload=("record.txt","糧單，基本薪金人民幣16,000。".encode(),"text/plain"))
    assert r["status"]=="needs_confirmation"
    chat(case,"選用糧單金額","zh-HK",confirmed_overrides={"monthly_wage":16000})
    assert chat(case,"我揀錯，月薪其實係一萬二千蚊。","zh-HK")["status"]=="needs_confirmation"
    assert "12,000.00" in doc(case,"en",True)
