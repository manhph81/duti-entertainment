"""Signed, expiring URLs so LINE can fetch files from projects/ through the tunnel.

/media/<job>/<path>?exp=<unix>&sig=<hmac>  — only files inside projects/<job>/ are served.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import time
import urllib.parse
from pathlib import Path

from libs.platform.platform import data_dir

_ALLOWED = re.compile(r"^[A-Za-z0-9_./-]+$")


from libs.common.media_urls import _sig, sign  # noqa: E402,F401  (shared kernel, ADR-0018)


def resolve(secret: str, job: str, path: str, exp: str, sig: str, now: float | None = None) -> Path | None:
    """Return the file if the signature is valid, not expired, and inside the job folder."""
    if not (re.fullmatch(r"\d{4}", job) and _ALLOWED.match(path) and ".." not in path):
        return None
    try:
        exp_i = int(exp)
    except ValueError:
        return None
    if exp_i < (now or time.time()) or not hmac.compare_digest(_sig(secret, job, path, exp_i), sig or ""):
        return None
    root = (data_dir() / job).resolve()
    f = (root / path).resolve()
    if root not in f.parents or not f.is_file():
        return None
    return f
