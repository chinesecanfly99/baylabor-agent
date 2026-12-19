"""Monitor only local, explicitly approved batches. No deployment and no network."""

from __future__ import annotations

import argparse
import hashlib
import time
from pathlib import Path

if __package__:
    from . import engine as e
else:
    import engine as e


def poll(root, region):
    root = Path(root) / region
    root.mkdir(parents=True, exist_ok=True)
    state = e.LOCAL / region / "watch.json"
    accepted = e.read(state) if state.exists() else {}
    current = sorted([*root.glob("*.approved.csv"), *root.glob("*.approved.jsonl")])
    batch = []
    fingerprint = {}
    active = e.read(e.LIVE / (region + ".json"))
    # A batch is marked consumed only when the candidate actually became active.
    if accepted.get("candidate") == active["version"] and accepted.get("eligible"):
        accepted.setdefault("used", {}).update(accepted.get("waiting", {}))
        accepted.update(waiting={}, candidate=None)
        e.dump(state, accepted)
    try:
        for path in current:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 8_000_000:
                raise ValueError("文件类型或大小不合规")
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            if checksum in accepted.get("used", {}).values():
                continue
            fingerprint[path.name] = checksum
        if not fingerprint or (
            accepted.get("waiting") == fingerprint and accepted.get("base") == active["version"]
        ):
            return None
        for name in fingerprint:
            batch.extend(e.records(root / name))
        if not batch:
            raise ValueError("空批次")
        e.load(region, batch)
        feed = e.LOCAL / region / "reviewed.jsonl"
        e.dump(feed, e.lines(batch))
        result = e.stage(region, feed)
        accepted.update(
            candidate=result["version"],
            eligible=result["eligible"],
            waiting=fingerprint,
            base=active["version"],
        )
        e.dump(state, accepted)
        return e.describe(result)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        # Fail closed, retry on corrected input. Never copy unapproved text into the report.
        e.dump(
            e.LOCAL / region / "rejected.json",
            {"error": type(exc).__name__, "action": "请检查地区、重复项、隐私和文件格式"},
        )
        return "已拦截批次，未更新运行版本。请检查地区、重复项、隐私和文件格式。"


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--once", action="store_true")
    args = cli.parse_args()
    inbox = e.LOCAL / "inbox"
    print("只监测已脱敏审核的 *.approved.csv 和 *.approved.jsonl 文件。关闭窗口即停止。", inbox, flush=True)
    while True:
        for region in e.kb.HOSTS:
            msg = poll(inbox, region)
            if msg:
                print(region, msg, flush=True)
        if args.once:
            return
        time.sleep(15)


if __name__ == "__main__":
    main()
