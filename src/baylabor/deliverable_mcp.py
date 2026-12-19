"""In-memory deliverables. No network, file paths, dossier IDs, email or model access."""

import asyncio
import base64
import uuid
from datetime import UTC, date, datetime
from typing import Literal

from mcp import Client, types
from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, ConfigDict

from .action_desk import IndexRequest, index_document

server = MCPServer("BayLabor-file-builder")
annotations = types.ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, openWorldHint=False
)


@server.tool(annotations=annotations)
async def evidence_index(index: IndexRequest) -> dict[str, str]:
    """Build a Word index from up to 50 user-reviewed metadata rows. Never open files."""
    doc = await asyncio.to_thread(index_document, index)
    return {"docx": base64.b64encode(doc.body).decode("ascii")}


class FollowUp(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: date
    lang: Literal["zh-CN", "zh-HK", "en"] = "zh-CN"
    kind: Literal["job", "hr", "check"] = "check"


@server.tool(annotations=annotations)
def calendar_entry(item: FollowUp) -> dict[str, str]:
    """Create a generic all-day ICS for a date chosen by the user, without any case content."""
    return render_calendar(item)


def render_calendar(item: FollowUp) -> dict[str, str]:
    title = {
        "job": ("跟进求职", "跟進求職", "Follow up on application"),
        "hr": ("跟进回复", "跟進回覆", "Check for a reply"),
        "check": ("核对资料", "核對資料", "Review documents"),
    }[item.kind][["zh-CN", "zh-HK", "en"].index(item.lang)]
    lines = [
        "BEGIN:VCALENDAR",
        "PRODID:-//BayLabor//Follow-up//EN",
        "VERSION:2.0",
        "BEGIN:VEVENT",
        "UID:" + uuid.uuid4().hex + "@baylabor.invalid",
        "DTSTAMP:" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        "DTSTART;VALUE=DATE:" + item.day.isoformat().replace("-", ""),
        "SUMMARY:" + title,
        "CLASS:PRIVATE",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ]
    return {"ics": "\r\n".join(lines)}


async def build(item: IndexRequest | FollowUp) -> bytes:
    # Dispatch only typed requests. The caller never supplies a tool name, path or server URL.
    word = isinstance(item, IndexRequest)
    name, param = ("evidence_index", "index") if word else ("calendar_entry", "item")
    async with asyncio.timeout(10), Client(server) as client:
        result = await client.call_tool(name, {param: item.model_dump(mode="json")})
    if result.is_error:
        raise ValueError("generation")
    data = result.structured_content
    if word:
        buf = base64.b64decode(data["docx"], validate=True)
        if len(buf) > 1000000 or not buf.startswith(b"PK\x03\x04"):
            raise ValueError("document")
        return buf
    raw = data["ics"]
    if not raw.startswith("BEGIN:VCALENDAR\r\n") or not raw.endswith(
        "END:VCALENDAR\r\n"
    ):
        raise ValueError("calendar")
    return raw.encode()


if __name__ == "__main__":
    server.run(transport="stdio")
