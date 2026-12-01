"""Hosted login (ADR-0011, PLAN G8.4): no "this machine" on hosting, password + TOTP, durable session key, a TOTP code
works once, wrong tries limited, no CORS for foreign origins. Threat model: docs/SECURITY.md §4."""
from __future__ import annotations

import base64
import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.bff import api, remote
from services.notify import line_api
from services.orchestrator.runner import Runner
from services.orchestrator.store import Store

PW = "mat-khau-chu-studio-rat-dai"
# RFC 6238 appendix B: ASCII "12345678901234567890" (SHA1), T = 59 s → 94287082 (8 digits) → 287082 (6 digits)
RFC6238_VECTOR = base64.b32encode(b"12345678901234567890").decode()
ALB = {"X-Forwarded-For": "203.0.113.7", "X-Forwarded-Proto": "https", "X-Forwarded-Host": "api.studio.example"}


@pytest.fixture(autouse=True)
def _secrets_from_test_env(monkeypatch):
    """tests/conftest.py makes remote.get_secret return None (never this machine's .env): here the secrets come from
    the test's own environment variables — still never .env."""
    monkeypatch.setattr(remote, "get_secret", lambda k: os.environ.get(k) or None)


@pytest.fixture
def hosted(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DUTI_PROFILE", "hosted")
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    for k in ("STUDIO_REMOTE_PASSWORD", "STUDIO_REMOTE_TOTP", "STUDIO_SESSION_KEY", "STUDIO_REMOTE_TEST", "STUDIO_UI_ORIGINS"):
        monkeypatch.delenv(k, raising=False)
    remote._reset_for_tests()
    store = Store(tmp_path / "studio.db")
    runner = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    app = FastAPI()
    app.include_router(api.router(store, runner, line_configured=lambda: True, token="tok"))
    app.include_router(api.ui_router())
    yield app
    remote._reset_for_tests()


def _code(now: float, key: str = RFC6238_VECTOR) -> str:
    return remote.totp_code(base64.b32decode(key), int(now // remote.TOTP_STEP_S))


def test_totp_matches_rfc_6238_and_a_code_works_once(monkeypatch):
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", RFC6238_VECTOR.lower()[:8] + " " + RFC6238_VECTOR.lower()[8:])   # spaces / lower case ok
    assert remote.totp_code(b"12345678901234567890", 59 // 30) == "287082"
    remote._reset_for_tests()
    assert remote.check_totp("287 082", now=59)                  # the code of this step
    assert not remote.check_totp("287082", now=59)               # the same code again: replay refused
    assert remote.check_totp(_code(59 + 30), now=59)             # next step (phone clock 30 s ahead): ok once
    assert not remote.check_totp(_code(59), now=59 + 30)         # in the window, but older than the step already used
    assert not remote.check_totp(_code(10_000), now=59)          # far from now
    assert not remote.check_totp("12345", now=59) and not remote.check_totp("", now=59)
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", base64.b32encode(b"short-key").decode())   # < 128 bits: not a secret
    assert not remote.totp_on()
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", "not base32 !!")
    assert not remote.totp_on()
    new = remote.new_totp_secret()
    assert len(base64.b32decode(new + "=" * (-len(new) % 8))) == 20
    uri = remote.otpauth_uri(new, "owner")
    assert uri.startswith("otpauth://totp/Duti%20Studio%3Aowner?") and f"secret={new}" in uri and "period=30" in uri


def test_hosting_trusts_no_machine_and_needs_password_plus_totp(hosted, monkeypatch):
    c = TestClient(hosted, base_url="http://127.0.0.1:8080")          # even 127.0.0.1 inside the task: not trusted
    assert not remote.trust_machine()
    assert c.get("/api/session").status_code == 403 and c.get("/api/jobs").status_code == 403
    assert c.get("/ui/", follow_redirects=False).headers["location"] == "/remote/login"

    monkeypatch.setenv("STUDIO_REMOTE_PASSWORD", PW)                   # password alone is not enough on hosting
    assert not remote.enabled()
    page = c.get("/remote/login").text
    assert "<b>tắt</b>" in page and "STUDIO_REMOTE_TOTP" in page and ".env" not in page and "127.0.0.1" not in page
    assert c.post("/remote/login", data={"password": PW}).status_code == 403
    assert any("STUDIO_REMOTE_TOTP" in w for w in remote.startup_warnings())

    monkeypatch.setenv("STUDIO_REMOTE_TOTP", RFC6238_VECTOR)
    assert remote.enabled()
    page = c.get("/remote/login")
    assert "name='code'" in page.text and "one-time-code" in page.text and "<script" not in page.text
    assert c.post("/remote/login", data={"password": PW}, follow_redirects=False).status_code == 401       # no code
    assert c.post("/remote/login", data={"password": PW, "code": "000000"}, follow_redirects=False).status_code == 401
    assert c.post("/remote/login", data={"password": "sai-mat-khau-dai", "code": _code_now()}).status_code == 401
    ok = c.post("/remote/login", data={"password": PW, "code": _code_now()}, headers=ALB, follow_redirects=False)
    assert ok.status_code == 303 and "studio_remote=" in ok.headers["set-cookie"] and "HttpOnly" in ok.headers["set-cookie"]
    assert c.get("/api/session").json() == {"ok": True} and c.get("/api/jobs").status_code == 200

    monkeypatch.setenv("STUDIO_REMOTE_TOTP", remote.new_totp_secret())   # TOTP secret rotated: every session out
    assert c.get("/api/jobs").status_code == 403


def _code_now() -> str:
    import time
    return _code(time.time())


def test_a_code_seen_once_cannot_log_in_again_and_wrong_codes_are_limited(hosted, monkeypatch):
    monkeypatch.setenv("STUDIO_REMOTE_PASSWORD", PW)
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", RFC6238_VECTOR)
    c = TestClient(hosted, base_url="http://127.0.0.1:8080", headers=ALB)
    code = _code_now()
    assert c.post("/remote/login", data={"password": PW, "code": code}, follow_redirects=False).status_code == 303
    other = TestClient(hosted, base_url="http://127.0.0.1:8080", headers=ALB)
    assert other.post("/remote/login", data={"password": PW, "code": code}, follow_redirects=False).status_code == 401
    remote._reset_for_tests()
    for _ in range(remote.IP_FAILS):
        other.post("/remote/login", data={"password": PW, "code": "000000"})
    assert other.post("/remote/login", data={"password": PW, "code": _code_now()}).status_code == 429


def test_durable_session_key_survives_a_restart(hosted, monkeypatch):
    monkeypatch.setenv("STUDIO_REMOTE_PASSWORD", PW)
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", RFC6238_VECTOR)
    cookie = remote.make_cookie()
    monkeypatch.setattr(remote, "_SESSION_HMAC", b"\1" * 32)            # "restart": a new process key
    assert not remote.valid(cookie)                                       # without STUDIO_SESSION_KEY: logged out
    assert any("STUDIO_SESSION_KEY" in w for w in remote.startup_warnings())

    monkeypatch.setenv("STUDIO_SESSION_KEY", "k" * 20)                    # too short: ignored
    assert remote.session_key() == b"\1" * 32
    monkeypatch.setenv("STUDIO_SESSION_KEY", "durable-session-key-" + "x" * 20)
    cookie = remote.make_cookie()
    monkeypatch.setattr(remote, "_SESSION_HMAC", b"\2" * 32)            # restart / a second ECS task
    assert remote.valid(cookie) and remote.startup_warnings() == []
    monkeypatch.setenv("STUDIO_SESSION_KEY", "another-durable-key-" + "y" * 20)   # key rotated: out
    assert not remote.valid(cookie)


def test_hosting_ignores_test_mode_and_sends_no_cors_to_other_sites(hosted, monkeypatch):
    monkeypatch.setenv("STUDIO_REMOTE_TEST", "true")
    c = TestClient(hosted, base_url="http://127.0.0.1:8080")
    assert c.get("/api/session").status_code == 403                       # STUDIO_REMOTE_TEST never opens the hosting UI
    assert any("STUDIO_REMOTE_TEST" in w for w in remote.startup_warnings())

    monkeypatch.setenv("STUDIO_REMOTE_PASSWORD", PW)
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", RFC6238_VECTOR)
    c.cookies.set(remote.COOKIE, remote.make_cookie())
    assert c.get("/api/session").status_code == 200
    evil = {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"}
    r = c.get("/api/jobs", headers=evil)
    assert "access-control-allow-origin" not in r.headers               # no CORS: a foreign page cannot read the API
    pre = c.options("/api/jobs", headers={**evil, "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in pre.headers
    assert c.post("/api/jobs", json={"topic": "a"}, headers=evil).status_code == 403


def test_on_the_studio_machine_totp_is_optional_but_enforced_once_set(tmp_path, monkeypatch):
    monkeypatch.delenv("DUTI_PROFILE", raising=False)
    monkeypatch.delenv("STUDIO_REMOTE_TOTP", raising=False)
    monkeypatch.setenv("STUDIO_REMOTE_PASSWORD", PW)
    remote._reset_for_tests()
    assert remote.trust_machine() and remote.enabled() and not remote.totp_required()
    assert remote.check_password("1.1.1.1", PW) and remote.startup_warnings() == []
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", RFC6238_VECTOR)                     # set → also needed on the machine's tunnel
    assert not remote.check_password("1.1.1.1", PW)
    assert remote.check_password("1.1.1.2", PW, code=_code_now())
    remote._reset_for_tests()


def test_a_garbled_cookie_is_refused_not_a_500(monkeypatch):
    """compare_digest on str raises TypeError for a non-ASCII character: a garbled studio_remote / studio_device
    cookie made every guarded request a 500 instead of a refusal."""
    from types import SimpleNamespace
    monkeypatch.setenv("STUDIO_REMOTE_PASSWORD", PW)
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", RFC6238_VECTOR)
    assert remote.enabled()
    good = remote.make_cookie()
    exp, nonce, fp, _sig = good.split(".")
    assert remote.valid(good)
    assert not remote.valid(f"{exp}.{nonce}.{fp}.é")
    assert not remote.valid(f"{exp}.{nonce}.é.{remote._sign(f'{exp}.{nonce}.é')}")
    assert remote.device_session(SimpleNamespace(cookies={remote.DEVICE_COOKIE: "d.x.9999999999.ab.é"})) is None
