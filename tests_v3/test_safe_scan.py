"""In-memory PDF fixtures; OCR is intercepted before any external process starts."""
from __future__ import annotations

import io

import pytest
from fastapi import HTTPException
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import (
    ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, RectangleObject,
)

from baylabor import coach_dialogue as coach


_FULL = b"200 0 0 250 0 0 cm "
_DRAW = b"q " + _FULL + b"/Sheet Do Q"
_NORMAL = b"1 0 0 1 0 0 cm BT /F1 12 Tf 14 TL ET " + _DRAW


def _pdf(*specs):
    writer = PdfWriter()
    for spec in specs:
        page = writer.add_blank_page(200, 250)
        resources = DictionaryObject()
        page[NameObject("/Resources")] = resources
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        resources[NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
        stream = DecodedStreamObject()
        if spec == "text":
            stream.set_data(b"BT /F1 10 Tf 20 100 Td (PAYROLL) Tj ET")
        else:
            image = DecodedStreamObject()
            image.set_data(b"\x80" * (160 * 200))
            w, h = spec.get("size", (160, 200))
            image.update({
                NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
                NameObject("/Width"): NumberObject(w), NameObject("/Height"): NumberObject(h),
                NameObject("/BitsPerComponent"): NumberObject(8), NameObject("/ColorSpace"): NameObject("/DeviceGray"),
            })
            if "mask" in spec:
                image[NameObject(spec["mask"])] = DictionaryObject()
            ref = writer._add_object(image)
            objects = DictionaryObject({NameObject("/Sheet"): ref})
            if spec.get("extra"):
                objects[NameObject("/Second")] = ref
            resources[NameObject("/XObject")] = objects
            if spec.get("annotation"):
                page[NameObject("/Annots")] = ArrayObject([DictionaryObject()])
            if spec.get("rotated"):
                page.rotate(90)
            if spec.get("cropped"):
                page.cropbox = RectangleObject([0, 0, 100, 250])
            stream.set_data(spec.get("ops", _NORMAL))
        page[NameObject("/Contents")] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_read_visible_scan_between_text_pages(monkeypatch):
    seen = []

    def local(data, lang):
        with Image.open(io.BytesIO(data)) as image:
            seen.append((image.size, lang, image.format))
        return "工资明细  12345.67"

    monkeypatch.setattr(coach, "_local_ocr", local)
    text, mode, clipped = coach.read_material("pay.PDF", _pdf("text", {}, "text"), "zh-HK")
    assert (text, mode, clipped) == ("PAYROLL\n工资明细 12345.67\nPAYROLL", "ocr", False)
    assert seen == [((160, 200), "zh-HK", "PNG")]


@pytest.mark.parametrize("bad", [
    {"ops": b"q " + _FULL + b"Q /Sheet Do"},                # transform restored before paint
    {"ops": b"/Sheet Do " + _FULL},                          # transform applied too late
    {"ops": _DRAW.replace(b"/Sheet", b"/Unknown")},
    {"ops": _DRAW + b" " + _DRAW},
    {"ops": _DRAW + b" 0 0 80 80 re f"},                    # potential redaction overlay
    {"ops": _DRAW.replace(b"200 0", b"400 0")},
    {"ops": b"q " + _DRAW},                                # unbalanced state
    {"cropped": True}, {"annotation": True}, {"rotated": True}, {"extra": True},
    {"mask": "/Mask"}, {"mask": "/SMask"}, {"mask": "/OC"}, {"mask": "/ImageMask"},
    {"size": (79, 200)}, {"size": (5000, 5000)},
])
def test_ambiguous_page_rejects_entire_document_before_ocr(monkeypatch, bad):
    calls = []
    monkeypatch.setattr(coach, "_local_ocr", lambda *_: calls.append(True) or "PAYROLL")
    with pytest.raises(HTTPException) as error:
        coach.read_material("test.pdf", _pdf({}, bad), "en")
    assert (error.value.status_code, error.value.detail) == (422, "unreadable")
    assert not calls


@pytest.mark.parametrize("specs", [({},) * 5, ({"size": (4000, 3500)},) * 2])
def test_aggregate_page_and_pixel_budgets(monkeypatch, specs):
    calls = []
    monkeypatch.setattr(coach, "_local_ocr", lambda *_: calls.append(True) or "PAYROLL")
    with pytest.raises(HTTPException) as error:
        coach.read_material("batch.pdf", _pdf(*specs), "en")
    assert error.value.status_code == 422 and not calls


def test_missing_or_empty_ocr_cannot_be_mistaken_for_a_complete_text_pdf(monkeypatch):
    data = _pdf("text", {})

    def missing(*_):
        raise FileNotFoundError

    for action, expected in ((missing, (503, "ocr_unavailable")), (lambda *_: " ", (422, "unreadable"))):
        monkeypatch.setattr(coach, "_local_ocr", action)
        with pytest.raises(HTTPException) as error:
            coach.read_material("scan.pdf", data, "en")
        assert (error.value.status_code, error.value.detail) == expected
    assert coach.read_material("normal.pdf", _pdf("text"), "en") == ("PAYROLL", "text", False)
