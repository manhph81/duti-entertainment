"""App keys and long-lived tokens of the publishers — all in .env (decision Q2, docs/PUBLISH-PLAN.md §5).

  missing_app(p)    names of the app keys still empty ([] = ready)
  token(p)          the long-lived token, or None (= not connected)
  save_token(p, v)  write it (None = disconnect) — the ONLY code that writes .env
  status()          {platform: {app, missing, connected}} — never a value, safe for API / UI / LINE / logs
  secrets()         every non-empty value above, for http.redact

Short-lived access tokens (YouTube 1 h, TikTok 2 h) are never stored: each upload exchanges the refresh token again.
A value exported in the shell wins over .env (like libs.platform.env.get_secret).

Accounts per channel (docs/CHANNEL-PLAN.md P3): the same app, another account. A "slot" is a channel id; its token is
<TOKEN_KEY>__<SLOT> (YOUTUBE_REFRESH_TOKEN__TRE_EM), its Facebook Page FACEBOOK_PAGE_ID__<SLOT> (else FACEBOOK_PAGE_ID).
`with using(slot):` makes token / save_token / app / state.accounts work on that slot — the platform modules stay as
they are. Slot "" = the studio's own account (the lines without a suffix, as before).
"""

from __future__ import annotations

import fcntl
import os
import re
import tempfile
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from libs.platform import PROJECT_ROOT
from libs.platform.env import read_dotenv

APP_KEYS = {
    "youtube": ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET"),
    "facebook": ("FACEBOOK_APP_ID", "FACEBOOK_APP_SECRET", "FACEBOOK_PAGE_ID"),
    "tiktok": ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET"),
}
TOKEN_KEY = {"youtube": "YOUTUBE_REFRESH_TOKEN", "facebook": "FACEBOOK_PAGE_TOKEN", "tiktok": "TIKTOK_REFRESH_TOKEN"}
PUBLIC_KEYS = {"FACEBOOK_PAGE_ID"}          # an id, not a secret: may be shown, is not redacted
_VALUE = re.compile(r"^[\x21-\x7e]{1,4096}$")   # printable ASCII, no spaces / quotes problems in a KEY=VALUE line


SLOT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")    # a channel id (services/catalog/channel.py ID_RE)
_SLOT: ContextVar[str] = ContextVar("publish_account", default="")


def env_file() -> Path:
    """.env of the repo; DUTI_TOKENS_FILE moves it (docker compose: a file on the data volume — the image's root
    filesystem is read-only and has no .env, ADR-0037)."""
    other = (os.environ.get("DUTI_TOKENS_FILE") or "").strip()
    return Path(other) if other else PROJECT_ROOT / ".env"


def _machine_env_blocked(path: Path) -> bool:
    """DUTI_DOTENV=0 (tests and the processes they start, ADR-0026): this machine's .env is neither read nor written —
    a test that points env_file() at a file of its own still uses that file."""
    return os.environ.get("DUTI_DOTENV") == "0" and path == PROJECT_ROOT / ".env"


def _dotenv() -> dict[str, str]:
    f = env_file()
    return {} if _machine_env_blocked(f) else read_dotenv(f)


def _get(name: str) -> str | None:
    return os.environ.get(name) or _dotenv().get(name) or None


def check_slot(slot: str | None) -> str:
    slot = slot or ""
    if slot and not SLOT_RE.match(slot):
        raise ValueError(f"Mã kênh không hợp lệ: {slot!r}")
    return slot


@contextmanager
def using(slot: str | None):
    """Work on the account of channel `slot` ('' / None = the studio's own) inside the block."""
    tok = _SLOT.set(check_slot(slot))
    try:
        yield
    finally:
        _SLOT.reset(tok)


def current() -> str:
    return _SLOT.get()


def key_of(name: str, slot: str | None = None) -> str:
    """YOUTUBE_REFRESH_TOKEN + slot "tre-em" → YOUTUBE_REFRESH_TOKEN__TRE_EM."""
    s = current() if slot is None else check_slot(slot)
    return f"{name}__{s.upper().replace('-', '_')}" if s else name


def app(platform: str) -> dict[str, str | None]:
    """App keys (one app for every account); a public key (the Facebook Page) may differ per slot."""
    return {k: (_get(key_of(k)) or _get(k)) if k in PUBLIC_KEYS else _get(k) for k in APP_KEYS[platform]}


def page_of_slot() -> str | None:
    """FACEBOOK_PAGE_ID__<SLOT> of the current slot (None = it uses FACEBOOK_PAGE_ID, the studio's Page)."""
    return _get(key_of("FACEBOOK_PAGE_ID")) if current() else None


def missing_app(platform: str) -> list[str]:
    return [k for k, v in app(platform).items() if not v]


def token(platform: str, slot: str | None = None) -> str | None:
    return _get(key_of(TOKEN_KEY[platform], slot))


def status(slot: str | None = None) -> dict:
    out = {}
    with using(current() if slot is None else slot):
        for p in APP_KEYS:
            miss = missing_app(p)
            out[p] = {"app": not miss, "missing": miss, "connected": bool(token(p))}
    return out


def _names() -> list[str]:
    """Every KEY in the environment + .env."""
    return list(dict.fromkeys([*os.environ, *_dotenv()]))


def secrets() -> list[str]:
    names = [k for keys in APP_KEYS.values() for k in keys if k not in PUBLIC_KEYS] + list(TOKEN_KEY.values())
    names += [n for n in _names() if any(n.startswith(t + "__") for t in TOKEN_KEY.values())]   # channel accounts
    return [v for v in (_get(n) for n in names) if v]


@contextmanager
def _locked(path: Path):
    lock = path.with_name(f".{path.name}.lock")
    with open(lock, "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)              # the publish task and the gateway never write .env together
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def save_token(platform: str, value: str | None) -> None:
    """Set TOKEN_KEY[platform] (of the current slot) = value in .env (None / "" = empty it)."""
    _write(key_of(TOKEN_KEY[platform]), value)


def save_page(page_id: str | None) -> None:
    """FACEBOOK_PAGE_ID of the current slot (a channel's own Page; '' = use FACEBOOK_PAGE_ID). Not for slot ''."""
    if not current():
        raise ValueError("FACEBOOK_PAGE_ID của studio sửa trong .env (docs/PUBLISH-SETUP.md)")
    if page_id and not re.fullmatch(r"\d{5,30}", page_id):
        raise ValueError("Page ID là dãy số (Facebook → Page → Giới thiệu → Page ID)")
    _write(key_of("FACEBOOK_PAGE_ID"), page_id)


def _write(key: str, value: str | None) -> None:
    """Set key=value in .env. Only that line changes; every other line and comment stays byte for byte; a missing line
    is added at the end. Atomic (temp file + os.replace), mode 0600."""
    value = (value or "").strip()
    if value and not _VALUE.match(value):
        raise ValueError(f"{key}: token có ký tự không hợp lệ (khoảng trắng / xuống dòng / ký tự lạ)")
    path = env_file()
    if _machine_env_blocked(path):
        raise RuntimeError("DUTI_DOTENV=0: không ghi .env của máy này (test) — trỏ tokens.env_file sang file tạm")
    with _locked(path):
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True) if path.is_file() else []
        found = False
        for i, raw in enumerate(lines):
            if raw.lstrip().startswith("#") or "=" not in raw:
                continue
            if raw.split("=", 1)[0].strip() == key:
                lines[i] = f"{key}={value}\n"
                found = True
        if not found:
            if lines and not lines[-1].endswith("\n"):
                lines[-1] += "\n"
            lines.append(f"{key}={value}\n")
        fd, tmp = tempfile.mkstemp(prefix=".env.", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
                fh.writelines(lines)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
