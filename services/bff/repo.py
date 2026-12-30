"""The bff's own store (ADR-0004 / ADR-0021): paired phones of the app (PLAN U4).

`projects/_devices/devices.json` in the data dir. A device token is shown ONCE (to the phone, at claim) and kept only
as its sha256; a pairing code is single-use, expires after PAIR_TTL_S and is kept only as its sha256 too. Read fresh on
every call (bff and its tests share no cache); a write takes a lock and replaces the file atomically. Never logs a token.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from libs.platform.platform import data_dir

STORE = "devices.json"
PAIR_TTL_S = 600                 # a QR / code is good for 10 minutes
MAX_PAIRINGS = 5                 # open codes at once (older ones dropped)
MAX_DEVICES = 20
TOUCH_S = 60                     # last_used is written at most once a minute per device
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"    # no 0/O, 1/I: typed by hand when the camera cannot read the QR
CODE_LEN = 8


def path() -> Path:
    return data_dir() / "_devices" / STORE


def staging_dir() -> Path:
    """Files uploaded for a music-lyric job before the job exists (ADR-0065); POST /api/jobs moves them into it."""
    return data_dir() / "_staging" / "music-lyric"


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def norm_code(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def _read() -> dict:
    f = path()
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("devices", [])
    data.setdefault("pairings", [])
    return data


@contextmanager
def _locked():
    """→ the data to change in place; written back atomically when the block ends without an error."""
    f = path()
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f.with_name(f".{f.name}.lock"), "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = _read()
        yield data
        fd, tmp = tempfile.mkstemp(dir=f.parent, prefix=f".{f.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(data, out, ensure_ascii=False, indent=2)
            os.replace(tmp, f)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise


def _public(d: dict) -> dict:
    return {k: d.get(k) for k in ("id", "name", "platform", "created_at", "last_used", "push")}


def start_pairing(by: str, now: float | None = None) -> dict:
    """A new single-use code → {"code", "expires_at"}. The code itself is returned here only."""
    now = time.time() if now is None else now
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))
    with _locked() as data:
        live = [p for p in data["pairings"] if p.get("expires_at", 0) > now]
        live.append({"code_hash": _hash(code), "expires_at": now + PAIR_TTL_S, "by": by})
        data["pairings"] = live[-MAX_PAIRINGS:]
    return {"code": code, "expires_at": now + PAIR_TTL_S}


def claim(code: str, name: str, platform: str, now: float | None = None) -> tuple[dict, str] | None:
    """Spend a code → (device, token), the token shown once; None for a wrong / used / expired code."""
    now = time.time() if now is None else now
    want = _hash(norm_code(code))
    with _locked() as data:
        live = [p for p in data["pairings"] if p.get("expires_at", 0) > now]
        hit = next((p for p in live if secrets.compare_digest(p["code_hash"], want)), None)
        data["pairings"] = [p for p in live if p is not hit]
        if hit is None:
            return None
        token = secrets.token_urlsafe(32)
        device = {"id": secrets.token_hex(6), "name": (name or "Điện thoại").strip()[:60] or "Điện thoại",
                  "platform": platform if platform in ("ios", "android") else "other",
                  "token_hash": _hash(token), "created_at": now, "last_used": now, "push": False,
                  "paired_by": hit.get("by", "")}
        data["devices"] = (data["devices"] + [device])[-MAX_DEVICES:]
    return _public(device), token


def verify(token: str, now: float | None = None) -> dict | None:
    """The paired device of a Bearer token, or None. Touches last_used (at most once a minute)."""
    if not token:
        return None
    now = time.time() if now is None else now
    want = _hash(token)
    found = next((d for d in _read()["devices"] if secrets.compare_digest(d.get("token_hash", ""), want)), None)
    if found is None:
        return None
    if now - (found.get("last_used") or 0) >= TOUCH_S:
        with _locked() as data:
            for d in data["devices"]:
                if d.get("id") == found["id"]:
                    d["last_used"] = now
    return _public(found)


def devices() -> list[dict]:
    return [_public(d) for d in _read()["devices"]]


def revoke(device_id: str) -> bool:
    with _locked() as data:
        before = len(data["devices"])
        data["devices"] = [d for d in data["devices"] if d.get("id") != device_id]
        data["tickets"] = [t for t in data.get("tickets", []) if t.get("device_id") != device_id]
        return len(data["devices"]) < before


def device(device_id: str) -> dict | None:
    """A paired device by id (its WebView session is checked against this: unpaired = session gone)."""
    return next((_public(d) for d in _read()["devices"] if d.get("id") == device_id), None)


# ---- WebView ticket (ADR-0045): a paired phone trades one for a cookie session inside its WebView
TICKET_TTL_S = 60
MAX_TICKETS = 10


def start_ticket(device_id: str, next_path: str, now: float | None = None) -> str:
    """A single-use ticket for 60 s → the ticket (only its sha256 is kept)."""
    now = time.time() if now is None else now
    ticket = secrets.token_urlsafe(24)
    with _locked() as data:
        live = [t for t in data.setdefault("tickets", []) if t.get("expires_at", 0) > now]
        live.append({"hash": _hash(ticket), "device_id": device_id, "next": next_path, "expires_at": now + TICKET_TTL_S})
        data["tickets"] = live[-MAX_TICKETS:]
    return ticket


def spend_ticket(ticket: str, now: float | None = None) -> tuple[str, str] | None:
    """→ (device_id, next) once; None for a wrong / used / expired ticket or a device unpaired meanwhile."""
    if not ticket:
        return None
    now = time.time() if now is None else now
    want = _hash(ticket)
    with _locked() as data:
        live = [t for t in data.setdefault("tickets", []) if t.get("expires_at", 0) > now]
        hit = next((t for t in live if secrets.compare_digest(t["hash"], want)), None)
        data["tickets"] = [t for t in live if t is not hit]
        if hit is None or not any(d.get("id") == hit["device_id"] for d in data["devices"]):
            return None
    return hit["device_id"], hit["next"]


def set_push(device_id: str, on: bool) -> None:
    """Whether the device registered a push token with notify (shown in the list; the token lives in notify)."""
    with _locked() as data:
        for d in data["devices"]:
            if d.get("id") == device_id:
                d["push"] = on
