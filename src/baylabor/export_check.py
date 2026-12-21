"""Verify only the in-memory outputs of our own renderers, never user uploads."""

import io
import zipfile
from base64 import b64decode
from decimal import Decimal
from xml.etree import ElementTree as ET

from docx.oxml import parse_xml
from lxml.etree import XMLSyntaxError

from . import service_files as files
from .tool_locale import text


def workbook(package, sheets):
    # Renderer writes only shared strings and plain numbers, in worksheet order.
    def read(path):
        return ET.fromstring(package.read("xl/" + path))

    if [x.attrib["name"] for x in read("workbook.xml").findall(".//{*}sheet")] != list(
        sheets
    ):
        raise ValueError("worksheet list mismatch")
    strings = ["".join(x.itertext()) for x in read("sharedStrings.xml")]
    for i, rows in enumerate(sheets.values(), 1):
        doc = read(f"worksheets/sheet{i}.xml")
        actual = {}
        for c in doc.findall(".//{*}c"):
            cell = c.attrib["r"]
            kind = c.get("t", "n")
            if kind not in ("n", "s") or c.find("{*}f") is not None or cell in actual:
                raise ValueError("unexpected cell")
            value = c.findtext("{*}v")
            actual[cell] = strings[int(value)] if kind == "s" else Decimal(value)
        expected = {}
        for j, row in enumerate(rows):
            for k, value in enumerate(row):
                if value is not None:
                    cell = files.xlsxwriter.utility.xl_rowcol_to_cell(j, k)
                    expected[cell] = (
                        Decimal(f"{value:.16G}")
                        if isinstance(value, (int, float))
                        else files.desk.clean(value)
                    )
        if actual != expected:
            raise ValueError("workbook values differ")


def checked_zip(q, reports, exports):
    stamp = (
        "BayLabor   /   "
        + text(q.lang, q.city or q.region)
        + "   /   "
        + text(q.lang, "核对草稿")
    )
    docs = {f"{i:02}-{r['title']}.docx": r for i, r in enumerate(reports, 1)}
    sheets = {text(q.lang, k): v for r in reports for k, v in r["sheets"].items()}
    encoded = files.archive(exports)
    try:
        with zipfile.ZipFile(io.BytesIO(b64decode(encoded, validate=True))) as bundle:
            if bundle.namelist() != [f["name"] for f in exports]:
                raise ValueError("archive list mismatch")
            for item in exports:
                name = item["name"]
                data = bundle.read(name)
                if data != b64decode(item["base64"], validate=True):
                    raise ValueError("archive differs")
                if name in docs:
                    with zipfile.ZipFile(io.BytesIO(data)) as part:
                        body = parse_xml(part.read("word/document.xml")).body
                        actual = ["".join(r.text for r in p.r_lst) for p in body.p_lst]
                        expected = [
                            files.desk.clean(line)
                            for _, line in files.contents(docs[name], stamp, q.lang)
                        ]
                        if actual != expected:
                            raise ValueError("report differs")
                if name.endswith(".xlsx"):
                    with zipfile.ZipFile(io.BytesIO(data)) as part:
                        workbook(part, sheets)
    except (
        zipfile.BadZipFile,
        ET.ParseError,
        XMLSyntaxError,
        KeyError,
        IndexError,
        ArithmeticError,
        AttributeError,
    ) as exc:
        raise ValueError("unreadable export") from exc
    return encoded
