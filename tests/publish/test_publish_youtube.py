"""PB2 — YouTube: OAuth loopback, resumable upload (tải tiếp khi đứt), trạng thái, quota. Google giả (MockTransport)."""

import datetime as dt
import json
import threading

import httpx
import pytest

from services.publish import http, oauth, preflight, record, run, state, tokens, youtube
from services.publish import publish as cli
from tests.publish.test_publish import ALL_KEYS, _write_release

SIZE = 600_000                      # 3 chunks of 256 KiB (262144 + 262144 + 75712)


class FakeGoogle:
    def __init__(self, fail_after_chunks=None, refresh_ok=True, final_status=None):
        self.stored = 0
        self.chunks = 0
        self.sessions = 0
        self.fail_after_chunks = fail_after_chunks
        self.refresh_ok = refresh_ok
        self.final_status = final_status or {"uploadStatus": "processed", "privacyStatus": "private"}
        self.metadata = None
        self.requests = []
        self.gone = set()

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.requests.append(req)
        url = str(req.url)
        if url == youtube.TOKEN_URL:
            form = dict(x.split("=", 1) for x in req.content.decode().split("&"))
            if form["grant_type"] == "authorization_code":
                assert form["code_verifier"] and form["code"] == "the-code"
                return httpx.Response(200, json={"refresh_token": "1//rt-abcdef", "access_token": "ya29.first"})
            if not self.refresh_ok:
                return httpx.Response(400, json={"error": "invalid_grant", "error_description": "Token expired"})
            return httpx.Response(200, json={"access_token": "ya29.fresh", "expires_in": 3599})
        if url.startswith(f"{youtube.API}/channels"):
            return httpx.Response(200, json={"items": [{"id": "UC123", "snippet": {"title": "Kênh Thử"}}]})
        if url == youtube.UPLOAD_URL:
            assert req.headers["Authorization"] == "Bearer ya29.fresh"
            self.metadata = json.loads(req.content)
            self.sessions += 1
            self.stored = 0
            return httpx.Response(200, headers={"Location": f"https://upload.test/s{self.sessions}"})
        if url.startswith("https://upload.test/"):
            if url in self.gone:
                return httpx.Response(404)
            rng = req.headers["Content-Range"]
            if rng.startswith("bytes */"):
                return httpx.Response(308, headers={"Range": f"bytes=0-{self.stored - 1}"} if self.stored else {})
            if self.fail_after_chunks is not None and self.chunks >= self.fail_after_chunks:
                raise httpx.ConnectError("network down")
            start, end = map(int, rng.split()[1].split("/")[0].split("-"))
            assert start == self.stored and len(req.content) == end - start + 1
            self.stored = end + 1
            self.chunks += 1
            if self.stored == SIZE:
                return httpx.Response(201, json={"id": "vid123"})
            return httpx.Response(308, headers={"Range": f"bytes=0-{self.stored - 1}"})
        if url.startswith(f"{youtube.API}/videos"):
            return httpx.Response(200, json={"items": [{"id": "vid123", "status": self.final_status,
                                                        "processingDetails": {"processingStatus": "succeeded"}}]})
        if url == youtube.REVOKE_URL:
            return httpx.Response(200)
        raise AssertionError(f"unexpected {req.method} {url}")


@pytest.fixture
def yt(tmp_path, monkeypatch):
    for k in ALL_KEYS:
        monkeypatch.delenv(k, raising=False)
    envf = tmp_path / ".env"
    envf.write_text("YOUTUBE_CLIENT_ID=cid-123456.apps\nYOUTUBE_CLIENT_SECRET=GOCSPX-secret999\n"
                    "YOUTUBE_REFRESH_TOKEN=1//rt-abcdef\n", encoding="utf-8")
    monkeypatch.setattr(tokens, "env_file", lambda: envf)
    data = tmp_path / "data"
    monkeypatch.setenv("STUDIO_DATA_DIR", str(data))
    job = data / "0042"
    _write_release(job)
    (job / "final.mp4").write_bytes(bytes(range(256)) * (SIZE // 256) + b"x" * (SIZE % 256))
    (job / "release.json").write_text(json.dumps({"current": 1, "releases": [{"v": 1, "at": "x", "by": "", "note": ""}],
                                                  "draft": None}))
    monkeypatch.setattr(youtube, "CHUNK", 256 * 1024)
    monkeypatch.setattr(http, "_sleep", lambda s: None)
    return envf


def _client(fake):
    return http.client(httpx.MockTransport(fake))


def test_upload_in_chunks_then_processed(yt):
    fake = FakeGoogle()
    with _client(fake) as c:
        post = run.post("0042", "youtube", caption=2, privacy="public", client=c)
    assert fake.chunks == 3 and fake.sessions == 1
    assert fake.metadata["status"]["containsSyntheticMedia"] is True
    assert fake.metadata["snippet"]["title"] == "Tập trung chỉ còn 30% #Shorts"
    assert post["state"] == "published" and post["url"] == "https://www.youtube.com/shorts/vid123"
    assert post["upload"] == {"session": None, "offset": SIZE, "size": SIZE}
    # chose public, YouTube kept it private (unaudited project) → said, not hidden
    assert "chưa qua audit" in post["note"]
    assert state.quota_used() == 1600


def test_long_story_is_a_normal_video_not_a_short(yt, tmp_path):
    """ADR-0050: > 3 minutes → same resumable upload, no "#Shorts" anywhere, URL /watch?v= (not /shorts/)."""
    job = tmp_path / "data" / "0042"
    rep = json.loads((job / "render_report.json").read_text())
    rep["duration_s"] = 600.0
    (job / "render_report.json").write_text(json.dumps(rep))
    fake = FakeGoogle()
    with _client(fake) as c:
        post = run.post("0042", "youtube", caption=2, client=c)
    snip = fake.metadata["snippet"]
    assert snip["title"] == "Tập trung chỉ còn 30%" and "#shorts" not in snip["description"].lower()
    assert "shorts" not in [t.lower() for t in snip["tags"]] and "#giacngu" in snip["description"]
    assert fake.chunks == 3 and post["url"] == "https://www.youtube.com/watch?v=vid123"
    assert post["title"] == "Tập trung chỉ còn 30%"


def test_upload_401_again_and_again_stops(yt):
    """A 401 on a chunk → a new access token, then the chunk again — at most twice, never a loop."""
    fake = FakeGoogle()
    base = fake.__call__

    def always_401(req):
        if str(req.url).startswith("https://upload.test/") and not req.headers["Content-Range"].startswith("bytes */"):
            fake.requests.append(req)
            return httpx.Response(401, json={"error": {"code": 401}})
        return base(req)
    with _client(always_401) as c, pytest.raises(http.PublishHTTPError):
        run.post("0042", "youtube", client=c)
    tokens_asked = [r for r in fake.requests if str(r.url) == youtube.TOKEN_URL]
    assert len(tokens_asked) == 3                                                 # first + 2 renewals, then it stops


def test_interrupted_upload_continues_without_a_second_post(yt):
    fake = FakeGoogle(fail_after_chunks=1)
    with _client(fake) as c, pytest.raises(http.PublishHTTPError):
        run.post("0042", "youtube", client=c)
    [p] = record.load("0042")["posts"]
    assert p["state"] == "uploading" and p["upload"]["offset"] == 262144 and "tải tiếp" in p["error"]
    res = preflight.check("0042", ["youtube"], confirmed=True)
    assert res["ok"] and any("tải tiếp" in w for w in res["posts"]["youtube"]["warnings"])
    fake.fail_after_chunks = None
    with _client(fake) as c:
        post = run.post("0042", "youtube", client=c)
    assert post["id"] == p["id"] and len(record.load("0042")["posts"]) == 1
    assert fake.sessions == 1 and fake.chunks == 3                               # continued at byte 262144
    assert state.quota_used() == 1600                                            # one insert only


def test_expired_session_starts_a_new_one(yt):
    fake = FakeGoogle(fail_after_chunks=1)
    with _client(fake) as c, pytest.raises(http.PublishHTTPError):
        run.post("0042", "youtube", client=c)
    fake.gone.add("https://upload.test/s1")
    fake.fail_after_chunks = None
    with _client(fake) as c:
        post = run.post("0042", "youtube", client=c)
    assert fake.sessions == 2 and post["state"] == "published"


def test_revoked_token_fails_the_post_and_asks_to_reconnect(yt):
    with _client(FakeGoogle(refresh_ok=False)) as c, pytest.raises(youtube.NeedsReconnect):
        run.post("0042", "youtube", client=c)
    [p] = record.load("0042")["posts"]
    assert p["state"] == "failed" and "connect youtube" in p["error"]
    assert preflight.check("0042", ["youtube"], confirmed=True)["ok"]           # a failed post does not block


def test_quota_error_is_readable_and_blocks_next_time(yt, monkeypatch):
    def quota(req):
        if str(req.url) == youtube.UPLOAD_URL:
            return httpx.Response(403, json={"error": {"errors": [{"reason": "quotaExceeded"}]}})
        return FakeGoogle()(req)

    with _client(quota) as c, pytest.raises(http.PublishHTTPError):
        run.post("0042", "youtube", client=c)
    assert "Hết quota" in record.load("0042")["posts"][0]["error"]
    state.add_quota(9000)
    blocks = preflight.check("0042", ["youtube"], confirmed=True)["posts"]["youtube"]["blocks"]
    assert any("Hết quota YouTube hôm nay" in b for b in blocks)


def test_quota_day_is_pacific():
    utc = dt.timezone.utc
    assert state.youtube_day(dt.datetime(2026, 11, 25, 7, 59, tzinfo=utc)) == "2026-11-24"
    assert state.youtube_day(dt.datetime(2026, 11, 25, 8, 1, tzinfo=utc)) == "2026-11-25"


def test_scheduled_upload_stays_scheduled(yt):
    at = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)).replace(microsecond=0).isoformat()
    fake = FakeGoogle(final_status={"uploadStatus": "processed", "privacyStatus": "private", "publishAt": at})
    with _client(fake) as c:
        post = run.post("0042", "youtube", at=at, client=c)
    assert fake.metadata["status"]["publishAt"] == at and post["state"] == "scheduled" and post["publish_at"] == at


def test_refresh_marks_rejected_video_failed(yt):
    fake = FakeGoogle()
    with _client(fake) as c:
        post = run.post("0042", "youtube", client=c)
        fake.final_status = {"uploadStatus": "rejected", "rejectionReason": "duplicate", "privacyStatus": "private"}
        again = run.refresh("0042", post["id"], client=c)
    assert again["state"] == "failed" and "duplicate" in again["error"]


def test_connect_with_loopback_and_pkce(yt, monkeypatch):
    tokens.save_token("youtube", None)
    seen = {}

    def say(msg):
        if "accounts.google.com" in msg:
            url = httpx.URL(msg.strip().splitlines()[-1].strip())
            seen.update(dict(url.params))
            threading.Thread(target=lambda: httpx.get(
                f"{seen['redirect_uri']}?code=the-code&state={seen['state']}", timeout=5)).start()

    with _client(FakeGoogle()) as c:
        acc = youtube.connect(c, say=say, timeout_s=10, paste=False)
    assert acc == {"id": "UC123", "name": "Kênh Thử"}
    assert seen["redirect_uri"].startswith("http://127.0.0.1:") and seen["code_challenge_method"] == "S256"
    assert seen["access_type"] == "offline" and seen["scope"] == youtube.SCOPE
    assert tokens.token("youtube") == "1//rt-abcdef" and state.accounts()["youtube"]["name"] == "Kênh Thử"


def test_second_connect_click_silences_the_first(yt, monkeypatch):
    """Kết nối clicked twice: the first login's thread ends at once (its server is closed) and writes nothing, so the
    second one's result is not turned into "hết 10 phút…" later."""
    import time
    from services.publish import connect
    monkeypatch.setattr(connect, "TTL_S", 1)
    connect.start("youtube")
    first = connect._threads["youtube"]
    monkeypatch.setattr(connect, "TTL_S", 60)
    connect.start("youtube")
    assert first.closed and connect._threads["youtube"] is not first
    connect._result("youtube", True, "Đã kết nối Kênh Thử")          # what the second login writes
    time.sleep(1.6)                                                     # past the first one's 1 s
    assert connect.result("youtube")["ok"] is True
    with pytest.raises(oauth.Superseded):
        first.wait("s", timeout_s=5)                                      # closed: ends now, not in 5 s
    connect._threads.pop("youtube").close()


def test_redirect_with_wrong_state_or_denied_is_refused():
    with pytest.raises(oauth.OAuthError, match="state không khớp"):
        oauth.code_from_url("http://127.0.0.1:5000/?code=x&state=other", "mine")
    with pytest.raises(oauth.OAuthError, match="Huỷ"):
        oauth.code_from_url("http://127.0.0.1:5000/?error=access_denied&state=mine", "mine")
    assert oauth.code_from_url("http://127.0.0.1:5000/?code=abc&state=mine", "mine") == "abc"


def test_disconnect_clears_token(yt):
    with _client(FakeGoogle()) as c:
        assert youtube.disconnect(c) is True
    assert tokens.token("youtube") is None


def test_cli_real_post_asks_first_and_never_leaks(yt, monkeypatch, capsys):
    fake = FakeGoogle()
    monkeypatch.setattr(http, "client", lambda transport=None: httpx.Client(transport=httpx.MockTransport(fake)))
    monkeypatch.setattr("builtins.input", lambda _q: "n")
    assert cli.main(["post", "0042", "--to", "youtube", "--confirm-checklist"]) == 3
    assert fake.requests == [] and record.load("0042")["posts"] == []           # said no → nothing sent
    assert cli.main(["post", "0042", "--to", "youtube"]) == 1                    # checklist not confirmed
    assert cli.main(["post", "0042", "--to", "youtube", "--confirm-checklist", "--yes"]) == 0
    out = capsys.readouterr()
    assert "youtube.com/shorts/vid123" in out.out
    assert cli.main(["post", "0042", "--to", "youtube", "--confirm-checklist", "--yes"]) == 1   # already posted
    assert cli.main(["status", "0042", "--refresh"]) == 0
    text = json.dumps(record.load("0042")) + capsys.readouterr().out
    for leak in ("GOCSPX-secret999", "1//rt-abcdef", "ya29.fresh"):
        assert leak not in text


# ── thumbnail (scene picture) + playlist ────────────────────────────────────────────────────────────────────────────
def _pictures(job):
    from PIL import Image
    (job / "assets" / "images").mkdir(parents=True, exist_ok=True)
    for sid in ("s01", "s02"):
        Image.new("RGB", (576, 1024), (200, 40, 40)).save(job / "assets" / "images" / f"{sid}.png")
    (job / "asset_manifest.json").write_text(json.dumps({"scenes": [
        {"scene_id": "s01", "visual_type": "ai_image", "file": "assets/images/s01.png"},
        {"scene_id": "s02", "visual_type": "ai_image", "file": "assets/images/s02.png"},
        {"scene_id": "s03", "visual_type": "text_card", "file": None}]}), encoding="utf-8")


class FakeGoogleExtras(FakeGoogle):
    def __init__(self, thumb_status=200, **kw):
        super().__init__(**kw)
        self.thumbs, self.created, self.items, self.thumb_status = [], [], [], thumb_status

    def __call__(self, req):
        url = str(req.url)
        if url.startswith(youtube.THUMB_URL):
            self.requests.append(req)
            assert req.headers["Content-Type"] == "image/jpeg" and req.content[:2] == b"\xff\xd8"   # a JPEG
            self.thumbs.append(req.url.params["videoId"])
            return httpx.Response(self.thumb_status, json={} if self.thumb_status == 200 else {"error": {"errors": [{"reason": "forbidden"}]}})
        if url.startswith(f"{youtube.API}/playlists"):
            self.requests.append(req)
            if req.method == "GET":
                return httpx.Response(200, json={"items": [{"id": "PLexisting01", "snippet": {"title": "Giấc ngủ"},
                                                            "status": {"privacyStatus": "public"}, "contentDetails": {"itemCount": 4}}]})
            self.created.append(json.loads(req.content)["snippet"]["title"])
            return httpx.Response(200, json={"id": "PLnewone0001"})
        if url.startswith(f"{youtube.API}/playlistItems"):
            self.requests.append(req)
            self.items.append(json.loads(req.content)["snippet"])
            return httpx.Response(200, json={"id": "item1"})
        return super().__call__(req)


def test_thumbnail_is_scene_s01_and_new_playlist_is_made_once(yt):
    job = yt.parent / "data" / "0042"
    _pictures(job)
    fake = FakeGoogleExtras()
    with _client(fake) as c:
        post = run.post("0042", "youtube", edit={"playlist_new": "Series giấc ngủ"}, client=c)
    assert fake.thumbs == ["vid123"] and post["thumbnail"] == "s01" and post["thumbnail_set"] is True
    assert fake.created == ["Series giấc ngủ"]
    assert fake.items == [{"playlistId": "PLnewone0001", "resourceId": {"kind": "youtube#video", "videoId": "vid123"}}]
    assert post["playlist"] == {"id": "PLnewone0001", "title": "Series giấc ngủ", "new": True, "added": True}
    from services.publish import draft
    p = draft.build("0042", "youtube", edit={"playlist_new": "Series giấc ngủ"})
    again = youtube.after_upload("0042", post, p, _client(fake))                      # a re-run: nothing twice
    assert len(fake.created) == 1 and len(fake.items) == 1 and len(fake.thumbs) == 1 and again["playlist"]["added"]
    assert state.quota_used() == 1600 + 50 + 50 + 50                                   # upload + thumbnail + playlist + item


def test_existing_playlist_and_no_thumbnail(yt):
    job = yt.parent / "data" / "0042"
    _pictures(job)
    fake = FakeGoogleExtras()
    with _client(fake) as c:
        assert youtube.playlists(c) == [{"id": "PLexisting01", "title": "Giấc ngủ", "count": 4, "privacy": "public"}]
        post = run.post("0042", "youtube", edit={"thumbnail": "none", "playlist_id": "PLexisting01",
                                                 "playlist_title": "Giấc ngủ"}, client=c)
    assert fake.thumbs == [] and fake.created == [] and fake.items[0]["playlistId"] == "PLexisting01"
    assert post["playlist"]["added"] and "thumbnail" not in post


def test_thumbnail_refused_does_not_fail_the_post(yt):
    _pictures(yt.parent / "data" / "0042")
    with _client(FakeGoogleExtras(thumb_status=403)) as c:
        post = run.post("0042", "youtube", client=c)
    assert post["state"] == "published" and not post.get("thumbnail_set") and "xác minh kênh" in post["note"]


def test_bad_thumbnail_or_playlist_choice_is_refused(yt):
    from services.publish import draft
    _pictures(yt.parent / "data" / "0042")
    with pytest.raises(draft.DraftError, match="s09"):
        draft.build("0042", "youtube", edit={"thumbnail": "s09"})
    with pytest.raises(draft.DraftError, match="Chọn một"):
        draft.build("0042", "youtube", edit={"playlist_id": "PLexisting01", "playlist_new": "x"})
    with pytest.raises(draft.DraftError, match="Mã danh sách phát"):
        draft.build("0042", "youtube", edit={"playlist_id": "x; rm -rf"})
    p = draft.build("0042", "youtube")
    assert p.thumbnail == "s01" and p.thumbnail_file.endswith("s01.png")              # default: config s01
    steps = youtube.preview(draft.build("0042", "youtube", edit={"playlist_new": "Mới"}))
    assert [s["step"].split(" ")[0] for s in steps] == ["Mở", "Tải", "Đặt", "Tạo", "Thêm"]
