"""Personal model IDs shared by the static build and the live request allowlist.

Keep this module dependency-free. Model visibility does not imply account
access or JSON support. Each selected model must pass the connection check.
"""

# Verified 2026-12-18. The two official routes move with DeepSeek releases.
# Date-stamped IDs below are exposed only by the corresponding hosted providers.
DEEPSEEK_VERSIONS = {
    "deepseek-flash": "V4.1 Flash · 1214",
    "deepseek-v4-pro": "V4 Pro · 0813",
}
_QWEN = (
    "qwen3.8-flash", "qwen3.7-flash", "qwen3.6-flash",
    "qwen3.7-plus", "qwen3.6-plus", "qwen4-max", "qwen4-35b-a3b",
    "qwen3.8-max", "qwen3.7-max",
)
_HOSTED = (
    "deepseek-v4.1-flash-1214", "deepseek-v4-pro-0813",
    "kimi-k3.1-pro", "kimi-k3", "glm-5.2", "glm-5.1",
)

# Case-sensitive IDs from SCNet.AI's /models endpoint (compatible with both pay-as-you-go & Token Plan keys).
_SCNET = (
    "Qwen3.8-Flash", "Kimi-K3.1-Pro", "DeepSeek-V4.1-Flash-1017", "DeepSeek-V4-Pro-0813",
    "GLM-5.2", "GLM-5.1", "GLM-5.4", "GLM-5.3", "GLM-5.3-Flash",
    "Kimi-K3", "Qwen3.8-Max",
)

# Fixed destinations independent of operator configuration and user input.
CATALOG = {
    "deepseek": ("https://api.deepseek.com", tuple(DEEPSEEK_VERSIONS)),
    "scnet": ("https://api.scnet.ai/api/llm/v1", _SCNET),
    "qianwen": ("https://maas.qianwenaiapi.com/compatible-mode/v1", _QWEN + _HOSTED),
    "qwen": ("https://dashscope.aliyuncs.com/compatible-mode/v1",
             _QWEN + ("qwen-flash", "qwen-plus") + _HOSTED),
}


def is_subscription_key(key: str, provider: str = "") -> bool:
    """Block unsupported legacy Coding Plan keys (`sk-sp-`) everywhere, and `sk-tp-` outside SCNet."""
    if not key:
        return False
    if key.startswith("sk-sp-"):
        return True
    if key.startswith("sk-tp-"):
        return provider != "scnet"
    return False
