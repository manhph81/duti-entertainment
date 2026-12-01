"""Web UI from another device, through a VS Code dev tunnel on the UI port (8080): a password, off by default.

The UI / API have no accounts: on this machine they trust the person at the keyboard (api.is_local). A request that comes
from the internet (dev tunnel → X-Forwarded-For, a real client IP) is refused — unless STUDIO_REMOTE_PASSWORD (≥ 12
characters) is set in .env and the browser logged in with it (GET/POST /remote/login): then it gets a session cookie
`studio_remote` (HttpOnly, Secure, SameSite=Strict, 12 h, signed with a key of this gateway process: a restart logs every
remote browser out). Wrong passwords: 5 per IP / 15 min, 20 in total / hour, then logins are refused for a while.
The public port (8081, LINE) never serves /ui, /api or /remote (api.PublicPortOnly). Keep the 8080 tunnel *Private*
(GitHub login first) — the password is the second lock, not the only one.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time

from fastapi import Request

from libs.platform.env import get_secret

COOKIE = "studio_remote"
SESSION_S = 12 * 3600
MIN_LEN = 12
IP_FAILS, IP_WINDOW_S = 5, 15 * 60
ALL_FAILS, ALL_WINDOW_S = 20, 3600

_SESSION_HMAC = secrets.token_bytes(32)                     # per process: restarting the gateway ends every remote session
_lock = threading.Lock()
_fails: list[tuple[float, str]] = []               # (time, ip) of wrong passwords


def password() -> str:
    return (get_secret("STUDIO_REMOTE_PASSWORD") or "").strip()


def enabled() -> bool:
    return len(password()) >= MIN_LEN


TRUE = ("1", "true", "yes", "on")


def test_mode() -> bool:
    """STUDIO_REMOTE_TEST=true in .env: a browser through the UI-port tunnel needs NO login (testing only). Whoever can
    open that tunnel URL controls the studio — keep the 8080 tunnel Private (GitHub login). The UI shows a red warning.
    Never for the LAN (ok(): loopback socket only)."""
    return (get_secret("STUDIO_REMOTE_TEST") or "").strip().lower() in TRUE


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def _sign(payload: str) -> str:
    return hmac.new(_SESSION_HMAC, payload.encode(), hashlib.sha256).hexdigest()


def make_cookie(now: float | None = None) -> str:
    exp = int((time.time() if now is None else now) + SESSION_S)
    payload = f"{exp}.{secrets.token_hex(8)}.{hashlib.sha256(password().encode()).hexdigest()[:12]}"   # password changed → out
    return f"{payload}.{_sign(payload)}"


def valid(cookie: str | None, now: float | None = None) -> bool:
    if not cookie or not enabled():
        return False
    try:
        exp, nonce, pw, sig = cookie.split(".")
    except ValueError:
        return False
    payload = f"{exp}.{nonce}.{pw}"
    return (hmac.compare_digest(sig, _sign(payload)) and exp.isdigit() and int(exp) > (time.time() if now is None else now)
            and hmac.compare_digest(pw, hashlib.sha256(password().encode()).hexdigest()[:12]))


def via_loopback(request: Request) -> bool:
    """The connection reached a loopback socket of the gateway — a tunnel / forwarder on this machine (VS Code dev
    tunnel connects to localhost). A phone on the LAN (STUDIO_LISTEN=0.0.0.0) reaches the LAN address instead."""
    server = request.scope.get("server") or ()
    return bool(server) and str(server[0]) in ("127.0.0.1", "::1")


def ok(request: Request) -> bool:
    """A browser that logged in with the remote password, or — while test_mode() is on — a request through a tunnel
    (loopback socket). test_mode never opens the UI to the LAN: anyone on the Wi-Fi would control the studio.
    (Non-local requests only; the public port never gets here — api.allowed.)"""
    return (test_mode() and via_loopback(request)) or valid(request.cookies.get(COOKIE))


def locked(ip: str, now: float | None = None) -> int:
    """Seconds this IP must wait before trying again (0 = may try)."""
    now = time.time() if now is None else now
    with _lock:
        _fails[:] = [(t, i) for t, i in _fails if now - t < max(IP_WINDOW_S, ALL_WINDOW_S)]
        mine = [t for t, i in _fails if i == ip and now - t < IP_WINDOW_S]
        every = [t for t, _ in _fails if now - t < ALL_WINDOW_S]
    if len(mine) >= IP_FAILS:
        return int(IP_WINDOW_S - (now - mine[0])) + 1
    if len(every) >= ALL_FAILS:
        return int(ALL_WINDOW_S - (now - every[0])) + 1
    return 0


def check_password(ip: str, given: str, now: float | None = None) -> bool:
    if not enabled() or locked(ip, now):
        return False
    good = hmac.compare_digest(given.encode("utf-8", "replace"), password().encode("utf-8"))
    if not good:
        with _lock:
            _fails.append((time.time() if now is None else now, ip))
    return good


def _reset_for_tests() -> None:
    with _lock:
        _fails.clear()


LOGIN_HEADERS = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
                 "X-Frame-Options": "DENY", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


def login_page(msg: str = "", disabled: bool = False, plain_http: bool = False) -> str:
    """No script, no external file: a form posting the password to /remote/login. plain_http: opened by IP on the LAN
    (STUDIO_LISTEN) — the password travels unencrypted, say so."""
    import html as _h
    short = bool(password()) and not enabled()           # set, but too short (the length itself is never shown)
    why = (f"<code>STUDIO_REMOTE_PASSWORD</code> trong <code>.env</code> <b>quá ngắn</b> — cần ít nhất {MIN_LEN} ký tự. "
           "Sửa trên máy chạy studio rồi chạy lại <code>./run.sh</code>." if short else
           "Trên máy chạy studio, thêm vào <code>.env</code> một dòng "
           f"<code>STUDIO_REMOTE_PASSWORD=&lt;mật khẩu ≥ {MIN_LEN} ký tự&gt;</code> rồi chạy lại <code>./run.sh</code>.")
    body = (f"<p>Đăng nhập từ xa đang <b>tắt</b>. {why}</p>"
            "<p>Hoặc mở <code>http://127.0.0.1:8080/ui/</code> ngay trên máy đó.</p>") if disabled else (
            "<form method='post' action='/remote/login'>"
            "<label>Mật khẩu từ xa (STUDIO_REMOTE_PASSWORD trong .env)<br>"
            "<input type='password' name='password' autocomplete='current-password' autofocus required></label>"
            "<button type='submit'>Đăng nhập</button></form>")
    note = f"<p class='m'>{_h.escape(msg)}</p>" if msg else ""
    if plain_http and not disabled:
        note += ("<p style='color:#fcd34d;font-size:12px'>⚠ Kết nối HTTP qua mạng LAN không mã hoá: chỉ dùng trong mạng nhà "
                 "tin cậy (Wi-Fi quán cà phê / công ty: dùng địa chỉ https của tunnel).</p>")
    return ("<!doctype html><html lang='vi'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>AI Film Studio — đăng nhập</title><style>body{font-family:system-ui,sans-serif;background:#0b1020;color:#e5e7eb;"
            "display:flex;min-height:100vh;align-items:center;justify-content:center;margin:0}main{background:#111827;padding:28px;"
            "border-radius:14px;max-width:380px;width:90%}h1{font-size:18px;margin:0 0 12px}input{width:100%;padding:10px;"
            "margin:8px 0 14px;border-radius:8px;border:1px solid #374151;background:#0b1020;color:#fff;box-sizing:border-box}"
            "button{width:100%;padding:10px;border:0;border-radius:8px;background:#4f46e5;color:#fff;font-weight:600}"
            "code{background:#1f2937;padding:1px 4px;border-radius:4px}.m{color:#fca5a5}p{font-size:14px;line-height:1.5}</style></head>"
            f"<body><main><h1>🎬 AI Film Studio</h1>{note}{body}</main></body></html>")
