"""Private worker deliverables. Only the current case may supply facts and figures."""

import io
import re
from typing import Literal

from docx.oxml import OxmlElement
from docx.shared import Cm, Pt
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from .departure_context import case_summary
from .desk_directory import FORM_SOURCE, OFFICES
from .desk_mail import available
from .desk_research import search_enabled
from .directory_policy import directories
from .docx_exporter import (
    _add_banner_title,
    _add_section_heading,
    _set_cell_bg,
    _style_doc_base,
)
from .worker_archive import get_dossier_if_exists
from .worker_coach import verification_required

router = APIRouter(prefix="/api/v3/worker/desk")

LANG = Literal["zh-CN", "zh-HK", "en"]


@router.get("/config")
def config():
    from . import institution
    from .public_search import providers, anonymous_exa
    return {
        "search_providers": providers(),
        "pilot": institution.enabled(),
        "anonymous_exa": anonymous_exa(),
        "directories": directories(),
        "providers": available(),
        "web_search": search_enabled(),
        "offices": OFFICES,
        "form_source": FORM_SOURCE,
    }


def translator(lang):
    i = {"zh-CN": 0, "zh-HK": 1, "en": 2}[lang]
    return lambda cn, hk, en: (cn, hk, en)[i]


def plan(dep, lang):
    """One checklist for both previews and documents. Recorded never means proven."""
    tr = translator(lang)
    hk = dep["jurisdiction"] == "HK"
    facts = dep["facts_with_provenance"]
    f = {k: v.get("value") for k, v in facts.items() if isinstance(v, dict)}
    rows = []

    def add(code, label, known, proof):
        rows.append(
            {"code": code, "label": label, "recorded": bool(known), "proof": proof}
        )

    offer = f.get("separation_offer") if not hk else None
    if offer:
        add(
            "offer_wording",
            tr("方案写法", "方案寫法", "Offer wording") + " · " + offer,
            offer in ("2N", "N+2"),
            tr(
                "HR 方案原文及计算明细",
                "人事部方案原文及計算明細",
                "Original proposal and breakdown",
            ),
        )
    add(
        "exit_terms",
        tr("离职方式", "離職方式", "Exit terms"),
        f.get("dismissal_nature"),
        tr("书面通知或协商记录", "書面通知或協商紀錄", "Notice or negotiation record"),
    )
    add(
        "exit_dates",
        tr("入职与最后工作日", "入職及最後工作日", "Start and end dates"),
        f.get("hire_date") and f.get("termination_date"),
        tr(
            "合同、考勤及离职通知",
            "合約、出勤及離職通知",
            "Contract, attendance and notice",
        ),
    )
    add(
        "pay_basis",
        tr("平均工资", "平均工資", "Average pay"),
        f.get("avg_wage_12m"),
        tr(
            "工资单和银行流水，分开月薪与均薪",
            "糧單及銀行紀錄，分開月薪與均薪",
            "Pay slips and bank records. Distinguish monthly and average pay.",
        ),
    )
    add(
        "leave_balance",
        tr("未休年假", "未放年假", "Unused leave"),
        f.get("unused_annual_leave_days") is not None,
        tr("休假余额或审批记录", "假期結餘或批核紀錄", "Leave balance or approvals"),
    )
    open_items = [r["code"] for r in rows if not r["recorded"]]
    if f.get("worker_goal") == "stay":
        draft = tr(
            "您好，我希望继续工作。能否书面说明原岗位安排及可选的转岗方案？",
            "您好，我希望繼續留任。可否書面列明原職安排及可選的轉職方案？",
            "I would like to stay. Could you outline my current role and any transfer options in writing?",
        )
    elif offer == "N2":
        draft = tr(
            "您好，方案中的“N2”具体指 2N、N+2 还是其他安排？请书面列出计算基数、各项金额及付款日期，谢谢。",
            "您好，方案中的「N2」指 2N、N+2 還是其他安排？請書面列明計算基數、各項金額及付款日期，謝謝。",
            "Could you clarify whether N2 means 2N, N+2 or something else? Please share the basis, breakdown and payment date in writing.",
        )
    else:
        draft = tr(
            "您好，烦请书面说明拟定的离职安排、最后工作日、各项结算依据及付款日期，方便我核对。谢谢。",
            "您好，請書面列明擬定的離職安排、最後工作日、各項結算依據及付款日期，方便我核對。謝謝。",
            "Could you confirm the proposed terms, last working day, settlement breakdown and payment date in writing?",
        )
    dates = [f.get(k) or "—" for k in ("hire_date", "termination_date")]
    return {
        "rows": rows,
        "missing": open_items,
        "draft": draft,
        "dates": dates,
        "notes": case_summary(facts, dep.get("city"), lang, hk=hk).replace("**", ""),
    }


SUGGEST = Literal["project", "plan", "research", "files", "form", "mail", "reply", "pay", "employer", "jobs", "resume", "bundle", "policy", "letter", "timeline", "monitor"]


def recommend(message, report, response, proposed=None):
    """Only advise, never invoke a side effect. Return at most one relevant next step."""
    if (
        report.get("status") in {"blocked", "failed", "need_region"}
        or response.get("injection_blocked")
        or response.get("is_sample_demo")
        or report.get("simulation")
        or report.get("region") == "conflict"
        or "blocked" in report.get("missing", [])
    ):
        return None
    if report["kind"] in ("resume", "offers"):
        return None
    s = message.lower()
    if re.search(
        r"不用推荐|不要推荐|不需要工具|只.{0,3}(?:回答|解释|解釋)|do not suggest", s
    ):
        return None
    # Remove declined actions before ranking explicit goals.
    affirmative = re.sub(
        r"(?:不想|不用|不要|无需|無需|暂不|先别|先別|不打算|拒绝|don't|do not|no )[^，。；,;!\n]{0,26}",
        " ",
        s,
    )
    eligible = []
    if report.get("region") in {"PRC","HK"}:
        if re.search(r"综合核[查对]|并行核查|一并核对|办事工作区|整[理合].{0,8}证据.{0,10}(?:核算|工资|查法)|case workspace|cross.check everything",affirmative) or (
            proposed=="project" and len(report.get("research_topics",[]))>1 and re.search(r"核对|核查|整理|查查|梳理|review|check",affirmative)
        ):
            eligible.append("project")
        needs = [
            ("bundle", r"整套材料|律师咨询|咨询材料包|律師諮詢|case pack"),
            ("letter", r"催付函|催薪函|payment letter"),
            ("pay",r"工资差额表|加班费明细|补偿测算表|工資差額表|overtime breakdown"),
            ("timeline", r"证据时间线|證據時間線|evidence timeline"),
            ("employer", r"公司背景|企业风险|查公司|查雇主|核查雇主|查企业|employer check"),
            ("jobs",r"岗位推荐|找岗位|薪资行情|职位推荐|vacancies"),
            ("resume",r"定制简历|定制履歷|tailor cv"),
            ("monitor",r"政策跟踪|政策监测|跟踪政策|policy alerts"),
            ("policy",r"深度检索|法律分析报告|法规案例报告|research report"),
        ]
        eligible.extend(key for key,rx in needs if re.search(rx,affirmative))
    if re.search(
        r"hr.{0,5}(回复|回覆|说|說|回信)|收到.{0,4}(回信|回复)|hr replied", affirmative
    ):
        eligible.append("reply")
    if re.search(
        r"找.{0,4}(?:机构|地址)|去哪|查.{0,8}(案例|政策|法)|法条|法规|依據|依据|法例|case law|legislation",
        affirmative,
    ):
        eligible.append("research")
    if (
        report["region"] in ("PRC", "HK")
        and response.get("dossier_version")
        and re.search(
            r"申请仲裁|仲裁申请|仲裁申請|提起仲裁|准备仲裁|要仲裁|申請調停|调停申请|arbitration application",
            affirmative,
        )
    ):
        eligible.append("form")
    if re.search(
        r"证据|證據|举证|舉證|流水|聊天记录|多份材料|evidence|bank records", affirmative
    ):
        eligible.append("files")
    draft = report.get("draft") or (response.get("action_plan") or {}).get("draft")
    if draft and re.search(
        r"写.{0,8}(信|邮件)|问.{0,4}hr|怎么回|如何回|联系|沟通|郵件|email|write to",
        affirmative,
    ):
        eligible.append("mail")
    if report.get("exit_sheet"):
        eligible.append("plan")
    if not eligible and report.get("knowledge", {}).get("source"):
        eligible.append("research")
    if not eligible and report["kind"] == "paycheck" and response.get("cards"):
        eligible.append("files")
    if (
        not eligible
        and report["kind"] == "sign"
        and draft
        and not report.get("missing")
    ):
        eligible.append("mail")
    if not eligible:
        return None
    chosen = proposed if proposed in eligible and proposed != "plan" else eligible[0]
    return {"key": chosen, "selected_by": "model" if chosen == proposed else "rules"}


def eligible(dep):
    return bool(
        dep
        and dep.get("jurisdiction") in {"PRC", "HK"}
        and not dep.get("hours_only")
        and dep.get("facts_with_provenance")
    )


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=240)
    source: str = Field(max_length=120)
    purpose: str = Field(max_length=220)
    date: str = Field(max_length=32)


class IndexRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lang: LANG = "zh-CN"
    evidence: list[Evidence] = Field(min_length=1, max_length=50)


class DocumentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["plan", "application"]
    dossier_id: str = Field(min_length=1, max_length=80)
    version: int = Field(ge=1)
    region: Literal["PRC", "HK"]
    city: str = Field(default="", max_length=12)
    lang: LANG = "zh-CN"
    requests: str = Field(default="", max_length=1400)
    narrative: str = Field(default="", max_length=3000)
    evidence: list[Evidence] = Field(default_factory=list, max_length=50)


def clean(text):
    return re.sub(r"[\x00-\x08\x0b-\x1f\ufffe\uffff]", "", str(text)).strip()


def grid(doc, headers, rows, widths):
    table = doc.add_table(rows=0, cols=len(headers))
    table.style = "Table Grid"
    table.autofit = False
    for col, width in zip(table.columns, widths):
        col.width = Cm(width)
    for i, row in enumerate([headers, *rows]):
        line = table.add_row()
        settings = line._tr.get_or_add_trPr()
        settings.append(OxmlElement("w:cantSplit"))
        if not i:
            settings.append(OxmlElement("w:tblHeader"))
        for cell, val, width in zip(line.cells, row, widths):
            cell.width = Cm(width)
            if not i:
                _set_cell_bg(cell, "E3EDFB")
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(3)
            run = p.add_run(clean(val))
            run.bold = not i
            run.font.size = Pt(9.5)


def base_document():
    doc = _style_doc_base()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    style = doc.styles["Normal"]
    style.font.size = Pt(11)
    style.paragraph_format.line_spacing = 1.18
    style.paragraph_format.space_after = Pt(5)
    footer = section.footer.paragraphs[0]
    footer.add_run("BayLabor    /    ").font.size = Pt(9)
    number = OxmlElement("w:fldSimple")
    number.set(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}instr", "PAGE"
    )
    footer._p.append(number)
    return doc


def index_document(req: IndexRequest):
    tr = translator(req.lang)
    doc = base_document()
    _add_banner_title(
        doc,
        tr("证据目录", "證據目錄", "Evidence index"),
        tr("当事人核对稿", "當事人核對稿", "Working copy")
        + "    /    "
        + str(len(req.evidence)),
    )
    doc.add_paragraph(
        tr(
            "提交人　____________　　对方　____________　　整理日期　____________",
            "提交人　____________　　對方　____________　　整理日期　____________",
            "Prepared by ____________     Other party ____________     Date ____________",
        )
    )
    doc.add_paragraph(
        tr(
            "请与原件逐项核实日期、来源及证明目的，按编号整理附件并补上页码。空栏及自动分类均待核实。",
            "請逐項核實日期、來源及用途，按編號整理附件並補上頁碼。空欄及自動分類均待核實。",
            "Check dates, sources and proposed uses against originals. Number the attachments and enter page references.",
        )
    )
    grid(
        doc,
        tr(
            ("编号", "证据名称", "日期", "来源或类别", "拟证明事项", "页码"),
            ("編號", "證據名稱", "日期", "來源或類別", "擬證明事項", "頁碼"),
            ("No.", "Exhibit", "Date", "Source / type", "Proposed relevance", "Page"),
        ),
        [
            (i, r.name, r.date or "—", r.source or "—", r.purpose or "—", "")
            for i, r in enumerate(req.evidence, 1)
        ],
        [1.2, 3.7, 2.7, 2.6, 4.7, 1.4],
    )
    raw = io.BytesIO()
    doc.save(raw)
    return Response(
        raw.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": 'attachment; filename="BayLabor-evidence.docx"'
        },
    )


def render(case, lang, form=None):
    dep = case.get("last_departure_check")
    if (
        verification_required(case)
        or case.get("pending_wage")
        or case.get("region_review_hold")
    ):
        raise ValueError("pending")
    if dep and (
        dep.get("jurisdiction") != case["jurisdiction"]
        or dep.get("city") != case.get("city")
    ):
        raise ValueError("region")
    hk = case["jurisdiction"] == "HK"
    tr = translator(lang)
    p = plan(dep, lang) if eligible(dep) else None
    doc = base_document()
    location = "HK" if hk else case.get("city", "")
    stamp = f"BayLabor    /    {location}    /    v{case['version']}"
    if case.get("is_sample_demo"):
        stamp += "    /    DEMO"
    if form is None:
        if not p:
            raise ValueError("empty")
        _add_banner_title(doc, tr("离职核对单", "離職核對單", "Exit checklist"), stamp)
        doc.add_paragraph(
            tr(
                "仅供本人核对。已记录的信息仍需核对原件，估算不能直接作为请求金额。",
                "只供本人核對。已記錄的資料仍需對照原件，估算不能直接作為申索金額。",
                "Private working copy. Check original records. Estimates are not claim amounts.",
            )
        )
        doc.add_paragraph(p["notes"])
        doc.add_paragraph(
            tr("入职日 / 最后工作日", "入職日 / 最後工作日", "Start / last day")
            + "    "
            + "  /  ".join(p["dates"])
        )
        _add_section_heading(doc, tr("逐项核实", "逐項核實", "Checks"))
        grid(
            doc,
            tr(
                ("事项", "资料状态", "核对什么"),
                ("事項", "資料狀態", "核對甚麼"),
                ("Item", "Status", "Check against"),
            ),
            [
                (
                    r["label"],
                    tr("已记录", "已記錄", "Recorded")
                    if r["recorded"]
                    else tr("待补充", "待補充", "Open"),
                    r["proof"],
                )
                for r in p["rows"]
            ],
            [5, 3, 8],
        )
        _add_section_heading(
            doc,
            tr(
                "给 HR 的询问稿 · 未发送",
                "給人事部的查詢稿 · 未傳送",
                "HR draft · unsent",
            ),
        )
        doc.add_paragraph(p["draft"])
        _add_section_heading(doc, tr("下次跟进", "下次跟進", "Next contact"))
        grid(
            doc,
            tr(
                ("日期", "对方原话", "待办"),
                ("日期", "對方原話", "待辦"),
                ("Date", "Reply", "Action"),
            ),
            [("", "", "")] * 2,
            [3, 8, 5],
        )
    else:
        if case.get("is_sample_demo"):
            raise ValueError("demo")
        title = "勞資調停準備單（草稿）" if hk else "劳动人事争议仲裁申请书（草稿）"
        _add_banner_title(
            doc, title, stamp + "    /    " + ("尚未遞交" if hk else "尚未提交")
        )
        if hk:
            doc.add_paragraph(
                "僱員姓名及聯絡方式　________________\n僱主名稱、地址及聯絡方式　________________"
            )
        else:
            doc.add_paragraph("致　________________ 劳动人事争议仲裁委员会")
            doc.add_paragraph(
                "申请人姓名、性别、出生日期、身份证件号码　________________\n住所、通讯地址及联系电话　________________"
            )
            doc.add_paragraph(
                "被申请人名称、住所、通讯地址及联系电话　________________\n法定代表人或主要负责人姓名、职务　________________"
            )
        _add_section_heading(doc, "申索事項" if hk else "仲裁请求")
        doc.add_paragraph(clean(form.requests) or "________________")
        _add_section_heading(doc, "事實經過與理由" if hk else "事实与理由")
        doc.add_paragraph(clean(form.narrative) or "________________")
        _add_section_heading(doc, "文件及來源" if hk else "证据及来源")
        grid(
            doc,
            ("編號", "名稱", "日期", "來源", "用途")
            if hk
            else ("编号", "名称", "日期", "来源", "证明目的"),
            [
                (i, r.name, r.date, r.source, r.purpose)
                for i, r in enumerate(form.evidence, 1)
            ]
            or [("", "", "", "", "")],
            [1.2, 5, 2.7, 3, 4.1],
        )
        if not hk:
            doc.add_paragraph(
                "证人姓名及住所（如有）　________________\n申请人签名　________________　日期　________________"
            )
        doc.add_paragraph(
            "請在正式申索表核實資料。本單只供準備。"
            if hk
            else "请核实受理机构及当地表格要求，补全空白并逐项核对后再使用。"
        )
    if form is not None and not hk:
        doc.add_paragraph(FORM_SOURCE)
    if not form:
        for title, url in OFFICES.get(location, [])[:1]:
            doc.add_paragraph(title + "\n" + url)
    raw = io.BytesIO()
    doc.save(raw)
    return raw.getvalue()


@router.post("/document")
def document(req: DocumentRequest):
    if req.kind == "application" and not (
        req.requests.strip() and req.narrative.strip()
    ):
        raise HTTPException(422, "missing_fields")
    case = get_dossier_if_exists(req.dossier_id)
    if not case:
        raise HTTPException(404, "missing")
    if (
        case["version"] != req.version
        or case["jurisdiction"] != req.region
        or (case.get("city") or "") != req.city
    ):
        raise HTTPException(409, "changed")
    try:
        data = render(case, req.lang, req if req.kind == "application" else None)
    except ValueError:
        raise HTTPException(409, "pending")
    return Response(
        data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": f'attachment; filename="BayLabor-{req.kind}.docx"'
        },
    )
