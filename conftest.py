"""Every test uses isolated, offline state, independent of local deployment credentials."""
import os
import pytest

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
for key in ("DEEPSEEK_API_KEY", "QIANWEN_API_KEY", "SCNET_API_KEY", "OPENAI_API_KEY", "DASHSCOPE_API_KEY", "ARB_LLM_API_KEY",
            "BAYLABOR_ADMIN_PASSWORD", "BAYLABOR_VIEWER_PASSWORD", "BAYLABOR_AUTH_URL", "BAYLABOR_AUTH_SECRET",
            "BAYLABOR_LOGIN_METHODS", "BAYLABOR_VERIFY_CN_SMS"):
    os.environ.pop(key, None)


@pytest.fixture(autouse=True)
def isolated_limits(tmp_path, monkeypatch):
    from baylabor import api, admin
    api._RATE_BUCKETS.clear()
    admin._attempts.clear()
    monkeypatch.setenv("BAYLABOR_OPS_DB", str(tmp_path / "usage.sqlite3"))
