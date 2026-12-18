"""Pin speech weights at image build time. Never fetch models or send speech at runtime."""
import hashlib
from pathlib import Path
import shutil
import tarfile
import tempfile
import time
import urllib.request
import wave

BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"
# Use the upstream quantized encoder and joiner with the original decoder.
# Each package's test utterance verifies that the installed model really decodes.
PACKAGES = {
    "zh-CN": ("sherpa-onnx-streaming-zipformer-small-ctc-zh-int8-2025-04-01",
              "b3b309f7ce4a737195fcc6963ea19b0653a7d3401580af5ae0d3e284cbb71f0b",
              None, "0.wav"),
    "zh-HK": ("sherpa-onnx-zipformer-cantonese-2024-03-13",
              "857277b80147b96e7e992fc38a88ceac6da5ad728aad966b131f993b822256b9",
              "45-avg-35", "test_wavs_1.wav"),
    "en": ("sherpa-onnx-zipformer-small-en-2023-06-26",
           "c8bff1091c26c49731cddbcd60ef18061142ea11523df1b73bf1b14451b9c15e",
           "99-avg-1", "0.wav"),
}


def install(archive, root, lang):
    package, checksum, epoch, fixture = PACKAGES[lang]
    if hashlib.file_digest(archive, "sha256").hexdigest() != checksum:
        raise ValueError(f"Unexpected ASR model archive: {lang}")
    archive.seek(0)
    folder = root if lang == "zh-CN" else root / lang
    folder.mkdir(parents=True, exist_ok=True)
    needed = {"tokens.txt": "tokens.txt", f"test_wavs/{fixture}": "sample.wav"}
    if epoch:
        needed.update({
            f"encoder-epoch-{epoch}.int8.onnx": "encoder.onnx",
            f"decoder-epoch-{epoch}.onnx": "decoder.onnx",
            f"joiner-epoch-{epoch}.int8.onnx": "joiner.onnx",
        })
    else:
        needed["model.int8.onnx"] = "model.int8.onnx"
    # Stream the archive once. Only known files get written under fixed names.
    with tarfile.open(fileobj=archive, mode="r|bz2") as bundle:
        for item in bundle:
            name = item.name.removeprefix("./").removeprefix(package + "/")
            if name not in needed or not item.isfile():
                continue
            with bundle.extractfile(item) as src, (folder / needed.pop(name)).open("wb") as dst:
                shutil.copyfileobj(src, dst)
    if needed:
        raise ValueError(f"Missing files: {needed}")
    return folder / "sample.wav"


def download(lang, root):
    url = f"{BASE}/{PACKAGES[lang][0]}.tar.bz2"
    for attempt in range(3):
        try:
            with tempfile.TemporaryFile() as tmp:
                with urllib.request.urlopen(url, timeout=120) as response:
                    shutil.copyfileobj(response, tmp)
                tmp.seek(0)
                return install(tmp, root, lang)
        except OSError:
            if attempt == 2:
                raise
            time.sleep(3)


def verify(lang, sample):
    import audioop
    from baylabor.coach_speech import _decode

    with wave.open(str(sample)) as f:
        assert f.getsampwidth() == 2 and f.getnchannels() == 1
        data = f.readframes(f.getnframes())
        if f.getframerate() != 16000:
            data, _ = audioop.ratecv(data, 2, 1, f.getframerate(), 16000, None)
    transcript = _decode(data, lang)
    if not transcript or (lang == "en" and not any(ch.isascii() and ch.isalpha() for ch in transcript)):
        raise ValueError(f"Failed speech recognition check: {lang}")
    if lang == "zh-HK" and not any(word in transcript for word in ("灣仔", "活道", "有冇")):
        raise ValueError("Unexpected result on Cantonese sample")
    print("Verified speech recognition", lang, flush=True)
    sample.unlink()


if __name__ == "__main__":
    import os
    import sys
    root = Path(os.environ["BAYLABOR_SPEECH_MODEL"])
    for locale in sys.argv[1:] or PACKAGES:
        verify(locale, download(locale, root))
