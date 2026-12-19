"""Read-only worker MCP. No HTTP transport, uploads, free-text, mailbox or live network."""

import asyncio
from typing import Any, Literal

from mcp import Client, types
from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, ConfigDict

from . import regional_knowledge as kb
from .desk_directory import JOBS, OFFICES
from .desk_topics import TERMS

server = MCPServer("BayLabor-public-reference")
readonly = types.ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)


class Area(BaseModel):
    model_config = ConfigDict(extra="forbid")
    region: Literal["HK", "PRC"]
    city: Literal["", "深圳", "北京", "广州", "上海", "杭州"] = ""


class Lookup(Area):
    topic: Literal[
        "dismissal",
        "notice",
        "severance",
        "offset",
        "maternity",
        "continuous",
        "leave",
        "contract",
        "relationship",
        "social",
        "protected",
        "noncompete",
        "wages",
        "bonus",
        "overtime",
    ]


@server.tool(annotations=readonly)
def office_directory(area: Area) -> dict[str, Any]:
    """List curated public dispute and employment portals. HK requires an empty city."""
    if area.region == "HK" and area.city:
        return {"state": "region_conflict"}
    location = "HK" if area.region == "HK" else area.city
    return {
        "state": "ok" if location else "choose_city",
        "offices": OFFICES.get(location, []),
        "job_portal": JOBS[area.region],
    }


@server.tool(annotations=readonly)
def local_sources(request: Lookup) -> dict[str, Any]:
    """Find dated public references from one regional bank. Never send case text or identifiers."""
    if request.region == "HK" and request.city:
        return {"state": "region_conflict"}
    bank = kb.active(request.region)
    day = kb.today().isoformat()
    rows = [
        {k: c[k] for k in ("title", "url", "kind", "checked", "review_by", "city")}
        for c in bank["cards"]
        if not c.get("pattern")
        and c["region"] == request.region
        and c["topic"] == request.topic
        and c["city"] in ("", request.city)
        and kb.valid_card(c, request.region)
        and c["checked"] <= day < c["review_by"]
    ]
    return {
        "state": "ok" if rows else "no_source",
        "region": request.region,
        "topic": TERMS[request.topic][0],
        "as_of": day,
        "rows": rows[:8],
    }


_catalog = {}


async def references(hit):
    """Cache public references by bank, region, topic and day. No case content."""
    region, city, topic = hit["region"], hit.get("city", ""), hit["topic"]
    req = Lookup(region=region, city=city, topic=topic)
    bank = kb.active(region)
    key = (region, city, topic, kb.today().isoformat(), bank["version"])
    if key not in _catalog:
        async with asyncio.timeout(0.35):
            async with Client(server) as client:
                result = await client.call_tool(
                    "local_sources", {"request": req.model_dump()}
                )
            if result.is_error:
                return []
            data = result.structured_content
            if data.get("region") != region or data.get("as_of") != key[3]:
                return []
            if len(_catalog) >= 192:
                _catalog.clear()
            _catalog[key] = [
                row
                for row in data["rows"]
                if any(
                    c["url"] == row["url"]
                    and c["title"] == row["title"]
                    and c["topic"] == topic
                    and c["city"] in ("", city)
                    and c["checked"] <= key[3] < c["review_by"]
                    and kb.valid_card(c, region)
                    for c in bank["cards"]
                )
            ]
    rows = _catalog[key]
    return [
        x
        for x in rows
        if x["kind"] in ("law", "guide") or x["url"] == hit.get("source", {}).get("url")
    ][:3]


if __name__ == "__main__":
    server.run(transport="stdio")
