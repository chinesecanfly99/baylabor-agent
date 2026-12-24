"""Tiered Multi-Provider LLM Router (SCNet.AI MaaS / DeepSeek / OpenAI) + Dynamic Adversarial Rehearsal.

- Zero global key leakage: reads environment variables from `.env` or host env.
- Automatically falls back to high-fidelity deterministic roleplay when offline / awaiting SCNet.AI key.
- Strict Privacy Rule: ONLY accepts already-masked XML-fenced payloads from EphemeralPrivacyVault.
"""
from __future__ import annotations

import json
from contextvars import ContextVar
import os
import sqlite3
import urllib.error
import time
import urllib.request
from typing import Any

from dotenv import load_dotenv

import httpx
from . import operations as ops, personal_ai
from .model_catalog import is_subscription_key
from .platform_settings import get_runtime_llm_credentials

load_dotenv()

agent_role = ContextVar("agent_role", default="interaction")
call_record = ContextVar("call_record", default=None)


def resolve_llm_config(tier: str = "flagship") -> dict[str, str] | None:
    """Resolve runtime BYOK UI config first, then SCNet.AI / DeepSeek / OpenAI env vars."""
    if ops.feature.get() == "moderation":
        key = os.getenv("DEEPSEEK_API_KEY", "").strip()
        return {"provider": "deepseek", "base_url": personal_ai.CATALOG["deepseek"][0],
                "model": "deepseek-flash" if tier == "fast" else "deepseek-v4-pro",
                "api_key": key} if key and not is_subscription_key(key, "deepseek") else None
    if personal_ai.current.get() is not None:
        cfg = personal_ai.config()
        if cfg and agent_role.get()=="execution":
            executor = personal_ai.current.get().link.execution_model
            if executor and executor!=cfg["model"]:
                return dict(cfg,model=executor,think=False,custom=False)
        return cfg  # An expired personal session may never spend a site key.
    cfg = get_runtime_llm_credentials(tier=tier)
    if cfg and agent_role.get()=="execution":
        executor = os.getenv("BAYLABOR_EXECUTION_MODEL","").strip()
        if executor and personal_ai.valid_selection(cfg["provider"],executor):
            return dict(cfg,model=executor)
    return cfg


# One transport pool for official origins, no automatic redirects, proxy, auth or cookie jar.
_transport = httpx.HTTPTransport(retries=0, trust_env=False, limits=httpx.Limits(
    max_connections=40, max_keepalive_connections=12, keepalive_expiry=45))

# SCNet distinguishes model access, team spending limits and free quota from
# an insufficient account balance. Do not expose provider response bodies.
_SCNET_ERRORS = {
    422: "model", 430: "model_access", 431: "forbidden", 432: "auth",
    433: "team_limit", 434: "free_limit",
}
_SCNET_SWITCHABLE = ("Qwen3", "DeepSeek-V4", "Kimi-K3.1", "GLM-5.2", "GLM-5.1")
_SCNET_LOW_EFFORT = ("GLM-5.4", "GLM-5.3", "Kimi-K3")
_THINK_BLOCK_RE = None


def _strip_think_tags(text: str) -> str:
    """Strip leaked <think>/<thought> CoT blocks emitted by some hosted Qwen/DeepSeek/custom endpoints."""
    global _THINK_BLOCK_RE
    if not text or "<" not in text:
        return text
    if _THINK_BLOCK_RE is None:
        import re
        _THINK_BLOCK_RE = re.compile(r"<(?:think|thought|reasoning)>.*?</(?:think|thought|reasoning)>\s*", re.IGNORECASE | re.DOTALL)
    cleaned = _THINK_BLOCK_RE.sub("", text).strip()
    return cleaned or text.strip()


def get_model_profile(provider: str, model: str, *, custom: bool = False) -> dict[str, Any]:
    """Return provider/model-aware execution profile so ANY API key performs at peak accuracy & reliability."""
    prov = (provider or "").lower()
    m_low = (model or "").lower()
    is_fast = (
        "flash" in m_low
        or "mini" in m_low
        or "turbo" in m_low
        or m_low in ("deepseek-chat", "qwen-plus", "qwen-flash")
    )
    is_always_reasoning = (
        (prov == "scnet" and (model or "").startswith(_SCNET_LOW_EFFORT))
        or "kimi-k3" in m_low
        or "reasoner" in m_low
        or "r1" in m_low
    )
    is_slow_reasoning = (
        is_always_reasoning
        or (not is_fast and any(k in m_low for k in ("max", "pro", "glm-5", "kimi", "opus", "o1", "o3")))
    )
    allow_temperature = not (custom or is_always_reasoning or "kimi" in m_low or "glm-5.3" in m_low or "glm-5.4" in m_low)
    return {
        "provider": prov,
        "model": model,
        "is_fast": is_fast and not is_always_reasoning,
        "is_always_reasoning": is_always_reasoning,
        "is_slow_reasoning": is_slow_reasoning,
        "single_pass_preferred": is_slow_reasoning,
        "allow_temperature": allow_temperature,
        "call_timeout_s": 110.0 if is_slow_reasoning else (38.0 if is_fast else 68.0),
        "total_budget_s": 138.0 if is_slow_reasoning else 115.0,
        "max_tool_rounds": 1 if is_slow_reasoning else 4,
        "max_tokens": 8192 if is_slow_reasoning else 4096,
        "retry_transient": 0 if is_slow_reasoning else 1,
    }


def _scnet_options(payload, *, keep_thinking: bool = False):
    # SCNet exposes enable_thinking=False for Qwen3, DeepSeek-V4, Kimi-K3.1, GLM-5.2 and GLM-5.1.
    # Always-on reasoning models (GLM-5.4, GLM-5.3*, Kimi-K3) reject or ignore enable_thinking=False
    # and instead accept reasoning_effort="low" to keep latency and token use bounded.
    model = payload["model"]
    if not keep_thinking and model.startswith(_SCNET_SWITCHABLE):
        payload["enable_thinking"] = False
        if not model.startswith(("Qwen3", "DeepSeek-V4")):
            payload.pop("temperature", None)
    else:
        payload.pop("temperature", None)
        if not keep_thinking and model.startswith(_SCNET_LOW_EFFORT) and not payload.get("reasoning_effort"):
            payload["reasoning_effort"] = "low"


def _personal_post(cfg, payload, timeout, *, json_mode: bool = True, keep_thinking: bool = False):
    custom = cfg.get("custom", False)
    if is_subscription_key(cfg["api_key"], cfg["provider"]) or not personal_ai.valid_selection(cfg["provider"], cfg["model"], custom):
        return None, "invalid"
    origin = personal_ai.CATALOG[cfg["provider"]][0]
    if cfg["base_url"] != origin:
        return None, "invalid"
    payload["model"] = cfg["model"]
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
        if "json" not in payload["messages"][0]["content"].lower():
            payload["messages"][0]["content"] += " Return a JSON object."
    if custom:
        # Different model families reject different optional flags. Require valid
        # JSON in the response when json_mode=True, without assuming provider extensions.
        payload.pop("response_format", None)
        payload.pop("temperature", None)
    elif cfg["provider"] == "deepseek":
        # Keep verification, voice and ordinary consultations fast unless reasoning is explicitly requested.
        payload["thinking"] = {"type": "enabled" if (keep_thinking or payload.get("reasoning_effort")) else "disabled"}
    elif cfg["provider"] == "scnet":
        _scnet_options(payload, keep_thinking=keep_thinking)
    else:
        if not keep_thinking:
            payload["enable_thinking"] = False
        # Kimi K3 accepts only the provider default. Use defaults on hosted models.
        if not cfg["model"].startswith("qwen"):
            payload.pop("temperature", None)
    request = httpx.Request("POST", origin+"/chat/completions", json=payload,
        headers={"Authorization": "Bearer "+cfg["api_key"], "Accept-Encoding": "identity"},
        extensions={"timeout":dict(connect=min(5.0,timeout),read=timeout,write=5.0,pool=1.0)})
    try:
        response = _transport.handle_request(request)
        try:
            if response.status_code != 200:
                if cfg["provider"] == "scnet" and response.status_code in _SCNET_ERRORS:
                    return None, _SCNET_ERRORS[response.status_code]
                return None, {401:"auth",403:"forbidden",402:"balance",404:"model",400:"model",
                              429:"limited"}.get(response.status_code,"unavailable")
            body=bytearray()
            for chunk in response.iter_bytes():
                if len(body)+len(chunk)>512000:
                    return None,"invalid_json"
                body.extend(chunk)
            raw=json.loads(body)
            if not isinstance(raw,dict) or cfg["api_key"] in json.dumps(raw,ensure_ascii=False):
                return None,"invalid_json"
            return raw,"ok"
        finally:
            response.close()
    except httpx.TimeoutException:
        return None,"timeout"
    except (httpx.HTTPError,ValueError,OSError,RecursionError):
        return None,"unavailable"


def staged_report(preview, finish):
    # Never stream unvalidated model output. Two complete public reports share a single upload.
    from fastapi.responses import StreamingResponse
    from fastapi.encoders import jsonable_encoder

    async def frames():
        yield json.dumps(jsonable_encoder(dict(preview,engine="pending")),ensure_ascii=False)+"\n"
        result = await finish()
        yield json.dumps(jsonable_encoder(result),ensure_ascii=False)+"\n"

    return StreamingResponse(frames(),media_type="application/x-ndjson",
                             headers={"X-Accel-Buffering":"no","Cache-Control":"no-store, no-transform"})


def verify_personal(cfg):
    # Fixed cost-bounded prompt, no user content or third-party lookup. Never retry a charge.
    try:
        cid, reason = ops.reserve(cfg, "fast")
    except (sqlite3.Error, OSError, ValueError):
        return "meter_unavailable"
    if cid is None:
        return reason
    started, status, usage = time.monotonic(), "unavailable", {}
    try:
        needs_room = cfg.get("custom") or (
            cfg["provider"] == "scnet" and not cfg["model"].startswith(_SCNET_SWITCHABLE))
        raw,status = _personal_post(cfg,{"messages":[{"role":"user","content":
            'Return exactly the JSON object {"ready":true} and no other text.'}],
            "max_tokens":1024 if needs_room else 64},12)
        if raw is not None:
            status = "invalid_json"
            if isinstance(raw.get("usage"),dict):
                usage=raw["usage"]
            reply = _chat_object(raw)
            if isinstance(reply, dict) and len(reply) == 1 and reply.get("ready") is True:
                status="ok"
    except (KeyError,TypeError,IndexError,ValueError,RecursionError):
        status="invalid_json"
    finally:
        try:
            ops.finish(cid,cfg,status,started,usage)
        except (OSError,sqlite3.Error):
            pass
    return status


def _chat_object(raw):
    """Parse only the final answer. Some hosted models wrap JSON in Markdown."""
    content = str(raw["choices"][0]["message"]["content"]).strip()
    if content.startswith("```") and content.endswith("```"):
        content = content[3:-3].strip()
        if content[:4].lower() == "json":
            content = content[4:].strip()
    return json.loads(content)


def call_chat_json(system_prompt: str, user_payload: str, tier: str = "flagship", timeout: int = 20) -> tuple[dict[str, Any] | None, str]:
    cfg = resolve_llm_config(tier=tier)
    if cfg is None:
        return None, "deterministic_fallback"
    cfg = dict(cfg)
    try:
        call_id, refused = ops.reserve(cfg, tier)
    except (OSError, sqlite3.Error, ValueError):
        return None, "meter_unavailable"
    if call_id is None:
        if personal_ai.current.get():
            personal_ai.current.get().status = refused
        return None, refused
    started, result, usage = time.monotonic(), "unavailable", {}
    trace = call_record.get()
    if trace is not None:
        trace["model"] = cfg["model"] if personal_ai.valid_selection(cfg["provider"], cfg["model"]) else "custom"
    try:
        payload = {
            "model": cfg["model"],
            "temperature": 0.2 if tier == "flagship" else 0.0,
            "max_tokens": 1024 if tier == "flagship" else 512,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_payload},
            ],
        }
        if cfg["provider"] == "qianwen":
            payload["max_tokens"] = 1800 if tier=="flagship" else 1100
            if "json" not in system_prompt.lower():
                payload["messages"][0]["content"] += " Return a JSON object."
        if cfg["provider"] == "scnet" and not cfg["model"].startswith(_SCNET_SWITCHABLE):
            payload["max_tokens"] = max(payload["max_tokens"], 2048 if tier == "flagship" else 1200)
        official_planner = (ops.feature.get() == "worker_agent" and cfg["provider"] == "deepseek"
                            and cfg["base_url"] == personal_ai.CATALOG["deepseek"][0]
                            and personal_ai.valid_selection("deepseek", cfg["model"]))
        official_scnet = (cfg["provider"] == "scnet" and cfg["base_url"] == personal_ai.CATALOG["scnet"][0])
        if official_scnet:
            cfg["custom"] = not personal_ai.valid_selection("scnet", cfg["model"])
        if cfg.get("personal") or ops.feature.get() == "moderation" or official_planner or official_scnet:
            if ops.feature.get() == "moderation":
                payload["max_tokens"] = 40
            if ops.feature.get()=="coach":
                payload["max_tokens"]=300
            elif cfg.get("think") and tier == "flagship" and ops.feature.get() in {"signing","career","coach_review"}:
                payload.pop("temperature", None)
                payload.update(reasoning_effort="low", max_tokens=2048)
            raw, result = _personal_post(cfg,payload,timeout)
            if raw is None:
                return None, "deterministic_fallback"
            result = "invalid_json"
        else:
            if cfg["provider"] == "deepseek":
                payload["thinking"] = {"type": "disabled"}
            if cfg["provider"] == "scnet":
                _scnet_options(payload)
                if "json" not in system_prompt.lower():
                    payload["messages"][0]["content"] += " Return a JSON object."
            if "dashscope" in cfg["base_url"]:
                if not any(x in cfg["model"].lower() for x in ("thinking", "qwq")):
                    payload["enable_thinking"] = False
            else:
                payload["response_format"] = {"type": "json_object"}
            req = urllib.request.Request(
                f"{cfg['base_url']}/chat/completions", data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {cfg['api_key']}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                result = "invalid_json"
                raw = json.loads(resp.read(256_000))
        if isinstance(raw.get("usage"), dict):
            usage = raw["usage"]
        obj = _chat_object(raw)
        if not isinstance(obj, dict):
            return None, result
        result = "ok"
        return obj, "live"
    except urllib.error.HTTPError as exc:
        result = f"http_{exc.code}"
    except TimeoutError:
        result = "timeout"
    except (ValueError, TypeError, IndexError, KeyError, AttributeError, OSError, RecursionError):
        pass
    finally:
        try:
            if personal_ai.current.get():
                personal_ai.current.get().status = result
            ops.finish(call_id, cfg, result, started, usage)
        except (OSError, sqlite3.Error):
            pass  # Reservation remains counted, even if final telemetry is unavailable.
    return None, "deterministic_fallback"


def call_chat_text(
    messages: list[dict[str, str]],
    *,
    tier: str = "flagship",
    timeout: float = 90.0,
    max_tokens: int = 4096,
    temperature: float = 0.1,
    keep_thinking: bool = False,
) -> tuple[str | None, str]:
    """Call configured live LLM for free-form grounded Markdown / tool-loop responses.

    Reuses the exact same config resolution, quota ledger, transport pool and key-echo
    guards as `call_chat_json`, without forcing JSON-object output mode.
    """
    cfg = resolve_llm_config(tier=tier)
    if cfg is None:
        return None, "deterministic_fallback"
    cfg = dict(cfg)
    try:
        call_id, refused = ops.reserve(cfg, tier)
    except (OSError, sqlite3.Error, ValueError):
        return None, "meter_unavailable"
    if call_id is None:
        if personal_ai.current.get():
            personal_ai.current.get().status = refused
        return None, refused
    started, result, usage = time.monotonic(), "unavailable", {}
    try:
        profile = get_model_profile(cfg["provider"], cfg["model"], custom=bool(cfg.get("custom")))
        payload: dict[str, Any] = {
            "model": cfg["model"],
            "max_tokens": max(max_tokens, profile["max_tokens"]),
            "messages": [dict(m) for m in messages],
        }
        if profile["allow_temperature"]:
            payload["temperature"] = temperature
        official_deepseek = (
            cfg["provider"] == "deepseek"
            and cfg["base_url"] == personal_ai.CATALOG["deepseek"][0]
            and personal_ai.valid_selection("deepseek", cfg["model"])
        )
        official_scnet = (
            cfg["provider"] == "scnet"
            and cfg["base_url"] == personal_ai.CATALOG["scnet"][0]
        )
        if official_scnet:
            cfg["custom"] = not personal_ai.valid_selection("scnet", cfg["model"])
        if cfg.get("personal") or official_deepseek or official_scnet:
            raw, result = _personal_post(
                cfg, payload, timeout, json_mode=False, keep_thinking=keep_thinking
            )
            if raw is None:
                return None, result if result in ("timeout", "empty", "limited", "unavailable") else "deterministic_fallback"
        else:
            if cfg["provider"] == "deepseek":
                payload["thinking"] = {"type": "enabled" if keep_thinking else "disabled"}
            elif cfg["provider"] == "scnet":
                _scnet_options(payload, keep_thinking=keep_thinking)
            elif "dashscope" in cfg["base_url"] and not keep_thinking:
                if not any(x in cfg["model"].lower() for x in ("thinking", "qwq")):
                    payload["enable_thinking"] = False
            req = urllib.request.Request(
                f"{cfg['base_url']}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {cfg['api_key']}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = json.loads(resp.read(512_000))
        if isinstance(raw.get("usage"), dict):
            usage = raw["usage"]
        msg = (raw.get("choices") or [{}])[0].get("message") or {}
        content = _strip_think_tags(str(msg.get("content") or "").strip())
        # Bridge OpenAI-native `tool_calls` array if a provider/custom model emits function calls instead of inline JSON
        if not content and isinstance(msg.get("tool_calls"), list) and msg["tool_calls"]:
            tc = msg["tool_calls"][0]
            fn = tc.get("function") or {}
            fname = fn.get("name")
            fargs = fn.get("arguments")
            if fname:
                try:
                    parsed_args = json.loads(fargs) if isinstance(fargs, str) else (fargs or {})
                except Exception:
                    parsed_args = {}
                content = json.dumps({"tool": fname, "args": parsed_args}, ensure_ascii=False)
        if not content:
            result = "empty"
            return None, "empty"
        result = "ok"
        return content, "live"
    except urllib.error.HTTPError as exc:
        result = f"http_{exc.code}"
    except TimeoutError:
        result = "timeout"
    except (ValueError, TypeError, IndexError, KeyError, AttributeError, OSError, RecursionError):
        pass
    finally:
        try:
            if personal_ai.current.get():
                personal_ai.current.get().status = result
            ops.finish(call_id, cfg, result, started, usage)
            if result != "ok":
                from . import bandit_router
                bandit_router.record_runtime_outcome(
                    provider=cfg.get("provider", "unknown"),
                    model="custom" if cfg.get("personal") and cfg.get("custom") else cfg.get("model", "unknown"),
                    tier=tier,
                    result_status=result,
                    latency_ms=round((time.monotonic() - started) * 1000, 1),
                )
        except (OSError, sqlite3.Error, ImportError):
            pass
    return None, "deterministic_fallback"


def run_adversarial_rehearsal_turn(
    role: str,
    jurisdiction: str,
    lang: str,
    masked_context_xml: str,
    masked_user_msg_xml: str,
    history: list[dict[str, str]],
    turn_index: int,
    use_live_llm: bool = True,
) -> dict[str, Any]:
    """Run one grounded turn of adversarial rehearsal (live LLM if configured, else deterministic expert)."""
    t0 = time.perf_counter()
    if role == "hr_compliance":
        persona = "香港劳资审裁处/员工方律师压力测试官" if jurisdiction == "HK" else "劳动仲裁员/员工代理律师压力测试官"
        sys_prompt = (
            "You are a senior labor tribunal adjudicator & employee counsel stress-testing an employer HR's dismissal plan. "
            "Strictly respect statutory facts in the context. NEVER fabricate evidence, NEVER guarantee win rates. "
            "Respond in JSON with keys: challenge_reply (string), vulnerability_flagged (string), recommended_evidence (list[str])."
        )
    else:
        persona = "资深企业 HR / 雇主法务抗辩模拟官"
        sys_prompt = (
            "You are a tough corporate HR legal counsel cross-examining a worker's claim to uncover evidence gaps before hearing. "
            "NEVER coach evidence fabrication, NEVER predict win rates. "
            "Respond in JSON with keys: challenge_reply (string), vulnerability_flagged (string), recommended_evidence (list[str])."
        )

    user_prompt = f"Jurisdiction={jurisdiction}, Lang={lang}, Turn={turn_index}\n{masked_context_xml}\nHistory={json.dumps(history[-4:], ensure_ascii=False)}\n{masked_user_msg_xml}"
    live_res, mode = call_chat_json(sys_prompt, user_prompt, tier="flagship") if use_live_llm else (None, "deterministic_fallback")
    if live_res and "challenge_reply" in live_res:
        return {
            "persona": persona,
            "challenge_reply": str(live_res["challenge_reply"]),
            "vulnerability_flagged": str(live_res.get("vulnerability_flagged", "证据链与程序合规风险")),
            "recommended_evidence": list(live_res.get("recommended_evidence", []))[:5],
            "llm_mode": mode,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        }

    # High-fidelity deterministic adversarial bank tailored by role & jurisdiction
    if role == "hr_compliance" and jurisdiction == "HK":
        bank = [
            (
                "【审裁处/员工律师第1轮质询】贵司拟用雇主强制性强积金（ERMC）抵销全部遣散费，请问是否已按 2025 年 5 月 1 日转制日精确拆分转制前与转制后年资？若违规将 ERMC 抵销转制后部分，将直接违反《僱傭條例》第 31IA 條。",
                "高危程序风险：2025-05-01 后转制部分严禁以 ERMC 对冲，否则面临劳工处检控及全额补付。",
                ["转制前(2025-04-30)最后月薪工资单", "强积金受托人 ERMC/ERVC 分项对账单", "分段遣散费书面核算确认书"],
            ),
            (
                "【审裁处/员工律师第2轮质询】贵司若主张即时解雇（Cap.57 s.9）或裁员，能否出示客观书证证明符合法定理由？同时，所有代通知金与年假薪金是否能在解雇后 7 天内（s.25）足额到账？",
                "7 天法定结薪死线与即时解雇高举证门槛（Cap.57 s.9 & s.25）。",
                ["书面警告与纪律调查会议纪要", "7天内银行转账排款凭证", "双方签署之最终结算清单"],
            ),
            (
                "【审裁处/员工律师第3轮质询】员工上传的银行流水显示每月固定津贴使实际平均月薪高于合同基本薪资，按 Cap.57「12个月平均工资（713条例）」计算代通知金与年假时，贵司是否遗漏了佣金/固定津贴？",
                "713 条例平均工资基数漏算风险（固定津贴/佣金未计入代通知金与年假）。",
                ["过去12个月完整工资表与银行流水", "津贴与佣金发放政策文件", "出勤与豁免不计日数明细"],
            ),
        ]
    elif role == "hr_compliance":
        bank = [
            (
                "【仲裁员/员工律师第1轮质询】贵司以「表现不达标/架构调整」单方解除合同，请问是否履行了「培训或调岗」法定前置程序并提前通知工会？否则极易被认定违法解除，赔偿直接从 N 翻倍至 2N！",
                "违法解除风险（《劳动合同法》第40/43/87条）：缺前置程序导致 2N 翻倍赔付。",
                ["经民主程序公示的绩效考核制度", "书面调岗/培训记录", "通知工会书面回执"],
            ),
            (
                "【仲裁员/员工律师第2轮质询】员工入职首月起是否已按时签署书面劳动合同？若存在漏签或迟签，司法解释（二）第 6 条支持按月追索最高 11 个月二倍工资差额。",
                "未签/漏签书面劳动合同二倍工资敞口（最高 11 个月）。",
                ["双方签章的历次书面劳动合同原件", "合同签收登记表", "社保与工资发放主体一致性核对"],
            ),
        ]
    else:
        bank = [
            (
                "【资深 HR 抗辩第1轮】你主张公司口头辞退，但我们系统里没有发出书面解雇通知，反而有你交接工牌的记录——你如何证明是公司单方辞退，而不是你自己主动离职？",
                "解除发起方举证缺口：若无法证明系单位发起解除，赔偿/遣散费核心基础动摇。",
                ["书面/邮件/微信辞退通知原件（保留原始载体）", "谈话录音（核实合法取证）", "社保停缴原因截屏或离职证明"],
            ),
            (
                "【资深 HR 抗辩第2轮】你主张的月薪高于劳动合同约定的基本工资，公司认为差额属于浮动绩效或报销款，不应计入法定赔偿基数——你有哪些连续流水和个税凭证支撑？",
                "工资基数认定争议：需用银行流水 + 工资条 + 税单形成闭环。",
                ["近12个月银行代发工资流水", "个税APP收入纳税明细 / 香港报税表 IR56B", "盖章工资条或薪酬确认邮件"],
            ),
        ]

    choice = bank[(turn_index - 1) % len(bank)]
    return {
        "persona": persona,
        "challenge_reply": choice[0],
        "vulnerability_flagged": choice[1],
        "recommended_evidence": choice[2],
        "llm_mode": "deterministic_fallback",
        "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
    }
