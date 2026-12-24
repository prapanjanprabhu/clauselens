"""Rate and storage limits that keep the public demo usable.

Session tokens are free to create, so the network address is limited too.
Counters live in memory: the API runs as a single instance.
"""

import json
import math
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

# name: (requests, per seconds)
RULES = {
    "upload_session": (10, 60),
    "upload_address": (40, 600),
    "question_session": (10, 60),
    "question_address": (100, 3600),
    "compare_address": (30, 60),
}
MAX_SESSION_BYTES = 60 * 1024 * 1024
MAX_TOTAL_BYTES = 300 * 1024 * 1024  # leaves room on a 0.5 GB free database
MAX_PENDING_EXTRACTIONS = 8

_hits: dict[tuple[str, str], deque] = defaultdict(deque)


def check(rule: str, key: str) -> None:
    count, window = RULES[rule]
    now, hits = time.monotonic(), _hits[(rule, key)]
    while hits and now - hits[0] >= window:
        hits.popleft()
    if len(hits) >= count:
        wait = math.ceil(window - (now - hits[0]))
        raise HTTPException(
            429, f"Too many requests. Try again in {wait} seconds.", headers={"Retry-After": str(wait)}
        )
    hits.append(now)


def reset() -> None:
    _hits.clear()


def client_address(request: Request) -> str:
    # Set by the host's edge proxy, which overwrites anything the client sends.
    for header in ("cf-connecting-ip", "true-client-ip"):
        if value := request.headers.get(header):
            return value
    return request.client.host if request.client else "unknown"


class BodySizeLimit:
    """Refuse an oversized request from its declared length, before reading it."""

    def __init__(self, app, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            declared = dict(scope["headers"]).get(b"content-length", b"")
            if declared.isdigit() and int(declared) > self.max_bytes:
                body = json.dumps({"detail": "The file is too large."}).encode()
                await send({"type": "http.response.start", "status": 413,
                            "headers": [(b"content-type", b"application/json")]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)
