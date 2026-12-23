"""Build a clean Netlify project. Only public/ is served as static content."""

import argparse
import shutil
from pathlib import Path

from build_netlify import ROOT, build


def assemble(target: Path):
    target = target.resolve()
    if target.exists() and any(target.iterdir()):
        raise ValueError("Use an empty release directory.")
    build(target / "public")
    # Do not copy source trees, workspace credentials, test databases, or node_modules.
    for name in (
        "package.json",
        "package-lock.json",
        "functions/follow.mjs",
        "functions/daily.mjs",
        "functions/vault.mjs",
        "lib/vault.mjs",
        "lib/jobs.mjs",
        "lib/brief.mjs",
    ):
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "followup" / name, dest)
    (target / "netlify.toml").write_text(
        '[build]\npublish = "public"\nfunctions = "functions"\n'
        '[build.environment]\nNODE_VERSION = "22"\n'
        '[functions]\nnode_bundler = "esbuild"\n',
        encoding="utf8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", required=True, type=Path)
    assemble(parser.parse_args().dest)
