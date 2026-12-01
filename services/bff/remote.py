"""Web UI from another device, through a VS Code dev tunnel on the UI port (8080): a password, off by default.

The UI / API have no accounts: on this machine they trust the person at the keyboard (api.is_local). A request that comes
from the internet (dev tunnel → X-Forwarded-For, a real client IP) is refused — unless STUDIO_REMOTE_PASSWORD (≥ 12
characters) is set in .env and the browser logged in with it (GET/POST /remote/login): then it gets a session cookie
`studio_remote` (HttpOnly, Secure, SameSite=Strict, 12 h, signed with a key of this gateway process: a restart logs every
remote browser out). Wrong passwords: 5 per IP / 15 min, 20 in total / hour, then logins are refused for a while.
The public port (8081, LINE) never serves /ui, /api or /remote (api.PublicPortOnly). Keep the 8080 tunnel *Private*
(GitHub login first) — the password is the second lock, not the only one.

Hosting (ADR-0011, PLAN G8.4): capability `auth.trust_machine` is off there — no request counts as "this machine", every
browser logs in, and the login needs password + TOTP (STUDIO_REMOTE_TOTP, RFC 6238; a code is good once). With
STUDIO_SESSION_KEY (≥ 32 characters, secret store) sessions are signed with a durable key: they survive a restart / a new
task. Changing the password or the TOTP secret logs every session out. New TOTP secret: `python -m services.bff.remote totp-new`.
Threat model: docs/SECURITY.md §4.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import sys
import threading
import time
import urllib.parse

from fastapi import Request

from libs.platform import capabilities
from libs.platform.env import get_secret

COOKIE = "studio_remote"
SESSION_S = 12 * 3600
MIN_LEN = 12
SESSION_KEY_MIN = 32
TOTP_STEP_S, TOTP_DIGITS, TOTP_SKEW = 30, 6, 1        # RFC 6238 defaults; ±1 step for a phone clock a little off
TOTP_MIN_BYTES = 16                                   # 128-bit secret (RFC 4226 asks ≥ 128, recommends 160)
IP_FAILS, IP_WINDOW_S = 5, 15 * 60
ALL_FAILS, ALL_WINDOW_S = 20, 3600

_SESSION_HMAC = secrets.token_bytes(32)                     # per process: restarting the gateway ends every remote session
_lock = threading.Lock()
_fails: list[tuple[float, str]] = []               # (time, ip) of wrong passwords
_totp_used: dict[str, int] = {}                    # secret fingerprint → last time step accepted (a code works once)


def password() -> str:
    return (get_secret("STUDIO_REMOTE_PASSWORD") or "").strip()


def trust_machine() -> bool:
    """Requests from this machine need no login (local / compose). Off on hosting: everybody logs in."""
    return capabilities.enabled("auth.trust_machine")


# ---------------------------------------------------------------- TOTP (RFC 6238, stdlib only)
def totp_secret() -> bytes:
    """The decoded STUDIO_REMOTE_TOTP (base32, spaces / lower case allowed); b"" when unset, invalid or too short."""
    raw = (get_secret("STUDIO_REMOTE_TOTP") or "").replace(" ", "").replace("-", "").upper()
    if not raw:
        return b""
    try:
        key = base64.b32decode(raw + "=" * (-len(raw) % 8))
    except (ValueError, base64.binascii.Error):
        return b""
    return key if len(key) >= TOTP_MIN_BYTES else b""


def totp_on() -> bool:
    return bool(totp_secret())


def totp_required() -> bool:
    return not trust_machine()


def totp_code(key: bytes, step: int) -> str:
    mac = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    off = mac[-1] & 0x0F
    n = (struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF) % (10 ** TOTP_DIGITS)
    return str(n).zfill(TOTP_DIGITS)


def check_totp(code: str, now: float | None = None) -> bool:
    """A 6-digit code of this step (±1); each step is accepted once (a code seen on screen / in a log cannot be replayed)."""
    key = totp_secret()
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    if not key or len(code) != TOTP_DIGITS:
        return False
    step = int((time.time() if now is None else now) // TOTP_STEP_S)
    fp = hashlib.sha256(key).hexdigest()[:16]
    for s in range(max(0, step - TOTP_SKEW), step + TOTP_SKEW + 1):
        if hmac.compare_digest(totp_code(key, s), code):
            with _lock:
                if s <= _totp_used.get(fp, -1):
                    return False
                _totp_used[fp] = s
            return True
    return False


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def otpauth_uri(secret: str, account: str = "owner", issuer: str = "Duti Studio") -> str:
    """What an authenticator app scans (Google Authenticator, 1Password, Aegis…)."""
    label = urllib.parse.quote(f"{issuer}:{account}")
    q = urllib.parse.urlencode({"secret": secret, "issuer": issuer, "algorithm": "SHA1", "digits": TOTP_DIGITS,
                                "period": TOTP_STEP_S})
    return f"otpauth://totp/{label}?{q}"


def enabled() -> bool:
    """Remote login can be used: a long enough password, and — where TOTP is required (hosting) — a TOTP secret."""
    return len(password()) >= MIN_LEN and (totp_on() or not totp_required())


def session_key() -> bytes:
    """STUDIO_SESSION_KEY (durable, shared by every task of the service) or a key of this process (as before)."""
    raw = (get_secret("STUDIO_SESSION_KEY") or "").strip()
    return hashlib.sha256(raw.encode()).digest() if len(raw) >= SESSION_KEY_MIN else _SESSION_HMAC


def _fingerprint() -> str:
    """Password (+ TOTP secret): changing either logs every session out. Same value as before when TOTP is unset."""
    key = totp_secret()
    return hashlib.sha256(password().encode() + (b"\0" + key if key else b"")).hexdigest()[:12]


def startup_warnings() -> list[str]:
    """Said once when the gateway starts (services/edge/app.py) — never the values."""
    if trust_machine():
        return []
    out = []
    if not enabled():
        out.append(f"Bản hosting: đăng nhập đang TẮT — cần STUDIO_REMOTE_PASSWORD (≥ {MIN_LEN} ký tự) và STUDIO_REMOTE_TOTP "
                   "(tạo: python -m services.bff.remote totp-new) trong secret store; tới lúc đó không ai vào được UI / API.")
    if session_key() is _SESSION_HMAC:
        out.append(f"Bản hosting: chưa có STUDIO_SESSION_KEY (≥ {SESSION_KEY_MIN} ký tự) — mỗi lần khởi động lại / mỗi task "
                   "ECS có khoá phiên riêng, người dùng bị đăng xuất.")
    if test_mode():
        out.append("Bản hosting: STUDIO_REMOTE_TEST bị bỏ qua (chỉ dùng thử trên máy studio).")
    return out


TRUE = ("1", "true", "yes", "on")


def test_mode() -> bool:
    """STUDIO_REMOTE_TEST=true in .env: a browser through the UI-port tunnel needs NO login (testing only). Whoever can
    open that tunnel URL controls the studio — keep the 8080 tunnel Private (GitHub login). The UI shows a red warning.
    Never for the LAN (ok(): loopback socket only)."""
    return (get_secret("STUDIO_REMOTE_TEST") or "").strip().lower() in TRUE


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


def _sign(payload: str) -> str:
    return hmac.new(session_key(), payload.encode(), hashlib.sha256).hexdigest()


def _same(a: str, b: str) -> bool:
    """compare_digest on bytes: on str it raises TypeError for a non-ASCII character (a garbled cookie → 500)."""
    return hmac.compare_digest(a.encode("utf-8", "replace"), b.encode("utf-8", "replace"))


def make_cookie(now: float | None = None) -> str:
    exp = int((time.time() if now is None else now) + SESSION_S)
    payload = f"{exp}.{secrets.token_hex(8)}.{_fingerprint()}"   # password / TOTP secret changed → out
    return f"{payload}.{_sign(payload)}"


def valid(cookie: str | None, now: float | None = None) -> bool:
    if not cookie or not enabled():
        return False
    try:
        exp, nonce, pw, sig = cookie.split(".")
    except ValueError:
        return False
    payload = f"{exp}.{nonce}.{pw}"
    return (_same(sig, _sign(payload)) and exp.isdigit() and int(exp) > (time.time() if now is None else now)
            and _same(pw, _fingerprint()))


DEVICE_COOKIE = "studio_device"


def make_device_cookie(device_id: str, now: float | None = None) -> str:
    """WebView session of a paired phone (ADR-0045): signed with the session key, 12 h, bound to the device. Unlike
    studio_remote it does not need the remote password (a phone pairs without one) and survives a password change."""
    exp = int((time.time() if now is None else now) + SESSION_S)
    payload = f"d.{device_id}.{exp}.{secrets.token_hex(8)}"
    return f"{payload}.{_sign(payload)}"


def device_session(request: Request, now: float | None = None) -> dict | None:
    """The paired device of a studio_device cookie, or None (bad signature, expired, device unpaired)."""
    cookie = request.cookies.get(DEVICE_COOKIE) or ""
    parts = cookie.split(".")
    if len(parts) != 5 or parts[0] != "d":
        return None
    payload = ".".join(parts[:4])
    if not _same(parts[4], _sign(payload)) or not parts[2].isdigit():
        return None
    if int(parts[2]) <= (time.time() if now is None else now):
        return None
    from services.bff import repo
    return repo.device(parts[1])


def via_loopback(request: Request) -> bool:
    """The connection reached a loopback socket of the gateway — a tunnel / forwarder on this machine (VS Code dev
    tunnel connects to localhost). A phone on the LAN (STUDIO_LISTEN=0.0.0.0) reaches the LAN address instead."""
    server = request.scope.get("server") or ()
    return bool(server) and str(server[0]) in ("127.0.0.1", "::1")


def ok(request: Request) -> bool:
    """A browser that logged in with the remote password, or — while test_mode() is on — a request through a tunnel
    (loopback socket). test_mode never opens the UI to the LAN: anyone on the Wi-Fi would control the studio.
    (Non-local requests only; the public port never gets here — api.allowed.)"""
    return (test_mode() and trust_machine() and via_loopback(request)) or valid(request.cookies.get(COOKIE))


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


def check_password(ip: str, given: str, now: float | None = None, code: str = "") -> bool:
    """Password, and the TOTP code when a TOTP secret is set (always on hosting). A wrong code counts as a wrong try."""
    if not enabled() or locked(ip, now):
        return False
    good = hmac.compare_digest(given.encode("utf-8", "replace"), password().encode("utf-8"))
    if good and totp_on():
        good = check_totp(code, now)
    if not good:
        with _lock:
            _fails.append((time.time() if now is None else now, ip))
    return good


def _reset_for_tests() -> None:
    with _lock:
        _fails.clear()
        _totp_used.clear()


LOGIN_HEADERS = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
                 "X-Frame-Options": "DENY", "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


def login_page(msg: str = "", disabled: bool = False, plain_http: bool = False) -> str:
    """No script, no external file: a form posting the password to /remote/login. plain_http: opened by IP on the LAN
    (STUDIO_LISTEN) — the password travels unencrypted, say so."""
    import html as _h
    short = bool(password()) and len(password()) < MIN_LEN   # set, but too short (the length itself is never shown)
    if not trust_machine():                              # hosting: secrets live in the secret store, there is no "this machine"
        why = (f"Chủ studio cần đặt <code>STUDIO_REMOTE_PASSWORD</code> (≥ {MIN_LEN} ký tự) và <code>STUDIO_REMOTE_TOTP</code> "
               "trong secret store của bản hosting (docs/SECURITY.md §4).")
        body = f"<p>Đăng nhập đang <b>tắt</b>. {why}</p>" if disabled else ""
    else:
        why = (f"<code>STUDIO_REMOTE_PASSWORD</code> trong <code>.env</code> <b>quá ngắn</b> — cần ít nhất {MIN_LEN} ký tự. "
               "Sửa trên máy chạy studio rồi chạy lại <code>./run.sh</code>." if short else
               "Trên máy chạy studio, thêm vào <code>.env</code> một dòng "
               f"<code>STUDIO_REMOTE_PASSWORD=&lt;mật khẩu ≥ {MIN_LEN} ký tự&gt;</code> rồi chạy lại <code>./run.sh</code>.")
        body = (f"<p>Đăng nhập từ xa đang <b>tắt</b>. {why}</p>"
                "<p>Hoặc mở <code>http://127.0.0.1:8080/ui/</code> ngay trên máy đó.</p>") if disabled else ""
    if not disabled:
        otp = ("<label>Mã 6 số trong app xác thực (TOTP)<br>"
               "<input name='code' inputmode='numeric' autocomplete='one-time-code' pattern='[0-9 ]{6,7}' maxlength='7' required></label>"
               ) if totp_on() else ""
        body = ("<form method='post' action='/remote/login'>"
                + ("<label>Mật khẩu chủ studio<br>" if not trust_machine() else "<label>Mật khẩu từ xa (STUDIO_REMOTE_PASSWORD trong .env)<br>")
                + "<input type='password' name='password' autocomplete='current-password' autofocus required></label>"
                + otp + "<button type='submit'>Đăng nhập</button></form>")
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


def main(argv: list[str] | None = None) -> int:
    """`python -m services.bff.remote totp-new [--account <tên>]`: a new TOTP secret + the otpauth:// link to scan.
    The owner runs it and puts the secret into the secret store (STUDIO_REMOTE_TOTP) — never into a commit / chat."""
    import argparse
    ap = argparse.ArgumentParser(prog="python -m services.bff.remote", description="Đăng nhập từ xa / bản hosting")
    sub = ap.add_subparsers(dest="cmd", required=True)
    new = sub.add_parser("totp-new", help="tạo khoá TOTP mới (STUDIO_REMOTE_TOTP) + link otpauth:// để quét")
    new.add_argument("--account", default="owner")
    a = ap.parse_args(argv)
    if a.cmd == "totp-new":
        secret = new_totp_secret()
        print(f"STUDIO_REMOTE_TOTP={secret}")
        print(otpauth_uri(secret, a.account))
        print("→ đưa STUDIO_REMOTE_TOTP vào secret store (hosted) / .env (local); mở link trên bằng app xác thực "
              "hoặc dán khoá vào app. Đổi khoá = mọi phiên đăng xuất.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    from libs.platform import result
    raise SystemExit(result.run("remote", main))
