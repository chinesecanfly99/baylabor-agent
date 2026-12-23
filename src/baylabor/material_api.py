"""One bounded, in-memory document extraction. No dossier, connection or model."""
import asyncio
from io import BytesIO
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import APIRouter, HTTPException, Request
from PIL import Image, ImageOps
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from . import coach_dialogue, scan_rows

router = APIRouter()
_LIMIT = 5 * 1024 * 1024
_MAX_BODY = _LIMIT + 8192
_capacity = BoundedSemaphore(1)
_LANG = ("zh-CN", "zh-HK", "en")


class _MemoryForm(MultiPartParser):
    # A normal Starlette upload rolls to a temporary file above 1 MiB.
    # The checked stream is smaller than this per-parser limit.
    spool_max_size = _MAX_BODY + 1


async def _stream(request):
    size = 0
    async for part in request.stream():
        size += len(part)
        if size > _MAX_BODY:
            raise HTTPException(413, "upload_size")
        yield part


def _table(pages, lang):
    empty, unclear, page = {
        "en": ("[empty]", "[check]", "Page"),
        "zh-CN": ("[空位]", "[待核]", "页"),
        "zh-HK": ("[空位]", "[待核]", "頁"),
    }[lang]
    lines = []
    for i, sheet in enumerate(pages, 1):
        lines.append(f"{page} {i}")
        lines.append(" | ".join(sheet["headers"]))
        for row in sheet["rows"]:
            if not row["number"].isdigit() and row["cells"][0]["value"] is not None:
                raise ValueError("uncertain row")
            cells = [c["value"] if c["value"] is not None else
                     (unclear + c["raw"] if c["raw"] else empty) for c in row["cells"]]
            lines.append(" | ".join(cells))
    text = "\n".join(lines)
    if not text:
        raise ValueError("empty scan")
    if len(text) > 12000:
        # Never present a truncated amount as a complete final row.
        return text[:12000].rsplit("\n", 1)[0], "rows", True
    return text, "rows", False


def _visible_image(raw):
    """Composite transparency before either OCR backend sees hidden pixels."""
    with Image.open(BytesIO(raw), formats=("PNG", "JPEG")) as image:
        if image.width * image.height > 16_000_000 or getattr(image, "n_frames", 1) != 1:
            raise ValueError("invalid image")
        if "A" not in image.getbands() and "transparency" not in image.info:
            return raw
        image.thumbnail((1900, 2400))
        rgba = ImageOps.exif_transpose(image).convert("RGBA")
        visible = Image.new("L", rgba.size, 255)
        visible.paste(rgba.convert("L"), mask=rgba.getchannel("A"))
        out = BytesIO()
        visible.save(out, "PNG")
        return out.getvalue()


def _extract(ext, raw, lang, statement=False):
    if ext not in {".pdf", ".txt", ".docx", ".jpg", ".jpeg", ".png"}:
        raise HTTPException(415, "unsupported")
    if not raw or len(raw) > _LIMIT:
        raise HTTPException(413 if raw else 422, "upload_size")
    if ext == ".pdf" and not raw.startswith(b"%PDF-"):
        raise HTTPException(422, "unreadable")
    if ext in {".jpg", ".jpeg", ".png"}:
        try:
            raw = _visible_image(raw)
        except Exception:
            raise HTTPException(422, "unreadable") from None
    if ext in {".pdf", ".jpg", ".jpeg", ".png"}:
        if not coach_dialogue._media.acquire(blocking=False):
            raise HTTPException(503, "media_busy")
        try:
            if statement and ext in {".jpg", ".jpeg", ".png"}:
                from .material_crosscheck import bank_lines
                return bank_lines(raw, lang)
            # One word pass per page. Ambiguous labels are left for manual review.
            return _table(scan_rows.extract_scan_rows(raw, lang, reread=False, keep_unindexed=True), lang)
        except Exception:
            # Text PDFs and non-tabular images use the existing safe local reader.
            pass
        finally:
            coach_dialogue._media.release()
    return coach_dialogue.read_material("material" + ext, raw, lang)


@router.post("/material", openapi_extra={
    "requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["file"], "properties": {
            "file": {"type": "string", "format": "binary"},
            "lang": {"type": "string", "enum": list(_LANG), "default": "zh-CN"},
        }}}}}})
async def material(request: Request):
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        raise HTTPException(403, "same_origin")
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "multipart/form-data":
        raise HTTPException(415, "unsupported")
    size = request.headers.get("content-length")
    if size is not None and (not size.isascii() or not size.isdecimal() or len(size) > 7 or int(size) > _MAX_BODY):
        raise HTTPException(413, "upload_size")
    if not _capacity.acquire(blocking=False):
        raise HTTPException(503, "media_busy")
    try:
        try:
            parser = _MemoryForm(request.headers, _stream(request), max_files=1, max_fields=1, max_part_size=32)
            form = await asyncio.wait_for(parser.parse(), timeout=15)
        except (MultiPartException, ValueError, TimeoutError):
            raise HTTPException(422, "invalid_input") from None
        try:
            f = form.get("file")
            lang = form.get("lang", "zh-CN")
            if not isinstance(f, UploadFile) or set(form) - {"file", "lang"} or lang not in _LANG:
                raise HTTPException(422, "invalid_input")
            ext = Path(f.filename or "").suffix.lower()
            raw = await f.read(_LIMIT + 1)
        finally:
            await form.close()
        options = (True,) if request.query_params.get("layout") == "statement" else ()
        text, kind, clipped = await asyncio.to_thread(_extract, ext, raw, lang, *options)
        return {"text": text[:12000], "kind": kind, "clipped": clipped or len(text) > 12000}
    finally:
        _capacity.release()
