"""Offline checks for provider switching. No host keys, requests or paid calls."""
import base64
import json
import secrets

import httpx
import pytest
from fastapi.testclient import TestClient

from baylabor import llm_router, operations, personal_ai, platform_settings as settings
from baylabor.api import app

SCNET = "https://api.scnet.ai/api/llm/v1"
DEEPSEEK = "https://api.deepseek.com"


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    monkeypatch.setattr(settings, "_LLM_RUNTIME", dict(settings._LLM_RUNTIME))
    monkeypatch.setattr(personal_ai, "_links", {})
    monkeypatch.setattr(personal_ai, "_challenges", {})
    for name in ("BAYLABOR_LLM_PROVIDER", "BAYLABOR_EXECUTION_MODEL", "BAYLABOR_FAST_MODEL",
                 "BAYLABOR_FLAGSHIP_MODEL", "SCNET_BASE_URL", "DEEPSEEK_BASE_URL",
                 "SCNET_FAST_MODEL", "SCNET_FLAGSHIP_MODEL", "DEEPSEEK_FAST_MODEL", "DEEPSEEK_FLAGSHIP_MODEL"):
        monkeypatch.delenv(name, raising=False)

    def block(*args, **kwargs):
        pytest.fail("Unexpected network request")

    monkeypatch.setattr(llm_router.urllib.request, "urlopen", block)
    monkeypatch.setattr(llm_router, "_transport", httpx.MockTransport(block))


def test_site_selection_is_explicit_and_isolated(monkeypatch):
    monkeypatch.setenv("SCNET_API_KEY", "mock-scnet")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "mock-deepseek")
    monkeypatch.setenv("QIANWEN_API_KEY", "mock-qianwen")
    assert llm_router.resolve_llm_config()["provider"] == "qianwen"
    monkeypatch.setenv("BAYLABOR_LLM_PROVIDER", "scnet")
    monkeypatch.setenv("BAYLABOR_FAST_MODEL", "legacy")
    monkeypatch.setenv("SCNET_FAST_MODEL", " Qwen3.7-Plus ")
    monkeypatch.setenv("SCNET_FLAGSHIP_MODEL", "DeepSeek-V4-Pro-0813")
    assert llm_router.resolve_llm_config("fast") == dict(
        provider="scnet", source="env", base_url=SCNET, model="Qwen3.7-Plus", api_key="mock-scnet")
    assert llm_router.resolve_llm_config()["model"] == "DeepSeek-V4-Pro-0813"
    monkeypatch.setenv("SCNET_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    assert llm_router.resolve_llm_config() is None
    monkeypatch.setenv("BAYLABOR_LLM_PROVIDER", "deepseek")
    assert llm_router.resolve_llm_config("fast") == dict(
        provider="deepseek", source="env", base_url=DEEPSEEK, model="deepseek-flash", api_key="mock-deepseek")
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    assert llm_router.resolve_llm_config() is None
    monkeypatch.setenv("BAYLABOR_LLM_PROVIDER", "typo")
    assert llm_router.resolve_llm_config() is None


def test_gateway_change_clears_previous_destination_key_and_models():
    settings.update_llm_gateway_config(provider="scnet", api_key="mock-scnet", fast_model="GLM-5.3")
    assert llm_router.resolve_llm_config("fast")["model"] == "GLM-5.3"
    settings.update_llm_gateway_config(provider="deepseek")
    assert llm_router.resolve_llm_config() is None
    settings.update_llm_gateway_config(provider="deepseek", api_key="mock-deepseek")
    assert llm_router.resolve_llm_config("fast") == dict(
        provider="deepseek", source="runtime_byok", base_url=DEEPSEEK,
        model="deepseek-flash", api_key="mock-deepseek")
    settings.update_llm_gateway_config(provider="deepseek", base_url="https://other.invalid")
    assert llm_router.resolve_llm_config() is None


def test_subscription_key_policy_blocks_sp_and_non_scnet_tp(monkeypatch):
    sp = "sk-sp-" + secrets.token_hex(24)
    monkeypatch.setenv("SCNET_API_KEY", sp)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "another-site-key")
    assert llm_router.call_chat_json("JSON", "Check") == (None, "deterministic_fallback")
    settings.update_llm_gateway_config(provider="scnet", api_key=sp)
    assert llm_router.resolve_llm_config() is None
    with TestClient(app, headers={"X-BayLabor-Space": "guest"}) as client:
        res = connect(client, sp)
        assert res.status_code == 400 and sp not in res.text
    assert not personal_ai._links and operations.overview("scnet")["calls"] == []

    # sk-tp- (SCNet Token Plan) is accepted on SCNet but rejected on non-SCNet providers.
    tp = "sk-tp-" + secrets.token_hex(24)
    settings.update_llm_gateway_config(provider="scnet", api_key="__CLEAR__")
    monkeypatch.delenv("SCNET_API_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", tp)
    monkeypatch.setenv("BAYLABOR_LLM_PROVIDER", "deepseek")
    assert llm_router.resolve_llm_config() is None
    monkeypatch.setenv("SCNET_API_KEY", tp)
    monkeypatch.setenv("BAYLABOR_LLM_PROVIDER", "scnet")
    resolved = llm_router.resolve_llm_config("fast")
    assert resolved and resolved["provider"] == "scnet" and resolved["api_key"] == tp
    settings.update_llm_gateway_config(provider="scnet", api_key=tp)
    resolved_rt = llm_router.resolve_llm_config("fast")
    assert resolved_rt and resolved_rt["provider"] == "scnet" and resolved_rt["api_key"] == tp


def connect(client, key, executor=""):
    path = "/api/v3/worker/personal/"
    challenge = client.get(path+"start").json()["challenge"]
    packet = json.dumps([challenge, "scnet", "Qwen3.8-Flash", key]).encode()
    sealed = personal_ai._private.public_key().encrypt(packet, personal_ai._pad)
    return client.post(path+"connect", content=base64.b64encode(sealed),
                       headers={"Content-Type": "text/plain", "X-BayLabor-Executor": executor})


@pytest.mark.parametrize(("status", "reason"), [
    (430, "model_access"), (433, "team_limit"), (434, "free_limit"),
])
def test_scnet_billing_and_access_errors_are_distinct(monkeypatch, status, reason):
    def denied(req):
        return httpx.Response(status, text="private error body")

    monkeypatch.setattr(llm_router, "_transport", httpx.MockTransport(denied))
    with TestClient(app, headers={"X-BayLabor-Space": "guest"}) as client:
        response = connect(client, "sk-" + secrets.token_hex(24))
        assert response.status_code == 422 and response.json() == {"detail": reason}
        assert not personal_ai._links


def test_personal_dual_model_stays_on_scnet(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "unrelated-site-key")
    key = "sk-" + secrets.token_hex(24)
    calls = []

    def handle(req):
        assert str(req.url) == SCNET+"/chat/completions"
        assert req.headers["authorization"] == "Bearer "+key
        data = json.loads(req.read())
        calls.append(data["model"])
        assert data["enable_thinking"] is False and "thinking" not in data
        return httpx.Response(200, json={"choices": [{"message": {"content": '```json\n{"ready":true}\n```'}}]})

    monkeypatch.setattr(llm_router, "_transport", httpx.MockTransport(handle))
    with TestClient(app, headers={"X-BayLabor-Space": "guest"}) as client:
        assert connect(client, key, "deepseek-flash").status_code == 400
        assert not calls
        response = connect(client, key, "DeepSeek-V4-Pro-0813")
        assert response.is_success and key not in response.text
        assert sorted(calls) == ["DeepSeek-V4-Pro-0813", "Qwen3.8-Flash"]
        identity, link = next(iter(personal_ai._links.items()))
        route = personal_ai.current.set(personal_ai.Route(identity, link))
        try:
            for role in ("interaction", "execution"):
                token = llm_router.agent_role.set(role)
                try:
                    assert llm_router.call_chat_json("Return a result", "Check") == ({"ready": True}, "live")
                finally:
                    llm_router.agent_role.reset(token)
        finally:
            personal_ai.current.reset(route)
        assert calls[2:] == ["Qwen3.8-Flash", "DeepSeek-V4-Pro-0813"]


@pytest.mark.parametrize("status", [200, 307, 401, 402, 429])
def test_scnet_site_response_no_retries_or_provider_fallback(monkeypatch, status):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "unrelated-site-key")
    monkeypatch.setenv("SCNET_API_KEY", "mock-scnet-key")
    calls = []

    def handle(req):
        assert str(req.url) == SCNET+"/chat/completions"
        assert req.headers["authorization"] == "Bearer mock-scnet-key"
        data = json.loads(req.read())
        calls.append(data["model"])
        assert "json" in data["messages"][0]["content"].lower()
        assert data["response_format"] == {"type": "json_object"}
        assert data["enable_thinking"] is False
        return httpx.Response(status, headers={"Location": "https://other.invalid"},
                              json={"choices": [{"message": {"content": '{"ok":true}'}}]})

    monkeypatch.setattr(llm_router, "_transport", httpx.MockTransport(handle))
    result = llm_router.call_chat_json("Return a result", "Check")
    assert result == (({"ok": True}, "live") if status == 200 else (None, "deterministic_fallback"))
    assert calls == ["Qwen3.8-Max"]
    assert len(operations.overview("scnet")["calls"]) == 1
