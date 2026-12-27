from __future__ import annotations

# Cloudflare's browser integrity check rejects Python-urllib. A browser
# User-Agent is enough for the current production rule.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def json_headers(*, content_type: bool = False) -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if content_type:
        headers["Content-Type"] = "application/json"
    return headers
