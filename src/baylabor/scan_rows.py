"""Offline Windows or Tesseract row reconstruction for simple scanned tables.

Each result retains the original word boxes. Empty columns are not populated
from other rows. Re-reading is confined to ambiguous Latin labels, never money.
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import unicodedata

from PIL import Image, ImageOps


def _tsv_words(content, width, height):
    """Read only Tesseract's word records. Never infer coordinates from text order."""
    if len(content) > 2_000_000:
        raise ValueError("OCR output too large")
    result = []
    for line in content.decode("utf-8-sig").splitlines():
        parts = line.split("\t", 11)
        if not parts or parts[0] != "5":
            continue
        if len(parts) != 12:
            raise ValueError("invalid OCR record")
        x, y, w, h = map(int, parts[6:10])
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
            raise ValueError("invalid OCR geometry")
        value = parts[-1].strip()
        if value:
            result.append({"t": value, "x": x, "y": y, "w": w, "h": h})
    return result


def _tesseract(bitmap, png, lang):
    languages = {"en": "eng+chi_sim+chi_tra", "zh-CN": "chi_sim+eng+chi_tra",
                 "zh-HK": "chi_tra+eng+chi_sim"}
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", languages[lang], "--psm", "6", "tsv"],
        input=png, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=9,
        check=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    return _tsv_words(result.stdout, bitmap.width, bitmap.height)


def _words(bitmap, lang):
    if lang not in ("en", "zh-CN", "zh-HK"):
        raise ValueError("unsupported OCR language")
    buf = io.BytesIO()
    bitmap.save(buf, "PNG")
    if os.name != "nt":
        return _tesseract(bitmap, buf.getvalue(), lang)
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = Path(__file__).with_name("windows_scan_words.ps1").read_text(encoding="utf-8")
    try:
        result = subprocess.run(
            [str(ps), "-NoProfile", "-NonInteractive", "-Command", script],
            input=buf.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=10, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
            env={**os.environ, "BAY_OCR_LANGUAGE": lang},
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return _tesseract(bitmap, buf.getvalue(), lang)
    return json.loads(result.stdout.decode("utf-8-sig"))


def _mid(word):
    return word["y"] + word["h"] / 2


def _bbox(words):
    return (min(w["x"] for w in words), min(w["y"] for w in words),
            max(w["x"] + w["w"] for w in words), max(w["y"] + w["h"] for w in words))


def _lines(words, size):
    out = []
    for word in sorted(words, key=_mid):
        if not out or _mid(word) - _mid(out[-1][0]) > size * .72:
            out.append([])
        out[-1].append(word)
    return [sorted(line, key=lambda w: w["x"]) for line in out]


def _clusters(line, gap):
    out = []
    for word in line:
        if not out or word["x"] - out[-1][-1]["x"] - out[-1][-1]["w"] > gap:
            out.append([])
        out[-1].append(word)
    return out


def _text(words, size):
    return " ".join("".join(w["t"] for w in part) for part in _clusters(words, size * .5))


def normalize(text):
    """Normalize typography only. Preserve ambiguous digits and words."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"(?<=\d) *· *(?=\d{2}\b)", ".", text)
    return re.sub(r"(?<=\d)一(?=\d)", "-", text)


def _consensus(original, readings):
    # The initial ASCII letters must agree. A replacement must have been read
    # verbatim in at least two distinct OCR crops with no competing reading.
    source = original.replace(" ", "")
    votes = []
    for reading in readings:
        candidate = reading.replace(" ", "")
        if (re.fullmatch(r"[A-Z]+", candidate) and len(candidate) == len(source)
                and all(not a.isascii() or a == b for a, b in zip(source, candidate))):
            votes.append(candidate)
    if len(votes) < 2 or len(set(votes)) != 1:
        return None
    result = iter(votes[0])
    return "".join(" " if c == " " else next(result) for c in original)


def _reread(bitmap, candidates, lang):
    # A bounded contact sheet avoids launching a new process for every crop.
    scales = (.55, .60, .65, .7, .75, .8, .85, 1.1)
    for offset in range(0, min(len(candidates), 6), 2):
        batch = candidates[offset:offset + 2]
        sheet = Image.new("L", (1200, len(scales) * len(batch) * 110), 255)
        for i, (_, words, _) in enumerate(batch):
            x1, y1, x2, y2 = _bbox(words)
            crop = bitmap.crop((max(0, x1 - 10), max(0, y1 - 12),
                                min(bitmap.width, x2 + 10), min(bitmap.height, y2 + 12)))
            if crop.width > 1000 or crop.height > 82:
                continue
            for j, scale in enumerate(scales):
                dims = (round(crop.width * scale), round(crop.height * scale))
                row = i * len(scales) + j
                sheet.paste(crop.resize(dims, Image.Resampling.LANCZOS), (45, row * 110 + 8))
        found = _words(sheet, lang)
        for i, (cell, _, prefix) in enumerate(batch):
            readings = []
            for j in range(len(scales)):
                strip = [w for w in found if int(_mid(w) // 110) == i * len(scales) + j]
                readings.append("".join(w["t"] for w in sorted(strip, key=lambda w: w["x"])))
            cell["readings"] = dict(zip(map(str, scales), readings))
            choice = _consensus(prefix, readings)
            if choice:
                cell["value"] = normalize(choice + cell["raw"][len(prefix):])
                cell["source"] = "repeat_ocr"


def reconstruct(words, bitmap=None, lang="en", *, keep_unindexed=False):
    """Use the visible header and horizontal gaps, not page-specific coordinates."""
    if not words or len(words) > 4096:
        raise ValueError("no words")
    size = statistics.median(w["h"] for w in words)
    lines = _lines(words, size)
    headers = []
    for index, line in enumerate(lines):
        groups = _clusters(line, size * 1.15)
        if len(groups) >= 3 and _text(groups[0], size).lower() in {"row", "no", "no.", "序号", "序號"}:
            headers.append((index, groups))
    if len(headers) != 1:
        raise ValueError("ambiguous table header")
    start, columns = headers[0]
    if len(columns) > 48:
        raise ValueError("too many columns")
    left = [_bbox(col)[0] for col in columns]
    rows, candidates = [], []
    for line in lines[start + 1:]:
        groups = _clusters(line, size * 1.15)
        if not keep_unindexed and (len(groups) < 2 or not _text(groups[0], size).isdigit()):
            continue
        buckets = [[] for _ in columns]
        for group in groups:
            x = _bbox(group)[0]
            slot = min(range(len(left)), key=lambda i: abs(x - left[i]))
            buckets[slot].extend(group)
        if keep_unindexed and sum(bool(b) for b in buckets) < 2 and not _text(buckets[0], size).isdigit():
            # Single non-numeric lines are not trustworthy table rows.
            raise ValueError("unplaced table text")
        cells = []
        for col, tokens in enumerate(buckets):
            raw = _text(tokens, size)
            cell = {"raw": raw, "value": normalize(raw) if raw else None,
                    "source": "ocr" if raw else "missing", "bbox": _bbox(tokens) if tokens else None}
            if keep_unindexed and col == 0 and raw and not raw.isdigit():
                cell.update(value=None, source="review")
            prefix = raw.partition("/")[0].strip()
            if (lang == "en" and re.fullmatch(r"[A-Z \u3400-\u9fff]+", prefix)
                    and re.search("[A-Z]{2}", prefix) and not prefix.isascii()):
                cell.update(value=None, source="review")
                segment = []
                for token in tokens:
                    if "/" in token["t"]:
                        break
                    segment.append(token)
                if segment and _text(segment, size) == prefix:
                    candidates.append((cell, segment, prefix))
            cells.append(cell)
        rows.append({"number": cells[0]["raw"], "raw_line": _text(line, size),
                     "bbox": _bbox(line), "cells": cells})
    numbers = [r["number"] for r in rows if r["number"].isdigit()]
    if not numbers or len(set(numbers)) != len(numbers) or (not keep_unindexed and len(numbers) != len(rows)):
        raise ValueError("missing or ambiguous row numbers")
    if bitmap is not None and candidates:
        _reread(bitmap, candidates, lang)
    for row in rows:
        row["review_columns"] = [i + 1 for i, cell in enumerate(row["cells"]) if cell["value"] is None]
    return {"headers": [_text(col, size) for col in columns], "rows": rows, "words": words}


def extract_scan_rows(raw: bytes, lang: str = "en", *, reread: bool = True,
                      keep_unindexed: bool = False) -> list[dict]:
    """Only accept bounded, visible single-raster pages or one plain image."""
    from pypdf import PdfReader
    from .coach_dialogue import _check_scan_drawing

    if not raw or len(raw) > 5 * 1024 * 1024:
        raise ValueError("invalid upload size")
    if raw.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8")):
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG")) as source:
            if source.width * source.height > 16_000_000 or getattr(source, "n_frames", 1) != 1:
                raise ValueError("invalid image")
            source.thumbnail((1900, 2400))
            visible = ImageOps.exif_transpose(source)
            if "A" in visible.getbands() or "transparency" in visible.info:
                rgba = visible.convert("RGBA")
                visible = Image.new("RGB", rgba.size, "white")
                visible.paste(rgba, mask=rgba.getchannel("A"))
            raster = ImageOps.autocontrast(visible.convert("L"))
        return [reconstruct(_words(raster, lang), raster if reread else None, lang,
                            keep_unindexed=keep_unindexed)]
    reader = PdfReader(io.BytesIO(raw))
    if not 1 <= len(reader.pages) <= 4:
        raise ValueError("unsupported page count")
    checked, pixels = [], 0
    for page in reader.pages:
        objects = page["/Resources"].get("/XObject")
        if objects is None or len(objects.get_object()) != 1:
            raise ValueError("need one image")
        name, ref = next(iter(objects.get_object().items()))
        image = ref.get_object()
        if image.get("/Subtype") != "/Image" or any(
            key in image for key in ("/Mask", "/SMask", "/ImageMask", "/SMaskInData", "/OC", "/Alternates")
        ):
            raise ValueError("unsupported scan")
        w, h = int(image["/Width"]), int(image["/Height"])
        pixels += w * h
        if min(w, h) < 80 or w * h > 16_000_000 or pixels > 24_000_000:
            raise ValueError("scan budget")
        _check_scan_drawing(page, page.get_contents(), name)
        checked.append((page, (w, h)))
    result = []
    for page, dims in checked:
        with page.images[0].image as bitmap:
            if bitmap.size != dims or bitmap.mode not in ("L", "RGB"):
                raise ValueError("unexpected image")
            bitmap.thumbnail((1900, 2400))
            raster = ImageOps.autocontrast(bitmap.convert("L"))
        result.append(reconstruct(_words(raster, lang), raster if reread else None, lang,
                                  keep_unindexed=keep_unindexed))
    return result
