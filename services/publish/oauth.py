"""OAuth 2.0 for an app running on this machine: PKCE + state, and a one-shot loopback server for the redirect.

  pkce()                        → (verifier, challenge S256)
  new_state()                   → random state, checked on the way back
  LoopbackServer()              127.0.0.1:<free port>, catches one redirect; .redirect_uri, .wait(state, timeout)
  code_from_url(url, state)     the code of a redirect URL pasted by hand (WSL2 browser that cannot reach 127.0.0.1)

The code and the state never go to a log: errors name what is wrong, not the values.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import select
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from libs.contracts.publishing import OAuthError  # noqa: F401 (moved, ADR-0018)

PAGE_OK = ("<!doctype html><meta charset='utf-8'><title>AI Film Studio</title>"
           "<p style='font:16px system-ui;margin:40px'>Đã kết nối. Quay lại terminal — có thể đóng tab này.</p>")
PAGE_BAD = ("<!doctype html><meta charset='utf-8'><title>AI Film Studio</title>"
            "<p style='font:16px system-ui;margin:40px'>Không kết nối được: {msg}. Quay lại terminal.</p>")


class Superseded(OAuthError):
    """This login was replaced by a newer one (the person clicked Kết nối again): it ends quietly, reports nothing."""


class NeedsReconnect(OAuthError):
    """The stored token no longer works (revoked, expired, password changed…): connect again."""


def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def new_state() -> str:
    return secrets.token_urlsafe(24)


def _code(query: dict, state: str) -> str:
    if query.get("error"):
        raise OAuthError(f"nền tảng trả lỗi: {query['error'][0]}"
                         + (" (anh/chị đã bấm Huỷ / không cho phép)" if query["error"][0] == "access_denied" else ""))
    got = (query.get("state") or [""])[0]
    if not secrets.compare_digest(got, state):
        raise OAuthError("state không khớp — mở lại đúng link đăng nhập vừa in, đừng dùng link cũ")
    code = (query.get("code") or [""])[0]
    if not code:
        raise OAuthError("địa chỉ quay về không có code")
    return code


def code_from_url(url: str, state: str) -> str:
    return _code(parse_qs(urlsplit(url.strip()).query), state)


class LoopbackServer:
    """Listens on 127.0.0.1 (a free port) for exactly one redirect, on its own thread."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0, path: str = "/"):
        self.path = path
        self.query: dict | None = None
        self._got = threading.Event()
        self.closed = False
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802 (http.server API)
                parts = urlsplit(self.path)
                if parts.path != outer.path:
                    self.send_response(404)
                    self.end_headers()
                    return
                outer.query = parse_qs(parts.query)
                ok = "code" in outer.query and "error" not in outer.query
                body = (PAGE_OK if ok else PAGE_BAD.format(msg=(outer.query.get("error") or ["thiếu code"])[0]))
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body.encode())
                outer._got.set()

            def log_message(self, *_a):  # the URL carries the code: never print it
                pass

        self._httpd = HTTPServer((host, port), Handler)
        self.port = self._httpd.server_address[1]
        self.redirect_uri = f"http://{host}:{self.port}{path}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        """Stop listening (idempotent). A wait() still running ends at once with Superseded."""
        if self.closed:
            return
        self.closed = True
        self._httpd.shutdown()
        self._httpd.server_close()
        self._got.set()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    def wait(self, state: str, timeout_s: float = 300.0, paste: bool = False) -> str:
        """The code of the redirect. paste=True also reads a redirect URL pasted on stdin (a WSL2 browser that cannot
        reach 127.0.0.1 shows the URL in its address bar)."""
        end = time.monotonic() + timeout_s
        while time.monotonic() < end:
            if self._got.wait(0.3):
                if self.query is None:                       # woken by close(), no redirect came
                    raise Superseded("lần kết nối này đã được thay bằng lần mới hơn")
                return _code(self.query, state)
            if paste and sys.stdin.isatty():
                ready, _, _ = select.select([sys.stdin], [], [], 0)
                if ready:
                    line = sys.stdin.readline().strip()
                    if line:
                        return code_from_url(line, state)
        raise OAuthError(f"hết {int(timeout_s // 60)} phút mà chưa đăng nhập xong — chạy lại lệnh connect")
