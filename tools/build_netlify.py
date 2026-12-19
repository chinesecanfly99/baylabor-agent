"""Build the public Netlify entry point with Python's standard library only."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from baylabor.ui_html import CONSOLE_HTML  # noqa: E402

ORIGIN = "https://baylabor-agent.onrender.com"
FRONT = "https://baylabor-agent.netlify.app"
PUBLIC = ROOT / "src" / "baylabor" / "web"
DIST = ROOT / "tools" / "netlify-dist"
ASSETS = ("brand.svg", "xiaowan.svg", "bay-wordmark.woff2", "OFL.txt", "icon-180.png", "icon-192.png", "icon-512.png", "icon-maskable.png",
          "share.png", "offline.html", "manifest.webmanifest")
REDIRECTS = f"""/guides /index.html 200
/community {ORIGIN}/community 200
/account/* {ORIGIN}/account/:splat 200
/api/v3/worker/* {ORIGIN}/api/v3/worker/:splat 200
/api/public/* {ORIGIN}/api/public/:splat 200
"""
HEADERS = """/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  X-Frame-Options: SAMEORIGIN
  Cache-Control: public, max-age=0, must-revalidate
/sw.js
  Service-Worker-Allowed: /
  Cache-Control: no-cache
/api/*
  Cache-Control: private, no-store
/account/*
  Cache-Control: private, no-store
/app/manifest.webmanifest
  Content-Type: application/manifest+json
"""


def build(dest: Path, archive: Path | None = None):
    html = CONSOLE_HTML.replace("__PUBLIC_ORIGIN__", FRONT)
    html = html.replace('id="openOriginal" href="/"', f'id="openOriginal" href="{ORIGIN}/"')
    if html.count("<body>") != 1:
        raise RuntimeError("Expected one page template")
    html = html.replace("<body>", '<body data-edge data-space="guest" data-auth="0" data-model="0">', 1)
    files = {"index.html": html.encode(), "_headers": HEADERS.encode(),
             "_redirects": REDIRECTS.encode(), "sw.js": (PUBLIC / "sw.js").read_bytes()}
    for name in ASSETS:
        files["app/" + name] = (PUBLIC / name).read_bytes()
    for path, data in files.items():
        if any(domain in data for domain in (b"baylabor.netlify.app", b"baylabor-guard-oc-ss-1139.onrender.com")):
            raise RuntimeError(f"Legacy deployment target in {path}")
    # Refuse to upload unrelated files left in the output tree by another process.
    if dest.exists() and any(p.is_symlink() or (p.is_file() and p.relative_to(dest).as_posix() not in files)
                             for p in dest.rglob("*")):
        raise RuntimeError("Unexpected file in output folder. Build into a clean folder.")
    for name, data in files.items():
        file = dest / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_bytes(data)
    if archive:
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
            for name, data in files.items():
                bundle.writestr(name, data)
    print(f"Built {len(files)} public assets.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, dest="archive")
    parser.add_argument("--dest", type=Path, default=DIST)
    options = parser.parse_args()
    build(options.dest, options.archive)
