"""Run the independent, loopback-only Agent copy with no preconfigured provider."""

import os
import sys
import webbrowser
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
HOST, PORT = "127.0.0.1", 8765


def prepare():
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "src"))
    # Do not import host credentials, callback URLs, storage settings or a sibling .env.
    for key in tuple(os.environ):
        if key.startswith(
            ("BAYLABOR_", "SCNET_", "DASHSCOPE_", "DEEPSEEK_", "QIANWEN_", "ARB_LLM_", "OPENAI_")
        ):
            del os.environ[key]
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ["BAYLABOR_OPS_DB"] = str(ROOT / ".baylabor" / "agent.sqlite3")


class LocalServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets=sockets)
        if self.started and "--open" in sys.argv:
            webbrowser.open(f"http://{HOST}:{PORT}/")


if __name__ == "__main__":
    prepare()
    LocalServer(uvicorn.Config("baylabor.api:app", host=HOST, port=PORT, proxy_headers=False)).run()
