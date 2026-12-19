"""Public, exact directory endpoints. Shared by the static build and API."""

import os
import re
from urllib.parse import urlsplit


def directories():
    allowed = []
    for endpoint in os.getenv("BAYLABOR_MCP_PUBLIC_DIRECTORIES", "").split(","):
        endpoint = endpoint.strip()
        if not re.fullmatch(
            r"https://[a-z0-9.-]+\.[a-z]{2,24}(?:/[A-Za-z0-9_~-]{1,40}){0,5}/mcp",
            endpoint,
        ):
            continue
        host = urlsplit(endpoint).hostname
        if len(endpoint) > 180 or host.endswith(
            (".internal", ".lan", ".local", ".localhost", ".home", ".test", ".invalid")
        ):
            continue
        if any(
            not x or x.startswith("-") or x.endswith("-") or len(x) > 63
            for x in host.split(".")
        ):
            continue
        if re.search(r"(?:sk-|token|secret|api[-_]?key)", endpoint, re.IGNORECASE):
            continue
        allowed.append(endpoint)
    return list(dict.fromkeys(allowed))[:16]


def with_directories(html):
    values = directories()
    if not values:
        return html
    return html.replace(
        "connect-src 'self';", "connect-src 'self' " + " ".join(values) + ";", 1
    )
