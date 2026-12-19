"""Bounded, transient 16 kHz mono PCM transcription for the negotiation coach."""
import asyncio
import os
import struct
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore, Lock

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from . import operations

MAX_BYTES = 16000 * 2 * 45
_decoder = BoundedSemaphore(1)
_lock = Lock()
_windows = OrderedDict()


def _admit():
    minute = int(time.monotonic() // 60)
    with _lock:
        for kind, ident, limit in (("network", operations.network.get(), 60),
                                   ("owner", operations.owner.get(), 24)):
            key = kind, ident
            slot, count = _windows.pop(key, (minute, 0))
            count = count + 1 if slot == minute else 1
            _windows[key] = (minute, count)
            if len(_windows) > 4096:
                _windows.popitem(last=False)
            if count > limit:
                raise HTTPException(429, "speech_limit")


_loaded = None
_loaded_lang = None


def _model(lang):
    # Called only under _decoder. Release the previous model before loading
    # another language on the single, memory-limited web worker.
    global _loaded, _loaded_lang
    if _loaded is None or _loaded_lang != lang:
        _loaded = None
        _loaded = _load(lang)
        _loaded_lang = lang
    return _loaded


def _load(lang):
    folder = Path(os.environ["BAYLABOR_SPEECH_MODEL"])
    if lang in ("zh-HK", "en"):
        import sherpa_onnx
        folder /= lang
        files = {part: str(folder / (part + ".onnx")) for part in ("encoder", "decoder", "joiner")}
        files["tokens"] = str(folder / "tokens.txt")
        if not all(Path(path).is_file() for path in files.values()):
            raise FileNotFoundError()
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            **files, num_threads=1, provider="cpu", blank_penalty=1.2 if lang == "zh-HK" else 0.0,
        )
    if not all((folder / name).is_file() for name in ("tokens.txt", "model.int8.onnx")):
        raise FileNotFoundError()
    import sherpa_onnx
    return sherpa_onnx.OnlineRecognizer.from_zipformer2_ctc(
        tokens=str(folder / "tokens.txt"), model=str(folder / "model.int8.onnx"),
        num_threads=1, sample_rate=16000, feature_dim=80, provider="cpu",
    )


def _lead_samples(raw):
    # The Mandarin streaming recognizer needs a short lead-in even for an
    # immediate onset. Pad only the missing part without trimming any speech.
    window = min(6400, (MAX_BYTES - len(raw)) // 2)
    samples = struct.iter_unpack("<h", memoryview(raw)[:window * 2])
    for i, (sample,) in enumerate(samples):
        if abs(sample) > 400:
            return window - i
    return 0


def _decode(raw, lang='zh-CN'):
    # Hold the slot in the worker even when a client hangs up mid-decode.
    if not _decoder.acquire(blocking=False):
        raise HTTPException(429, "speech_busy")
    try:
        model = _model(lang)
        import numpy as np
        audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
        if np.max(np.abs(audio)) < .003:
            return ""
        if lang != "zh-CN":
            # Keep transient tensors bounded even on the longest allowed turns.
            parts = []
            for start in range(0, len(audio), 16000 * 14):
                segment = audio[start:start+16000*14]
                if len(segment) < 3200:
                    segment = np.pad(segment, (0, 3200-len(segment)))
                stream = model.create_stream()
                stream.accept_waveform(16000, segment)
                model.decode_stream(stream)
                parts.append(stream.result.text.strip())
            return (" " if lang == "en" else "").join(parts).strip()[:1500]
        stream = model.create_stream()
        lead = _lead_samples(raw)
        if lead:
            stream.accept_waveform(16000, np.zeros(lead, dtype=np.float32))
        stream.accept_waveform(16000, audio)
        stream.accept_waveform(16000, np.zeros(12800, dtype=np.float32))
        stream.input_finished()
        while model.is_ready(stream):
            model.decode_stream(stream)
        return model.get_result(stream).strip()[:1500]
    except Exception:
        raise HTTPException(503, "speech_unavailable") from None
    finally:
        _decoder.release()


async def _warm_speech():
    # The decoder loads its single resident model and numerical libraries before
    # its silence check. No audio capture, network calls or request quota here.
    try:
        await asyncio.to_thread(_decode, bytes(6400), "zh-CN")
    except HTTPException:
        # A missing model must not disable text chat. Real requests can retry.
        pass


@asynccontextmanager
async def _speech_lifespan(app):
    if not os.environ.get("BAYLABOR_SPEECH_MODEL"):
        yield
        return
    task = asyncio.create_task(_warm_speech())
    try:
        yield {"speech_warmup": task}
    finally:
        await task


speech_router = APIRouter(lifespan=_speech_lifespan)


@speech_router.post("/transcribe")
async def transcribe(request: Request):
    if (request.headers.get("x-baylabor-voice") != "pcm16"
            or request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none")):
        raise HTTPException(403, "speech_origin")
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "speech_format")
    lang = request.headers.get("x-baylabor-language", "zh-CN")
    if lang not in ("zh-CN", "zh-HK", "en"):
        raise HTTPException(400, "speech_language")
    _admit()
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "speech_too_long")
        data.extend(chunk)
    if len(data) < 6400 or len(data) % 2:
        raise HTTPException(400, "speech_length")
    # Only an actual, validated speech request waits for model loading.
    warmup = getattr(request.state, "speech_warmup", None)
    if warmup is not None:
        await asyncio.shield(warmup)
    text = await asyncio.to_thread(_decode, data, lang)
    return JSONResponse({"text": text}, headers={"Cache-Control": "no-store"})
