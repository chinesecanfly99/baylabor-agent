"""Read public vendor announcements on demand. No credentials, model, case access, or automatic rollout."""

import argparse
import asyncio
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import httpx
from lxml import html

PAGES = {
    "Manus": "https://manus.im/blog/product",
    "TRAE": "https://www.trae.ai/changelog",
    "Claude": "https://claude.com/changelog",
    "Gemini": "https://gemini.google/release-notes/",
}
BASE = Path(__file__).resolve().parents[1] / ".baylabor" / "market-watch.json"
FILTER = re.compile(
    r"^(?:resources|get started with trae.*|changelog|recent posts|product|news|release notes|what.s new in trae|"
    r"also shipped this week.*|[\d.\- /]+|[a-z]{3,9} \d{1,2}, \d{4})$",
    re.IGNORECASE,
)
# These are prompts for a developer to review, not instructions for an agent.
CHECKS = {
    "权限与撤销": r"privacy|permission|security|connector|MCP|authoriz|computer use",
    "引用复核": r"research|search|citations?|sources?",
    "记忆隔离": r"context|memory|projects?",
    "交付物": r"file|spreadsheet|artifact|document|export|workspace",
    "多步执行": r"parallel|agent|tasks?|workflow|plan|schedule",
}


def headings(data):
    doc = html.fromstring(data.decode("utf8"))
    for node in doc.xpath("//header|//footer|//nav|//style|//script|//aside"):
        node.drop_tree()
    candidates = doc.xpath("//h2|//h3|//h4")
    labels = []
    for el in candidates[:120]:
        title = " ".join(el.text_content().split())
        if (
            8 <= len(title) <= 190
            and not FILTER.match(title)
            and not re.search(
                r"[<>@\x00-\x1f\u202a-\u202e\u2066-\u2069]|https?://",
                title,
                re.IGNORECASE,
            )
            and title not in labels
        ):
            labels.append(title)
    return labels[:20]


async def read(name):
    try:
        async with (
            asyncio.timeout(12),
            httpx.AsyncClient(
                trust_env=False, follow_redirects=False, timeout=9
            ) as client,
            client.stream("GET", PAGES[name]) as response,
        ):
            response.raise_for_status()
            if "text/html" not in response.headers.get("content-type", "").lower():
                return []
            data = bytearray()
            async for piece in response.aiter_bytes():
                data.extend(piece)
                if len(data) > 3_000_000:
                    return []
        return headings(data)
    except (httpx.HTTPError, ValueError, OSError, TimeoutError, html.etree.ParserError):
        return []


def compare(prior, batches):
    snapshot = {}
    report = {}
    for name, link in PAGES.items():
        previous = prior.get(name, [])
        rows = batches.get(name, [])
        ids = [hashlib.sha256(x.casefold().encode("utf8")).hexdigest() for x in rows]
        snapshot[name] = ids or previous
        titles = [
            text for code, text in zip(ids, rows, strict=True) if code not in previous
        ]
        status = (
            "manual"
            if not rows
            else "baseline"
            if not previous
            else "changed"
            if titles
            else "no_new_heading"
        )
        report[name] = {
            "url": link,
            "status": status,
            "headings_seen": len(rows),
            "added_count": len(titles) if previous else None,
            "review": [
                tag
                for tag, pattern in CHECKS.items()
                if re.search(pattern, " ".join(titles), re.IGNORECASE)
            ],
        }
    return snapshot, report


async def main(record=False):
    prior = json.loads(BASE.read_text(encoding="utf8")) if BASE.exists() else {}
    data = await asyncio.gather(*(read(name) for name in PAGES))
    snapshot, report = compare(prior, dict(zip(PAGES, data, strict=True)))
    if record:
        BASE.parent.mkdir(parents=True, exist_ok=True)
        temp = BASE.with_suffix(".tmp")
        temp.write_text(json.dumps(snapshot), encoding="utf8")
        temp.replace(BASE)
    print(
        json.dumps(
            {
                "checked_utc": datetime.now(UTC).isoformat(timespec="seconds"),
                "recorded": record,
                "sources": report,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--record",
        action="store_true",
        help="Store only the public heading fingerprints as a local baseline.",
    )
    asyncio.run(main(parser.parse_args().record))
