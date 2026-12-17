"""Localised personal reports. Use only existing case data, never rerun a calculation."""
from __future__ import annotations

import re
from datetime import date
from io import BytesIO

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from .privacy_vault import EphemeralPrivacyVault

_LABEL = {
    "PRC": ("Mainland China", "中國內地"), "HK": ("Hong Kong", "香港"),
    "深圳": ("Shenzhen", "深圳"), "广州": ("Guangzhou", "廣州"), "上海": ("Shanghai", "上海"),
    "北京": ("Beijing", "北京"), "杭州": ("Hangzhou", "杭州"),
    "user_input": ("Your statement", "本人陳述"), "narrative": ("Original statement", "本人原先陳述"),
    "sample_demo": ("Sample data", "示例資料"), "confirmed_by_user": ("Selected by you", "本人已選定"),
    "uploaded_document": ("From an upload", "擷取自上載檔案"),
    "已核实": ("Checked", "已核對"), "条件性估算": ("Conditional estimate", "有條件估算"),
    "待补资料": ("More details needed", "尚欠資料"), "待专业复核": ("Professional review needed", "須專業覆核"),
    "待确认": ("Confirmation needed", "尚待確認"), "待核实": ("Unverified", "尚待核實"),
    "hire_date": ("Start date", "入職日期"), "termination_date": ("Last working day", "最後工作日"),
    "tenure_years": ("Service in years", "服務年資（年）"), "tenure_months": ("Months of service", "服務月數"),
    "resolved_entity_jurisdiction": ("Region after review", "覆核後選定的地區"),
    "monthly_wage": ("Monthly pay", "月薪"), "avg_wage_12m": ("12-month average gross pay", "過去 12 個月平均應發薪金"),
    "company_offer_amount": ("Employer’s offer", "僱主提出的金額"), "unused_annual_leave_days": ("Unused leave (days)", "未放年假（日）"),
    "dismissal_nature": ("Reason for leaving", "離職原因"), "written_contract_status": ("Written contract", "書面僱傭合約"),
    "weekly_hours": ("Hours by week", "每星期工時"), "weekly_hours_sequences": ("Weekly records", "各組每星期工時"),
    "prior_3w_hours_468": ("Previous three weeks", "對上三星期工時"),
    "is_new_employment_468": ("First four weeks", "入職首四個星期"),
    "has_variable_pay_or_disregarded_periods": ("Variable pay or exclusions", "浮動薪酬或須剔除的期間"),
    "hourly_wage_hkd": ("Hourly pay", "時薪"), "employer_mandatory_mpf_hkd": ("Employer’s mandatory MPF", "僱主強積金強制性供款"),
    "signed": ("Signed", "已簽署"), "confirmed_unsigned": ("Unsigned", "未簽署"),
    "voluntary_resignation": ("Voluntary resignation", "自願辭職"), "redundancy": ("Redundancy", "裁員"),
    "mutual_agreement_proposed": ("Under negotiation", "仍在商討"), "mutual_agreement": ("Mutual agreement", "雙方協議離職"),
    "unilateral_illegal": ("Alleged unlawful dismissal", "指稱遭違法解僱"), "summary_dismissal": ("Summary dismissal", "即時解僱"),
    "unverified_hypothetical": ("Hypothetical only", "僅屬假設"),
    "contract_basic_salary": ("Contractual base pay", "合約底薪"), "payslip_basic_salary": ("Base pay on payslip", "糧單底薪"),
    "gross_pay": ("Gross pay", "應發薪金"), "net_pay": ("Net pay", "實收薪金"), "allowances": ("Allowances", "津貼"),
    "deductions": ("Deductions", "扣款"), "reimbursements": ("Reimbursements", "實報實銷款項"),
    "hours_worked": ("Hours worked", "工作時數"), "absence_days": ("Days absent", "缺勤日數"), "wage_period": ("Pay period", "糧期"),
    "PRC_N_EST": ("Economic compensation (N)", "經濟補償金（N）"), "PRC_2N_EST": ("Unlawful dismissal (2N)", "違法解除賠償金（2N）"),
    "PRC_ANNUAL_LEAVE_EST": ("Unused leave adjustment", "未放年假差額"),
    "HK_SP_PRE": ("Severance before transition", "轉制前遣散費"), "HK_SP_POST": ("Severance after transition", "轉制後遣散費"),
    "HK_LSP_PRE": ("Long service before transition", "轉制前長期服務金"), "HK_LSP_POST": ("Long service after transition", "轉制後長期服務金"),
    "HK_NOTICE_PAY": ("Payment in lieu of notice", "代通知金"), "HK_UNPAID_WAGES": ("Outstanding wages", "欠薪"),
    "HK_ANNUAL_LEAVE": ("Unused leave pay", "未放年假薪酬"), "HK_ANNUAL_LEAVE_VOLUNTARY_EST": ("Unused leave pay", "未放年假薪酬"),
    "HK_RL_01_POST_MPF_OFFSET": ("MPF offset after transition", "轉制後強積金抵銷"),
    "HK_RL_02_OUTDATED_418": ("Old continuous contract test", "舊有連續性合約準則"),
    "HK_RL_03_BELOW_SMW_2026": ("Minimum wage", "最低工資"), "HK_RL_04_713_EXCLUSION": ("Average pay exclusions", "平均工資剔除項目"),
    "HK_RL_05_UNLAWFUL_SUMMARY_DISMISSAL": ("Summary dismissal terms", "即時解僱條款"),
    "HK_RL_06_7DAY_PAY_VIOLATION": ("Final pay deadline", "支付尾糧期限"),
    "HK_RL_07_ANNUAL_LEAVE_FORFEIT": ("Forfeiture of leave", "年假作廢條款"),
    "PRC_RL_08_SOCIAL_INSURANCE_WAIVER": ("Social insurance waiver", "放棄社保條款"),
    "PRC_WK_PROBATION_CAP": ("Probation length", "試用期長度"), "PRC_WK_NO_SOCIAL_INSURANCE_PROBATION": ("Insurance during probation", "試用期社保"),
    "HK_WK_PROBATION_INFO": ("Probation terms", "試用期條款"), "MANUAL_REVIEW_NON_COMPETE": ("Non-compete restrictions", "競業限制"),
    "MANUAL_REVIEW_EQUITY_IP": ("Equity or IP rights", "股權或知識產權"),
    "BASIC_SALARY_DIFF_EXPLAINED_ADJUSTMENT": ("Check the agreed pay adjustment.", "請核對已議定的調薪安排。"),
    "BASIC_SALARY_DIFF_ABSENCE_RECHECKED": ("Check the leave type and the deduction for absence.", "請核對假期類別及缺勤扣薪方式。"),
    "BASIC_SALARY_DIFF_SUSPECTED_SHORTPAY": ("Possible shortfall in base pay. Ask for a breakdown.", "底薪可能少付，請索取明細。"),
    "BASIC_SALARY_DIFF_PENDING": ("Check attendance and pay adjustments.", "請核對出勤及調薪紀錄。"),
    "BASIC_SALARY_HIGHER": ("Payslip base pay exceeds contract pay.", "糧單底薪高於合約底薪。"),
    "BASIC_SALARY_MATCH": ("Base pay matches the contract.", "底薪與合約相符。"),
    "REIMBURSEMENT_SEPARATED": ("Reimbursements are shown separately.", "實報實銷款項已另列。"),
    "NET_EXCEEDS_GROSS": ("Net pay exceeds gross pay. Check each item.", "實收薪金高於應發薪金，請逐項核對。"),
    "IMPLIED_DEDUCTION_CHECK": ("Reconcile deductions with the payslip.", "請逐項核對糧單扣款。"),
    "HK_SMW_CHECK": ("Review pay against hours worked.", "請按工時核對薪酬。"),
    "HK_468_CHECK": ("Review the weekly hours record.", "請核對每星期工時。"),
    "PRC_CONTRACT_SIGNED": ("Contract recorded as signed.", "已記錄簽署合約。"),
    "PRC_CONTRACT_UNSIGNED": ("Contract recorded as unsigned.", "已記錄尚未簽約。"),
    "PRC_CONTRACT_MISSING_RECORD": ("Confirm whether a contract was signed.", "請確認是否已簽約。"),
}

_MONEY = {"monthly_wage","company_offer_amount","avg_wage_12m","hourly_wage_hkd","employer_mandatory_mpf_hkd",
          "contract_basic_salary","payslip_basic_salary","gross_pay","net_pay","allowances","deductions","reimbursements"}

def _article_number(text: str) -> str:
    """Render the short article numbers used in the existing statute labels."""
    if text.isdecimal():
        return text
    digits = "零一二三四五六七八九"
    if "十" not in text:
        return "".join(str(digits.index(ch)) for ch in text)
    high, _, low = text.partition("十")
    if len(high)>1 or len(low)>1 or "十" in low:
        return text
    return str(10 * digits.index(high or "一") + digits.index(low or "零"))


def export_localized(case: dict, lang: str, *, checklist: bool) -> bytes:
    """Render a view of a snapshot. Mandatory export guards live in docx_exporter."""
    en = lang == "en"
    def tr(a, b):
        return a if en else b
    def label(k, fallback=None):
        return tr(*_LABEL[k]) if k in _LABEL else fallback or tr("To verify", "尚待核實")
    vault = EphemeralPrivacyVault()
    def safe(x):
        return vault.sanitize_and_mask(str(x or ""))
    region = case.get("jurisdiction")
    hk = region == "HK"
    cur = {"PRC":"CNY", "HK":"HKD"}.get(region, "")
    area = " · ".join(filter(None, (label(region), label(case["city"]) if region == "PRC" and case.get("city") else "", cur)))
    facts = case.get("facts") or {}
    dep = case.get("last_departure_check") or {}
    cc = case.get("last_contract_check") or {}
    pay = {k:v for k,v in (case.get("monthly_paychecks") or {}).items() if isinstance(v,dict) and v.get("jurisdiction")==region and v.get("currency", cur)==cur}
    def val(obj):
        return obj.get("value") if isinstance(obj,dict) else obj
    def value(k, x):
        x = val(x)
        if isinstance(x, bool):
            return tr("Yes","是") if x else tr("No","否")
        if isinstance(x,(float,int)):
            return f"{cur} {x:,.2f}" if k in _MONEY else f"{x:g}"
        if isinstance(x,list):
            return ("  |  " if x and isinstance(x[0],list) else " / ").join(value(k,i) for i in x)
        if x is None:
            return "—"
        return label(x, safe(x)) if isinstance(x,str) else "—"
    doc = Document()
    sec = doc.sections[0]
    sec.page_width,sec.page_height = Mm(210), Mm(297)
    sec.left_margin=sec.right_margin=Mm(19)
    sec.top_margin,sec.bottom_margin=Mm(20),Mm(20)
    style = doc.styles["Normal"]
    style.font.name="Calibri"
    style.font.size=Pt(10.5)
    style.font.color.rgb=RGBColor.from_string("253B51")
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft JhengHei")
    spelling=OxmlElement("w:lang")
    spelling.set(qn("w:val"), "en-GB" if en else "zh-HK")
    spelling.set(qn("w:eastAsia"),"zh-HK")
    style.element.rPr.append(spelling)
    style.paragraph_format.space_after=Pt(5)
    style.paragraph_format.line_spacing=1.12
    def run(p,text,size,color,bold=False):
        r=p.add_run(text)
        r.bold=bold
        r.font.size=Pt(size)
        r.font.color.rgb=RGBColor.from_string(color)
        return r
    def line(text,color="253B51",size=10.5,bold=False,heading=False):
        p=doc.add_paragraph()
        p.paragraph_format.keep_together=True
        if heading:
            p.paragraph_format.keep_with_next=True
            p.paragraph_format.space_before=Pt(8)
        run(p,text,size,color,bold)
    def head(text):
        line(text, "00685F", 13, True, True)
    def table(titles, rows, widths):
        if not rows:
            return
        tab=doc.add_table(rows=0,cols=len(titles))
        tab.autofit=False
        for col,width in zip(tab.columns,widths):
            col.width=Mm(width)
        for i,items in enumerate([titles,*rows]):
            row=tab.add_row()
            pr=row._tr.get_or_add_trPr()
            pr.append(OxmlElement("w:cantSplit"))
            if i==0:
                pr.append(OxmlElement("w:tblHeader"))
            for j,(cell,txt) in enumerate(zip(row.cells,items)):
                cell.width=Mm(widths[j])
                shade=OxmlElement("w:shd")
                shade.set(qn("w:fill"),"173650" if i==0 else ("F0F5F8" if i%2 else "F9FBFC"))
                cell._tc.get_or_add_tcPr().append(shade)
                p=cell.paragraphs[0]
                p.paragraph_format.space_before=Pt(3)
                p.paragraph_format.space_after=Pt(3)
                p.paragraph_format.keep_with_next=(i==0)
                run(p,str(txt),9.5,"FFFFFF" if not i else "193951",i==0 or j==0)
    title = tr("Evidence checklist", "補交資料及核實清單") if checklist else tr("Personal employment review", "個人勞工權益核對報告")
    doc.core_properties.title=title
    doc.core_properties.author="BayLabor Guard"
    run(sec.header.paragraphs[0], "BAYLABOR GUARD     /     "+tr("PERSONAL REVIEW","個人權益核對")+"     •     "+area,9,"0C726B",True)
    foot=sec.footer.paragraphs[0]
    run(foot,tr("For reference only. Seek professional advice before acting.","僅供參考。如有疑問，請先徵詢專業意見。")+"    •    "+tr("Page ","頁 "),8.5,"52697F")
    page=OxmlElement("w:fldSimple")
    page.set(qn("w:instr"),"PAGE")
    foot._p.append(page)
    line(title,"16334C",21,True,True)
    version=case.get("version") or 1
    line(f"{tr('Case','個案')}  {safe(case.get('dossier_id'))}   /   v{version}     •     {case.get('business_date') or date.today().isoformat()}     •     {safe(case.get('policy_version') or dep.get('policy_version'))}", "50677A",9)
    if case.get("is_sample_demo") or any(isinstance(v,dict) and v.get("source")=="sample_demo" for v in facts.values()) or any(x.get("is_sample_demo") for x in [dep,cc,*pay.values()]):
        line(tr("SAMPLE DATA   ·   For demonstration only. Start a new case for your own records.","含示例資料，僅供示範。請另開個案並輸入本人的實際資料。"),"A33B32",11,True)
    def source_name(s):
        if s in _LABEL:
            return label(s)
        if s and ":" in s:
            return tr("File  ","原檔  ")+safe(s.split(":",1)[1])
        return tr("Uploaded record","上載紀錄")
    def hours(result):
        if not result:
            return
        comps = result.get("continuous_contract_comparisons") or [{"result": result.get("continuous_contract_check") or result.get("hk_continuous_check")}]
        if not comps[0].get("result"):
            return
        head(tr("Weekly hours and continuous employment", "每星期工時與連續性合約"))
        for idx,obj in enumerate(comps):
            check=obj["result"]
            flag=check.get("is_continuous")
            outcome=tr("Meets the hours test","符合工時要求") if flag is True else tr("Below the hours threshold","未符合工時要求") if flag is False else tr("Earlier records needed","尚欠較早的工時紀錄")
            total=check.get("total_4w_hours")
            line(f"{chr(65+idx)}   ·   {total:g} {tr('hours','小時')}   ·   {outcome}" if total is not None else outcome, bold=True)
            details=[]
            for w in check.get("week_by_week") or []:
                tag=w.get("result","")
                msg={"PASS_17H":tr("Weekly threshold met","符合每星期工時要求"),"PASS_18H":tr("Weekly threshold met","符合每星期工時要求"),
                     "PASS_ROLLING_68H":tr("Met using the rolling four-week total","按連續四星期總工時計算後符合要求"),
                     "FAIL_FIRST_3W_BELOW_17H":tr("Below 17 hours in the first three weeks","入職首三星期內，該星期不足 17 小時")}.get(tag)
                details.append((w["week_index"],f'{w["hours"]:g}',msg or (tr("Below threshold","未達要求") if tag.startswith("FAIL") else tr("Check the preceding three weeks","請核對之前三星期的工時"))))
            table([tr("Week","星期"),tr("Hours","時數"),tr("Check","核對結果")],details,(25,25,122))
        line(tr("Confirm the records cover the same employer and include qualifying absences. Benefits have separate conditions.","請確認工時來自同一僱主，並已計入應計的缺勤時數。各項福利另有資格要求。"))
    only_hours=bool(dep.get("continuous_contract_check") and not dep.get("line_items") and not dep.get("excluded_items"))
    def rate_check(obj):
        smw = obj.get("smw_check") or obj.get("hk_smw_check") or {}
        rate = smw.get("applicable_smw_hkd")
        if rate is None or not hk:
            return
        if smw.get("compliant") is None:
            msg = tr("Confirm total working hours and pay that counts towards the minimum wage for the same pay period.",
                     "請核對同一糧期的總工時及可計入最低工資的薪酬。")
        else:
            msg = tr("Hourly threshold met.","符合時薪要求。") if smw["compliant"] else tr("Possible shortfall. Check the pay and hours records.","薪酬可能不足，請核對工時及糧單。")
        line(tr(f"Hourly benchmark used in this check  HKD {rate:,.2f}   ·   ",f"本次核對採用的時薪標準  HKD {rate:,.2f}   ·   ")+msg)
    if checklist:
        active=case.get("active_conflicts") or []
        held=case.get("human_review_hold") or case.get("region_review_hold")
        unresolved = [(month,c) for month,rec in sorted(pay.items()) for c in rec.get("field_conflicts") or []]
        if active or held or unresolved or case.get("pending_task") or case.get("last_response_status") in {"confirmation_withdrawn","needs_confirmation","needs_human_legal_review","needs_region_confirmation","invalidated_region_changed"}:
            line(tr("Report paused until the open issues are resolved.","請先核實以下事項，期間暫停匯出金額報告。"),"A33B32",11,True)
        if case.get("human_review_hold"):
            head(tr("Cross-border employment review","跨境僱傭關係覆核"))
            line(tr("Arrange professional review of the contracting employer, work location and paying entity. Bring the signed contract, assignment letters and bank records.","請備妥已簽署的合約、派駐文件及銀行紀錄，交由專業人士核對簽約僱主、工作地點及發薪機構。"))
        if case.get("region_review_hold"):
            head(tr("Confirm the work location and currency","核實工作地點及發薪貨幣"))
            line(tr("Check the selected region against the contract and payslip. A change of language does not change the case region.","請按合約和糧單核對適用地區。切換語言不會改變個案地區。"))
        if case.get("last_response_status")=="confirmation_withdrawn":
            line(tr("Your previous choice was withdrawn. Check the sources again.","已撤回上次選擇，請重新核對資料來源。"))
        for cf in active:
            k=cf.get("field_key")
            head(label(k)+"   ·   "+tr("Conflicting records","紀錄不一致"))
            rows=[]
            candidates=cf.get("candidates") or []
            if candidates:
                for c in candidates:
                    origin=c.get("source") or c.get("label")
                    rows.append((source_name(origin),value(k,c)))
            else:
                rows=[(tr("Original or previous choice","原先陳述或上次選擇"),value(k,cf.get("narrative_value"))),
                      (source_name(cf.get("document_source")),value(k,cf.get("document_value")))]
            table([tr("Source","資料來源"),tr("Value to check","待核實數值")], rows,(108,64))
            if cf.get("narrative_value") is not None and "此前已确认" in str(cf.get("narrative_basis_note")):
                line(tr("Previous selection   ","上次選擇   ")+value(k,cf.get("narrative_value")))
            line(tr("Check the original and revised records. Confirm which figure applies and keep the supporting document.","請核對原件及修訂版本，確認應採用的數值，並保留相關憑證。"))
        if unresolved:
            head(tr("Pay records for the same period","同一糧期的不同紀錄"))
            table([tr("Period","糧期"),tr("Item","項目"),tr("On file","原有紀錄"),tr("New record","新紀錄")],
                  [(m,label(c["field_key"]),value(c["field_key"],c.get("existing_value"))," / ".join(value(c["field_key"],x) for x in [c.get("uploaded_value"),*(c.get("additional_candidates") or [])])) for m,c in unresolved],(29,53,45,45))
        head(tr("What to collect","要準備的資料"))
        tasks=[]
        if only_hours:
            tasks.append(tr("Timesheets for each week and any preceding weeks needed for the check. Include qualifying absences.","每星期的考勤表及核對所需的較早紀錄，並列明應計缺勤時數。"))
            tasks.append(tr("Employment start date and evidence that the records relate to the same employer.","入職日期及受僱於同一僱主的證明。"))
        else:
            tasks.extend([tr("Signed contract, start date and any changes to base pay. Ask HR for missing copies.","已簽署的僱傭合約、入職日期及調薪通知。如有缺頁，請向人事部索取。"),
                          tr("Payslips and bank deposits for the last 12 months. Separate allowances, bonuses and reimbursements.","過去 12 個月的糧單及銀行入賬紀錄，分開列明津貼、花紅及實報實銷款項。"),
                          tr("Attendance, overtime approvals and unused leave balance.","出勤紀錄、加班批核及未放年假結餘。")])
            if dep or active or held:
                tasks.append(tr("If employment ended, confirm the reason, who initiated it, the notice given and the final day. Keep all written offers.","如已離職，請確認原因、由哪一方提出、通知期及最後工作日，並保留書面方案。"))
            if hk:
                tasks.append(tr("MPF statements showing mandatory and voluntary employer contributions separately.","列明僱主強制性及自願性供款的強積金結單。"))
            elif region=="PRC":
                tasks.append(tr("Local social insurance and housing fund contribution records.","當地社保及住房公積金供款紀錄。"))
        for n,task in enumerate(tasks,1):
            line(f"{n:02}    {task}")
        line(tr("Bring the records back to your case and confirm only the figures you can support.","備妥資料後，請返回個案，僅確認有憑證支持的數值。"),"00685F",10,True)
    else:
        if dep:
            status=label(dep.get("overall_status"))
            amount=dep.get("total_estimated_or_verified")
            offer=dep.get("company_offer_amount")
            if amount is not None:
                line(f"{status}     {cur} {amount:,.2f}", "00685F",14,True)
                if offer is not None:
                    line(tr(f"The employer offered {cur} {offer:,.2f}. Ask for an itemised offer before comparing it with this figure.",f"僱主提出 {cur} {offer:,.2f}。請先索取分項明細，再比較兩個金額涵蓋的項目。"))
            elif not only_hours:
                line(status+"   ·   "+tr("No payment figure established.","尚未能確定金額。"),"93482B",11,True)
            if hk and not only_hours and not val(facts.get("dismissal_nature")):
                line(tr("Asking about severance does not establish redundancy. Confirm who ended the employment and why.","查詢遣散費不代表已遭裁員。請先確認由哪一方終止僱傭關係及原因。"))
            if val(facts.get("dismissal_nature"))=="unverified_hypothetical":
                line(tr("This is a hypothetical scenario. No dismissal has been confirmed.","這是假設情況，尚未確認曾發生解僱。"))
            if val(facts.get("hire_date")) and val(facts.get("termination_date")) and str(val(facts["hire_date"]))>str(val(facts["termination_date"])):
                line(tr("The start date falls after the last day. Please correct the dates.","入職日期在最後工作日之後，請更正日期。"),"A33B32",11,True)
        if facts:
            head(tr("Case details and sources","個案資料及來源"))
            rows=[]
            for k,meta in facts.items():
                if k not in _LABEL or k=="tenure_years" and "tenure_months" in facts or k=="weekly_hours" and "weekly_hours_sequences" in facts:
                    continue
                src=label(meta.get("source")) if isinstance(meta,dict) else label("user_input")
                if k=="resolved_entity_jurisdiction":
                    src=tr("Review reported by you","由本人轉述覆核結果")
                rows.append((label(k),value(k,meta),src))
            table([tr("Item","項目"),tr("Recorded value","紀錄"),tr("Source","資料來源")],rows,(57,62,53))
        names=[safe(x.get("filename")) for x in case.get("documents") or [] if x.get("filename")]
        if names:
            line(tr("Original filenames   ","原檔名稱   ")+"  ·  ".join(names),"50677A",9)
        if dep:
            hours(dep)
            rate_check(dep)
            items=dep.get("line_items") or []
            if items:
                head(tr("How the figure was calculated","金額計算方式"))
                rows=[]
                for item in items:
                    code=item.get("code")
                    name=label(code,None)
                    if re.match(r"PRC_\d+$",code or ""):
                        name=next((tr(a,b) for pattern,a,b in [
                            ("违法解除|赔偿金","Unlawful dismissal (2N)","違法解除賠償金（2N）"),
                            ("经济补偿","Economic compensation (N)","經濟補償金（N）"),
                            ("年休|年假","Unused leave","未放年假"),("加班","Overtime","加班費"),
                            ("双倍|二倍","Double wages","雙倍工資"),("工资","Outstanding pay","未付薪金"),
                            ("代通知金","Payment in lieu of notice","代通知金")
                        ] if re.search(pattern,item.get("name",""))),tr("Additional item","其他項目"))
                    formula=str(item.get("formula",""))
                    for src,a,b in [("元/月","CNY per month","元／月"), ("元/天","CNY per day","元／日"),
                                    ("元/小时","CNY per hour","元／小時"), ("本单位","service with this employer","本單位"),
                                    ("工龄折算"," of service","年資折算"),("工作日","working days","工作日"),
                                    ("法定节假日","statutory holidays","法定假日"),("休息日","rest days","休息日"),
                                    ("已安排调休，不计","excluded for time off in lieu","已安排補假，不計"),
                                    ("欠发金额","outstanding pay","未付金額"),(" 元"," CNY"," 元"),(" 至 "," to "," 至 "),
                                    ("，共 ",", total ","，共 "),("，上限 ",", cap ","，上限 "),("；",", ","，"),
                                    ("最后月薪初筛（未核713平均工资）","last pay, average unverified","按最後月薪初算，平均工資尚待核實"),
                                    ("12个月平均月薪","12-month average","12 個月平均月薪"),("已确认固定月薪","fixed pay","已確認固定月薪"),
                                    ("12个月ADW","12-month daily average","12 個月平均日薪"),("初筛日薪","estimated daily pay","估算日薪"),
                                    ("核實未付工資","Outstanding pay","核實未付工資"),("个月"," months"," 個月"),("個月"," months","個月"),("年"," years","年"),("天"," days","日"),("（"," (","（"),("）",") ","）")]:
                        formula=formula.replace(src,tr(a,b))
                    if re.search(r"[\u3400-\u9fff]" if en else r"补|偿|资|个|计|应|递|实|除数|额|标|离|劳动|约|双|为",formula):
                        formula=tr("Original calculation  ","原計算式  ")+safe(item.get("formula"))
                    basis = str(item.get("statute_basis") or "")
                    if hk:
                        refs = re.findall(r"cap(\d+):s([\dA-Za-z]+)",basis,re.I)
                        reference = ", ".join(f"Cap. {cap} s. {section}" for cap,section in refs)
                    else:
                        reference = ""
                        if "劳动合同法" in basis:
                            articles = re.findall(r"第\s*([一二三四五六七八九十\d]+)\s*条",basis)
                            if articles:
                                reference=tr("Labour Contract Law, Art. ","《勞動合同法》第 ")+", ".join(_article_number(x) for x in articles)+tr(""," 條")
                    if reference:
                        formula += "\n"+reference
                    rows.append((name+"\n"+label(item.get("verification_status")),formula,f'{item["amount"]:,.2f}'))
                table([tr("Item and status","項目及狀態"),tr("Calculation","計算式"),cur],rows,(55,84,33))
                if dep.get("mpf_offset_applied") is not None:
                    line(tr("MPF offset applied   ","已抵銷的強積金款額   ")+f'HKD {dep["mpf_offset_applied"]:,.2f}')
                if any(x["code"]=="HK_NOTICE_PAY" for x in items):
                    line(tr("Payment in lieu assumes a notice shortfall. Verify the notice period, time worked and average wages.","代通知金以通知期不足為前提。請核對合約通知期、實際工作日數及平均工資。"))
                if dep.get("payment_due_date"):
                    line(tr("Recorded final pay date   ","系統所列尾糧支付日期   ")+str(dep["payment_due_date"]))
            if not only_hours:
                head(tr("What still needs checking","仍須核實的事項"))
                if hk:
                    line(tr("Check the termination reason and length of service. The calculation keeps severance and long service payment separate for the same service period.","請核對離職原因及服務年資。同一段年資的遣散費與長期服務金不會重複計算。"))
                    line(tr("Check the 12-month wage record, leave balance and MPF statements. Compare contributions before and after 1 May 2025 separately.","請核對過去 12 個月薪酬、年假結餘及強積金結單，分開核對 2025 年 5 月 1 日前後的供款。"))
                else:
                    line(tr("Confirm who proposed the separation and the written reason. Compensation (N) and damages for unlawful dismissal (2N) are alternative scenarios.","請核對由哪一方提出離職及書面原因。經濟補償金（N）與違法解除賠償金（2N）屬不同情況，不會相加。"))
                    line(tr("Check 12 months of gross pay, including allowances and bonuses. A single payslip cannot establish the average. Check unpaid wages, leave and overtime separately.","請按 12 個月應發薪金核對津貼和獎金。單一糧期不足以確定平均工資，另須核對欠薪、年假及加班費。"))
        if cc:
            head(tr("Contract review","僱傭合約核對"))
            if cc.get("is_excerpt"):
                line(tr("Only the supplied extract was checked. Review the full signed text.","僅核對了所提供的節錄，請另行核對完整簽署版本。"))
            findings=cc.get("findings") or []
            if not findings:
                line(tr("No matching clauses were flagged. This is a limited check.","本次未有標示相關條款，核對範圍有限。"))
            for f in findings:
                ref=re.search(r"第\s*(\d+)\s*段.*?第\s*(\d+)[–-](\d+)",f.get("source_location",""))
                loc=tr(f"Paragraph {ref[1]}, lines {ref[2]}–{ref[3]}",f"第 {ref[1]} 段，第 {ref[2]}–{ref[3]} 行") if ref else ""
                line("   ·   ".join(filter(None,[label(f.get("rule_id")),label(f.get("verification_status")),loc])),bold=True)
                if f.get("masked_excerpt"):
                    line(tr("Original text   ","原文節錄   ")+safe(f["masked_excerpt"]),"50677A",9)
            if findings:
                line(tr("Ask HR to confirm how each clause applies and to provide any agreed changes in writing. Refer flagged issues for professional review.","請人事部說明各項條款的實際安排，並以書面確認修改內容。涉及專業判斷的條款請另作覆核。"))
        for month,rec in sorted(pay.items()):
            head(tr("Pay review","糧單核對")+f'   ·   {month}   ·   '+label(rec.get("overall_status")))
            parts=rec.get("components") or {}
            rows=[(label(k),value(k,v),label(v.get("source")) if isinstance(v,dict) else "—") for k,v in parts.items() if k in _LABEL and val(v) is not None]
            table([tr("Component","項目"),tr("Amount or hours","金額或時數"),tr("Source","資料來源")],rows,(67,50,55))
            for check in rec.get("checks") or []:
                msg=label(check.get("code"),tr("Check the original pay record.","請核對原有薪酬紀錄。"))
                if check.get("code")=="BASIC_SALARY_DIFF_ABSENCE_RECHECKED":
                    if check.get("estimated_deduction") is not None:
                        nums=[f'{check["pay_gap"]:,.2f}', f'{check["absence_days"]:g}', f'{check["estimated_deduction"]:,.2f}']
                    else:  # Keep older archived records readable.
                        nums=re.findall(r"\d[\d,]*\.?\d*",check.get("title",""))
                    if len(nums)>=3:
                        msg+=tr(f" Pay gap {cur} {nums[0]}. Estimated reduction for {nums[1]} days absent, {cur} {nums[2]}.",f" 底薪差額 {cur} {nums[0]}。缺勤 {nums[1]} 日的估算扣款為 {cur} {nums[2]}。")
                line(label(check.get("status"))+"   ·   "+msg)
            hours(rec)
            rate_check(rec)
    if region in ("HK","PRC"):
        head(tr("Where to get help","求助途徑"))
        line((tr("Labour Department, Labour Relations Division   ·   2717 1771    /    Labour Tribunal","勞工處勞資關係科   ·   2717 1771    /    勞資審裁處") if hk else
              tr("Local labour dispute arbitration committee    /    Public legal services   ·   12348","當地勞動人事爭議仲裁委員會    /    公共法律服務熱線   ·   12348")),size=10)
    stream=BytesIO()
    doc.save(stream)
    return stream.getvalue()
