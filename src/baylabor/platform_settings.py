"""Runtime Platform Settings, BYOK LLM API Gateway Config, Tenant Adaptation & Feedback/Badcase Loop.

Production-grade enterprise capabilities:
  1. Hot-swappable BYOK LLM Gateway (SCNet.AI / DeepSeek / Qwen / OpenAI / Private Ollama-vLLM)
     with live connectivity & latency Ping test and strict API-key masking (never echoed back).
  2. Tenant Adaptation Profile (zh-CN / zh-HK / EN language preference, live HKD<->CNY FX rate,
     super-statutory company notice/annual-leave defaults, C-End accessibility font, IM Webhook).
  3. Privacy-Safe User & Enterprise Feedback / Badcase Flywheel (auto-masks PII in comments,
     tracks CSAT %, and lets admins promote Badcases directly into the regression test queue).
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid
from collections import deque
from datetime import datetime, timezone
from threading import Lock
from typing import Any

from .model_catalog import CATALOG, is_subscription_key
from .privacy_vault import EphemeralPrivacyVault


PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "scnet": {
        "label": "海光 SCNet.AI（按量付费 / Token Plan）",
        "base_url": CATALOG["scnet"][0],
        "flagship_model": "Qwen3.8-Max",
        "fast_model": "Qwen3.8-Flash",
    },
    "deepseek": {
        "label": "DeepSeek 官方 API",
        "base_url": CATALOG["deepseek"][0],
        "flagship_model": "deepseek-v4-pro",
        "fast_model": "deepseek-flash",
    },
    "qianwen": {
        "label": "千问AI平台（按量付费）",
        "base_url":"https://maas.qianwenaiapi.com/compatible-mode/v1",
        "flagship_model":"qwen4-max",
        "fast_model":"qwen3.8-flash",
    },
    "qwen": {
        "label": "阿里云通义千问 / 百炼（DashScope OpenAI 兼容）",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "flagship_model": "qwen-plus",
        "fast_model": "qwen-plus",
    },
    "openai": {
        "label": "OpenAI / Azure OpenAI 兼容网关",
        "base_url": "https://api.openai.com/v1",
        "flagship_model": "gpt-4o",
        "fast_model": "gpt-4o-mini",
    },
    "ollama_private": {
        "label": "企业私有化本地模型（Ollama / vLLM VPC 内网）",
        "base_url": "http://127.0.0.1:11434/v1",
        "flagship_model": "qwen2.5:14b",
        "fast_model": "qwen2.5:7b",
    },
}

_LOCK = Lock()

_LLM_RUNTIME: dict[str, Any] = {
    "provider": "scnet",
    "base_url": "",
    "api_key": "",
    "flagship_model": "",
    "fast_model": "",
    "enabled": True,
    "last_ping": None,
}

_TENANT_SETTINGS: dict[str, Any] = {
    "ui_lang": "zh-CN",  # zh-CN | zh-HK | en
    "default_jurisdiction": "HK",  # HK | PRC
    "fx_hkd_to_cny": 0.92,
    "company_notice_months": 1.0,
    "company_min_annual_leave_days": 7,
    "strict_hitl_conflict_gate": True,
    "worker_large_font": False,
    "im_webhook_url": "",
}

_FEEDBACK_STORE: deque[dict[str, Any]] = deque(maxlen=300)


def _mask_secret(secret: str) -> str:
    s = (secret or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:4]}****{s[-4:]}"


def get_runtime_llm_credentials(tier: str = "flagship") -> dict[str, str] | None:
    """Internal helper for `llm_router.py`: resolves runtime UI config first, then env vars."""
    with _LOCK:
        if not _LLM_RUNTIME["enabled"]:
            return None
        rt_key = _LLM_RUNTIME["api_key"].strip()
        rt_base = _LLM_RUNTIME["base_url"].strip()
        rt_provider = _LLM_RUNTIME["provider"]
        preset = PROVIDER_PRESETS.get(rt_provider, PROVIDER_PRESETS["scnet"])
        rt_model = (
            (_LLM_RUNTIME["fast_model"] if tier == "fast" else _LLM_RUNTIME["flagship_model"]).strip()
            or (preset["fast_model"] if tier == "fast" else preset["flagship_model"])
        )

    if rt_key or (rt_provider == "ollama_private" and rt_base):
        if is_subscription_key(rt_key, rt_provider):
            return None
        resolved_provider = rt_provider
        resolved_base = (rt_base or preset["base_url"]).rstrip("/")
        resolved_model = rt_model
        # Smart auto-route if user pastes an Alibaba Cloud Bailian workspace key (`sk-ws-`) while default SCNet URL is selected
        if rt_key.startswith("sk-ws-") and "scnet" in resolved_base and not rt_base:
            resolved_provider = "qwen"
            resolved_base = PROVIDER_PRESETS["qwen"]["base_url"]
            resolved_model = PROVIDER_PRESETS["qwen"]["fast_model" if tier == "fast" else "flagship_model"]
        return {
            "provider": resolved_provider,
            "source": "runtime_byok",
            "api_key": rt_key or "ollama-local",
            "base_url": resolved_base,
            "model": resolved_model,
        }

    # Keep auto-detection by default. An explicit selection must never spend another key.
    selected = os.getenv("BAYLABOR_LLM_PROVIDER", "").strip().lower()
    auto = selected in ("", "auto")

    def provider_key(provider, variable):
        return os.getenv(variable, "").strip() if auto or selected == provider else ""

    qw_key = provider_key("qianwen", "QIANWEN_API_KEY")
    if qw_key:
        if is_subscription_key(qw_key, "qianwen"):
            return None
        preset=PROVIDER_PRESETS["qianwen"]
        name="fast" if tier=="fast" else "flagship"
        model=(os.environ.get("QIANWEN_"+name.upper()+"_MODEL") or "").strip() or preset[name+"_model"]
        return {"provider":"qianwen","source":"env","api_key":qw_key,"base_url":preset["base_url"],"model":model}
    scnet_key = provider_key("scnet", "SCNET_API_KEY")
    dash_key = provider_key("qwen", "DASHSCOPE_API_KEY")
    ds_key = provider_key("deepseek", "DEEPSEEK_API_KEY")
    arb_key = provider_key("env", "ARB_LLM_API_KEY")
    oa_key = provider_key("openai", "OPENAI_API_KEY")

    env_key = scnet_key or dash_key or ds_key or arb_key or oa_key
    env_hint = (
        "scnet" if scnet_key else
        "qwen" if dash_key else
        "deepseek" if ds_key else
        "env" if arb_key else
        "openai"
    )
    if not env_key or is_subscription_key(env_key, env_hint):
        return None

    # Legacy installations used SCNET_* for Bailian. Do not let a leftover
    # SCNET_BASE_URL divert a DeepSeek key to a different provider.
    scnet_base = os.getenv("SCNET_BASE_URL", "").strip()
    legacy_dash = bool(scnet_key) and (scnet_key.startswith("sk-ws-") or "dashscope" in scnet_base.lower())
    if legacy_dash and not auto:
        return None

    if legacy_dash or (not scnet_key and dash_key):
        env_provider = "qwen"
        raw_base = os.getenv("DASHSCOPE_BASE_URL", "").strip() or (scnet_base if legacy_dash else "")
        if not raw_base or "scnet" in raw_base.lower():
            raw_base = PROVIDER_PRESETS["qwen"]["base_url"]
        env_base = raw_base.rstrip("/")
        raw_flag = (os.environ.get("DASHSCOPE_MODEL") or os.environ.get("BAYLABOR_FLAGSHIP_MODEL") or "").strip()
        raw_fast = (os.environ.get("DASHSCOPE_FAST_MODEL") or os.environ.get("BAYLABOR_FAST_MODEL") or "").strip()
        if not raw_flag or raw_flag in ("DeepSeek-R1", "deepseek-chat"):
            raw_flag = PROVIDER_PRESETS["qwen"]["flagship_model"]
        if not raw_fast or raw_fast in ("Qwen2.5-7B-Instruct", "deepseek-chat"):
            raw_fast = PROVIDER_PRESETS["qwen"]["fast_model"]
        env_model = raw_fast if tier == "fast" else raw_flag
    elif scnet_key or ds_key:
        env_provider = "scnet" if scnet_key else "deepseek"
        preset = PROVIDER_PRESETS[env_provider]
        prefix = env_provider.upper()
        slot = "fast_model" if tier == "fast" else "flagship_model"
        env_base = (os.getenv(f"{prefix}_BASE_URL", "").strip() or preset["base_url"]).rstrip("/")
        # The legacy site-wide model settings contain SCNet-specific IDs.
        legacy = os.getenv(f"BAYLABOR_{slot.upper()}", "").strip() if scnet_key else ""
        env_model = os.getenv(f"{prefix}_{slot.upper()}", "").strip() or legacy or preset[slot]
    elif oa_key and not arb_key:
        env_provider = "openai"
        env_base = (os.environ.get("OPENAI_BASE_URL") or PROVIDER_PRESETS["openai"]["base_url"]).rstrip("/")
        env_model = (
            (os.environ.get("BAYLABOR_FAST_MODEL") or PROVIDER_PRESETS["openai"]["fast_model"])
            if tier == "fast"
            else (os.environ.get("BAYLABOR_FLAGSHIP_MODEL") or PROVIDER_PRESETS["openai"]["flagship_model"])
        )
    else:
        env_provider = "env"
        env_base = (
            os.environ.get("ARB_LLM_BASE_URL")
            or os.environ.get("SCNET_BASE_URL")
            or os.environ.get("DEEPSEEK_BASE_URL")
            or "https://api.deepseek.com/v1"
        ).rstrip("/")
        env_model = (
            (os.environ.get("BAYLABOR_FAST_MODEL") or "deepseek-chat")
            if tier == "fast"
            else (os.environ.get("BAYLABOR_FLAGSHIP_MODEL") or "deepseek-chat")
        )
    return {"provider": env_provider, "source": "env", "api_key": env_key, "base_url": env_base, "model": env_model}


def update_llm_gateway_config(
    *,
    provider: str = "scnet",
    base_url: str | None = None,
    api_key: str | None = None,
    flagship_model: str | None = None,
    fast_model: str | None = None,
    enabled: bool = True,
) -> dict[str, Any]:
    if provider not in PROVIDER_PRESETS:
        raise ValueError("Unknown LLM provider")
    preset = PROVIDER_PRESETS[provider]
    with _LOCK:
        if provider != _LLM_RUNTIME["provider"]:
            _LLM_RUNTIME.update(provider=provider, base_url="", api_key="", flagship_model="",
                                fast_model="", last_ping=None)
        elif base_url is not None and (base_url.strip() or preset["base_url"]).rstrip("/") != (
                _LLM_RUNTIME["base_url"] or preset["base_url"]).rstrip("/"):
            _LLM_RUNTIME.update(api_key="", last_ping=None)
        _LLM_RUNTIME["enabled"] = bool(enabled)
        if base_url is not None:
            _LLM_RUNTIME["base_url"] = base_url.strip() or preset["base_url"]
        elif not _LLM_RUNTIME["base_url"]:
            _LLM_RUNTIME["base_url"] = preset["base_url"]
        if flagship_model is not None:
            _LLM_RUNTIME["flagship_model"] = flagship_model.strip() or preset["flagship_model"]
        if fast_model is not None:
            _LLM_RUNTIME["fast_model"] = fast_model.strip() or preset["fast_model"]
        # Only overwrite api_key when explicitly provided (empty string keeps existing unless "__CLEAR__")
        if api_key == "__CLEAR__":
            _LLM_RUNTIME["api_key"] = ""
        elif api_key and api_key.strip():
            _LLM_RUNTIME["api_key"] = api_key.strip()
    return get_public_llm_config()


def get_public_llm_config() -> dict[str, Any]:
    """Never returns raw API keys; returns masked status + active effective tier info (UI or Render env)."""
    eff = get_runtime_llm_credentials("flagship")
    eff_fast = get_runtime_llm_credentials("fast")
    with _LOCK:
        prov = _LLM_RUNTIME["provider"]
        preset = PROVIDER_PRESETS.get(prov, PROVIDER_PRESETS["scnet"])
        use_env = bool(eff and eff.get("source") == "env")
        active_provider = eff["provider"] if use_env else prov
        active_base = eff["base_url"] if use_env else (_LLM_RUNTIME["base_url"] or preset["base_url"])
        active_flag = eff["model"] if use_env else (_LLM_RUNTIME["flagship_model"] or preset["flagship_model"])
        active_fast = (eff_fast["model"] if (use_env and eff_fast) else (_LLM_RUNTIME["fast_model"] or preset["fast_model"]))
        return {
            "provider": active_provider,
            "source": eff.get("source", "offline") if eff else "offline",
            "enabled": _LLM_RUNTIME["enabled"],
            "base_url": active_base,
            "flagship_model": active_flag,
            "fast_model": active_fast,
            "api_key_configured": bool(eff),
            "api_key_masked": _mask_secret(eff["api_key"]) if eff else "",
            "active_mode": "live_llm_ready" if eff else "deterministic_fallback",
            "last_ping": _LLM_RUNTIME["last_ping"],
        }


def test_llm_connectivity(timeout: int = 8) -> dict[str, Any]:
    """Use the same quota and log path as ordinary requests."""
    from .llm_router import call_chat_json
    start = time.perf_counter()
    reply, mode = call_chat_json('Return only a JSON object {"ok":true}.', 'Service check.', 'fast', timeout)
    ok = bool(reply and reply.get("ok") is True)
    return {"reachable": ok, "mode": "live_llm_connected" if ok else "deterministic_fallback",
            "latency_ms": round((time.perf_counter() - start)*1000), "status": mode}


def get_tenant_settings() -> dict[str, Any]:
    with _LOCK:
        return dict(_TENANT_SETTINGS)


def update_tenant_settings(patch: dict[str, Any]) -> dict[str, Any]:
    allowed = set(_TENANT_SETTINGS.keys())
    with _LOCK:
        for k, v in patch.items():
            if k in allowed and v is not None:
                _TENANT_SETTINGS[k] = v
        return dict(_TENANT_SETTINGS)


def test_im_webhook(webhook_url: str | None = None) -> dict[str, Any]:
    """Send a test proactive sentinel alert card to Feishu / WeCom / Teams webhook (or dry-run)."""
    url = (webhook_url or get_tenant_settings().get("im_webhook_url") or "").strip()
    payload = {
        "msg_type": "text",
        "content": {
            "text": "【BayLabor Guard 主动哨兵测试】您的企业群 Webhook 通道已连通！系统将在每月 25 号发薪前自动推送 468 / 最低工资 43.1 / 30 天未签合同高危预警。"
        },
    }
    if not url:
        return {
            "delivered": True,
            "mode": "dry_run_simulation",
            "detail": "未填写真实群机器人 URL，已完成本地 Dry-Run 模拟卡片验证。填入飞书 / 企微 / Teams Webhook URL 后即可真实推送到企业群！",
            "sample_payload": payload,
        }
    if not (url.startswith("https://") or url.startswith("http://127.0.0.1")):
        return {
            "delivered": False,
            "mode": "blocked_unsafe_url",
            "detail": "出于 SSRF 安全合规限制，仅允许推送至 HTTPS 外部企业群 Webhook 或本地回环测试地址。",
        }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return {"delivered": True, "mode": "live_http", "http_status": resp.status, "detail": "已成功推送真实告警卡片至企业 IM 群！"}
    except Exception as exc:
        return {"delivered": False, "mode": "live_http_error", "detail": f"推送失败（{type(exc).__name__}），请核对群机器人安全签名或网络策略。"}


def submit_feedback(
    *,
    trace_id: str,
    rating: str,  # "up" | "down"
    category: str = "general",
    comment: str = "",
    source_mode: str = "enterprise_copilot",
    tenant_id: str = "demo_sme_hk",
) -> dict[str, Any]:
    """Store user/enterprise feedback with automatic Local PII redaction (zero raw PII persisted)."""
    vault = EphemeralPrivacyVault()
    masked_comment = vault.sanitize_and_mask(comment) if comment.strip() else ""
    pii_cnt = sum(vault.counters.values())
    ticket = {
        "ticket_id": f"FB-{uuid.uuid4().hex[:6].upper()}",
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "trace_id": trace_id or "manual",
        "tenant_id": tenant_id,
        "source_mode": source_mode,
        "rating": "up" if rating == "up" else "down",
        "category": category,
        "masked_comment": masked_comment[:800],
        "pii_redacted_count": pii_cnt,
        "status": "POSITIVE_LOGGED" if rating == "up" else "OPEN_BADCASE",
        "promoted_to_ci": False,
    }
    with _LOCK:
        _FEEDBACK_STORE.appendleft(ticket)
    return ticket


def get_feedback_dashboard(limit: int = 40) -> dict[str, Any]:
    with _LOCK:
        items = list(_FEEDBACK_STORE)
    total = len(items)
    ups = sum(1 for x in items if x["rating"] == "up")
    downs = total - ups
    open_badcases = sum(1 for x in items if x["status"] == "OPEN_BADCASE")
    promoted = sum(1 for x in items if x["promoted_to_ci"])
    csat_pct = round((ups / total) * 100.0, 1) if total > 0 else 100.0
    return {
        "total_feedback": total,
        "thumbs_up": ups,
        "thumbs_down": downs,
        "csat_pct": csat_pct,
        "open_badcases": open_badcases,
        "promoted_to_ci_count": promoted,
        "tickets": items[:limit],
    }


def triage_feedback_ticket(ticket_id: str, action: str) -> dict[str, Any]:
    """Admin action: promote a Badcase into CI regression queue or mark resolved."""
    with _LOCK:
        for x in _FEEDBACK_STORE:
            if x["ticket_id"] == ticket_id:
                if action == "promote_ci":
                    x["promoted_to_ci"] = True
                    x["status"] = "QUEUED_FOR_CI_REGRESSION"
                else:
                    x["status"] = "RESOLVED"
                return dict(x)
    raise KeyError(f"Feedback ticket not found: {ticket_id}")


def reset_platform_settings_for_tests() -> None:
    with _LOCK:
        _LLM_RUNTIME.update({
            "provider": "scnet",
            "base_url": "",
            "api_key": "",
            "flagship_model": "",
            "fast_model": "",
            "enabled": True,
            "last_ping": None,
        })
        _TENANT_SETTINGS.update({
            "ui_lang": "zh-CN",
            "default_jurisdiction": "HK",
            "fx_hkd_to_cny": 0.92,
            "company_notice_months": 1.0,
            "company_min_annual_leave_days": 7,
            "strict_hitl_conflict_gate": True,
            "worker_large_font": False,
            "im_webhook_url": "",
        })
        _FEEDBACK_STORE.clear()
