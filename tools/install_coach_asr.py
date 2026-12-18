"""Fetch only model weights and labels during the image build, never at request time."""
import hashlib
from pathlib import Path
import shutil
import tarfile
import tempfile
import urllib.request

MODEL = "sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01"
SHA256 = "b3b309f7ce4a737195fcc6963ea19b0653a7d3401580af5ae0d3e284cbb71f0b"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{MODEL}.tar.bz2"


def install(archive, folder):
    if hashlib.file_digest(archive, "sha256").hexdigest() != SHA256:
        raise ValueError("Unexpected ASR model archive")
    archive.seek(0)
    folder.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=archive, mode="r:bz2") as bundle:
        for name in ("model.int8.onnx", "tokens.txt"):
            item = bundle.getmember(f"./{MODEL}/{name}")
            if not item.isfile():
                raise ValueError(name)
            with bundle.extractfile(item) as src, (folder / name).open("wb") as dst:
                shutil.copyfileobj(src, dst)


if __name__ == "__main__":
    with tempfile.TemporaryFile() as tmp:
        with urllib.request.urlopen(URL, timeout=120) as response:
            shutil.copyfileobj(response, tmp)
        tmp.seek(0)
        install(tmp, Path("/opt/coach-asr"))
