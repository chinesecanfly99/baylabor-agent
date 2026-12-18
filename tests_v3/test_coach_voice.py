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
