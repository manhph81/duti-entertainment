"""Shared kernel (ADR-0018 §3): signed, expiring /media URLs — pure (HMAC + the clock), no IO.

  /media/<job>/<path>?exp=<unix>&sig=<hmac>

Owner: edge (services/edge/media.py re-exports these and serves the file). The runner signs links for LINE.
Moved word for word from AI-film-studio gateway/media.py.
"""

from __future__ import annotations

import hashlib
import hmac
import time
import urllib.parse


def _sig(secret: str, job: str, path: str, exp: int) -> str:
    return hmac.new(secret.encode(), f"{job}/{path}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]


def sign(base_url: str, secret: str, job: str, path: str, ttl_s: int = 86400, now: float | None = None) -> str:
    exp = int((now or time.time()) + ttl_s)
    q = urllib.parse.urlencode({"exp": exp, "sig": _sig(secret, job, path, exp)})
    return f"{base_url.rstrip('/')}/media/{job}/{path}?{q}"
