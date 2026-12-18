"""Personal model IDs shared by the static build and the live request allowlist.

Keep this module dependency-free. Only list chat models with non-thinking JSON
output, so a short rehearsal can use the same model as an extended report.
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

# Fixed destinations independent of operator configuration and user input.
CATALOG = {
    "deepseek": ("https://api.deepseek.com", tuple(DEEPSEEK_VERSIONS)),
    "qianwen": ("https://maas.qianwenaiapi.com/compatible-mode/v1", _QWEN + _HOSTED),
    "qwen": ("https://dashscope.aliyuncs.com/compatible-mode/v1",
             _QWEN + ("qwen-flash", "qwen-plus") + _HOSTED),
}
