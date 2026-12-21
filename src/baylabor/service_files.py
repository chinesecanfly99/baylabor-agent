"""Render the exact reviewed report in memory. No remote image fetches, macros or workbook formulas."""

import base64
import io
import re
import zipfile
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

import xlsxwriter
from docx.opc.oxml import serialize_part_xml
from docx.oxml import parse_xml
from docx.shared import Pt, RGBColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate

from . import action_desk as desk
from .service_reports import block, report
from .tool_locale import text

pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))

CJK = Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
if not CJK.is_file() and Path("C:/Windows/Fonts/msyh.ttc").is_file():
    CJK = Path("C:/Windows/Fonts/msyh.ttc")
if CJK.is_file():
    pdfmetrics.registerFont(TTFont("BayCJK", str(CJK), subfontIndex=0))


def contents(r, stamp, lang="zh-CN"):
    yield 0, stamp
    yield 1, r["title"]
    if r["summary"]:
        yield 2, r["summary"]
    for item in r["sections"]:
        yield 3, item["heading"]
        for line in item["lines"]:
            yield 2, line
    if r["links"]:
        yield 3, text(lang, "来源与入口")
        for x in r["links"]:
            yield 2, x["title"]
            yield 0, x["url"]


@lru_cache(maxsize=1)
def _blank_word():
    """Cache only the fixed, empty OPC parts and four paragraph styles as bytes."""
    doc = desk.base_document()
    for level in range(4):
        p = doc.add_paragraph()
        p.paragraph_format.keep_with_next = level in (1, 3)
        p.paragraph_format.space_before = Pt([3, 6, 0, 10][level])
        r = p.add_run()
        r.font.bold = level in (1, 3)
        r.font.size = Pt([9, 19, 11, 12][level])
        r.font.color.rgb = RGBColor.from_string(
            ["54677C", "173754", "263B51", "126E65"][level]
        )
    b = io.BytesIO()
    doc.save(b)
    static = io.BytesIO()
    with (
        zipfile.ZipFile(b) as src,
        zipfile.ZipFile(static, "w", zipfile.ZIP_DEFLATED) as dest,
    ):
        template = src.read("word/document.xml")
        for name in src.namelist():
            if name != "word/document.xml":
                dest.writestr(name, src.read(name))
    return static.getvalue(), template


def word(lines):
    # Each request owns its XML tree and output buffer. Text goes through
    # python-docx's run setter for XML escaping, newlines and tabs.
    static, template = _blank_word()
    root = parse_xml(template)
    body = root.body
    styles = list(body.p_lst)
    for item in styles:
        body.remove(item)
    for level, text in lines:
        paragraph = deepcopy(styles[level])
        paragraph.r_lst[0].text = desk.clean(text)
        body.insert_element_before(paragraph, "w:sectPr")
    output = io.BytesIO(static)
    with zipfile.ZipFile(output, "a", zipfile.ZIP_DEFLATED) as package:
        package.writestr("word/document.xml", serialize_part_xml(root))
    return output.getvalue()


def pdf(lines, hk):
    b = io.BytesIO()
    styles = [
        ParagraphStyle(
            str(i),
            fontName="BayCJK"
            if CJK.is_file()
            else "MSung-Light"
            if hk
            else "STSong-Light",
            fontSize=size,
            leading=size * 1.55,
            spaceBefore=10 if i == 3 else 2,
            spaceAfter=6,
            wordWrap="CJK",
            keepWithNext=i in (1, 3),
            textColor=color,
        )
        for i, (size, color) in enumerate(
            [(9, "#50667C"), (20, "#173754"), (11, "#263B51"), (13, "#126E65")]
        )
    ]
    latin = [
        ParagraphStyle(
            f"latin-{i}",
            parent=style,
            wordWrap=None,
            fontName="Helvetica-Bold" if i in (1, 3) else "Helvetica",
        )
        for i, style in enumerate(styles)
    ]

    def paragraph(i, s):
        line = desk.clean(s)
        try:
            line.encode("cp1252")
            style = latin[i]
        except UnicodeEncodeError:
            style = styles[i]
        return Paragraph(escape(line).replace("\n", "<br/>"), style)

    flow = [paragraph(i, s) for i, s in lines]

    def footer(c, d):
        c.setFont("Helvetica", 9)
        c.setFillColorRGB(0.32, 0.42, 0.51)
        c.drawRightString(A4[0] - 50, 32, f"{d.page:02d}")

    SimpleDocTemplate(
        b,
        pagesize=A4,
        topMargin=48,
        bottomMargin=53,
        leftMargin=48,
        rightMargin=48,
        title="Private draft",
    ).build(flow, onFirstPage=footer, onLaterPages=footer)
    return b.getvalue()


def excel(sheets):
    b = io.BytesIO()
    with xlsxwriter.Workbook(
        b, {"in_memory": True, "strings_to_urls": False, "strings_to_formulas": False}
    ) as w:
        head = w.add_format(
            {
                "bold": True,
                "font_color": "#FFFFFF",
                "bg_color": "#183F65",
                "valign": "vcenter",
            }
        )
        num = w.add_format(
            {"num_format": "#,##0.00;[Red](#,##0.00);0.00", "valign": "vcenter"}
        )
        normal = w.add_format({"text_wrap": True, "valign": "vcenter"})
        for title, rows in sheets.items():
            sheet = w.add_worksheet(title)
            sheet.freeze_panes(1, 1)
            sheet.set_row(0, 27)
            sheet.set_landscape()
            sheet.fit_to_pages(1, 0)
            sheet.repeat_rows(0)
            for col, label in enumerate(rows[0]):
                sheet.set_column(
                    col,
                    col,
                    37
                    if label
                    in (
                        "材料",
                        "来源",
                        "计算说明",
                        "原文链接",
                        "依据",
                        "拟证明事项",
                        "职位",
                        "单位",
                        "薪酬原文",
                    )
                    or (isinstance(label, str) and label.isascii() and len(label) > 12)
                    else 19,
                )
            sheet.write_row(0, 0, rows[0], head)
            for i, row in enumerate(rows[1:], 1):
                sheet.set_row(
                    i, 91 if title in ("来源核查", "來源核對", "Source review") else 48
                )
                for j, val in enumerate(row):
                    if isinstance(val, (int, float)):
                        sheet.write_number(i, j, val, num)
                    elif val is not None:
                        sheet.write_string(i, j, desk.clean(val), normal)
            sheet.autofilter(0, 0, len(rows) - 1, len(rows[0]) - 1)
    return b.getvalue()


def make_files(q, reports, case, *, missing=None):
    stamp = (
        "BayLabor   /   "
        + text(q.lang, q.city or q.region)
        + "   /   "
        + text(q.lang, "核对草稿")
    )
    docs = {}
    sheets = {}

    def render(name, fn, *args):
        try:
            docs[name] = fn(*args)
        except (
            RuntimeError,
            ValueError,
            TypeError,
            OSError,
            KeyError,
            ArithmeticError,
        ):
            if missing is None:
                raise
            missing.append(name)

    def add(name, r, tag=stamp):
        lines = list(contents(r, tag, q.lang))
        render(name + ".docx", word, lines)
        render(name + ".pdf", pdf, lines, q.region == "HK")

    for i, r in enumerate(reports, 1):
        sheets.update({text(q.lang, name): rows for name, rows in r["sheets"].items()})
        add(f"{i:02}-{r['title']}", r)
        if q.kind == "resume":
            for j, entry in enumerate(r["sections"][::2], 1):
                cv = report(
                    text(q.lang, "【姓名】"),
                    text(q.lang, "【联系电话】  ·  【电子邮箱】"),
                )
                block(cv, text(q.lang, "应聘方向"), entry["heading"])
                block(cv, text(q.lang, "相关经历"), *entry["lines"])
                add(f"CV-{j}", cv, "CURRICULUM VITAE")
    if sheets:
        render(text(q.lang, "核对明细.xlsx"), excel, sheets)
    if q.kind == "bundle" and q.evidence:
        data = desk.IndexRequest(
            lang=q.lang,
            evidence=[
                x.model_dump(include={"name", "date", "source", "purpose"})
                for x in q.evidence
            ],
        )
        render(text(q.lang, "证据目录.docx"), lambda: desk.index_document(data).body)
    if q.kind == "bundle" and case and q.requests:
        form = desk.DocumentRequest(
            kind="application",
            **q.model_dump(
                include={
                    "lang",
                    "requests",
                    "narrative",
                    "region",
                    "city",
                    "version",
                    "dossier_id",
                }
            ),
            evidence=[
                x.model_dump(include={"name", "date", "source", "purpose"})
                for x in q.evidence
            ],
        )
        name = (
            text(q.lang, "劳资调停准备单.docx")
            if q.region == "HK"
            else text(q.lang, "劳动仲裁申请书草稿.docx")
        )
        docs[name] = desk.render(case, q.lang, form)
    if q.kind == "bundle" and case and desk.eligible(case.get("last_departure_check")):
        docs[text(q.lang, "离职核对单.docx")] = desk.render(case, q.lang)
    if not docs:
        raise ValueError("no export available")
    return [
        {"name": name, "base64": base64.b64encode(raw).decode("ascii")}
        for name, raw in docs.items()
    ]


def archive(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            if re.search(r"[/\\]|^\.", f["name"]):
                raise ValueError("name")
            content = base64.b64decode(f["base64"], validate=True)
            ext = Path(f["name"]).suffix
            if ext == ".pdf":
                if not content.startswith(b"%PDF-") or not content.rstrip().endswith(b"%%EOF"):
                    raise ValueError("incomplete PDF")
            elif ext in (".docx", ".xlsx"):
                main = "word/document.xml" if ext == ".docx" else "xl/workbook.xml"
                try:
                    with zipfile.ZipFile(io.BytesIO(content)) as package:
                        if main not in package.namelist() or package.testzip() is not None:
                            raise ValueError("incomplete Office file")
                except zipfile.BadZipFile as exc:
                    raise ValueError("truncated export") from exc
            z.writestr(f["name"], content)
    return base64.b64encode(data.getvalue()).decode("ascii")
