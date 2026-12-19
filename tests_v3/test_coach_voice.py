"""Synthetic coach tests. No live provider or audio device required."""
import json
from collections import OrderedDict

from fastapi.testclient import TestClient
from baylabor.api import app
from baylabor import coach_speech, llm_router

ROOT = "/api/v3/worker/coach/"
PCM = {"content-type": "application/octet-stream", "x-baylabor-voice": "pcm16"}


def test_audio_boundaries(monkeypatch):
    monkeypatch.setattr(coach_speech, "_windows", OrderedDict())
    seen = []
    def decode(data, lang):
        assert lang == "zh-CN"
        seen.append(len(data))
        return "测试转写"

    monkeypatch.setattr(coach_speech, "_decode", decode)
    c = TestClient(app, base_url="https://testserver")
    def post(n, headers=PCM):
        return c.post(ROOT + "transcribe", headers=headers, content=bytes(n))

    assert post(8000, {}).status_code == 403
    assert post(8000, {**PCM, "sec-fetch-site": "cross-site"}).status_code == 403
    assert post(8000, {**PCM, "content-type": "text/plain"}).status_code == 415
    for n in [0, 1000, 6401]:
        assert post(n).status_code == 400
    assert post(coach_speech.MAX_BYTES + 2).status_code == 413
    assert not seen
    res = post(8000)
    assert "no-store" in res.headers["cache-control"].split(", ")
    assert res.json() == {"text": "测试转写"} and seen == [8000]
    for _ in range(19):
        assert post(8000).status_code == 200
    assert post(8000).status_code == 429


def test_unavailable_asr_releases_decoder(monkeypatch):
    monkeypatch.setattr(coach_speech, "_windows", OrderedDict())
    monkeypatch.setattr(coach_speech, "_model", lambda lang: 1/0)
    c = TestClient(app)
    for _ in range(2):
        res = c.post(ROOT + "transcribe", headers=PCM, content=bytes(10000))
        assert res.status_code == 503 and "speech_unavailable" in res.text


def test_transcription_language_is_explicit_and_bounded(monkeypatch):
    monkeypatch.setattr(coach_speech, "_windows", OrderedDict())
    monkeypatch.setattr(coach_speech, "_decode", lambda data, lang: lang)
    c = TestClient(app)
    for locale in ("zh-CN", "zh-HK", "en", "unknown"):
        res = c.post(ROOT + "transcribe", headers={**PCM, "x-baylabor-language": locale},
                     content=bytes(8000))
        if locale == "unknown":
            assert res.status_code == 400
        else:
            assert res.json() == {"text": locale}


def test_call_speaks_contextual_answer_with_consent_only(monkeypatch):
    calls = []
    reply = "你可以先问清楚合同里的加班审批流程。"
    def provider(system, payload, tier, limit):
        calls.append((system, payload, tier, limit))
        return dict(reply=reply, say="可以把加班审批流程写进合同吗？", question="你想怎么核对工时？",
                    tip="先确认审批方式。", evidence="请保留考勤记录。"), "live"

    monkeypatch.setattr(llm_router, "call_chat_json", provider)
    c = TestClient(app, base_url="https://testserver")
    def send(kind, consent):
        body = dict(dossier_id="voice-test", role="coach", interaction=kind, use_live_llm=consent,
                    history=[dict(user="合同没写加班费", coach="先确认工时。")], message="我应该问什么？")
        response = c.post(ROOT+"turn", data={"payload": json.dumps(body)})
        assert response.status_code == 200
        return response.json()

    assert send("call", False)["mode"] == "rules" and not calls
    for kind in ("hold", "call"):
        data = send(kind, True)
        assert data["mode"] == "live" and data["speech"] == reply
        assert data["content"]["say"] != reply and "reply" not in data["content"]
        system, payload, tier, limit = calls[-1]
        assert "spoken conversation" in system and "加班费" in payload and tier == "fast" and limit == 3
    assert len(calls) == 2
    monkeypatch.setattr(llm_router, "call_chat_json", lambda *args: ({"reply": "incomplete"}, "live"))
    assert send("call", True)["mode"] == "fallback"


def test_speech_warmup_only_blocks_transcription(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    monkeypatch.setattr(coach_speech, "_windows", OrderedDict())
    monkeypatch.setenv("BAYLABOR_SPEECH_MODEL", "synthetic")
    loading, ready = Event(), Event()
    seen = []

    def decode(raw, lang):
        if not any(raw):
            seen.append(("startup", lang))
            loading.set()
            assert ready.wait(6)
            return ""
        seen.append(("audio", lang))
        return "转写完成"

    monkeypatch.setattr(coach_speech, "_decode", decode)
    with TestClient(app) as c, ThreadPoolExecutor(1) as pool:
        try:
            assert loading.wait(3)
            pending = pool.submit(c.post, ROOT+"transcribe", headers=PCM, content=b"x"*6400)
            assert c.get("/health").status_code == 200
            assert not pending.done() and seen == [("startup", "zh-CN")]
        finally:
            ready.set()
        assert pending.result(timeout=4).json() == {"text": "转写完成"}
        assert seen == [("startup", "zh-CN"), ("audio", "zh-CN")]


def test_speech_warmup_failure_does_not_disable_retry(monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setattr(coach_speech, "_windows", OrderedDict())
    monkeypatch.setenv("BAYLABOR_SPEECH_MODEL", "synthetic")
    attempts = []

    def decode(raw, lang):
        attempts.append(lang)
        if len(attempts) == 1:
            raise HTTPException(503, "speech_unavailable")
        return "重试成功"

    monkeypatch.setattr(coach_speech, "_decode", decode)
    with TestClient(app) as c:
        assert c.post(ROOT+"transcribe", headers=PCM, content=b"x"*6400).json() == {"text": "重试成功"}
        assert len(attempts) == 2


def test_speech_lead_in_is_bounded_and_never_duplicated():
    pulse = (-401).to_bytes(2, "little", signed=True)
    assert coach_speech._lead_samples(pulse * 3200) == 6400
    assert coach_speech._lead_samples(bytes(4000) + pulse * 2000) == 4400
    assert coach_speech._lead_samples(bytes(12800) + pulse) == 0
    assert coach_speech._lead_samples(pulse + bytes(coach_speech.MAX_BYTES - 4)) == 1
    assert coach_speech._lead_samples(pulse + bytes(coach_speech.MAX_BYTES - 2)) == 0
