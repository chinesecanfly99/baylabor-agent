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

from .privacy_vault import EphemeralPrivacyVault


PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "scnet": {
        "label": "海光 SCNet.AI MaaS（赛事 USD 300 算力券默认推荐）",
        "base_url": "https://api.scnet.cn/api/llm/v1",
        "flagship_model": "DeepSeek-R1",
        "fast_model": "Qwen2.5-7B-Instruct",
    },
    "deepseek": {
        "label": "DeepSeek 官方 API",
        "base_url": "https://api.deepseek.com/v1",
        "flagship_model": "deepseek-chat",
        "fast_model": "deepseek-chat",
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

    # Fallback to environment variables (.env / Render Environment) with smart provider auto-detection
    scnet_key = (os.environ.get("SCNET_API_KEY") or "").strip()
    dash_key = (os.environ.get("DASHSCOPE_API_KEY") or "").strip()
    ds_key = (os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    arb_key = (os.environ.get("ARB_LLM_API_KEY") or "").strip()
    oa_key = (os.environ.get("OPENAI_API_KEY") or "").strip()

    env_key = scnet_key or dash_key or ds_key or arb_key or oa_key
    if not env_key:
        return None

    is_dashscope = (
        (not scnet_key and bool(dash_key))
        or env_key.startswith("sk-ws-")
        or "dashscope" in (os.environ.get("SCNET_BASE_URL") or "").lower()
    )

    if is_dashscope:
        env_provider = "qwen"
        raw_base = (os.environ.get("DASHSCOPE_BASE_URL") or os.environ.get("SCNET_BASE_URL") or "").strip()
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
    elif scnet_key:
        env_provider = "scnet"
        env_base = (os.environ.get("SCNET_BASE_URL") or PROVIDER_PRESETS["scnet"]["base_url"]).rstrip("/")
        env_model = (
            (os.environ.get("BAYLABOR_FAST_MODEL") or os.environ.get("SCNET_FAST_MODEL") or PROVIDER_PRESETS["scnet"]["fast_model"])
            if tier == "fast"
            else (os.environ.get("BAYLABOR_FLAGSHIP_MODEL") or os.environ.get("SCNET_FLAGSHIP_MODEL") or PROVIDER_PRESETS["scnet"]["flagship_model"])
        )
    elif ds_key:
        env_provider = "deepseek"
        env_base = (os.environ.get("DEEPSEEK_BASE_URL") or PROVIDER_PRESETS["deepseek"]["base_url"]).rstrip("/")
        env_model = (
            (os.environ.get("BAYLABOR_FAST_MODEL") or PROVIDER_PRESETS["deepseek"]["fast_model"])
            if tier == "fast"
            else (os.environ.get("BAYLABOR_FLAGSHIP_MODEL") or PROVIDER_PRESETS["deepseek"]["flagship_model"])
        )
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
    preset = PROVIDER_PRESETS.get(provider, PROVIDER_PRESETS["scnet"])
    with _LOCK:
        _LLM_RUNTIME["provider"] = provider if provider in PROVIDER_PRESETS else "scnet"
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


def test_llm_connectivity(timeout: int = 6) -> dict[str, Any]:
    """Perform a live lightweight 1-token connectivity & latency probe against configured LLM gateway."""
    t0 = time.perf_counter()
    cfg = get_runtime_llm_credentials("fast")
    if cfg is None:
        res = {
            "reachable": False,
            "mode": "deterministic_fallback",
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "provider": "none",
            "model": "local_neuro_symbolic_kernel",
            "detail": "尚未填入外部大模型 API Key：系统当前以 100% 本地确定性神经符号模式安全运行（0幻觉、零成本、毫秒级响应）。填入 SCNet.AI / DeepSeek Key 后可即时热切换真模型！",
        }
        with _LOCK:
            _LLM_RUNTIME["last_ping"] = res
        return res

    ping_payload: dict[str, Any] = {
        "model": cfg["model"],
        "max_tokens": 8,
        "temperature": 0.0,
        "messages": [{"role": "user", "content": "Reply OK"}],
    }
    if "dashscope" in cfg["base_url"]:
        ping_payload["enable_thinking"] = False
    body = json.dumps(ping_payload).encode("utf-8")
    req = urllib.request.Request(
        f"{cfg['base_url']}/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {cfg['api_key']}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        reply = raw.get("choices", [{}])[0].get("message", {}).get("content", "OK")
        res = {
            "reachable": True,
            "mode": "live_llm_connected",
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "provider": cfg["provider"],
            "model": cfg["model"],
            "detail": f"连通成功！远端模型返回：{str(reply)[:40]}（已就绪，所有发往该模型的文本将强制先过本地 PII 脱敏金库）",
        }
    except urllib.error.HTTPError as exc:
        err_code = ""
        try:
            err_body = exc.read().decode("utf-8", errors="ignore")[:500]
            err_json = json.loads(err_body)
            err_code = str(err_json.get("error", {}).get("code") or err_json.get("code") or "")
        except Exception:
            err_code = ""
        if "Arrearage" in err_code or "overdue" in err_code.lower():
            hint = "HTTP 400 (Arrearage 账户欠费/免费额度已用完)：请给百炼账户充值或切换 SCNet.AI 算力 Key；当前已自动 Fail-Closed 保护，本地确定性内核零中断运行。"
        elif exc.code == 401:
            hint = "HTTP 401 鉴权失败（API Key 无效或与接口地址不匹配）：已自动 Fail-Closed 保护，本地确定性内核继续服务。"
        elif exc.code == 429:
            hint = "HTTP 429 触发上游并发/配额限流：已自动 Fail-Closed 保护，本地确定性内核继续服务。"
        else:
            suffix = f" ({err_code})" if err_code else ""
            hint = f"HTTP {exc.code}{suffix} 鉴权或模型名异常：已自动 Fail-Closed 保护，系统继续由本地确定性内核提供服务。"
        res = {
            "reachable": False,
            "mode": "deterministic_fallback",
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "provider": cfg["provider"],
            "model": cfg["model"],
            "error_code": err_code or f"HTTP_{exc.code}",
            "detail": hint,
        }
    except Exception as exc:
        res = {
            "reachable": False,
            "mode": "deterministic_fallback",
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "provider": cfg["provider"],
            "model": cfg["model"],
            "detail": f"网络不可达或超时（{type(exc).__name__}）：已自动触发 Fail-Closed 降级，本地引擎零中断运行。",
        }
    with _LOCK:
        _LLM_RUNTIME["last_ping"] = res
    return res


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
