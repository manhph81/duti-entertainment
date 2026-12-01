"""libs/common/rpc.py (ADR-0024): values, errors, token, the client adapter and the port table — in this process
(the server through starlette's TestClient). The real child processes: tests/catalog/test_rpc_process.py."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from libs.common import ports, rpc
from libs.contracts.music_library import Suggestion
from libs.contracts.ports.catalog import CatalogPort

TOKEN = "t0k3n"


def test_values_cross_as_themselves():
    v = {"p": Path("a/b.wav"), "s": {"x", "y"}, "t": (1, 2.5, None), "n": [{"k": Path("c")}], 3: "int key",
         "sg": Suggestion(Path("m.mp3"), 120.0, 3.0, 64.0, "to, đều"), "inf": float("inf"), "b": bytes(range(256))}
    back = rpc.decode(rpc.encode(v))
    assert back == v and isinstance(back["p"], Path) and isinstance(back["sg"], Suggestion)
    assert back["sg"].label() == v["sg"].label()
    assert rpc.decode(rpc.encode({"$path": "not a path"})) == {"$path": "not a path"}     # a "$" key stays data


def test_only_dataclasses_of_libs_cross():
    from dataclasses import dataclass

    @dataclass
    class Local:
        x: int
    with pytest.raises(TypeError):
        rpc.encode(Local(1))
    with pytest.raises(TypeError):
        rpc.decode({"$type": "services.catalog.port:CatalogAdapter", "fields": {}})
    with pytest.raises(TypeError):
        rpc.encode(object())


class Fake:
    """A CatalogPort whose answers / errors the tests choose."""
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        if name.startswith("_") or name not in rpc.public_methods(CatalogPort):
            raise AttributeError(name)

        def f(*a, **kw):
            self.calls.append((name, a, kw))
            return self.answer(name, *a, **kw)
        return f

    def answer(self, name, *a, **kw):
        if name == "channel_set_default":
            raise ValueError(f"Kênh {a or kw} chưa có hồ sơ hoặc còn là nháp")
        if name == "music_preview":
            raise SystemExit("ffmpeg not found")
        if name == "music_needed_length":
            raise subprocess.CalledProcessError(1, ["ffprobe", "x"])
        if name == "learnings_entries":
            class Odd(Exception):        # a class the caller cannot import
                pass
            raise Odd("lạ")
        if name == "music_suggest":
            return Suggestion(kw["src"], 90.0, 4.0, 40.0, "ổn")
        return {"name": name, "a": a, "kw": kw}


@pytest.fixture
def remote(monkeypatch):
    monkeypatch.setenv(rpc.TOKEN_ENV, TOKEN)
    fake = Fake()
    app = rpc.make_app("catalog", fake, CatalogPort, store=lambda: {"channels": Path("/x")})
    client = TestClient(app)
    monkeypatch.setenv(rpc.url_env("catalog"), "http://testserver")
    adapter = rpc.remote_adapter("catalog", CatalogPort)
    adapter._client = client
    return adapter, fake, client


def test_remote_adapter_has_the_protocol_with_the_same_parameters():
    a = rpc.remote_adapter("catalog", CatalogPort)
    assert isinstance(a, CatalogPort)
    want, got = rpc.public_methods(CatalogPort), rpc.public_methods(type(a))
    assert set(want) == set(got)
    for name, sig in want.items():
        assert list(sig.parameters) == list(got[name].parameters), name


def test_calls_go_by_name_with_defaults_left_to_the_service(remote):
    adapter, fake, _ = remote
    out = adapter.channel_caption_issues("0003", {"tiktok": {"#a", "#b"}})
    assert out == {"name": "channel_caption_issues", "a": (), "kw": {"job": "0003", "tagsets": {"tiktok": {"#a", "#b"}}}}
    assert fake.calls[-1] == ("channel_caption_issues", (), {"job": "0003", "tagsets": {"tiktok": {"#a", "#b"}}})
    sg = adapter.music_suggest("0003", Path("lib/a.mp3"))
    assert isinstance(sg, Suggestion) and sg.src == Path("lib/a.mp3") and sg.label() == "0:04 → 0:44 (40s)"
    with pytest.raises(TypeError):
        adapter.channel_prompt_block("0003")                        # missing argument: refused before any HTTP


def test_errors_come_back_as_the_same_class_and_text(remote):
    adapter, _, _ = remote
    with pytest.raises(ValueError, match="chưa có hồ sơ"):
        adapter.channel_set_default("x")
    with pytest.raises(SystemExit, match="ffmpeg not found"):
        adapter.music_preview(Path("a"), 0.0, Path("b"))
    with pytest.raises(subprocess.CalledProcessError) as e:
        adapter.music_needed_length("0003")
    assert e.value.returncode == 1 and e.value.cmd == ["ffprobe", "x"]
    with pytest.raises(rpc.RemoteError, match="lạ"):
        adapter.learnings_entries()


def test_token_is_required_on_every_route(remote, monkeypatch):
    adapter, fake, client = remote
    assert client.get("/healthz").status_code == 401
    assert client.get("/healthz", headers={rpc.HEADER: "wrong"}).status_code == 401
    h = client.get("/healthz", headers={rpc.HEADER: TOKEN}).json()
    assert h["ok"] is True and h["service"] == "catalog" and h["store"] == {"channels": {"$path": "/x"}}
    assert client.post("/rpc/learnings_path", json={"args": {}}).status_code == 401
    assert client.post("/rpc/nope", json={"args": {}}, headers={rpc.HEADER: TOKEN}).status_code == 404
    n = len(fake.calls)
    monkeypatch.setenv(rpc.TOKEN_ENV, "wrong")
    with pytest.raises(rpc.ServiceUnavailable, match="401"):
        adapter.learnings_path()
    assert len(fake.calls) == n                                     # nothing ran


def test_a_service_never_starts_without_a_token(monkeypatch):
    monkeypatch.delenv(rpc.TOKEN_ENV, raising=False)
    with pytest.raises(SystemExit):
        rpc.make_app("catalog", Fake(), CatalogPort)


def test_no_answer_is_service_unavailable_never_in_process(monkeypatch):
    monkeypatch.setenv(rpc.TOKEN_ENV, TOKEN)
    monkeypatch.setenv(rpc.url_env("catalog"), "http://127.0.0.1:1")          # nothing listens there
    a = rpc.remote_adapter("catalog", CatalogPort)
    with pytest.raises(rpc.ServiceUnavailable, match="catalog"):
        a.learnings_path()
    monkeypatch.delenv(rpc.url_env("catalog"))
    with pytest.raises(rpc.ServiceUnavailable, match="DUTI_SVC_CATALOG_URL"):
        a.learnings_path()


def test_service_unavailable_crosses_rpc_as_itself():
    """qa → catalog down: what qa answers its caller is the same error, the same text (not "Service Service …")."""
    exc = rpc.ServiceUnavailable("catalog", "ConnectError: refused")
    with pytest.raises(rpc.ServiceUnavailable) as e:
        rpc._raise("qa", rpc._error(exc))
    assert str(e.value) == str(exc) == "Service catalog không trả lời: ConnectError: refused" and e.value.svc == "catalog"


def test_a_libs_error_with_its_own_constructor_crosses_as_itself():
    """CapabilityDisabled(capability, reason) keeps only (reason,) in .args: it came back as a plain RuntimeError, so
    `except CapabilityDisabled` on the caller's side missed it."""
    from libs.platform.capabilities import CapabilityDisabled
    exc = CapabilityDisabled("ai.local", "Tắt ở hosted")
    with pytest.raises(CapabilityDisabled) as e:
        rpc._raise("creative", rpc._error(exc))
    assert str(e.value) == "Tắt ở hosted"
    assert (e.value.capability, e.value.reason, e.value.code) == ("ai.local", "Tắt ở hosted", "feature_disabled")


def test_an_error_whose_attribute_cannot_cross_is_never_half_built(monkeypatch):
    """Made without __init__ only when every attribute came back: an attribute RPC cannot send (here an object) would
    be missing on the caller's side → the nearest base class instead, with the attributes that did come back."""
    from libs.platform import capabilities
    exc = capabilities.CapabilityDisabled("ai.local", "Tắt")
    exc.ctx = object()
    err = rpc._error(exc)
    assert err["lost"] == ["ctx"]
    with pytest.raises(RuntimeError) as e:
        rpc._raise("creative", err)
    assert type(e.value) is RuntimeError and e.value.capability == "ai.local" and not hasattr(e.value, "ctx")
    assert e.value.remote_type == "libs.platform.capabilities.CapabilityDisabled"


def test_port_table_is_remote_only_under_the_gateway(monkeypatch):
    from services.catalog.port import CatalogAdapter
    monkeypatch.setattr(ports, "_made", {})
    assert isinstance(ports.catalog(), CatalogAdapter)                         # conftest: nothing remote
    monkeypatch.setenv(rpc.REMOTE_ENV, "catalog")
    assert isinstance(ports.catalog(), CatalogAdapter)                         # listed, but no gateway started it
    monkeypatch.setenv(rpc.url_env("catalog"), "http://127.0.0.1:1")
    assert isinstance(ports.catalog(), rpc.RemoteAdapter) and ports.catalog() is ports.catalog()
    monkeypatch.setenv(rpc.SELF_ENV, "catalog")                                # inside catalog's own process
    assert isinstance(ports.catalog(), CatalogAdapter)
    monkeypatch.setenv(rpc.REMOTE_ENV, " qa , catalog ")
    monkeypatch.delenv(rpc.SELF_ENV)
    assert rpc.remote_services() == {"qa", "catalog"}


def test_shipped_config_lists_known_services_with_timeouts():
    cfg = rpc.CONFIG.read_text(encoding="utf-8")
    import yaml
    data = yaml.safe_load(cfg)
    assert set(data["remote"]) <= set(ports.ADAPTERS)
    assert rpc.timeout_s("catalog", "music_suggest") >= 60 and rpc.timeout_s("catalog", "channel_prompt_block") == 30
    assert set(ports.PROTOCOLS) == set(ports.ADAPTERS)
