"""Publish as its own process (ADR-0026, PLAN G5.4): the same answers in-process and over RPC (datetimes and
timedeltas cross as themselves), the five blocks the bff used to compose (disconnect, playlists, cancel / move, refresh),
a services.* error caught by the bff's `except PublishError`, a `client=` refused, publish reaching edge over RPC, and
the tokens never read from — nor written to — this machine's .env under tests. No request leaves the machine."""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import pytest

from libs.common import ports, rpc
from libs.contracts import channels as chan_contract
from libs.contracts import publishing
from libs.contracts.ports.edge import EdgePort
from libs.contracts.ports.publish import PublishPort
from services.edge.port import EdgeAdapter
from services.edge.supervisor import Supervisor
from services.publish import http, tokens, youtube
from services.publish.port import PublishAdapter
from publish_child import fake_client  # noqa: E402  (tests/publish/publish_child.py)

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes (macOS / WSL2)")
CHILD = Path(__file__).with_name("publish_child.py")
NOW = dt.datetime(2026, 12, 2, 9, 30, tzinfo=dt.timezone(dt.timedelta(hours=7)))


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "data" / "0001").mkdir(parents=True)
    envf = tmp_path / "test.env"
    envf.write_text(f"{tokens.TOKEN_KEY['youtube']}=fake-refresh-token-1234\n"
                    "YOUTUBE_CLIENT_ID=fake-client-id\nYOUTUBE_CLIENT_SECRET=fake-client-secret\n", encoding="utf-8")
    fail = tmp_path / "fail-playlists"
    monkeypatch.setattr(tokens, "env_file", lambda: envf)
    monkeypatch.setattr(http, "client", fake_client)
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    ports.edge().public_url_save("https://pub.example.test")
    monkeypatch.setenv(rpc.REMOTE_ENV, "edge")                 # the child asks edge over RPC (ADR-0025 §2)
    monkeypatch.setattr(ports, "_made", {})
    sup = Supervisor(["publish"], log=lambda job, msg: None,
                     command=lambda name, port: [sys.executable, str(CHILD), "--port", str(port), "--env-file", str(envf),
                                                 "--channels", str(chan_contract.DIR), "--config", str(chan_contract.CONFIG),
                                                 "--fail", str(fail)])
    sup.host("edge", EdgeAdapter(), EdgePort)                  # this test process plays the gateway
    assert sup.start() == []
    yield rpc.remote_adapter("publish", PublishPort), envf, fail
    sup.stop()


def _outcome(fn, *a, **kw):
    try:
        return "ok", fn(*a, **kw)
    except Exception as exc:
        return type(exc).__name__, str(exc)


def test_publish_contract_in_process_and_over_rpc_are_the_same(world):
    remote, _, _ = world
    local = PublishAdapter()
    calls = [
        ("parse_platforms", ("youtube,tiktok",), {}), ("parse_platforms", (None,), {}),
        ("parse_at", ("2026-12-02 09:00",), {}), ("parse_at", ("không phải ngày",), {}),
        ("youtube_day", (), {"now": NOW}),
        ("schedule_due", (), {"now": NOW}), ("schedule_cut", (), {"now": NOW}),
        ("schedule_to_refresh", (), {"now": NOW}), ("schedule_thumbnails_due", (), {"now": NOW}),
        ("config", (), {}), ("connect_overview", (), {}), ("state_accounts", (), {}),
        ("tokens_token", ("youtube",), {}), ("tokens_token", ("tiktok",), {}),
        ("connect_redirect_uri", ("facebook", 8080), {}), ("connect_redirect_uri", ("tiktok",), {}),
        ("record_load", ("0001",), {}),
        ("youtube_playlists", ("",), {}),
        ("refresh_all", ("0001", 5.0), {}),
        ("cancel_now", ("0001", "p00000001"), {}),
        ("reschedule_now", ("0001", "p00000001", "2026-12-03 10:00"), {}),
    ]
    for name, a, kw in calls:
        want = _outcome(getattr(local, name), *a, **kw)
        assert _outcome(getattr(remote, name), *a, **kw) == want, name
    assert isinstance(remote.parse_at("2026-12-02 09:00"), dt.datetime)
    assert remote.connect_redirect_uri("tiktok").startswith("https://pub.example.test/")     # edge, over RPC
    assert remote.youtube_playlists("")["connected"] is True


def test_a_services_error_is_caught_as_publish_error_by_the_bff(world):
    remote, _, fail = world
    fail.write_text("x")
    with pytest.raises(publishing.PublishError) as e:
        remote.youtube_playlists("")
    assert str(e.value) == "YouTube 500: backendError" and e.value.status == 500
    assert e.value.remote_type == "services.publish.http.PublishHTTPError"


def test_disconnect_revokes_and_empties_the_token_in_the_services_file(world):
    remote, envf, _ = world
    assert remote.disconnect("youtube", "") is True
    assert f"{tokens.TOKEN_KEY['youtube']}=\n" in envf.read_text(encoding="utf-8")
    assert remote.tokens_token("youtube") is None and PublishAdapter().tokens_token("youtube") is None


def test_a_client_argument_never_crosses_rpc(world):
    remote, _, _ = world
    with pytest.raises(TypeError, match="RPC cannot send"):
        remote.run_refresh("0001", "p00000001", client=fake_client())


def test_this_machines_env_is_never_read_nor_written_under_tests(monkeypatch):
    from libs.platform import PROJECT_ROOT
    monkeypatch.setattr(tokens, "env_file", lambda: PROJECT_ROOT / ".env")      # the default
    assert tokens._dotenv() == {} and tokens.token("youtube") is None
    with pytest.raises(RuntimeError, match="DUTI_DOTENV=0"):
        tokens.save_token("youtube", "x")


def test_the_port_no_longer_hands_out_publish_objects():
    names = set(rpc.public_methods(PublishPort))
    assert not names & {"http_client", "http_interactive", "publisher", "tokens_using"}
    assert {"disconnect", "youtube_playlists", "cancel_now", "reschedule_now", "refresh_all"} <= names
    assert youtube.playlists                                      # still publish's own
