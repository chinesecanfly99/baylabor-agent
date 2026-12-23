"""In-memory multipart and geometry fixtures. No external OCR service or network."""
from io import BytesIO
import tempfile
from types import SimpleNamespace

from docx import Document
from fastapi.testclient import TestClient
from PIL import Image
import pytest
from reportlab.pdfgen.canvas import Canvas

from baylabor import coach_dialogue as coach, material_api as material, scan_rows
from baylabor.api import app

URL = "/api/v3/worker/review/material"


@pytest.fixture
def client(monkeypatch):
    def never(*args, **kwargs):
        pytest.fail("material must remain in memory and offline")
    monkeypatch.setattr("socket.create_connection", never)
    monkeypatch.setattr("baylabor.llm_router.call_chat_json", never)
    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", never)
    with TestClient(app) as c:
        yield c


def post(client, name, data, lang="zh-CN"):
    return client.post(URL, files={"file": (name, data)}, data={"lang": lang})


def picture(format="PNG"):
    buf = BytesIO()
    Image.new("RGB", (720, 300), "white").save(buf, format)
    return buf.getvalue()


def tsv():
    lines = ["level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext",
             "1\t1\t0\t0\t0\t0\t0\t0\t720\t300\t-1\t"]
    for y, cells in enumerate([
        ("Row","Period","Amount"), ("111","2026-04","120.50"), ("112","","183.20"),
        ("","2026-06","200.00"), ("114","2026-07","")]):
        for x, text in enumerate(cells):
            if text:
                lines.append(f"5\t1\t1\t1\t{y+1}\t{x+1}\t{20+200*x}\t{20+50*y}\t80\t18\t92.151\t{text}")
    return "\n".join(lines).encode()


@pytest.mark.parametrize("ext", ["png", "jpg", "jpeg", "pdf"])
def test_word_positions_keep_holes_including_unreadable_row_number(client, ext, monkeypatch):
    monkeypatch.setattr(scan_rows, "_words", lambda im, lang: scan_rows._tsv_words(tsv(), *im.size))
    monkeypatch.setattr(coach, "read_material", lambda *_: pytest.fail("unexpected fallback"))
    content = picture(dict(png="PNG", jpg="JPEG", jpeg="JPEG", pdf="PDF")[ext])
    r = post(client, "table."+ext, content)
    assert r.status_code == 200
    result = r.json()
    assert result["kind"] == "rows" and result["clipped"] is False
    assert result["text"].splitlines()[1:] == [
        "Row | Period | Amount", "111 | 2026-04 | 120.50", "112 | [空位] | 183.20",
        "[空位] | 2026-06 | 200.00", "114 | 2026-07 | [空位]"]


def test_tesseract_tsv_uses_bounded_binary_pipes(monkeypatch):
    def run(cmd, **kw):
        assert cmd == ["tesseract","stdin","stdout","-l","chi_tra+eng+chi_sim","--psm","6","tsv"]
        assert kw["timeout"] == 9 and kw["input"] == b"synthetic" and kw["check"]
        assert kw["env"]["OMP_THREAD_LIMIT"] == "1"
        return SimpleNamespace(stdout=tsv())
    monkeypatch.setattr(scan_rows.subprocess, "run", run)
    words = scan_rows._tesseract(Image.new("L", (720,300)), b"synthetic", "zh-HK")
    assert len(words) == 12
    assert words[-1] == {"t": "2026-07", "x": 220, "y": 220, "w": 80, "h": 18}
    with pytest.raises(ValueError):
        scan_rows._tsv_words(tsv(), 120, 300)


def test_non_table_falls_back_to_existing_reader(client, monkeypatch):
    monkeypatch.setattr(scan_rows, "_words", lambda *_: [])
    monkeypatch.setattr(coach, "_local_ocr", lambda *_: "工资明细   120.00")
    assert post(client, "wages.png", picture()).json() == {
        "text": "工资明细 120.00", "kind": "ocr", "clipped": False}


def test_hidden_pixels_are_not_exposed_by_flat_ocr_fallback(client, monkeypatch):
    buf = BytesIO()
    Image.new("RGBA", (150,150), (0,0,0,0)).save(buf, "PNG")
    monkeypatch.setattr(scan_rows, "_words", lambda *_: [])
    def inspect(data, lang):
        with Image.open(BytesIO(data)) as visible:
            assert visible.getextrema() == (255, 255)
        return "Visible only"
    monkeypatch.setattr(coach, "_local_ocr", inspect)
    assert post(client, "alpha.png", buf.getvalue()).json()["text"] == "Visible only"


def test_text_pdf_and_docx(client, monkeypatch):
    monkeypatch.setattr(scan_rows, "_words", lambda *_: pytest.fail("text sent to OCR"))
    doc = Document()
    doc.add_paragraph("工资核对表")
    doc.add_table(rows=1, cols=1).cell(0,0).text = "项目明细"
    buf = BytesIO()
    doc.save(buf)
    assert post(client, "sample.DOCX", buf.getvalue()).json() == {
        "text": "工资核对表\n项目明细", "kind": "text", "clipped": False}
    buf = BytesIO()
    pdf = Canvas(buf)
    pdf.drawString(30,500,"Wage record")
    pdf.save()
    assert post(client, "sample.pdf", buf.getvalue()).json() == {
        "text": "Wage record", "kind": "text", "clipped": False}


def test_large_material_is_not_written_to_temp_storage(client, caplog):
    raw = b"PRIVATE_PAYLOAD " * 73000
    r = post(client, "PRIVATE_NAME.txt", raw)
    assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
    assert r.json()["clipped"] and len(r.json()["text"]) == 12000
    assert "PRIVATE_PAYLOAD" not in caplog.text and "PRIVATE_NAME" not in caplog.text
    assert post(client, "rejected.txt", b"x" * (material._LIMIT + 1)).status_code == 413


@pytest.mark.parametrize("name,payload,lang,status", [
    ("test.xlsx",b"private record","en",415), ("test.pdf",b"private record","en",422),
    ("test.png",b"private record","en",422), ("test.docx",b"private record","en",422),
    ("test.txt",b"","en",422), ("test.txt",b"private record","unknown",422),
])
def test_rejections_do_not_echo_input(client, name, payload, lang, status):
    r = post(client, name, payload, lang)
    assert r.status_code == status
    assert "private record" not in r.text


def test_duplicate_or_busy(client):
    r = client.post(URL, files=[("file", ("one.txt", b"first")), ("file", ("two.txt", b"second"))])
    assert r.status_code == 422
    assert client.post(URL, json={}).status_code == 415
    with material._capacity:
        assert post(client, "small.txt", b"TEST").status_code == 503
    with coach._media:
        assert post(client, "small.png", picture()).status_code == 503


def test_table_excerpt_does_not_cut_an_amount():
    row = dict(number="100", cells=[dict(value="100"), dict(value="x"*1000), dict(value="5000.01")])
    text, kind, clipped = material._table([dict(headers=["Row","Item","Amount"], rows=[row]*20)], "en")
    assert clipped and kind == "rows" and len(text) <= 12000 and text.endswith("5000.01")
