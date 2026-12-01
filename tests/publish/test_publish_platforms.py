"""PB3 Facebook · PB4 TikTok · PB5 kết nối qua gateway, API, tác vụ "publish". Facebook / TikTok giả (MockTransport)."""

import json
import time
from types import SimpleNamespace
from urllib.parse import parse_qs

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import services.orchestrator.tasks as T
from services.bff import api
from services.notify import line_api
from services.orchestrator.runner import Runner
from services.orchestrator.store import Store
from services.publish import connect, facebook, http, oauth, preflight, record, run, state, tiktok, tokens
from tests.publish.test_publish import ALL_KEYS, _write_release

SIZE = 12_000_000                    # TikTok: 1 chunk of 10 MiB + the rest in the last one (≥ 5 MB → chunked)
GRAPH = "https://graph.facebook.com/v26.0"


@pytest.fixture
def pub(tmp_path, monkeypatch):
    for k in ALL_KEYS + ["NGROK_DOMAIN"]:
        monkeypatch.delenv(k, raising=False)
    envf = tmp_path / ".env"
    envf.write_text("FACEBOOK_APP_ID=111\nFACEBOOK_APP_SECRET=fbsecret999\nFACEBOOK_PAGE_ID=555\n"
                    "TIKTOK_CLIENT_KEY=ttkey123\nTIKTOK_CLIENT_SECRET=ttsecret999\nNGROK_DOMAIN=abc.ngrok-free.app\n"
                    "YOUTUBE_CLIENT_ID=cid\nYOUTUBE_CLIENT_SECRET=ytsecret999\n", encoding="utf-8")
    monkeypatch.setattr(tokens, "env_file", lambda: envf)
    monkeypatch.setattr("services.edge.public_url.get_secret", lambda k: tokens._get(k))   # NGROK_DOMAIN still read (old .env)
    data = tmp_path / "data"
    monkeypatch.setenv("STUDIO_DATA_DIR", str(data))
    job = data / "0042"
    _write_release(job)
    (job / "final.mp4").write_bytes(b"v" * SIZE)
    (job / "release.json").write_text(json.dumps({"current": 1, "releases": [{"v": 1, "at": "x", "by": "", "note": ""}],
                                                  "draft": None}))
    monkeypatch.setattr(http, "_sleep", lambda s: None)
    return envf


def _form(req):
    return {k: v[0] for k, v in parse_qs(req.content.decode()).items()}


class FakeMeta:
    def __init__(self, fail_upload=False, pages=None, page="555", token="EAApage777"):
        self.fail_upload, self.page, self.token = fail_upload, page, token
        self.pages = pages if pages is not None else [{"id": page, "name": "Trang Thử", "access_token": token}]
        self.uploaded = 0
        self.finished = None
        self.calls = []

    def __call__(self, req):
        url, q = str(req.url), dict(req.url.params)
        self.calls.append(f"{req.method} {req.url.path}")
        if req.url.path.endswith("/oauth/access_token"):
            if q.get("grant_type") == "fb_exchange_token":
                assert q["fb_exchange_token"] == "EAAshort"
                return httpx.Response(200, json={"access_token": "EAAlong"})
            assert q["code"] == "the-code" and q["redirect_uri"].startswith("http://localhost:")
            return httpx.Response(200, json={"access_token": "EAAshort"})
        if req.url.path.endswith("/me/accounts"):
            return httpx.Response(200, json={"data": self.pages})
        if url == f"{GRAPH}/{self.page}/video_reels":
            f = _form(req)
            assert f["access_token"] == self.token
            if f["upload_phase"] == "start":
                return httpx.Response(200, json={"video_id": "v900", "upload_url": "https://rupload.facebook.com/x"})
            self.finished = f
            return httpx.Response(200, json={"success": True})
        if url.startswith("https://rupload.facebook.com/video-upload/"):
            assert req.headers["Authorization"] == f"OAuth {self.token}"
            if self.fail_upload:
                raise httpx.ConnectError("down")
            assert int(req.headers["offset"]) == self.uploaded and int(req.headers["file_size"]) == SIZE
            self.uploaded += len(req.content)
            return httpx.Response(200, json={"success": True})
        if req.url.path.endswith("/v900"):
            return httpx.Response(200, json={"permalink_url": "/reel/v900", "status": {
                "video_status": "ready", "uploading_phase": {"status": "complete" if self.uploaded == SIZE else "in_progress",
                                                             "bytes_transferred": self.uploaded},
                "processing_phase": {"status": "complete"}, "publishing_phase": {"status": "complete", "publish_status": "published"}}})
        raise AssertionError(f"unexpected {req.method} {url}")


class FakeTikTok:
    def __init__(self, scope="user.info.basic,video.upload", status="SEND_TO_USER_INBOX", fail_chunk=None):
        self.scope, self.status, self.fail_chunk = scope, status, fail_chunk
        self.chunks, self.inits, self.ranges = 0, 0, []

    def __call__(self, req):
        url = str(req.url)
        if url == tiktok.TOKEN_URL:
            f = _form(req)
            assert f["client_key"] == "ttkey123"
            if f["grant_type"] == "authorization_code":
                assert f["redirect_uri"] == "https://abc.ngrok-free.app/publish/oauth/tiktok/callback"
                return httpx.Response(200, json={"access_token": "act.1", "refresh_token": "rft.1", "open_id": "o1",
                                                 "scope": self.scope})
            return httpx.Response(200, json={"access_token": "act.2", "refresh_token": "rft.2", "open_id": "o1"})
        if url.startswith(f"{tiktok.API}/user/info/"):
            return httpx.Response(200, json={"data": {"user": {"display_name": "Kênh TikTok"}}, "error": {"code": "ok"}})
        if url == f"{tiktok.API}/post/publish/inbox/video/init/":
            assert req.headers["Authorization"] == "Bearer act.2"
            src = json.loads(req.content)["source_info"]
            assert src["source"] == "FILE_UPLOAD" and src["video_size"] == SIZE
            self.inits += 1
            return httpx.Response(200, json={"data": {"publish_id": f"pub{self.inits}", "upload_url": f"https://up.tt/{self.inits}"},
                                             "error": {"code": "ok"}})
        if url.startswith("https://up.tt/"):
            if self.fail_chunk is not None and self.chunks >= self.fail_chunk:
                raise httpx.ConnectError("down")
            self.ranges.append(req.headers["Content-Range"])
            self.chunks += 1
            return httpx.Response(201)
        if url == f"{tiktok.API}/post/publish/status/fetch/":
            return httpx.Response(200, json={"data": {"status": self.status}, "error": {"code": "ok"}})
        if url == tiktok.REVOKE_URL:
            return httpx.Response(200, json={})
        raise AssertionError(f"unexpected {req.method} {url}")


def _c(fake):
    return http.client(httpx.MockTransport(fake))


# ── Facebook ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_facebook_connect_keeps_the_page_token(pub):
    with _c(FakeMeta()) as c:
        acc = facebook.finish_connect(c, "the-code", connect.redirect_uri("facebook", 8080))
    assert acc == {"id": "555", "name": "Trang Thử"} and tokens.token("facebook") == "EAApage777"


def test_facebook_connect_without_the_page_is_refused(pub):
    with _c(FakeMeta(pages=[{"id": "9", "name": "Trang khác", "access_token": "x"}])) as c, \
            pytest.raises(oauth.OAuthError, match="Trang khác"):
        facebook.finish_connect(c, "the-code", connect.redirect_uri("facebook", 8080))
    assert tokens.token("facebook") is None


def test_facebook_reel_start_upload_finish(pub):
    tokens.save_token("facebook", "EAApage777")
    fake = FakeMeta()
    with _c(fake) as c:
        post = run.post("0042", "facebook", caption=2, client=c)
    assert fake.uploaded == SIZE and fake.finished["video_state"] == "PUBLISHED"
    assert fake.finished["description"].startswith("Reels hai.")
    assert post["state"] == "published" and post["url"] == "https://www.facebook.com/reel/v900"


def test_facebook_interrupted_then_resumed(pub):
    tokens.save_token("facebook", "EAApage777")
    fake = FakeMeta(fail_upload=True)
    with _c(fake) as c, pytest.raises(http.PublishHTTPError):
        run.post("0042", "facebook", client=c)
    [p] = record.load("0042")["posts"]
    assert p["state"] == "uploading" and p["upload"]["session"] == "v900"
    fake.fail_upload = False
    with _c(fake) as c:
        post = run.post("0042", "facebook", client=c)
    assert post["id"] == p["id"] and fake.calls.count("POST /v26.0/555/video_reels") == 2   # 1 start + 1 finish


def test_facebook_expired_token_asks_to_reconnect(pub):
    tokens.save_token("facebook", "EAAold")

    def gone(_req):
        return httpx.Response(400, json={"error": {"message": "Error validating access token", "code": 190}})

    with _c(gone) as c, pytest.raises(oauth.NeedsReconnect):
        run.post("0042", "facebook", client=c)
    assert record.load("0042")["posts"][0]["state"] == "failed"


def test_facebook_schedule_sends_unix_time(pub):
    import datetime as dt
    tokens.save_token("facebook", "EAApage777")
    at = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5)).replace(microsecond=0)
    fake = FakeMeta()
    with _c(fake) as c:
        run.post("0042", "facebook", at=at.isoformat(), client=c)
    assert fake.finished["video_state"] == "SCHEDULED" and int(fake.finished["scheduled_publish_time"]) == int(at.timestamp())


GRAPH_VIDEO = "https://graph-video.facebook.com/v26.0"
FB_CHUNK = 5_000_000                 # Facebook decides the chunks: 5 MB + 5 MB + 2 MB of SIZE


def _parts(req) -> dict:
    """multipart/form-data body → {name: bytes}."""
    boundary = req.headers["content-type"].split("boundary=")[1].encode()
    out = {}
    for part in req.content.split(b"--" + boundary)[1:-1]:
        head, _, body = part.partition(b"\r\n\r\n")
        name = head.split(b'name="')[1].split(b'"')[0].decode()
        out[name] = body[:-2]                                       # the \r\n before the next boundary
    return out


class FakeMetaVideo(FakeMeta):
    """A Page video (/{page}/videos on graph-video): start → transfer chunks → finish."""

    def __init__(self, fail_transfer_at=None, **kw):
        super().__init__(**kw)
        self.fail_transfer_at, self.starts, self.transfers, self.got = fail_transfer_at, 0, 0, b""

    def __call__(self, req):
        if str(req.url) != f"{GRAPH_VIDEO}/{self.page}/videos":
            return super().__call__(req)
        self.calls.append(f"{req.method} {req.url.path}")
        f = _form(req) if "multipart" not in req.headers["content-type"] else \
            {k: v.decode() if k != "video_file_chunk" else v for k, v in _parts(req).items()}
        assert f["access_token"] == self.token
        if f["upload_phase"] == "start":
            assert int(f["file_size"]) == SIZE
            self.starts += 1
            self.got = b""
            return httpx.Response(200, json={"video_id": "v900", "upload_session_id": f"sess{self.starts}",
                                             "start_offset": "0", "end_offset": str(FB_CHUNK)})
        if f["upload_phase"] == "transfer":
            if self.fail_transfer_at is not None and self.transfers >= self.fail_transfer_at:
                raise httpx.ConnectError("down")
            assert f["upload_session_id"] == f"sess{self.starts}" and int(f["start_offset"]) == len(self.got)
            self.got += f["video_file_chunk"]
            self.transfers += 1
            self.uploaded = len(self.got)
            nxt = min(len(self.got) + FB_CHUNK, SIZE)
            return httpx.Response(200, json={"start_offset": str(len(self.got)), "end_offset": str(nxt)})
        assert f["upload_phase"] == "finish" and f["upload_session_id"] == f"sess{self.starts}"
        self.finished = f
        return httpx.Response(200, json={"success": True})


def _long(pub_env, seconds=600.0):
    job = pub_env.parent / "data" / "0042"
    rep = json.loads((job / "render_report.json").read_text())
    rep["duration_s"] = seconds
    (job / "render_report.json").write_text(json.dumps(rep))


def test_facebook_long_story_is_a_page_video_not_a_reel(pub):
    """ADR-0050: > 3 minutes → /{page}/videos resumable (start → transfer → finish), never video_reels / rupload."""
    tokens.save_token("facebook", "EAApage777")
    _long(pub)
    fake = FakeMetaVideo()
    with _c(fake) as c:
        post = run.post("0042", "facebook", caption=2, client=c)
    assert fake.starts == 1 and fake.transfers == 3 and fake.got == b"v" * SIZE
    assert not any("video_reels" in x or "video-upload" in x for x in fake.calls)
    assert fake.finished["published"] == "true" and fake.finished["title"] == "Reels hai."
    assert fake.finished["description"].startswith("Reels hai.") and "scheduled_publish_time" not in fake.finished
    assert post["remote_id"] == "v900" and post["state"] == "published"
    assert post["upload"] == {"session": None, "offset": SIZE, "size": SIZE}


def test_facebook_long_story_resumes_where_it_stopped(pub):
    tokens.save_token("facebook", "EAApage777")
    _long(pub)
    fake = FakeMetaVideo(fail_transfer_at=1)
    with _c(fake) as c, pytest.raises(http.PublishHTTPError):
        run.post("0042", "facebook", client=c)
    [p] = record.load("0042")["posts"]
    assert p["state"] == "uploading" and p["upload"] == {"session": f"v900:sess1:{2 * FB_CHUNK}", "offset": FB_CHUNK,
                                                         "size": SIZE}
    fake.fail_transfer_at = None
    with _c(fake) as c:
        post = run.post("0042", "facebook", client=c)
    assert post["id"] == p["id"] and fake.starts == 1 and fake.got == b"v" * SIZE     # no new session, no byte twice


def test_facebook_long_story_schedule(pub):
    import datetime as dt
    tokens.save_token("facebook", "EAApage777")
    _long(pub, 700.0)
    at = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5)).replace(microsecond=0)
    fake = FakeMetaVideo()
    with _c(fake) as c:
        post = run.post("0042", "facebook", at=at.isoformat(), client=c)
    assert fake.finished["published"] == "false" and int(fake.finished["scheduled_publish_time"]) == int(at.timestamp())
    assert post["publish_at"]


def test_facebook_reel_path_unchanged_up_to_90s(pub):
    tokens.save_token("facebook", "EAApage777")
    _long(pub, 90.0)
    fake = FakeMeta()
    with _c(fake) as c:
        post = run.post("0042", "facebook", client=c)
    assert fake.uploaded == SIZE and post["url"] == "https://www.facebook.com/reel/v900"
    assert not any("/videos" in x for x in fake.calls)


# ── TikTok ───────────────────────────────────────────────────────────────────────────────────────────────────────
def test_tiktok_connect_needs_upload_scope(pub):
    uri = connect.redirect_uri("tiktok")
    with _c(FakeTikTok(scope="user.info.basic")) as c, pytest.raises(oauth.OAuthError, match="video.upload"):
        tiktok.finish_connect(c, "the-code", uri)
    with _c(FakeTikTok()) as c:
        acc = tiktok.finish_connect(c, "the-code", uri)
    assert acc["name"] == "Kênh TikTok" and tokens.token("tiktok") == "rft.1"


def test_tiktok_inbox_upload_rotates_refresh_token(pub):
    tokens.save_token("tiktok", "rft.1")
    fake = FakeTikTok()
    with _c(fake) as c:
        post = run.post("0042", "tiktok", client=c)
    assert fake.ranges == [f"bytes 0-{SIZE - 1}/{SIZE}"]                       # 12 MB: the 10 MiB chunk takes the rest
    assert post["state"] == "inbox" and "hộp nháp" in post["note"] and post["remote_id"] == "pub1"
    assert tokens.token("tiktok") == "rft.2"


def test_tiktok_refresh_uses_the_token_another_process_rotated(pub):
    """Gateway (status) and a publish task refresh at about the same time: the second must use the token the first one
    got (TikTok rotates it; the old one → invalid_grant), not ask the person to connect again."""
    tokens.save_token("tiktok", "rft.1")
    used, other = [], {"rotates": True}

    def tt(req):
        f = _form(req)
        used.append(f["refresh_token"])
        if f["refresh_token"] == "rft.1":
            if other.pop("rotates", False):          # meanwhile another process rotated rft.1 → rft.2 and saved it
                tokens.save_token("tiktok", "rft.2")
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"access_token": "act.3", "refresh_token": "rft.3"})
    with _c(tt) as c:
        assert tiktok.access_token(c) == "act.3"
    assert used == ["rft.1", "rft.2"] and tokens.token("tiktok") == "rft.3"
    tokens.save_token("tiktok", "rft.1")                                             # nothing changed: really gone
    used.clear()
    with _c(tt) as c, pytest.raises(oauth.NeedsReconnect):
        tiktok.access_token(c)


def test_tiktok_refresh_waits_briefly_when_a_person_waits(pub, monkeypatch):
    """A publish task holds the refresh lock: the web UI (interactive) gives up after a short wait, with a message."""
    import fcntl
    import time
    from libs.platform.platform import data_dir
    tokens.save_token("tiktok", "rft.1")
    monkeypatch.setattr(http, "LOCK_WAIT_INTERACTIVE_S", 0.3)
    f = data_dir() / "_publish" / ".tiktok_refresh.lock"
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)                   # = the other process
        t0 = time.monotonic()
        with http.interactive(), _c(FakeTikTok()) as c, pytest.raises(oauth.OAuthError, match="tác vụ đăng bài"):
            tiktok.access_token(c)
        assert time.monotonic() - t0 < 2
    with http.interactive(), _c(FakeTikTok()) as c:      # free again
        assert tiktok.access_token(c) == "act.2"


def test_tiktok_resume_after_network_error(pub, monkeypatch):
    monkeypatch.setattr(tiktok, "CHUNK", 5 * tiktok.MiB)
    tokens.save_token("tiktok", "rft.1")
    fake = FakeTikTok(fail_chunk=1)
    big = tiktok.chunks(SIZE, 5 * tiktok.MiB)
    monkeypatch.setattr(tiktok, "chunks", lambda size, chunk=None: big)
    with _c(fake) as c, pytest.raises(http.PublishHTTPError):
        run.post("0042", "tiktok", client=c)
    [p] = record.load("0042")["posts"]
    assert p["state"] == "uploading" and p["upload"]["offset"] == 5 * tiktok.MiB
    fake.fail_chunk = None
    with _c(fake) as c:
        run.post("0042", "tiktok", client=c)
    assert fake.inits == 1 and fake.ranges[1].startswith(f"bytes {5 * tiktok.MiB}-")   # same upload, next chunk


def test_interrupted_upload_is_not_resumed_at_another_time(pub, monkeypatch):
    """An interrupted TikTok upload (posted "now") + the person now picks a time: continuing it would post NOW, not at
    that time → refused (preflight and run.post), nothing sent; the same choice as before continues it."""
    import datetime as dt
    from services.publish.draft import DraftError
    monkeypatch.setattr(tiktok, "CHUNK", 5 * tiktok.MiB)
    big = tiktok.chunks(SIZE, 5 * tiktok.MiB)
    monkeypatch.setattr(tiktok, "chunks", lambda size, chunk=None: big)
    tokens.save_token("tiktok", "rft.1")
    fake = FakeTikTok(fail_chunk=1)
    with _c(fake) as c, pytest.raises(http.PublishHTTPError):
        run.post("0042", "tiktok", client=c)
    at = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)).replace(microsecond=0).isoformat()
    res = preflight.check("0042", ["tiktok"], at=at, confirmed=True)
    assert not res["ok"] and any("Còn lần tải dở" in b for b in res["posts"]["tiktok"]["blocks"])
    sent = fake.chunks
    with _c(fake) as c, pytest.raises(DraftError, match="Còn lần tải dở"):
        run.post("0042", "tiktok", at=at, client=c)
    assert fake.chunks == sent and record.load("0042")["posts"][0]["state"] == "uploading"
    assert preflight.check("0042", ["tiktok"], confirmed=True)["posts"]["tiktok"]["ok"]       # same as before: resume


def test_tiktok_api_error_in_a_200_is_an_error(pub):
    tokens.save_token("tiktok", "rft.1")

    def handler(req):
        if str(req.url).endswith("/inbox/video/init/"):
            return httpx.Response(200, json={"data": {}, "error": {"code": "spam_risk_too_many_posts", "message": "x"}})
        return FakeTikTok()(req)

    with _c(handler) as c, pytest.raises(http.PublishHTTPError):
        run.post("0042", "tiktok", client=c)
    assert "giới hạn số bài" in record.load("0042")["posts"][0]["error"]


# ── connect through the gateway (pending state) + callbacks ─────────────────────────────────────────────────────
def test_pending_state_is_single_use_and_expires(pub, monkeypatch):
    started = connect.start("facebook")
    q = dict(httpx.URL(started["url"]).params)
    assert q["redirect_uri"] == "http://localhost:8080/api/publish/oauth/facebook/callback"
    assert "pages_manage_posts" in q["scope"]
    monkeypatch.setattr(connect.http, "client", lambda transport=None: httpx.Client(transport=httpx.MockTransport(FakeMeta())))
    assert connect.finish("facebook", {"code": "the-code", "state": q["state"]})["name"] == "Trang Thử"
    assert connect.result("facebook")["ok"]
    with pytest.raises(oauth.OAuthError, match="hết hạn hoặc đã dùng"):
        connect.finish("facebook", {"code": "the-code", "state": q["state"]})      # used once
    assert connect.result("facebook")["ok"] is True                   # a stray / reused state writes nothing
    with pytest.raises(oauth.OAuthError):
        connect.finish("tiktok", {"code": "x", "state": "made-up"})                # the public URL, called by anyone
    assert connect.result("tiktok") is None
    s2 = dict(httpx.URL(connect.start("facebook")["url"]).params)["state"]
    t0 = time.time()
    monkeypatch.setattr(connect.time, "time", lambda: t0 + connect.TTL_S + 60)
    with pytest.raises(oauth.OAuthError):
        connect.finish("facebook", {"code": "c", "state": s2})                 # expired
    pend = (connect._file()).stat().st_mode & 0o777
    assert pend == 0o600


def test_callback_routes(pub, monkeypatch):
    app = FastAPI()
    app.include_router(api.publish_oauth_router())
    c = TestClient(app, base_url="http://localhost:8080")
    q = dict(httpx.URL(connect.start("facebook")["url"]).params)
    monkeypatch.setattr(connect.http, "client", lambda transport=None: httpx.Client(transport=httpx.MockTransport(FakeMeta())))
    assert c.get("/api/publish/oauth/facebook/callback", params={"code": "the-code", "state": q["state"]},
                 headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 404       # never through ngrok
    r = c.get("/api/publish/oauth/facebook/callback", params={"code": "the-code", "state": q["state"]})
    assert r.status_code == 200 and "Trang Thử" in r.text and "EAApage777" not in r.text
    bad = c.get("/publish/oauth/tiktok/callback", params={"code": "x", "state": "forged"},
                headers={"X-Forwarded-For": "1.2.3.4", "Host": "abc.ngrok-free.app"})
    assert bad.status_code == 400 and "hết hạn" in bad.text
    assert tokens.token("tiktok") is None


# ── API + task ───────────────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def client(pub, tmp_path):
    store = Store(tmp_path / "data" / "studio.db")
    runner = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    app = FastAPI()
    app.include_router(api.router(store, runner, token="tok"))
    c = TestClient(app, base_url="http://127.0.0.1:8080")
    assert c.get("/api/session").status_code == 200
    return c


def test_api_accounts_check_and_connect(client):
    tokens.save_token("facebook", "EAApage777")
    state.set_account("facebook", {"id": "555", "name": "Trang Thử"})
    acc = client.get("/api/publish/accounts").json()
    assert acc["platforms"]["facebook"]["account"]["name"] == "Trang Thử" and acc["tiktok_mode"] == "inbox"
    text = json.dumps(acc)
    for leak in ("EAApage777", "fbsecret999", "ttsecret999", "ytsecret999"):
        assert leak not in text
    r = client.post("/api/jobs/0042/post/check", json={"to": ["facebook"], "caption": 2, "confirmed": True}).json()
    assert r["posts"]["facebook"]["ok"] and r["posts"]["facebook"]["post"]["video"] == "final.mp4"
    assert r["defaults"]["platforms"] == ["youtube", "facebook", "tiktok"] and r["history"] == []
    assert "/" not in json.dumps(r["posts"]["facebook"]["requests"][1]["body"]).split("(")[0].strip('"')
    assert client.post("/api/jobs/0042/post/check", json={"to": ["myspace"]}).status_code == 400
    assert client.post("/api/jobs/9999/post/check", json={}).status_code == 404
    url = client.post("/api/publish/connect/tiktok").json()["url"]
    assert url.startswith(tiktok.AUTH_URL) and "video.upload" in url
    assert client.post("/api/publish/connect/nope").status_code == 404
    assert client.post("/api/publish/disconnect/facebook").json() == {"ok": True, "revoked": False, "channel": None}
    assert tokens.token("facebook") is None


def test_api_needs_token():
    app = FastAPI()
    app.include_router(api.router(SimpleNamespace(), None, token="tok"))
    c = TestClient(app, base_url="http://127.0.0.1:8080")
    assert c.get("/api/publish/accounts").status_code == 401
    assert c.post("/api/publish/connect/youtube").status_code == 401


def test_publish_task_argv(pub, tmp_path):
    b = lambda p: T.KINDS["publish"].build(p)                                   # noqa: E731
    with pytest.raises(T.TaskError, match="checklist"):
        b({"job": "0042", "to": "youtube"})
    s = b({"job": "0042", "to": "youtube,tiktok", "caption": 2, "confirmed": True, "privacy": {"youtube": "public"},
           "edits": {"tiktok": {"text": "Sửa; rm -rf /"}}, "at": "2026-12-01T19:00", "again": True})
    assert s.argv[:4] == ["./scripts/publish.sh", "post", "0042", "--to"] and s.argv[4] == "youtube,tiktok"
    assert "--yes" in s.argv and "--again" in s.argv and ["--privacy", "youtube=public"] == s.argv[s.argv.index("--privacy"):][:2]
    assert s.argv[s.argv.index("--at") + 1] == "2026-12-01T19:00:00+07:00"
    edit = s.argv[s.argv.index("--edit") + 1]
    assert json.loads(open(edit, encoding="utf-8").read()) == {"tiktok": {"text": "Sửa; rm -rf /"}}
    yt = b({"job": "0042", "to": "youtube,tiktok", "confirmed": True,
            "edits": {"youtube": {"thumbnail": "s02", "playlist_new": "Mới", "evil": "x"}, "tiktok": {"playlist_id": "PLx"}}})
    got = json.loads(open(yt.argv[yt.argv.index("--edit") + 1], encoding="utf-8").read())
    assert got == {"youtube": {"thumbnail": "s02", "playlist_new": "Mới"}}           # YouTube extras only, nothing else
    from pathlib import Path
    from services.publish import edits_dir
    from services.publish import publish as cli
    assert Path(edit).parent == edits_dir() and not (pub.parent / "data" / "0042" / "publish_edit.json").exists()
    assert cli._edits(Path(edit)) == {"tiktok": {"text": "Sửa; rm -rf /"}} and not Path(edit).exists()   # read once, gone
    assert not any("rm -rf" in a for a in s.argv)                                # text never on the command line
    assert s.job_id == "0042" and not s.gpu
    for bad in ({"privacy": {"youtube": "everyone"}}, {"caption": 9}, {"to": "myspace"}, {"at": "tomorrow"}):
        with pytest.raises(T.TaskError):
            b({"job": "0042", "to": "youtube", "confirmed": True, **bad})


def test_preflight_and_run_cover_all_three(pub):
    assert set(run.LIVE) == {"youtube", "facebook", "tiktok"}
    tokens.save_token("tiktok", "rft.1")
    res = preflight.check("0042", ["tiktok"], confirmed=True)
    assert res["ok"], res


# ── nguồn nhạc nền (file có sẵn) chặn đăng tới khi ghi ─────────────────────────────────────────────────────────
def test_music_licence_unblocks_and_is_kept_for_the_track(pub, tmp_path, monkeypatch):
    from services.qa import captions
    from services.media import music_licence
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "lofi_acestep-ai.wav").write_bytes(b"RIFF")
    (lib / "lofi_acestep-ai.txt").write_text("Nguồn: tự tạo bằng ACE-Step 1.5 turbo (AI)", encoding="utf-8")
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(lib))
    job = tmp_path / "data" / "0042"
    (job / "assets" / "music").mkdir(parents=True)
    (job / "assets" / "music" / "choice.json").write_text(json.dumps({"source": "file", "name": "lofi_acestep-ai.wav"}))
    md = (job / "captions.md").read_text(encoding="utf-8").replace(
        "- [ ] Nhạc nền: AI tạo bằng ACE-Step — không cần giấy phép.",
        "- [ ] Nhạc nền: nhạc có sẵn “lofi_acestep-ai.wav” — điền tác giả: ______ · giấy phép: ______ (chỉ đăng khi được phép dùng).")
    (job / "captions.md").write_text(md, encoding="utf-8")
    tokens.save_token("youtube", "1//rt")
    res = preflight.check("0042", ["youtube"], confirmed=True)
    assert not res["ok"] and res["music_licence"] == {"name": "lofi_acestep-ai.wav", "hint": "Nguồn: tự tạo bằng ACE-Step 1.5 turbo (AI)",
                                                      "suggest_ai": True}
    with pytest.raises(music_licence.LicenceError):
        music_licence.save("0042", {"kind": "licensed", "author": "", "licence": ""})
    out = music_licence.save("0042", {"kind": "ai", "tool": "ACE-Step 1.5"})
    assert out["patched"] == ["0042"] and "______" not in (job / "captions.md").read_text(encoding="utf-8")
    res = preflight.check("0042", ["youtube"], confirmed=True)
    assert res["ok"] and res["music_licence"] is None
    assert json.loads((lib / "lofi_acestep-ai.licence.json").read_text())["kind"] == "ai"     # next jobs: filled already
    (job / "assets" / "music" / "licence.json").unlink()
    line = captions.checklist_block("0042")
    assert "do AI tạo (ACE-Step 1.5)" in line and "______" not in line


def test_api_music_licence(client):
    assert client.put("/api/jobs/0042/music-licence", json={"kind": "ai", "tool": "ACE-Step"}).status_code == 409   # no file music
    assert client.put("/api/jobs/0042/music-licence", json={"kind": "stolen"}).status_code == 422
    assert client.put("/api/jobs/9999/music-licence", json={"kind": "ai"}).status_code == 404


# ── accounts per channel (docs/CHANNEL-PLAN.md P3) ───────────────────────────────────────────────────────────────
def test_a_channel_posts_with_its_own_facebook_page(pub, monkeypatch):
    """A channel connects its own Page (same app): its job posts there, the studio's account is untouched, the post
    keeps the account it was made with, disconnecting the channel falls back to the studio's account."""
    from services.catalog import channel
    f = channel.path("tre-em")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({k: v for k, v in channel.TEMPLATE.items() if k != "draft"}, ensure_ascii=False), encoding="utf-8")
    bf = pub.parent / "data" / "0042" / "brief.json"
    bf.write_text(json.dumps({"topic": "Bé ngủ trưa", "channel": "tre-em"}, ensure_ascii=False), encoding="utf-8")
    tokens.save_token("facebook", "EAApage777")
    state.set_account("facebook", {"id": "555", "name": "Trang Thử"})
    assert connect.account_for("0042", "facebook") == ""                       # no own account yet → the studio's
    started = connect.start("facebook", "tre-em", "66666")
    assert "FACEBOOK_PAGE_ID__TRE_EM=66666" in pub.read_text() and "FACEBOOK_PAGE_ID=555" in pub.read_text()
    q = dict(httpx.URL(started["url"]).params)
    kid = FakeMeta(pages=[{"id": "66666", "name": "Trang Kênh", "access_token": "EAAkid"}], page="66666", token="EAAkid")
    monkeypatch.setattr(connect.http, "client", lambda transport=None: httpx.Client(transport=httpx.MockTransport(kid)))
    acc = connect.finish("facebook", {"code": "the-code", "state": q["state"]})
    assert acc == {"id": "66666", "name": "Trang Kênh", "channel": "tre-em"} and connect.result("facebook", "tre-em")["ok"]
    assert tokens.token("facebook") == "EAApage777" and tokens.token("facebook", "tre-em") == "EAAkid"
    assert "FACEBOOK_PAGE_TOKEN__TRE_EM=EAAkid" in pub.read_text() and "EAAkid" in tokens.secrets()
    assert state.accounts()["facebook"]["name"] == "Trang Thử" and state.accounts("tre-em")["facebook"]["name"] == "Trang Kênh"
    assert connect.overview("tre-em")["facebook"]["page_id"] == "66666" and connect.result("facebook") is None
    assert connect.account_for("0042", "facebook") == "tre-em" and connect.account_for("0042", "tiktok") == ""
    assert preflight.check("0042", ["facebook"], confirmed=True)["posts"]["facebook"]["account"] == {"channel": "tre-em", "name": "Trang Kênh"}
    with _c(kid) as c:                                                        # /66666/video_reels with EAAkid
        post = run.post("0042", "facebook", client=c)
    assert post["account"] == {"channel": "tre-em", "name": "Trang Kênh"} and kid.uploaded == SIZE
    bf.write_text(json.dumps({"topic": "Bé ngủ trưa", "channel": "khac"}), encoding="utf-8")   # the job moves channel later
    g = channel.path("khac")
    g.parent.mkdir(parents=True, exist_ok=True)
    g.write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    assert connect.account_for("0042", "facebook") == ""
    monkeypatch.setattr(facebook, "refresh", lambda job, rec, c: {**rec, "seen": tokens.current()})
    assert run.refresh("0042", post["id"])["seen"] == "tre-em"                  # the post keeps its own account
    with tokens.using("tre-em"):
        facebook.disconnect(None)
    assert tokens.token("facebook", "tre-em") is None and tokens.token("facebook") == "EAApage777"
    assert "channels" not in json.loads((pub.parent / "data" / "_publish" / "accounts.json").read_text())


def test_account_slots_are_checked():
    assert tokens.key_of("YOUTUBE_REFRESH_TOKEN", "tre-em") == "YOUTUBE_REFRESH_TOKEN__TRE_EM"
    assert tokens.key_of("YOUTUBE_REFRESH_TOKEN", "") == "YOUTUBE_REFRESH_TOKEN"
    with pytest.raises(ValueError):
        tokens.check_slot("../x")
    with pytest.raises(ValueError):
        tokens.save_page("123456")                                             # the studio's Page: edited in .env only
    with tokens.using("tre-em"):
        assert tokens.current() == "tre-em"
        with pytest.raises(ValueError, match="dãy số"):
            tokens.save_page("abc")
    assert tokens.current() == ""


def test_api_channel_accounts(client, pub):
    from services.catalog import channel
    f = channel.path("tre-em")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(channel.TEMPLATE, ensure_ascii=False), encoding="utf-8")     # a draft can connect too
    tokens.save_token("facebook", "EAApage777")
    state.set_account("facebook", {"id": "555", "name": "Trang Thử"})
    with tokens.using("tre-em"):
        tokens.save_token("facebook", "EAAkid")
        state.set_account("facebook", {"id": "66666", "name": "Trang Kênh"})
    acc = client.get("/api/publish/accounts", params={"channel": "tre-em"}).json()
    assert acc["channel"] == "tre-em" and acc["platforms"]["facebook"]["account"]["name"] == "Trang Kênh"
    assert acc["studio"]["facebook"]["account"]["name"] == "Trang Thử" and not acc["platforms"]["tiktok"]["connected"]
    assert "EAAkid" not in json.dumps(acc) and "EAApage777" not in json.dumps(acc)
    assert client.get("/api/publish/accounts").json()["platforms"]["facebook"]["account"]["name"] == "Trang Thử"
    assert client.get("/api/publish/accounts", params={"channel": "nope"}).status_code == 404
    assert client.post("/api/publish/connect/youtube", json={"page_id": "66666"}).status_code == 400   # page: Facebook of a channel
    r = client.post("/api/publish/connect/facebook", json={"channel": "tre-em", "page_id": "77777"}).json()
    assert r["channel"] == "tre-em" and "facebook.com" in r["url"] and "FACEBOOK_PAGE_ID__TRE_EM=77777" in pub.read_text()
    assert client.post("/api/publish/connect/facebook", json={"channel": "nope"}).status_code == 404
    assert client.post("/api/publish/disconnect/facebook", params={"channel": "tre-em"}).json()["channel"] == "tre-em"
    assert tokens.token("facebook", "tre-em") is None and tokens.token("facebook") == "EAApage777"
