"""Anonymous workspaces: the browser holds a random token, we store its hash."""

import hashlib
import re

from fastapi import Header, HTTPException

_TOKEN = re.compile(r"^[A-Za-z0-9_-]{32,128}$")


def session_owner(x_session_token: str = Header(default="")) -> str:
    if not _TOKEN.match(x_session_token):
        raise HTTPException(401, "Missing or invalid session token.")
    return hashlib.sha256(x_session_token.encode()).hexdigest()
