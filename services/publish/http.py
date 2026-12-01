"""One HTTP client for the three publishers: timeouts, retry on 429 / 5xx / network errors, and no secret ever in an
error message or a log line (docs/PUBLISH-PLAN.md §5, acceptance 5).

  client(transport=None)            httpx.Client (tests pass httpx.MockTransport)
  request(c, method, url, **kw)     → httpx.Response with 2xx, else PublishHTTPError (message already redacted)
  redact(text)                      text with tokens / keys / Authorization values replaced by ***
  interactive()                     with-block for calls made while a person waits on a web request (refresh, disconnect,
                                    cancel / move a schedule): no retries, short timeouts — answer in seconds or fail
"""

from __future__ import annotations

import contextlib
import contextvars
import re
import time
from collections.abc import Callable

import httpx

from libs.contracts.publishing import PublishError

from services.publish import tokens

USER_AGENT = "ai-film-studio-publisher/1"
TIMEOUT = httpx.Timeout(30.0, read=180.0, write=180.0)     # a video chunk may take a while on a slow uplink
TIMEOUT_INTERACTIVE = httpx.Timeout(10.0, read=20.0, write=20.0)
_INTERACTIVE = contextvars.ContextVar("publish_http_interactive", default=False)
RETRY_STATUS = {429, 500, 502, 503, 504}
RETRIES = 3
BACKOFF_S = (2.0, 8.0, 30.0)
MAX_WAIT_S = 120.0

_PATTERNS = [
    re.compile(r"(?i)(authorization\s*[:=]\s*)(?:bearer|oauth)?\s*[^\s,;\"']+"),
    # not a bare "code": Graph errors carry "code": 190 and must stay readable (the OAuth code is redacted by PB2's
    # callback before anything is logged)
    re.compile(r"(?i)\b((?:access|refresh|id)_token|client_secret|app_secret|code_verifier|"
               r"fb_exchange_token|input_token)(\"?\s*[:=]\s*\"?)[^\s&\"',}]+"),
]


class PublishHTTPError(PublishError):
    """A failed call. str() is safe to show / log; .status is the HTTP status (None = network error)."""

    def __init__(self, message: str, status: int | None = None, body: str = ""):
        super().__init__(redact(message))
        self.status = status
        self.body = redact(body)[:2000]


def redact(text: str) -> str:
    out = str(text or "")
    for value in sorted(tokens.secrets(), key=len, reverse=True):
        if len(value) >= 6:
            out = out.replace(value, "***")
    out = _PATTERNS[0].sub(lambda m: m.group(1) + "***", out)
    return _PATTERNS[1].sub(lambda m: m.group(1) + m.group(2) + "***", out)


@contextlib.contextmanager
def interactive():
    """A person waits on this (a web request): clients made inside get short timeouts and request() does not retry."""
    tok = _INTERACTIVE.set(True)
    try:
        yield
    finally:
        _INTERACTIVE.reset(tok)


def is_interactive() -> bool:
    return _INTERACTIVE.get()


LOCK_WAIT_INTERACTIVE_S = 10.0


def client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT_INTERACTIVE if _INTERACTIVE.get() else TIMEOUT, transport=transport,
                        follow_redirects=False,
                        headers={"User-Agent": USER_AGENT})


def _wait_s(resp: httpx.Response | None, attempt: int) -> float:
    if resp is not None:
        try:
            return min(float(resp.headers.get("Retry-After", "")), MAX_WAIT_S)
        except ValueError:
            pass
    return BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)]


def _sleep(seconds: float) -> None:          # tests replace it: retries must not make a test wait
    time.sleep(seconds)


def request(c: httpx.Client, method: str, url: str, *, retries: int = RETRIES,
            sleep: Callable[[float], None] | None = None, **kw) -> httpx.Response:
    """Send; retry 429 / 5xx / network errors with backoff (Retry-After wins, ≤ 2 min). A non-2xx answer after the
    retries (or any 4xx but 429) raises PublishHTTPError with the URL path and the platform's message, redacted."""
    sleep = sleep or _sleep
    if _INTERACTIVE.get():
        retries = 0                                          # a person is waiting: one try, the error says what failed
    where = f"{method} {httpx.URL(url).copy_with(query=None)}"
    for attempt in range(retries + 1):
        try:
            resp = c.request(method, url, **kw)
        except httpx.TransportError as exc:
            if attempt < retries:
                sleep(_wait_s(None, attempt))
                continue
            raise PublishHTTPError(f"{where}: lỗi mạng ({type(exc).__name__}: {exc})") from None
        if resp.status_code < 400:
            return resp
        if resp.status_code in RETRY_STATUS and attempt < retries:
            sleep(_wait_s(resp, attempt))
            continue
        body = resp.text
        raise PublishHTTPError(f"{where}: HTTP {resp.status_code} — {body[:500]}", resp.status_code, body)
    raise AssertionError("unreachable")
