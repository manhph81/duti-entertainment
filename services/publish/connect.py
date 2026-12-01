"""Connect an account from the web UI (or the terminal while the gateway runs) — docs/PUBLISH-PLAN.md §5.

  start(platform)          → {"url"} to open in the browser. The redirect comes back to:
      youtube   a one-shot loopback server on 127.0.0.1:<free port>, on a thread of this process (Desktop client)
      facebook  http://localhost:<port>/api/publish/oauth/facebook/callback   (the URI registered at Meta, local only)
      tiktok    <public URL>/publish/oauth/tiktok/callback   (TikTok wants HTTPS → VS Code Ports, services/edge/public_url.py)
                (no PKCE: TikTok's Login Kit for Web exchanges the code with the client secret kept on this machine —
                docs/PUBLISH-PLAN.md §5; the single-use state is what guards this public route)
  finish(platform, query)  the gateway's callback: single-use state (10 min) → tokens in .env + account → {id, name}
  result(platform)         the last connect of that platform: {ok, message, at} (the UI polls it)
  slot                     start(platform, slot=<channel>) connects that channel's own account (tokens.using):
                           the slot rides in the pending login / the YouTube thread, results are kept per slot

The pending logins live in <data_dir>/_publish/pending.json (0600), so a terminal `connect facebook|tiktok` and the
gateway that receives the callback share them. A state is removed when used or expired.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT
from libs.common import ports                      # edge: the public address (ADR-0018)
from libs.contracts import routes
from libs.platform.platform import data_dir
from services.publish import LABEL, http, oauth, publisher, state, tokens

TTL_S = 600
_threads: dict[str, oauth.LoopbackServer] = {}
from services.publish.repo import PENDING_LOCK as _lock, pending_file as _file, pending_load as _load  # noqa: E402,F401
from services.publish.repo import pending_locked as _locked, pending_save as _save  # noqa: E402,F401 (ADR-0021)


def gateway_port() -> int:
    try:
        cfg = yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}
        return int((cfg.get("line") or {}).get("port") or 8080)
    except (OSError, ValueError, yaml.YAMLError):
        return 8080


def redirect_uri(platform: str, port: int | None = None) -> str:
    if platform == "facebook":
        return f"http://localhost:{port or gateway_port()}/api/publish/oauth/facebook/callback"
    if platform == "tiktok":
        base = ports.edge().public_url_get()
        if not base:
            raise oauth.OAuthError("chưa có địa chỉ public — TikTok cần HTTPS: mở cổng public ở VS Code → Ports rồi dán vào UI → Trạng thái")
        return f"{base}{routes.TIKTOK_PATH}"
    raise ValueError(platform)




def _rkey(platform: str, slot: str = "") -> str:
    return f"{platform}@{slot}" if slot else platform


def _result(platform: str, ok: bool, message: str, slot: str = "") -> None:
    with _locked():
        data = _load()
        data["results"][_rkey(platform, slot)] = {"ok": ok, "message": http.redact(message)[:500],
                                     "at": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
        _save(data)


def result(platform: str, slot: str = "") -> dict | None:
    return _load()["results"].get(_rkey(platform, slot))


def _youtube_thread(srv: oauth.LoopbackServer, st: str, verifier: str, slot: str = "") -> None:
    key = _rkey("youtube", slot)
    try:
        code = srv.wait(st, timeout_s=TTL_S)
        with http.client() as c, tokens.using(slot):         # a thread does not inherit the caller's slot: set it here
            acc = publisher("youtube").finish_connect(c, code, srv.redirect_uri, verifier)
        _result("youtube", True, f"Đã kết nối {acc['name']}", slot)
    except oauth.Superseded:
        pass                                                  # a newer click took over: its result is the one to show
    except Exception as exc:                                  # noqa: BLE001 — shown to the person, never a traceback
        with _lock:
            latest = _threads.get(key) is srv
        if latest:                                            # an older login never overwrites the newer one's result
            _result("youtube", False, str(exc), slot)
    finally:
        srv.close()
        with _lock:
            if _threads.get(key) is srv:
                _threads.pop(key, None)


def start(platform: str, slot: str | None = None, page_id: str | None = None) -> dict:
    """slot = a channel id: connect that channel's own account (None / '' = the studio's). page_id: Facebook Page of
    that channel (written to FACEBOOK_PAGE_ID__<SLOT> before the login; '' keeps the one set / FACEBOOK_PAGE_ID)."""
    if platform not in LABEL:
        raise ValueError(platform)
    slot = tokens.check_slot(slot)
    with tokens.using(slot):
        if page_id and platform == "facebook":
            tokens.save_page(page_id)
        miss = tokens.missing_app(platform)
        if miss:
            raise oauth.OAuthError(f"chưa có {', '.join(miss)} trong .env (docs/PUBLISH-SETUP.md)")
        st = oauth.new_state()
        verifier, challenge = oauth.pkce()
        mod = publisher(platform)
        if platform == "youtube":
            key = _rkey("youtube", slot)
            with _lock:
                old = _threads.pop(key, None)
            if old:
                old.close()                                   # a newer click wins
            srv = oauth.LoopbackServer()
            with _lock:
                _threads[key] = srv
            threading.Thread(target=_youtube_thread, args=(srv, st, verifier, slot), daemon=True, name="youtube-login").start()
            return {"url": mod.login_url(srv.redirect_uri, st, challenge)}
        uri = redirect_uri(platform)
        with _locked():
            data = _load()
            data["pending"] = {k: v for k, v in data["pending"].items()
                               if not (v["platform"] == platform and v.get("slot", "") == slot)}
            data["pending"][st] = {"platform": platform, "slot": slot, "redirect_uri": uri, "verifier": verifier,
                                   "exp": time.time() + TTL_S}
            _save(data)
        return {"url": mod.login_url(uri, st, challenge)}


def finish(platform: str, query: dict) -> dict:
    """query = the callback's query string ({"code": …, "state": …} or {"error": …})."""
    q = {k: (v if isinstance(v, list) else [v]) for k, v in query.items()}
    st = (q.get("state") or [""])[0]
    with _locked():
        data = _load()
        pend = data["pending"].get(st)
        if pend and pend["platform"] == platform:
            del data["pending"][st]                             # single use
            _save(data)
        else:
            pend = None
    if not pend:
        # not a login of ours (expired / used / someone calling the public TikTok URL): nothing is written, so a
        # stray request cannot turn the login the person is doing right now into an error
        raise oauth.OAuthError("link đăng nhập đã hết hạn hoặc đã dùng — bấm Kết nối lại")
    slot = pend.get("slot", "")
    try:
        code = oauth._code(q, st)
        with http.client() as c, tokens.using(slot):
            acc = publisher(platform).finish_connect(c, code, pend["redirect_uri"], pend["verifier"])
    except (oauth.OAuthError, http.PublishHTTPError) as exc:
        _result(platform, False, str(exc), slot)
        raise
    _result(platform, True, f"Đã kết nối {acc['name']}", slot)
    return {**acc, "channel": slot or None}


def overview(slot: str | None = None) -> dict:
    """{platform: {label, app, missing, connected, account, last}} of the studio's accounts, or of channel `slot` —
    names and states only, never a value."""
    slot = tokens.check_slot(slot)
    with tokens.using(slot):
        accs = state.accounts()
        out = {}
        for p, st in tokens.status().items():
            out[p] = {"label": LABEL[p], **st, "account": accs.get(p) if st["connected"] else None, "last": result(p, slot)}
            if p == "facebook" and slot:                                                # public ids: shown
                out[p]["page_id"] = tokens.page_of_slot()
    return out


def account_for(job: str, platform: str) -> str:
    """The account slot a job posts with: its channel's own account on that platform when connected, else '' (the
    studio's). The channel = the one its profile comes from (brief / series / default — services/catalog/channel.id_for_job)."""
    from libs.contracts import channels as channel          # read side (ADR-0018)
    try:
        cid = channel.id_for_job(job)
    except (OSError, ValueError):
        return ""
    return cid if cid and tokens.SLOT_RE.match(cid) and tokens.token(platform, cid) else ""
